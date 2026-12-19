"""When nobody uses the app (3.17.13, Server Settings -> Background work).

The library and the performer tables are kept in memory so pages and filters are quick: a few
hundred MB with thousands of videos and performers. When nobody has used the app (no page, no
request from a browser or an extension) for `unload_idle_minutes` and nothing is running -- no task,
download, re-encode, upload, video playing, nothing waiting for its turn -- they leave memory
(unload_library). Whatever needs them next reads them again from the database (Reloaded below):
the first page after that takes about a second longer. Every change is saved to the database as it
happens, so nothing is lost by dropping them.

restart_idle_above_mb (0 = never): idle the same way and the app itself above this for
RESTART_AFTER seconds -> it restarts (backend/app_control.request_restart): a fresh process, back
to its smallest. Only when it runs under run.py's supervisor (or the tray), which starts it again.
After such a restart the start-up checks are skipped (after_idle_restart), so the new process stays
small: since 4.0.0 start-up reads neither the library nor the performer tables (core._load).
"""
from __future__ import annotations

import asyncio
import sys
import threading
import time
from typing import Optional

from loguru import logger

from .. import activity, usage

CHECK_EVERY = 60.0      # seconds
RESTART_AFTER = 600.0   # seconds idle and above the line before a restart
IDLE_RESTART_KEY = "idle_restart_at"   # 4.0.0: app_state -- set just before an idle restart
IDLE_RESTART_FRESH = 900.0             # a mark older than this is from a restart that never happened

_MISSING = object()
_load_lock = threading.RLock()


class Reloaded:
    """A table kept in memory that may be dropped while the app is idle: read again from the
    database (by the owner's `loader` method) the first time it's used after that."""

    def __init__(self, loader: str):
        self.loader = loader

    def __set_name__(self, owner, name: str) -> None:
        self.name = name
        self.key = "_mem" + name

    def __get__(self, obj, owner=None):
        if obj is None:
            return self
        d = obj.__dict__
        value = d.get(self.key, _MISSING)
        if value is _MISSING:
            with _load_lock:
                value = d.get(self.key, _MISSING)
                if value is _MISSING:
                    getattr(obj, self.loader)(self.name)
                    value = d[self.key]
        return value

    def __set__(self, obj, value) -> None:
        obj.__dict__[self.key] = value

    def drop(self, obj) -> None:
        obj.__dict__.pop(self.key, None)

    def loaded(self, obj) -> bool:
        return self.key in obj.__dict__


def _caller() -> str:
    """Which code needed the data again (for the log)."""
    f = sys._getframe(3)
    for _ in range(6):
        if f is None:
            break
        if "idle.py" not in f.f_code.co_filename:
            return f"{f.f_code.co_filename.rsplit('backend', 1)[-1]}:{f.f_code.co_name}"
        f = f.f_back
    return "?"


