"""Stall watchdog (3.17.8): says in the log what held the app up.

Everything the web pages ask for is answered by one event loop. Work that runs on it without
pausing (a long loop, reading many files, a slow disk) makes every page wait until it's done. A
small task on the loop notes the time every BEAT seconds; a separate thread looks at that note,
and when the loop hasn't come back for STALL seconds it logs where the loop is (the stack of the
code running there), once per stall, and how long the stall lasted once it ends. Nothing else
changes; the cost is one wake-up of each four times a second.

3.17.11: the same thread logs the app's memory 10 minutes after the start and then every hour
(a warning above MEMORY_WARN), so a version that keeps more than it should shows in the log.
"""
from __future__ import annotations

import asyncio
import sys
import threading
import time
import traceback
from typing import Optional

from loguru import logger

BEAT = 0.25          # how often the loop notes it's alive
STALL = 1.0          # held up this long -> logged
SAME_PLACE_QUIET = 300.0   # the same place logged again only after this long (seconds)
MEMORY_FIRST = 600.0       # 3.17.11: memory logged this long after the start...
MEMORY_EVERY = 3600.0      # ...then this often
MEMORY_WARN = 1024         # MB: above this it's a warning

_last = time.monotonic()
_task: Optional[asyncio.Task] = None
_thread: Optional[threading.Thread] = None
_stop = threading.Event()


def _where(thread_id: int) -> tuple[str, str]:
    """(the app's innermost line, the app's frames innermost first) on the loop's thread."""
    frame = sys._current_frames().get(thread_id)
    if frame is None:
        return "", ""
    stack = traceback.extract_stack(frame)

    def short(f) -> str:
        path = f.filename.replace("\\", "/")
        return f"{path.split('/backend/')[-1] if '/backend/' in path else path.split('/')[-1]}:{f.lineno} {f.name}"

    ours = [f for f in stack if "/backend/" in f.filename.replace("\\", "/")][-8:]
    if not ours:
        return short(stack[-1]), short(stack[-1])
    text = " <- ".join(short(f) for f in reversed(ours))
    if stack[-1] is not ours[-1]:   # inside a library call: which one
        text += f" (in {short(stack[-1])})"
    return short(ours[-1]), text


def _memory_mb() -> Optional[float]:
    try:
        import psutil
        return psutil.Process().memory_info().rss / 2**20
    except Exception:  # noqa: BLE001 -- psutil missing: nothing logged
        return None


def _log_memory() -> None:
    mb = _memory_mb()
    if mb is None:
        return
    extra = ""
    try:   # 3.17.13: with the worker process and FFmpeg
        from . import memory
        u = memory.usage()
        if u["worker"] or u["tools"]:
            extra = f" (with its worker process {u['worker'] or 0:.0f} MB and FFmpeg {u['tools']:.0f} MB: {u['total']:.0f} MB)"
    except Exception:  # noqa: BLE001
        pass
    if mb > MEMORY_WARN:
        logger.warning("The app is using {:.0f} MB of memory (more than {} MB){}", mb, MEMORY_WARN, extra)
    else:
        logger.info("The app is using {:.0f} MB of memory{}", mb, extra)


def _watch(thread_id: int) -> None:
    logged_at: dict[str, float] = {}
    stall_start: Optional[float] = None
    place = ""
    memory_at = time.monotonic() + MEMORY_FIRST
    while not _stop.wait(BEAT):
        now = time.monotonic()
        if now >= memory_at:
            memory_at = now + MEMORY_EVERY
            _log_memory()
        held = now - _last
        if held >= STALL:
            if stall_start is None:
                stall_start = _last
                place, stack = _where(thread_id)
                if now - logged_at.get(place, -1e9) >= SAME_PLACE_QUIET:
                    logged_at[place] = now
                    logger.warning("The app is held up (no answer for {:.1f} s) by: {}", held, stack or "?")
                else:
                    place = ""   # logged lately: its end isn't logged either
        elif stall_start is not None:
            if place:
                logger.warning("The app was held up for {:.1f} s by: {}", _last - stall_start, place)
            stall_start, place = None, ""


async def _beat() -> None:
    global _last
    while True:
        _last = time.monotonic()
        await asyncio.sleep(BEAT)


def start() -> None:
    """At startup, on the loop."""
    global _task, _thread, _last
    if _task is not None:
        return
    _last = time.monotonic()
    _stop.clear()
    _task = asyncio.get_running_loop().create_task(_beat())
    _thread = threading.Thread(target=_watch, args=(threading.get_ident(),), name="loop-watch", daemon=True)
    _thread.start()


def stop() -> None:
    global _task
    _stop.set()
    if _task is not None:
        _task.cancel()
        _task = None
