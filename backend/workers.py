"""The worker process for heavy jobs (3.17.13).

Reading faces, comparing photos, the duplicate scan's sampling and comparing, scene hashing, pHash
and song lookups use OpenCV, numpy and shazamio: big libraries, and working memory that a process
keeps once it has had it. They run here, in ONE separate process, started when the first job needs
it and closed when nothing has used it for IDLE_CLOSE seconds -- everything it loaded and used goes
back to the system then. The app itself never loads those libraries (backend/lazy_import.py).

    result = await workers.call(module.function, arg, ...)     # from the app's loop
    result = workers.call_sync(module.function, arg, ...)      # from a worker thread

The function must be a module-level function; its arguments and result go between the processes
(pickled), so they're plain values -- bytes, numbers, strings, lists, dicts -- never numpy arrays
(those would load numpy into the app to be read). What the function logs shows in the app's log,
from "worker".

A job that needs data kept between calls (the duplicate scan's arrays, the performers' faces)
keeps it in `cache` here, under a name of its own; it's gone when the process closes, so such a
job checks with `cached(name)` and sends it again (WorkerLost / a missing entry).

If the process ends unexpectedly (a crash in a library), the call raises WorkerLost and the next
call starts a new process.

3.17.14: on Windows the app runs inside .venv/Scripts/PMVNexus.exe (installer/windows/launcher), and
Python's multiprocessing would start "<Python folder>/PMVNexus.exe" for the worker -- a file that
doesn't exist. The worker is started with the Python the environment was made from (pythonw.exe: no
window) told to use the app's environment (_python_for_worker). If a worker process can't be started
at all, the job runs inside the app as before 3.17.13 (more memory, but nothing fails) and starting
one is tried again after SPAWN_RETRY seconds.
"""
from __future__ import annotations

import asyncio
import os
import sys
import threading
import time
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from typing import Any, Callable, Optional

from loguru import logger

IDLE_CLOSE = 60.0      # seconds without a job before the process closes
SPAWN_RETRY = 600.0    # 3.17.14: a worker that couldn't be started is tried again after this long
_lock = threading.RLock()
_pool: Optional[ProcessPoolExecutor] = None
_pending = 0
_last_used = 0.0
_reaper: Optional[threading.Thread] = None
_log_queue = None
_log_thread: Optional[threading.Thread] = None
_started = 0           # processes started (Monitoring)
_lost = 0              # processes that ended unexpectedly
_spawn_failed_at: Optional[float] = None   # 3.17.14: the last time a worker couldn't be started
_spawn_error = ""

# In the worker process: data kept between calls ({name: value}); IN_WORKER tells code where it runs.
cache: dict[str, Any] = {}
IN_WORKER = False


class WorkerLost(RuntimeError):
    """The worker process ended in the middle of a job (it's started again by the next call)."""


# ------------------------------------------------------------------ the worker process's side
def _worker_init(log_queue, root: str, level: str) -> None:
    global IN_WORKER
    IN_WORKER = True
    import signal
    signal.signal(signal.SIGINT, signal.SIG_IGN)   # Ctrl+C is for the app: it closes this process itself
    # 3.17.15: started with pythonw.exe on Windows (no window) it has no stdout / stderr: code that
    # writes there or needs their file numbers (media_tools._suppress_native_av_output) gets a null device
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
    # 3.17.15: like the app (run.py): FFmpeg / FFprobe started from here open no window on Windows
    try:
        from .winproc import hide_console_windows
        hide_console_windows()
    except Exception:  # noqa: BLE001
        pass
    if root not in sys.path:
        sys.path.insert(0, root)
    try:   # the lowest CPU priority: the app's pages and downloads come first
        if sys.platform == "win32":
            import psutil
            psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
        else:
            os.nice(10)
    except Exception:  # noqa: BLE001
        pass
    logger.remove()

    def forward(message) -> None:
        r = message.record
        text = r["message"]
        if r["exception"] is not None:
            import traceback
            exc = r["exception"]
            text += "\n" + "".join(traceback.format_exception(exc.type, exc.value, exc.traceback))
        extra = {k: v for k, v in r["extra"].items() if isinstance(v, (str, int, float, bool, type(None)))}
        try:
            log_queue.put_nowait((r["level"].name, text, r["name"], extra))
        except Exception:  # noqa: BLE001 -- a full / closed queue: the line is lost, the job isn't
            pass
    logger.add(forward, level=level, format="{message}", catch=True)


def _plain(o):
    """A result made of plain values: numpy numbers / arrays become Python ones (reading a numpy
    value in the app would load numpy into it)."""
    if isinstance(o, (str, bytes, int, float, bool, type(None))):
        return o
    if isinstance(o, dict):
        return {_plain(k): _plain(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, set, frozenset)):
        return type(o)(_plain(v) for v in o)
    if type(o).__module__ == "numpy":
        return o.tolist() if hasattr(o, "tolist") else o.item()
    return o


