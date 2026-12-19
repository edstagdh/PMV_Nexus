"""
Details written into the video files (4.0.0): title, performers, creators, date, tags, music,
description and the video's link go into the file's own tags, so other players, file managers
and media servers show them. Nothing is re-encoded -- FFmpeg copies every stream into a new file
with the tags (media_tools.write_metadata), which is checked and then put in place of the old one
(its date is kept). Which details: Server Settings -> Downloads (settings.embed).

When:
  - new downloads and uploads, right away (settings.embed.new_videos);
  - re-encodes write them into the new file as it's made (media_tools.reencode_video metadata=);
  - the videos already in the library: Maintenance -> "Write details into the video files", or
    the Scheduler job of the same name (only files whose details changed since they were written:
    LibraryItem.embedded_meta holds a fingerprint of what was written).

Tags (MP4 / MOV; MKV / WebM get the same names): title, artist = performers, album_artist =
creators (or the uploader), date, genre = tags, composer = music, description, comment = the link.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Optional

from loguru import logger

from ..i18n import L
from ..resources import AUTO, JOB, resources
from .. import activity, media_tools, open_files
from ..spellings import spellings
from .core import JobBlockedError

_ACTIVE = ("queued", "encoding")
TAG_VERSION = 1          # bump to write every file again when what's written changes


def _join(values) -> str:
    return ", ".join(v for v in dict.fromkeys(str(x).strip() for x in values or []) if v)


class EmbedMetaMixin:

    # ------------------------------------------------------------- what's written
    def embed_tags(self, item) -> dict:
        """The tags for this video, by the chosen fields (Server Settings -> Downloads). Every tag
        a field can write is listed -- an empty one removes what an older write put there."""
        fields = set(self.settings.embed.fields)
        on = lambda f: f in fields   # noqa: E731
        link = item.url if item.url and not str(item.url).startswith("local:") else ""
        return {
            "title": (item.title or "") if on("title") else "",
            "artist": _join(spellings.canon_list("performers", item.performers)) if on("performers") else "",
            "album_artist": _join(item.creators_or_uploader()) if on("creators") else "",
            "date": (item.upload_date or "")[:10] if on("date") else "",
            "genre": _join(spellings.canon_list("tags", item.tags)) if on("tags") else "",
            "composer": _join(spellings.canon_list("music", item.music)) if on("music") else "",
            "description": (item.description or "") if on("description") else "",
            "comment": link if on("link") else "",
        }

    def embed_signature(self, item) -> str:
        raw = json.dumps([TAG_VERSION, self.embed_tags(item)], sort_keys=True, ensure_ascii=False)
        return hashlib.sha1(raw.encode()).hexdigest()[:16]

    def embed_due(self, item) -> bool:
        """A finished video whose file doesn't carry its current details yet."""
        return (item.status == "done" and bool(item.video_path) and item.reencode_status not in _ACTIVE
                and Path(item.video_path).suffix.lower() in media_tools.EMBED_FORMATS
                and item.embedded_meta != self.embed_signature(item))

    # ------------------------------------------------------------- writing one file
    async def write_item_details(self, item, priority=JOB, force: bool = False) -> bool:
        """Writes the video's details into its file. True when the file was rewritten, False when
        nothing was needed. Raises RuntimeError when it didn't work (the original stays)."""
        sig = self.embed_signature(item)
        if not force and item.embedded_meta == sig:
            return False
        path = item.video_path
        if not path or not Path(path).is_file():
            raise RuntimeError(L("The video file isn't there"))
        if Path(path).suffix.lower() not in media_tools.EMBED_FORMATS:
            return False
        size = os.path.getsize(path)
        free = shutil.disk_usage(Path(path).parent).free
        if free < size + 512 * 1024 * 1024:
            raise RuntimeError(L("Not enough free space to write the details ({mb} MB free, {needed} MB needed)",
                                 mb=free // 2 ** 20, needed=size // 2 ** 20))
        tags = self.embed_tags(item)
        async with resources.use({"disk"}, L("Writing details into {name}", name=Path(path).name), priority, {"item": item.id}):
            before = os.stat(path)
            tmp = await asyncio.to_thread(media_tools.write_metadata, path, tags)
            if tmp is None:
                raise RuntimeError(L("FFmpeg couldn't write the details (see the log)"))
            try:
                for attempt in range(3):
                    open_files.release(path)   # an open stream would block the swap on Windows
                    try:
                        os.replace(tmp, path)
                        break
                    except PermissionError:
                        if attempt == 2:
                            raise
                        await asyncio.sleep(2)
            except OSError as exc:
                Path(tmp).unlink(missing_ok=True)
                raise RuntimeError(L("Couldn't replace the file: {error}", error=exc)) from exc
            try:
                os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))   # the file's date stays (Untracked / adopt use it)
            except OSError:
                pass
            source_hash = None
            if item.local_phash:   # the picture is the same, so the fingerprint stays; only the file changed
                source_hash = await asyncio.to_thread(media_tools.compute_file_sha256, path)
        after = os.path.getsize(path)
        async with self._lock:
            if item.id not in self._items:
                return True
            item.embedded_meta = sig
            if source_hash:
                item.local_phash_source_hash = source_hash
                item.local_phash_source_size = after
            item.touch()
            self.db.save_item(item)
        logger.info("Details written into the file of '{}' [{}] ({:.1f} -> {:.1f} MB)", item.title, item.id,
                    size / 2 ** 20, after / 2 ** 20)
        return True

    async def write_details_after_new(self, item) -> None:
        """After a download / upload, when "new videos" is on. Never fails the download."""
        if not self.settings.embed.new_videos:
            return
        try:
            await self.write_item_details(item, priority=AUTO)
        except Exception as exc:  # noqa: BLE001 -- the video itself is fine
            logger.warning("Couldn't write the details into the file of '{}' [{}]: {}", item.title, item.id, exc)

    def embed_overview(self) -> dict:
        items = [i for i in self._items.values() if i.status == "done" and i.video_path]
        due = sum(1 for i in items if self.embed_due(i))
        written = sum(1 for i in items if i.embedded_meta)
        return {"videos": len(items), "due": due, "written": written,
                "running": any(a.get("kind") == "embed_meta" for a in activity.running()),
                "new_videos": self.settings.embed.new_videos, "fields": self.settings.embed.fields}

    # ------------------------------------------------------------- the whole library
    async def run_embed_meta(self) -> dict:
        """Maintenance / Scheduler job "Write details into the video files": every finished video
        whose file doesn't carry its current details. Changes files, so it doesn't run alongside
        other jobs that do. Stoppable between files."""
        if not self._try_acquire_invasive_lock("embed_meta"):
            raise JobBlockedError(L("Blocked: '{job}' is already running", job=self._invasive_lock_holder))
        state = {"done": 0, "written": 0, "failed": 0, "total": 0, "current": None, "item": None}
        stop = {"now": False}
        try:
            items = [i for i in self._items.values() if self.embed_due(i)]
            state["total"] = len(items)

            def progress() -> dict:
                return {"stage": L("Writing details"), "done": state["done"], "total": state["total"],
                        "detail": f"{state['written']} written" + (f" · {state['current']}" if state["current"] else ""),
                        "item": state["item"] if state["current"] else None}

            def stop_now() -> None:
                stop["now"] = True

            async with activity.track("embed_meta", L("Writing details into the video files"), progress=progress, stop=stop_now):
                for item in items:
                    if stop["now"] or self._shutting_down:
                        break
                    state["done"] += 1
                    if item.id not in self._items or not self.embed_due(item) or not Path(item.video_path).is_file():
                        continue
                    state["current"], state["item"] = item.title, activity.item_ref(item)
                    try:
                        if await self.write_item_details(item):
                            state["written"] += 1
                    except Exception as exc:  # noqa: BLE001 -- one bad file mustn't stop the rest
                        state["failed"] += 1
                        logger.warning("Couldn't write the details into '{}' [{}]: {}", item.title, item.id, exc)
                    finally:
                        state["current"] = None
            result = {"checked": state["done"], "written": state["written"], "failed": state["failed"]}
            if stop["now"]:
                result["stopped"] = True
            logger.info("Write details into the video files: {}", result)
            return result
        finally:
            self._release_invasive_lock("embed_meta")

    def start_embed_meta(self) -> None:
        """Maintenance button: the job in the background (409 handled by the caller)."""
        if self._invasive_lock_holder:
            raise JobBlockedError(L("Blocked: '{job}' is already running", job=self._invasive_lock_holder))
        activity.spawn(self.run_embed_meta(), "embed_meta")

    def details_for_reencode(self, item) -> Optional[dict]:
        """The tags for a re-encode to write into the new file as it's made (its old tags aren't
        copied), when this video's file carried them -- so the new file needs no second pass."""
        if not item.embedded_meta:
            return None
        return self.embed_tags(item)
