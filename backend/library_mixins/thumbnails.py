"""
Video thumbnails as WebP (4.3.0): about a third of the size of a JPEG at the same look.

  - Every thumbnail the app saves -- downloaded from the site, made from the file (uploads,
    Repair), picked or uploaded by hand (Set thumbnail), a PMVStash cover -- goes through
    _thumb_as_webp right after it's written, while Server Settings -> Download -> "Save video
    thumbnails as WebP" is on (the default). Same name, ".webp" at the end.
  - The ones already in the library: Maintenance -> Thumbnails -> "Convert to WebP" (on Tasks,
    stoppable). A preserved original ("<name>_original.<ext>", for Revert) is left as it is.
A file that isn't a usable picture stays as it is; one that can't be written is tried again next
time. Pictures shown elsewhere (performer photos, frames, seekbar previews) were WebP already.
"""
from __future__ import annotations

import asyncio
import time
from pathlib import Path

from loguru import logger

from ..i18n import L
from .. import activity, images
from .core import JobBlockedError

JOB = "thumbnails_webp"
SAVE_EVERY = 200


class ThumbnailsMixin:

    async def _thumb_as_webp(self, path) -> Path:
        """A thumbnail just written -> where it is now (the WebP file, or the same file when
        switched off / not a picture / it couldn't be converted)."""
        path = Path(path)
        if not self.settings.download.thumbnails_webp:
            return path
        try:
            new, _before, _after = await asyncio.to_thread(images.thumbnail_to_webp, path)
            return new
        except (ValueError, OSError) as exc:
            logger.debug("Thumbnail {} kept as it is: {}", path.name, exc)
            return path

    @staticmethod
    def _thumb_needs_webp(item) -> bool:
        return bool(item.thumbnail_path) and Path(item.thumbnail_path).suffix.lower() != ".webp"

    def thumbnails_overview(self) -> dict:
        todo = [i for i in self._items.values() if self._thumb_needs_webp(i)]
        size = 0
        for i in todo:
            try:
                size += Path(i.thumbnail_path).stat().st_size
            except OSError:
                pass
        return {"to_convert": len(todo), "bytes": size, "enabled": self.settings.download.thumbnails_webp,
                "running": any(a.get("kind") == JOB for a in activity.running())}

    async def convert_thumbnails(self) -> dict:
        """Maintenance: every thumbnail that isn't WebP yet. Stoppable between files."""
        if any(a.get("kind") == JOB for a in activity.running()):
            raise JobBlockedError(L("Converting thumbnails is already running"))
        todo = [i for i in self._items.values() if self._thumb_needs_webp(i)]
        state = {"done": 0, "converted": 0, "failed": 0, "before": 0, "after": 0}
        stop = {"now": False}

        def progress() -> dict:
            return {"stage": L("Converting thumbnails"), "done": state["done"], "total": len(todo),
                    "detail": L("{n} converted", n=state["converted"])}

        def stop_now() -> None:
            stop["now"] = True
        changed = []
        async with activity.track(JOB, L("Converting thumbnails to WebP"), progress=progress, stop=stop_now) as act:
            for item in todo:
                if stop["now"] or self._shutting_down:
                    break
                state["done"] += 1
                path = Path(item.thumbnail_path) if item.thumbnail_path else None
                if path is None or path.suffix.lower() == ".webp" or item.id not in self._items:
                    continue
                if not path.is_file():
                    continue          # missing: Repair makes it again (as WebP)
                try:
                    new, before, after = await asyncio.to_thread(images.thumbnail_to_webp, path)
                except (ValueError, OSError) as exc:
                    state["failed"] += 1
                    logger.debug("Thumbnail of '{}' not converted: {}", item.title, exc)
                    continue
                async with self._lock:
                    if item.thumbnail_path == str(path):
                        item.thumbnail_path = str(new)
                        item.thumbnail_updated_at = time.time()
                        item.touch()
                        changed.append(item)
                state["converted"] += 1
                state["before"] += before
                state["after"] += after
                if len(changed) >= SAVE_EVERY:
                    await asyncio.to_thread(self.db.save_items, changed)
                    changed = []
                await asyncio.sleep(0)
            if changed:
                await asyncio.to_thread(self.db.save_items, changed)
            saved_mb = (state["before"] - state["after"]) / 2**20
            if act.kind == JOB:
                act.summary = L("{n} thumbnails converted, {mb} MB saved", n=state["converted"], mb=f"{saved_mb:.1f}")
        result = {"converted": state["converted"], "failed": state["failed"], "saved_bytes": state["before"] - state["after"]}
        if stop["now"]:
            result["stopped"] = True
        logger.info("Thumbnails converted to WebP: {} ({} failed, {:.1f} MB saved){}", state["converted"], state["failed"],
                    saved_mb, " -- stopped" if stop["now"] else "")
        return result

    def start_convert_thumbnails(self) -> None:
        if any(a.get("kind") == JOB for a in activity.running()):
            raise JobBlockedError(L("Converting thumbnails is already running"))
        activity.spawn(self.convert_thumbnails(), JOB)
