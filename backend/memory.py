"""Giving memory back to the system once the app goes quiet (3.17.12).

Python and the C libraries it uses (OpenCV, numpy, SQLite) keep memory they freed for the next time
instead of returning it to the system, so after a big job the app can stay hundreds of MB bigger
than what it still uses. When the last task has finished and nothing new started for IDLE_AFTER
seconds, release() collects Python's garbage and asks the C library to return its free memory:
malloc_trim on Linux, _heapmin + HeapCompact on Windows. Nothing still in use is dropped; it costs
well under a second, and only when the app is idle.
"""
from __future__ import annotations

import asyncio
import gc
import sys
import time
from typing import Optional

from loguru import logger

IDLE_AFTER = 60.0   # seconds without a running task before memory is given back
_timer: Optional[asyncio.TimerHandle] = None


def _rss_mb() -> Optional[float]:
    try:
        import psutil
        return psutil.Process().memory_info().rss / 2**20
    except Exception:  # noqa: BLE001
        return None


def _trim() -> None:
    import ctypes
    if sys.platform.startswith("linux"):
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    elif sys.platform == "win32":
        ctypes.cdll.ucrtbase._heapmin()            # the C runtime's free memory (OpenCV, numpy, SQLite)
        k32 = ctypes.windll.kernel32
        heaps = (ctypes.c_void_p * 256)()
        for n in range(min(k32.GetProcessHeaps(256, heaps), 256)):
            k32.HeapCompact(ctypes.c_void_p(heaps[n]), 0)


def release() -> None:
    """BLOCKING (well under a second). Collect garbage and give free memory back to the system."""
    before = _rss_mb()
    gc.collect()
    try:
        _trim()
    except Exception:  # noqa: BLE001 -- not offered on this system: garbage collection alone
        logger.debug("Giving memory back to the system isn't available here", exc_info=True)
    after = _rss_mb()
    if before is not None and after is not None:
        logger.debug("Memory given back to the system: {:.0f} MB -> {:.0f} MB", before, after)


def when_idle(running: int) -> None:
    """Called when a task finishes (activity.Activity.finish) with the number still running: once
    none has run for IDLE_AFTER seconds, release() on a worker thread. A new task cancels nothing --
    the check is made again when the time is up."""
    global _timer
    if running or _timer is not None:
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    _timer = loop.call_later(IDLE_AFTER, _fire)


def _fire() -> None:
    global _timer
    _timer = None
    from . import activity
    if activity.count():
        return   # another task started meanwhile: tried again when that one finishes
    asyncio.get_running_loop().run_in_executor(None, release)


# ------------------------------------------------------------------ 3.17.13: the memory limit
TIGHT_AT = 0.8      # of the limit: new heavy steps wait from here...
EASY_AT = 0.7       # ...until it's below this again
WATCH_EVERY = 3.0   # seconds
_watch_thread = None
_last_usage: dict = {}
_stopped_worker_at = 0.0


def usage() -> dict:
    """The app's memory now, MB: the app itself, the worker process, FFmpeg and other programs it
    started, and the total (what the limit counts)."""
    out = {"app": None, "worker": None, "tools": 0.0, "total": None, "tools_count": 0}
    try:
        import psutil
        from . import workers
        me = psutil.Process()
        out["app"] = me.memory_info().rss / 2**20
        wpid = workers.status()["pid"]
        tools = 0.0
        for child in me.children(recursive=True):
            try:
                mb = child.memory_info().rss / 2**20
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
            if child.pid == wpid:
                out["worker"] = mb
            else:
                tools += mb
                out["tools_count"] += 1
        out["tools"] = tools
        out["total"] = out["app"] + (out["worker"] or 0) + tools
    except Exception:  # noqa: BLE001 -- psutil missing / not allowed: no figures
        pass
    return out


def _limit_mb() -> int:
    try:
        from .config import get_settings
        return int(get_settings().tasks.memory_limit_mb or 0)
    except Exception:  # noqa: BLE001
        return 0


def _check_limit() -> None:
    """Near the limit: new heavy steps wait (resources.memory_tight). Over it: the worker process is
    stopped -- its job fails and is tried again later; the app, downloads and pages go on."""
    global _last_usage, _stopped_worker_at
    from .resources import resources
    u = _last_usage = usage()
    limit = _limit_mb()
    total = u["total"]
    if not limit or total is None:
        resources.set_memory_tight(False)
        return
    if total >= limit * TIGHT_AT and not resources.memory_tight:
        logger.info("Memory near its limit ({:.0f} of {} MB): new heavy work waits", total, limit)
        resources.set_memory_tight(True)
    elif total < limit * EASY_AT and resources.memory_tight:
        logger.info("Memory below its limit again ({:.0f} of {} MB): heavy work goes on", total, limit)
        resources.set_memory_tight(False)
    if total > limit and u["worker"] and time.monotonic() - _stopped_worker_at > 30:
        from . import workers
        pid = workers.status()["pid"]
        logger.warning("The app used {:.0f} MB, more than its limit of {} MB (the worker process {:.0f} MB): "
                       "the worker process is stopped, its job is tried again later", total, limit, u["worker"])
        _stopped_worker_at = time.monotonic()
        try:
            import psutil
            psutil.Process(pid).kill()
        except Exception as exc:  # noqa: BLE001
            logger.debug("Couldn't stop the worker process: {}", exc)


def _watch() -> None:
    while True:
        time.sleep(WATCH_EVERY)
        try:
            _check_limit()
        except Exception:  # noqa: BLE001 -- the watch must never stop
            logger.debug("Memory watch failed", exc_info=True)


def start_watch() -> None:
    """At the app's start (library_manager.start)."""
    global _watch_thread
    import threading
    if _watch_thread is None or not _watch_thread.is_alive():
        _watch_thread = threading.Thread(target=_watch, name="memory-watch", daemon=True)
        _watch_thread.start()


def last_usage() -> dict:
    return dict(_last_usage) if _last_usage else usage()
