"""Problem notifications resolved by themselves (3.17.4).

A warning or error the app sent about something that can stop being a problem is kept as
"Resolved" once it has (out of the badge, greyed in the list, still in the history):
- right away, where the fix happens: the work succeeds later (download / re-encode / repair --
  notifications.resolve(ref)), disk space comes back, duplicates are merged or marked "not
  duplicates", a video is removed (resolve_duplicate_notices / forget_video_notices);
- and by "Checking notifications" (on Tasks) at start and daily (Scheduler: "Check
  notifications"), which looks again at every open one -- for anything fixed another way and for
  notices from before 3.17.4, which don't say what they're about.

What a notice is about is its `ref`: "dup:<a>:<b>" (one pair), "dups:<a>:<b>,<c>:<d>" (a summary),
"download:<id>", "reencode:<id>", "repair:<id>", "disk:low", "folder:<what>", "scenes:inexact" (3.17.7). History notices
(downloaded, backup made, job finished...) have none and are never touched.
"""
from __future__ import annotations

import asyncio
import re
from typing import Optional

from loguru import logger

from ..i18n import L
from .. import activity

START_DELAY = 60   # seconds after start (the app settles first)
_VIDEO_LINK = re.compile(r"^/video/([^/?#]+)")


class NotificationCheckMixin:
    # ------------------------------------------------------------ what's still a problem
    def _duplicate_groups_now(self) -> dict[str, int]:
        """item id -> its open duplicate group (the Duplicates page's Possible list, any score)."""
        return {i: n for n, g in enumerate(self._find_duplicate_groups(0.0)) for i in g["item_ids"]}

    @staticmethod
    def _pair_open(key: str, groups: dict[str, int]) -> bool:
        a, _, b = key.partition(":")
        return a in groups and groups.get(a) == groups.get(b)

    def _still_a_problem(self, n: dict, groups: Optional[dict]) -> Optional[bool]:
        """True / False, or None when it can't be told (left as it is)."""
        ref = n.get("ref") or ""
        kind, _, what = ref.partition(":")
        if not ref:   # before 3.17.4: what the notice itself shows
            if n["category"] == "duplicate":
                kind, what = "dups-any", ""
            elif n["category"] == "system" and str(n.get("title") or "").startswith("Low disk space"):
                kind = "disk"
            elif n["category"] in ("reencode", "repair") and (m := _VIDEO_LINK.match(n.get("link") or "")):
                what = m.group(1)
                kind = n["category"]
            else:
                return None
        if kind in ("dup", "dups", "dups-any"):
            if groups is None:
                return None
            if kind == "dup":
                return self._pair_open(what, groups)
            if kind == "dups":
                return any(self._pair_open(k, groups) for k in what.split(",") if k)
            return bool(groups)
        if kind == "disk":
            return bool(self._disk.get("low"))
        if kind == "folder":
            return self.settings.folder_unreachable(what) is not None
        if kind == "scenes":   # 3.17.7: PMVStash matches that aren't exact, not looked at yet
            return self.scenes_inexact_open() > 0
        item = self._items.get(what)
        if kind == "download":
            return item is not None and item.status != "done"
        if kind == "reencode":
            return item is not None and item.reencode_status in ("failed", "queued", "encoding")
        if kind == "repair":
            return item is not None and item.repair_status in ("failed", "queued", "running")
        return None

    def _resolve_fixed(self, only: Optional[set] = None) -> tuple[int, int]:
        """Looks at the open problem notices (only these categories when given). -> (looked at, resolved)."""
        rows = [n for n in self.db.open_problem_notifications() if only is None or n["category"] in only]
        groups = None
        if any(n["category"] == "duplicate" for n in rows):
            try:
                groups = self._duplicate_groups_now()
            except Exception:  # noqa: BLE001 -- the duplicate ones stay open this time
                logger.opt(exception=True).warning("Notification check: duplicate groups couldn't be read")
        fixed = [n for n in rows if self._still_a_problem(n, groups) is False]
        resolved = self.db.resolve_notifications([n["id"] for n in fixed])
        for n in fixed[:20]:
            logger.info("Notification resolved: {} ({})", n["title"], n.get("ref") or n["category"])
        return len(rows), resolved

    # ------------------------------------------------------------ right where the fix happens
    def resolve_duplicate_notices(self) -> int:
        """After a merge, "not duplicates" or a removal. Never raises."""
        try:
            return self._resolve_fixed({"duplicate"})[1]
        except Exception:  # noqa: BLE001
            logger.opt(exception=True).warning("Couldn't resolve duplicate notifications")
            return 0

    def forget_video_notices(self, video_id: str) -> None:
        """A removed video: its failure notices and the duplicate ones it was in are resolved."""
        from .. import notifications
        notifications.resolve(f"download:{video_id}", f"reencode:{video_id}", f"repair:{video_id}")
        self.resolve_duplicate_notices()

    # ------------------------------------------------------------ the check (start, daily job)
    async def run_notification_check(self, source: Optional[str] = None) -> dict:
        """On Tasks ("Checking notifications"; inside the Scheduler's run when it starts it)."""
        async with activity.track("notification_check", L("Checking notifications"), source=source or "manual") as act:
            looked, resolved = await asyncio.to_thread(self._resolve_fixed)
            if act.kind == "notification_check":
                act.summary = L("{n} open problem notifications looked at, {resolved} resolved", n=looked, resolved=resolved)
        return {"checked": looked, "resolved": resolved}

    async def notification_check_at_start(self) -> None:
        await asyncio.sleep(START_DELAY)
        if not self._shutting_down:
            await self.run_notification_check(source="auto")