def _run(fn: Callable, args: tuple):
    """In the worker: one job, its result made plain."""
    return _plain(fn(*args))


def ping() -> int:
    """For tests and Monitoring: the worker's process id."""
    return os.getpid()


def cached(name: str) -> bool:
    return name in cache


def drop(name: str) -> None:
    cache.pop(name, None)


# ------------------------------------------------------------------ the app's side
def _relay_logs(q) -> None:
    while True:
        try:
            item = q.get()
        except (EOFError, OSError, ValueError):
            return
        if item is None:
            return
        level, text, name, extra = item
        try:
            logger.bind(**extra, source=f"worker:{name}").log(level, text)
        except Exception:  # noqa: BLE001
            pass


def _log_level() -> str:
    try:
        from .config import get_settings
        return get_settings().logging.level
    except Exception:  # noqa: BLE001
        return "INFO"


def _python_for_worker() -> Optional[str]:
    """3.17.14: on Windows, inside a virtual environment, the interpreter to start the worker with:
    the environment's base pythonw.exe (python.exe if there's none), pointed at the environment by
    __PYVENV_LAUNCHER__ -- what the environment's own python.exe does, without depending on the name
    of the program the app runs in (PMVNexus.exe). None: multiprocessing's own choice is right."""
    if sys.platform != "win32" or sys.prefix == sys.base_prefix:
        return None
    from pathlib import Path
    venv_python = Path(sys.prefix) / "Scripts" / "python.exe"
    for name in ("pythonw.exe", "python.exe"):
        exe = Path(sys.base_prefix) / name
        if exe.is_file():
            os.environ["__PYVENV_LAUNCHER__"] = str(venv_python)   # inherited by the worker: the app's packages
            return str(exe)
    return None


def _get_pool() -> ProcessPoolExecutor:
    global _pool, _log_queue, _log_thread, _reaper, _started
    with _lock:
        if _pool is None:
            import multiprocessing
            ctx = multiprocessing.get_context("spawn")   # a clean process (the same on Windows and Linux)
            ctx.set_executable(_python_for_worker() or sys.executable)
            if _log_queue is None:
                _log_queue = ctx.Queue()
                _log_thread = threading.Thread(target=_relay_logs, args=(_log_queue,), name="worker-logs", daemon=True)
                _log_thread.start()
            root = str(__import__("pathlib").Path(__file__).resolve().parent.parent)
            _pool = ProcessPoolExecutor(max_workers=1, mp_context=ctx, initializer=_worker_init,
                                        initargs=(_log_queue, root, _log_level()))
            _started += 1
            logger.debug("Worker process started")
            if _reaper is None or not _reaper.is_alive():
                _reaper = threading.Thread(target=_reap, name="worker-reaper", daemon=True)
                _reaper.start()
        return _pool


def _reap() -> None:
    """Closes the process when no job has used it for IDLE_CLOSE seconds."""
    while True:
        time.sleep(min(10.0, IDLE_CLOSE / 2))
        with _lock:
            if _pool is None:
                return
            if _pending or time.monotonic() - _last_used < IDLE_CLOSE:
                continue
        shutdown("idle")
        return


def shutdown(why: str = "", kill: bool = False) -> None:
    """Closes the worker process: when idle (waits for a running job), or at the app's end
    (kill=True: a running job is stopped -- it's done again at the next start)."""
    global _pool
    with _lock:
        pool, _pool = _pool, None
    if pool is not None:
        if kill:
            for pid in list(getattr(pool, "_processes", None) or {}):
                kill_tree(pid)
            pool.shutdown(wait=False, cancel_futures=True)
        else:
            pool.shutdown(wait=True, cancel_futures=True)
        logger.debug("Worker process closed{}", f" ({why})" if why else "")
        if why == "idle":
            try:
                from . import memory
                memory.release()
            except Exception:  # noqa: BLE001
                pass


def _begin() -> None:
    global _pending, _last_used
    with _lock:
        _pending += 1
        _last_used = time.monotonic()


def _end() -> None:
    global _pending, _last_used
    with _lock:
        _pending -= 1
        _last_used = time.monotonic()


def _lost_pool(pool: ProcessPoolExecutor) -> WorkerLost:
    global _pool, _lost
    with _lock:
        if _pool is pool:
            _pool = None
        _lost += 1
    logger.warning("The worker process for heavy jobs ended unexpectedly; it's started again for the next job")
    return WorkerLost("The worker process ended unexpectedly")


def _can_spawn() -> bool:
    return _spawn_failed_at is None or time.monotonic() - _spawn_failed_at >= SPAWN_RETRY


