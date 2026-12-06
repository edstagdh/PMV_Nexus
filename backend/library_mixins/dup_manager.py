"""Duplicates -> Merged and Not duplicates (3.12.0).

Merged: the copies removed as duplicates, each with the video it was merged into. One can be
brought back (Server Settings -> Duplicate scan -> "Switching a merged pair", or asked each time):
- undo: it becomes a library video again, and the pair is marked "not duplicates";
- swap: it comes back, then the kept video is merged into it (its playlists, favorites, where
  everyone was in it and its watch history move over; its files are removed as for any merge).
Its file is used when it's still in the download folder (a merge leaves a file that was in use);
otherwise it's downloaded again -- only when the site still has it.

Not duplicates: the groups marked "Not duplicates", which can be shown again.
"""
from __future__ import annotations

import asyncio
import os
import time
from pathlib import Path
from typing import Optional

from loguru import logger

from ..i18n import L
from .. import activity
from ..notifications import notify, title_of, video_link
from ..models import LibraryItem

SWAPS_KEY = "dup_swaps"   # app_state: {brought-back id: {"into": id to merge into it once it's downloaded, "at": ts}}
SWAP_DAYS = 14            # 3.17.3: a swap not finished by then is dropped (both videos stay)


def _swap_target(entry) -> Optional[str]:
    """The kept id of a swap entry (3.17.3 dict, or the id itself as written before)."""
    return entry.get("into") if isinstance(entry, dict) else entry


