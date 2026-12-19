"""
Notifications (2.10.0): what finished or went wrong in the background.

    notify("download", "success", "Downloaded “Title”", link="/video/<id>", user_id=item.added_by)

Each one is saved (table `notifications`, see LibraryDB) and announced to
open pages through the live-update stream ("notifications" change). The UI
pops a toast for new ones (if the person's Settings allow that category)
and keeps them in the notification center (the bell); the bell's badge
counts unread warnings and errors.

Who sees it: `user_id` = that user (e.g. the person who added the video);
None = the admins (permission settings.manage). Admins see both.

Categories: download, reencode, repair, upload, extension (2.30.0), job, duplicate (3.2.0), system.
Levels: success, info, warning, error.

Never put secrets, codes or phone numbers in a notification.

Resolved (3.17.4): a problem notice can say what it's about (`ref`: "dup:<a>:<b>", "dups:<pairs>",
"download:<video id>", "reencode:<id>", "repair:<id>", "disk:low", "folder:<what>"). When that stops
being a problem -- the work later succeeds (resolve(ref)), or the notification check finds it fixed
(library_mixins/notification_check.py: at start and daily) -- it's kept as "Resolved": out of the
badge, still in the list, greyed.
"""
from __future__ import annotations

import json
import time
from typing import Optional

from loguru import logger

from . import i18n

KEEP_DAYS = 30
KEEP_MAX = 2000
CATEGORIES = ("download", "reencode", "repair", "upload", "extension", "job", "duplicate", "system", "update",  # update: 3.11.5
              "radar")   # 4.0.0: new videos with your favourite performers
LEVELS = ("success", "info", "warning", "error")

_db = None
_added = 0


def bind(db) -> None:
    global _db
    _db = db


def resolve(*refs: str) -> int:
    """3.17.4: the problem notices about these refs are resolved (e.g. a re-encode that failed went
    through now). Never raises. -> how many."""
    if _db is None or not refs:
        return 0
    try:
        return _db.resolve_notifications(_db.notification_ids_by_ref(list(refs)))
    except Exception:  # noqa: BLE001
        logger.opt(exception=True).warning("Couldn't mark notifications as resolved")
        return 0


def notify(category: str, level: str, title: str, body: Optional[str] = None, link: Optional[str] = None,
           user_id: Optional[str] = None, ref: Optional[str] = None) -> None:
    """Never raises: a notification failing must not break the work it reports on."""
    global _added
    if _db is None:
        return
    try:
        stored = {"t": i18n.to_stored(title), "b": i18n.to_stored(body) if body else None}
        _db.add_notification(user_id, category if category in CATEGORIES else "system",
                             level if level in LEVELS else "info", title[:200], (body or None) and body[:1000], link,
                             json.dumps(stored, ensure_ascii=False) if stored["t"] or stored["b"] else None, ref=ref)
        _db._note_change(["notifications"])
        if category in ("download", "reencode", "upload", "extension", "job") and level in ("success", "error"):
            from . import stats_store
            stats_store.bump(f"{category}s" if level == "success" else f"{category}_failures")
        _added += 1
        if _added % 200 == 0:
            _db.prune_notifications(time.time() - KEEP_DAYS * 86400, KEEP_MAX)
    except Exception:  # noqa: BLE001
        logger.opt(exception=True).debug("Could not save a notification")


def video_link(item) -> str:
    return f"/video/{item.id}"


def title_of(item) -> str:
    return f"“{(getattr(item, 'title', '') or 'a video')[:80]}”"


def readable(row: dict) -> dict:
    """A stored notification for the API: its title/body as translatable texts (3.7.0)."""
    if row.get("msg"):
        try:
            stored = json.loads(row["msg"])
            row["title"] = i18n.from_stored(stored.get("t"), row["title"])
            row["body"] = i18n.from_stored(stored.get("b"), row["body"]) if row.get("body") else row["body"]
        except (ValueError, AttributeError):
            pass
    row.pop("msg", None)
    return row
