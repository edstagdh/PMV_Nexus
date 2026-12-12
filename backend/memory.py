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