class DupManagerMixin:
    # ------------------------------------------------------------ lists
    def merged_list(self) -> list[dict]:
        swaps = self.db.get_app_state(SWAPS_KEY, {}) or {}
        out = []
        for item in self._items.values():
            if item.status != "merged":
                continue
            kept = self._items.get(item.merged_into or "")
            out.append({"id": item.id, "url": item.url, "site": item.site, "title": item.merged_title or None,
                        "merged_at": item.merged_at or item.updated_at,
                        "kept": {"id": kept.id, "title": kept.title, "status": kept.status} if kept else None,
                        "swap_pending": item.id in swaps})
        for vid, entry in swaps.items():   # brought back, waiting to finish downloading
            item = self._items.get(vid)
            if item and item.status != "merged":
                kept = self._items.get(_swap_target(entry) or "")
                out.append({"id": vid, "url": item.url, "site": item.site, "title": item.title, "merged_at": None,
                            "kept": {"id": kept.id, "title": kept.title, "status": kept.status} if kept else None,
                            "swap_pending": True, "coming_back": item.status})
        out.sort(key=lambda r: r["merged_at"] or 9e12, reverse=True)
        return out

    def not_duplicates_list(self) -> list[dict]:
        out = []
        for row in self.db.list_ignored_issues(issue_type="duplicate"):
            ids = row["item_ids"] if isinstance(row["item_ids"], list) else []
            out.append({"item_ids": ids, "items": [{"id": i, "title": getattr(self._items.get(i), "title", None),
                                                    "status": getattr(self._items.get(i), "status", None)} for i in ids]})
        return out

    def show_again(self, item_ids: list[str]) -> None:
        """A group marked "Not duplicates" can be found again by the next scan."""
        self.db.unignore_issue("duplicate", item_ids)
        logger.info("Duplicates: {} can be found as duplicates again", ", ".join(item_ids))

    # ------------------------------------------------------------ bringing one back
    def _leftover_video(self, vid: str) -> Optional[Path]:
        """BLOCKING. A video file in the download folder with this id that no video uses."""
        from .untracked_files import _kind, _norm
        tracked, keep = self._tracked_paths()
        root = _norm(self.settings.output_dir) + os.sep
        for p in self._untracked_with_ids(tracked, keep):
            if _norm(p).startswith(root) and _kind(p) == "video" and self._video_id_of(p.name) == vid and p.is_file() and p.stat().st_size:
                return p
        return None

    async def bring_back_merged(self, video_id: str, mode: str, user_id: Optional[str]) -> dict:
        if mode not in ("undo", "swap"):
            raise ValueError(L("Unknown way to switch"))
        item = self._items.get(video_id)
        if not item or item.status != "merged":
            raise KeyError(video_id)
        kept_id = item.merged_into
        kept = self._items.get(kept_id or "")
        if mode == "swap" and (not kept or kept.status != "done"):
            raise ValueError(L("The video it was merged into isn't in the library any more -- use Get it back instead"))
        if self.adopt_running():
            raise ValueError(L("Videos are being added from Untracked files -- try again when that's done"))
        leftover = await asyncio.to_thread(self._leftover_video, video_id)
        how = "file" if leftover else "download"
        if not leftover:
            found = await self._site_details(video_id)
            if not found:
                raise ValueError(L("The site doesn't have it any more, and its file isn't in the download folder"))
        # from here the merged row is replaced; on any failure it's put back as it was
        async with self._lock:
            self._items.pop(video_id, None)
        try:
            if leftover:
                untracked = await asyncio.to_thread(self._untracked_with_ids, *self._tracked_paths())
                await self._adopt_one(video_id, leftover, untracked, user_id)
            else:
                async with self._lock:
                    new = LibraryItem(id=video_id, url=item.url, site=item.site, status="fetching",
                                      title=item.merged_title or "Fetching details...", added_by=user_id)
                    self._items[video_id] = new
                    self.db.save_item(new)
                self._ensure_metadata_worker()
        except BaseException:
            async with self._lock:
                self._items[video_id] = item
                self.db.save_item(item)
            raise
        if mode == "swap":
            swaps = self.db.get_app_state(SWAPS_KEY, {}) or {}
            swaps[video_id] = {"into": kept_id, "at": time.time()}
            self.db.set_app_state(SWAPS_KEY, swaps)
        elif kept:
            self.db.ignore_issue("duplicate", sorted([video_id, kept.id]))   # you want both: not found again
        logger.info("Duplicates: [{}] brought back ({}; {}){}", video_id, "its file was still there" if leftover else "downloading it again",
                    mode, f", then [{kept_id}] is merged into it" if mode == "swap" else "")
        if mode == "swap" and leftover:
            await self.complete_dup_swap(video_id)
        return {"ok": True, "how": how, "mode": mode}

    def drop_dup_swap(self, video_id: str, why: str) -> None:
        """3.17.3: forget a swap without finishing it (its download failed, it was removed, too old)."""
        swaps = self.db.get_app_state(SWAPS_KEY, {}) or {}
        gone = {k for k, v in swaps.items() if k == video_id or _swap_target(v) == video_id}
        if gone:
            self.db.set_app_state(SWAPS_KEY, {k: v for k, v in swaps.items() if k not in gone})
            logger.info("Duplicates: swap for {} dropped: {}", ", ".join(f"[{k}]" for k in sorted(gone)), why)

    async def complete_dup_swap(self, video_id: str) -> None:
        """After a brought-back copy is in the library (its file found, or downloaded): the video it
        had been merged into is merged into it. Never raises (it's called after a download)."""
        try:
            swaps = self.db.get_app_state(SWAPS_KEY, {}) or {}
            entry = swaps.get(video_id)
            kept_id = _swap_target(entry)
            if not kept_id:
                return
            new = self._items.get(video_id)
            kept = self._items.get(kept_id)
            # 3.17.3: an old swap (asked > SWAP_DAYS ago, or written before 3.17.3 without a time) never
            # finishes by itself -- a video re-added months later must not take the kept copy's file
            asked = entry.get("at") if isinstance(entry, dict) else None
            if not asked or time.time() - asked > SWAP_DAYS * 86400:
                self.drop_dup_swap(video_id, "it was asked for too long ago -- both videos stay")
                return
            if not new or new.status != "done" or not new.video_path or not Path(new.video_path).is_file():
                return       # not there yet: tried again when its download finishes
            if not kept or kept.status != "done":
                self.drop_dup_swap(video_id, f"[{kept_id}] isn't in the library any more")
                return
            # 3.17.3: the brought-back file must be a good copy before the kept one's file goes
            from .. import media_tools
            problem = await asyncio.to_thread(media_tools.check_new_copy, kept.video_path, new.video_path) \
                if kept.video_path and Path(kept.video_path).is_file() else None
            if problem:
                self.drop_dup_swap(video_id, f"the brought-back copy doesn't match ({problem}) -- both videos stay")
                notify("duplicate", "warning", L("Swap not finished: {title}", title=title_of(new)),
                       body=L("The copy that was brought back doesn't match the one it would replace (length, picture "
                              "or sound), so both videos stay in the library."), link=video_link(new))
                return
            swaps.pop(video_id, None)
            self.db.set_app_state(SWAPS_KEY, swaps)
            async with activity.track("dup_swap", L("Duplicates: finishing a swap"), source="auto",
                                      item=activity.item_ref(new)):   # 3.15.1: on Tasks
                result = await self.merge_items(video_id, [kept_id])
            logger.info("Duplicates: swapped -- [{}] kept, [{}] merged into it ({})", video_id, kept_id, result)
        except Exception as exc:  # noqa: BLE001
            logger.opt(exception=exc).warning("Duplicates: the swap for [{}] couldn't be finished: {}", video_id, exc)
