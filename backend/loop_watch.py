"""Stall watchdog (3.17.8): says in the log what held the app up.

Everything the web pages ask for is answered by one event loop. Work that runs on it without
pausing (a long loop, reading many files, a slow disk) makes every page wait until it's done. A
small task on the loop notes the time every BEAT seconds; a separate thread looks at that note,
and when the loop hasn't come back for STALL seconds it logs where the loop is (the stack of the
code running there), once per stall, and how long the stall lasted once it ends. Nothing else
changes; the cost is one wake-up of each four times a second.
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


def _watch(thread_id: int) -> None:
    logged_at: dict[str, float] = {}
    stall_start: Optional[float] = None
    place = ""
    while not _stop.wait(BEAT):
        now = time.monotonic()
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