def _spawn_failed(exc: BaseException) -> None:
    """3.17.14: the worker process couldn't be started: jobs run inside the app for a while."""
    global _pool, _spawn_failed_at, _spawn_error
    with _lock:
        pool, _pool = _pool, None
        first = _spawn_failed_at is None
        _spawn_failed_at = time.monotonic()
        _spawn_error = f"{exc.__class__.__name__}: {exc}"
    if pool is not None:
        try:
            pool.shutdown(wait=False, cancel_futures=True)
        except Exception:  # noqa: BLE001
            pass
    (logger.warning if first else logger.debug)(
        "The worker process for heavy jobs couldn't be started ({}): they run inside the app for now "
        "(more memory); it's tried again in {:.0f} minutes", _spawn_error, SPAWN_RETRY / 60)


def _submit(fn: Callable, args: tuple):
    """(pool, future), or (None, None) when the process couldn't be started (_spawn_failed): its
    program not found, a pipe to it broken... A pool that broke later raises BrokenProcessPool."""
    pool = None
    try:
        pool = _get_pool()
        return pool, pool.submit(_run, fn, args)
    except BrokenProcessPool:
        raise _lost_pool(pool) from None
    except (OSError, RuntimeError) as exc:
        _spawn_failed(exc)
        return None, None


async def call(fn: Callable, *args) -> Any:
    """fn(*args) in the worker process, awaited from the app's loop. 3.17.15: a job whose worker
    process ended under it (a crash, or stopped for the memory limit) is tried once more in a new one."""
    try:
        return await _call_once(fn, args)
    except WorkerLost:
        logger.info("Trying {} again in a new worker process", getattr(fn, "__name__", fn))
        return await _call_once(fn, args)


async def _call_once(fn: Callable, args: tuple) -> Any:
    if not _can_spawn():
        return await asyncio.to_thread(_run, fn, args)
    _begin()
    try:
        pool, fut = _submit(fn, args)
        if fut is None:
            return await asyncio.to_thread(_run, fn, args)
        try:
            return await asyncio.wrap_future(fut)
        except BrokenProcessPool:
            raise _lost_pool(pool) from None
    finally:
        _end()


def call_sync(fn: Callable, *args) -> Any:
    """fn(*args) in the worker process, from a worker thread (BLOCKING); tried once more as call()."""
    try:
        return _call_sync_once(fn, args)
    except WorkerLost:
        logger.info("Trying {} again in a new worker process", getattr(fn, "__name__", fn))
        return _call_sync_once(fn, args)


def _call_sync_once(fn: Callable, args: tuple) -> Any:
    if not _can_spawn():
        return _run(fn, args)
    _begin()
    try:
        pool, fut = _submit(fn, args)
        if fut is None:
            return _run(fn, args)
        try:
            return fut.result()
        except BrokenProcessPool:
            raise _lost_pool(pool) from None
    finally:
        _end()


HEAVY = ("numpy", "cv2", "shazamio")
_watching = False


class _HeavyImportWatch:
    """3.17.15: a meta path finder that only notices: the first time OpenCV / numpy / shazamio is
    loaded into the app itself (they belong in the worker process), the log says from where."""

    def find_spec(self, name, path=None, target=None):
        if name in HEAVY and name not in sys.modules:
            import traceback
            where = " <- ".join(f"{f.filename.rsplit('backend', 1)[-1]}:{f.lineno} {f.name}"
                                for f in reversed(traceback.extract_stack(limit=12)) if "backend" in f.filename)
            logger.warning("{} was loaded into the app itself instead of the worker process (more memory): {}",
                           name, where or "?")
        return None


def watch_heavy_imports() -> None:
    """At the app's start (core._start_work)."""
    global _watching
    if not _watching and not IN_WORKER:
        sys.meta_path.insert(0, _HeavyImportWatch())
        _watching = True


def kill_tree(pid: int) -> None:
    """3.17.15: stops the worker process and the programs it started (FFmpeg) -- stopping only the
    worker would leave an FFmpeg running on its own."""
    try:
        import psutil
        proc = psutil.Process(pid)
        for child in proc.children(recursive=True):
            try:
                child.kill()
            except psutil.Error:
                pass
        proc.kill()
    except Exception:  # noqa: BLE001 -- already gone
        pass


def status() -> dict:
    """For Monitoring."""
    with _lock:
        running = _pool is not None
        pid = None
        if running:
            procs = getattr(_pool, "_processes", None) or {}
            pid = next(iter(procs), None)
        return {"running": running, "pid": pid, "jobs": _pending, "started": _started, "lost": _lost,
                "inside_app": not _can_spawn(), "error": _spawn_error if not _can_spawn() else "",
                "idle_seconds": round(time.monotonic() - _last_used) if running and not _pending else 0,
                "closes_after": IDLE_CLOSE}


def memory_mb() -> Optional[float]:
    """The worker process's memory now (None when it isn't running)."""
    pid = status()["pid"]
    if not pid:
        return None
    try:
        import psutil
        return psutil.Process(pid).memory_info().rss / 2**20
    except Exception:  # noqa: BLE001
        return None