class IdleMixin:
    _idle_task: Optional[asyncio.Task] = None
    _unloaded_at: Optional[float] = None
    _unloads = 0
    _reloads = 0
    _restart_since: Optional[float] = None

    # ------------------------------------------------------------ loading again
    def _wake_items(self, _name: str) -> None:
        started = time.monotonic()
        self._items = self.db.load_all()
        if self._unloaded_at is not None:
            self._reloads += 1
            logger.info("The library was read into memory again ({} videos, {:.1f} s) for {}",
                        len(self._items), time.monotonic() - started, _caller())
            self._unloaded_at = None
        else:   # 4.0.0: not read at start any more -- the first use reads it
            logger.info("The library was read into memory ({} videos, {:.1f} s) for {}",
                        len(self._items), time.monotonic() - started, _caller())

    def _wake_performers(self, _name: str) -> None:
        self._perf_load()

    def library_in_memory(self) -> bool:
        return Reloaded_loaded(self, "_items")

    # ------------------------------------------------------------ dropping
    def app_busy(self) -> Optional[str]:
        """Why the app isn't idle now, or None."""
        from .. import workers
        from ..resources import resources
        if activity.count():
            return "a task is running"
        if workers.status()["jobs"]:
            return "the worker process is busy"
        snap = resources.snapshot()
        if snap["holding"] or snap["waiting"] or snap["live"]:
            return "heavy work is running or waiting"
        for name in ("_active_download_tasks", "_active_metadata_tasks"):
            if getattr(self, name, None):
                return "a download is running"
        for name in ("_reencode_queue", "_repair_queue", "_sb_queue", "_fr_queue"):
            if getattr(self, name, None):
                return "work is queued"
        if Reloaded_loaded(self, "_items") and any(
                i.status in ("pending", "fetching", "downloading") or i.reencode_status in ("queued", "encoding")
                for i in list(self._items.values())):
            return "downloads or re-encodes are waiting"
        try:
            from ..now_playing import now_playing
            if now_playing.playing_count():
                return "a video is playing"
        except Exception:  # noqa: BLE001
            pass
        if any(u.get("state") not in ("done", "failed") for u in (getattr(self, "_uploads", None) or {}).values()):
            return "an upload is in progress"
        return None

    def unload_library(self, why: str = "") -> bool:
        """The library and performer tables leave memory (read again when needed). -> False when
        they weren't in memory."""
        with _load_lock:
            if not Reloaded_loaded(self, "_items") and not self._perf_loaded:
                return False
            n = len(self._items) if Reloaded_loaded(self, "_items") else 0
            for cls in type(self).__mro__:
                for attr in cls.__dict__.values():
                    if isinstance(attr, Reloaded):
                        attr.drop(self)
            self._perf_loaded = False
            self._links_cache = None
            self._scene_links = None
            self._dup_plan_cache = (0.0, None)
            self._unloaded_at = time.time()
            self._unloads += 1
        logger.info("The library ({} videos) and performer data left memory{}; they're read again when needed",
                    n, f" ({why})" if why else "")
        return True

    # ------------------------------------------------------------ the check, every minute
    def _ensure_idle_watch(self) -> None:
        if self._idle_task is None or self._idle_task.done():
            self._idle_task = asyncio.create_task(self._idle_loop())

    async def _idle_loop(self) -> None:
        while not self._shutting_down:
            await asyncio.sleep(CHECK_EVERY)
            try:
                await self._idle_check()
            except Exception:  # noqa: BLE001 -- the watch must never stop
                logger.debug("Idle check failed", exc_info=True)

    async def _idle_check(self) -> None:
        from .. import app_control, memory, workers
        cfg = self.settings.tasks
        quiet = usage.seconds_since_use()
        busy = self.app_busy()
        if busy:
            self._restart_since = None
            return
        if cfg.unload_idle_minutes and quiet >= cfg.unload_idle_minutes * 60:
            dropped = self.unload_library(f"nobody used the app for {cfg.unload_idle_minutes} minutes")
            if workers.status()["running"]:
                await asyncio.to_thread(workers.shutdown, "idle")
            if dropped:
                await asyncio.to_thread(memory.release)
        line = cfg.restart_idle_above_mb
        if not line or quiet < RESTART_AFTER:
            self._restart_since = None
            return
        mb = memory._rss_mb() or 0
        if mb <= line:
            self._restart_since = None
            return
        if self._restart_since is None:
            self._restart_since = time.monotonic()
            return
        if time.monotonic() - self._restart_since >= RESTART_AFTER and app_control.can_restart():
            self._restart_since = None
            self.db.set_app_state(IDLE_RESTART_KEY, time.time())   # 4.0.0: the next start stays quiet
            if not app_control.request_restart(f"idle and using {mb:.0f} MB (more than {line} MB)"):
                self.db.set_app_state(IDLE_RESTART_KEY, None)

    def after_idle_restart(self) -> bool:
        """4.0.0: was this start an idle restart (the last few minutes)? Then the start-up checks
        (performer photos, faces, notifications, upload dates) are skipped -- they ran in the process
        before, and their daily jobs still run. Asked once: the mark is cleared."""
        at = self.db.get_app_state(IDLE_RESTART_KEY, None)
        if at is None:
            return False
        self.db.set_app_state(IDLE_RESTART_KEY, None)
        try:
            return 0 <= time.time() - float(at) < IDLE_RESTART_FRESH
        except (TypeError, ValueError):
            return False

    def idle_status(self) -> dict:
        """For Monitoring."""
        return {"library_in_memory": Reloaded_loaded(self, "_items"), "unloaded_at": self._unloaded_at,
                "unloads": self._unloads, "reloads": self._reloads, "idle_seconds": round(usage.seconds_since_use()),
                "busy": self.app_busy()}


def Reloaded_loaded(obj, name: str) -> bool:   # noqa: N802
    """Is this Reloaded table in memory now (without loading it)?"""
    for cls in type(obj).__mro__:
        attr = cls.__dict__.get(name)
        if isinstance(attr, Reloaded):
            return attr.loaded(obj)
    return name in obj.__dict__
