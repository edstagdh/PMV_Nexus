"""Technical details checked against the files (3.17.0).

A video's codec / resolution / file size / duration are saved in the database
when it's downloaded, re-encoded or uploaded. After a restore from an older
backup (or a lost database) they can describe a file that isn't there any more,
for example the original of a video that was re-encoded since. This re-reads
them from every video file (MediaInfo: the file's headers, nothing is decoded),
corrects the ones that differ and writes them into the video's metadata JSON
too ("Sync from files" would otherwise put the old values back).

Runs from Maintenance -> "Check technical details", and by itself after every
backup; both show on Tasks and can be stopped. Repair / update does the same for
the videos it repairs (repair_worker). Video files are only read, never changed.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Optional

from loguru import logger

from ..i18n import L
from .. import activity, media_tools
from ..resources import AUTO, JOB, resources

# item field -> key in media_tools.get_technical_info()
TECH_FIELDS = (("tech_codec", "Video Codec"), ("tech_resolution", "Resolution"),
               ("tech_filesize", "File Size"), ("tech_duration", "Duration"))


def tech_changes(item, tech: dict) -> dict:
    """{item field: value read from the file} for every field that differs. A value the
    file didn't give (MediaInfo couldn't read it) never replaces a saved one."""
    out = {}
    for field, key in TECH_FIELDS:
        value = tech.get(key)
        if value and value != getattr(item, field, None):
            out[field] = value
    return out


def write_tech_to_json(meta_path: Optional[str], tech: dict) -> bool:
    """Puts the file's technical details into the metadata JSON's "video_details" (the other
    keys there are kept). False when there's no readable JSON (nothing is created)."""
    if not meta_path or not tech:
        return False
    path = Path(meta_path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not isinstance(data, dict):
        return False
    details = data.get("video_details") if isinstance(data.get("video_details"), dict) else {}
    if all(details.get(k) == v for k, v in tech.items()):
        return True
    data["video_details"] = {**details, **tech}
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
    except OSError as exc:
        tmp.unlink(missing_ok=True)
        logger.warning("Couldn't write the technical details into {}: {}", path, exc)
        return False
    return True


class TechCheckMixin:
    _tc_task: Optional[asyncio.Task] = None
    _tc_stop = False

    def tech_check_running(self) -> bool:
        return bool(self._tc_task and not self._tc_task.done())

    def start_tech_check(self, source: str = "manual") -> bool:
        """Starts the check of every downloaded video (on Tasks). False when it's already running."""
        if self.tech_check_running():
            return False
        self._tc_stop = False
        state = {"done": 0, "fixed": 0, "missing": 0, "unreadable": 0, "current": None, "ids": []}

        def progress() -> dict:
            item = self._items.get(state["current"] or "")
            return {"done": state["done"], "total": len(state["ids"]), "detail": item.title if item else None,
                    "item": activity.item_ref(item)}

        def stop() -> None:
            self._tc_stop = True

        # activity.start (not track): on Tasks at once, as its own entry also when a Scheduler
        # job (a scheduled backup) started it
        act = activity.start("tech_check", L("Checking the videos' technical details"), source=source, progress=progress)
        act.stopper = stop
        self._tc_task = asyncio.create_task(self._tech_check_all(source, act, state))
        return True

    async def fix_tech_details(self, item, tech: Optional[dict] = None) -> list[str]:
        """Re-reads one video's technical details from its file and saves the ones that
        differ (and the metadata JSON's). The fields changed; [] when nothing did."""
        if tech is None:
            tech = await asyncio.to_thread(media_tools.get_technical_info, str(item.video_path))
        if not tech:
            return []
        changes = tech_changes(item, tech)
        await asyncio.to_thread(write_tech_to_json, item.metadata_path, tech)
        if not changes:
            return []
        async with self._lock:
            if item.id not in self._items:
                return []
            old = {f: getattr(item, f, None) for f in changes}
            for field, value in changes.items():
                setattr(item, field, value)
            item.touch()
            self.db.save_item(item)
        logger.info("Technical details of '{}' [{}] corrected from the file: {}", item.title, item.id,
                    ", ".join(f"{f[5:]} {old[f] or '-'} -> {v}" for f, v in changes.items()))
        return list(changes)

    async def _tech_check_all(self, source: str, act, state: dict) -> None:
        from .file_check import file_state
        ids = state["ids"] = [i.id for i in self._items.values() if i.status == "done" and i.video_path]
        priority = AUTO if source == "auto" else JOB
        try:
            for vid in ids:
                if self._tc_stop or self._shutting_down:
                    break
                item = self._items.get(vid)
                state["done"] += 1
                if item is None or item.status != "done" or not item.video_path:
                    continue
                if await asyncio.to_thread(file_state, item.video_path):
                    state["missing"] += 1
                    continue
                state["current"] = vid
                try:
                    async with resources.use({"disk"}, L("Technical details: {title}", title=item.title or vid), priority,
                                             {"item": vid}):
                        tech = await asyncio.to_thread(media_tools.get_technical_info, str(item.video_path))
                    if not tech:
                        state["unreadable"] += 1
                        continue
                    if await self.fix_tech_details(item, tech):
                        state["fixed"] += 1
                except Exception as exc:  # noqa: BLE001 -- one file mustn't stop the rest
                    state["unreadable"] += 1
                    logger.warning("Couldn't check the technical details of '{}' [{}]: {}", item.title, vid, exc)
                finally:
                    state["current"] = None
            parts = [f"{state['done']} checked", f"{state['fixed']} corrected"]
            if state["missing"]:
                parts.append(f"{state['missing']} file(s) missing")
            if state["unreadable"]:
                parts.append(f"{state['unreadable']} unreadable (see the log)")
            logger.info("Technical details check: {}", " · ".join(parts))
            if self._tc_stop:
                act.finish("cancelled", (f"Stopped by {act.stopped_by} · " if act.stopped_by else "") + " · ".join(parts))
            else:
                act.finish("success", " · ".join(parts))
        except BaseException as exc:
            logger.exception("The technical details check stopped by an error: {}", exc)
            act.finish("failed", L("Stopped by an error (see the log)"))
            if not isinstance(exc, Exception):
                raise
