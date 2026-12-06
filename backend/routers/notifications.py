"""
The notification center (2.10.0, backend/notifications.py): each user sees
their own notifications; admins (settings.manage) also see the admins' ones
(jobs, disk space...).

  GET    /api/notifications?after=<id>&problems=1&limit=   newest first + unread count
         (3.17.3: plus every unread problem older than those -- the badge counts them all, so the
         list always holds what the badge counts; before, a busy day's newer notices pushed an
         unread warning out of the newest 100 and the badge pointed at an empty list)

Reading, deleting and clearing tell every open page (3.17.3: "notifications" change), so other
tabs and the other admins (who share the admins' notifications) see it too.
  POST   /api/notifications/read      {"ids": [..]} or {} for all
  DELETE /api/notifications           clears them
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from .. import notifications
from ..library_manager import library_manager
from ..security import AuthContext, get_current_user

router = APIRouter()


def _admin(user: AuthContext) -> bool:
    return user.has_permission("settings.manage")


class ReadRequest(BaseModel):
    ids: Optional[list[int]] = None


@router.get("/api/notifications")
def list_notifications(after: int = Query(0, ge=0), problems: bool = False, limit: int = Query(100, ge=1, le=300),
                       user: AuthContext = Depends(get_current_user)):
    db = library_manager.db
    rows = db.list_notifications(user.id, _admin(user), after=after, limit=limit, problems_only=problems)
    if not after and len(rows) == limit:
        seen = {r["id"] for r in rows}
        rows += [r for r in db.list_notifications(user.id, _admin(user), limit=300, problems_only=True, unread_only=True)
                 if r["id"] not in seen]
        rows.sort(key=lambda r: r["id"], reverse=True)
    return {"items": [notifications.readable(r) for r in rows], **db.notification_counts(user.id, _admin(user))}


def _changed() -> None:
    library_manager.db._note_change(["notifications"])


@router.post("/api/notifications/read")
def mark_read(body: ReadRequest, user: AuthContext = Depends(get_current_user)):
    library_manager.db.mark_notifications_read(user.id, _admin(user), body.ids)
    _changed()
    return library_manager.db.notification_counts(user.id, _admin(user))


@router.delete("/api/notifications")
def clear(user: AuthContext = Depends(get_current_user)):
    library_manager.db.clear_notifications(user.id, _admin(user))
    _changed()
    return {"ok": True}


@router.delete("/api/notifications/{notification_id}")
def delete_notification(notification_id: int, user: AuthContext = Depends(get_current_user)):
    """3.11.3: one notification (only one this person can see)."""
    library_manager.db.clear_notifications(user.id, _admin(user), [notification_id])
    _changed()
    return library_manager.db.notification_counts(user.id, _admin(user))
