"""
Currently Playing (2.20.0, backend/now_playing.py).

  POST /api/now-playing  {tab, item_id|null}   library.stream   the player: "this tab plays X" / "stopped"
                                                               (4.5.0: "radar:<id>" = a Radar video, radar.view)
  GET  /api/now-playing                         live.view        the videos being played right now
                                                               (+ "radar": the Radar videos, for radar.view)

The page only ever gets the videos: no names, no positions, no times.
"""
from __future__ import annotations

from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from ..hardening import scrub_item
from ..library_manager import library_manager
from ..now_playing import now_playing
from ..security import AuthContext, require_permission

RADAR = "radar:"

router = APIRouter()

# The page's live updates: the list changing is a library "change" called "playing".
now_playing.set_on_change(lambda: library_manager.db._note_change(["playing"]))


class PlayingReport(BaseModel):
    tab: str = Field(..., min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    item_id: Optional[str] = Field(None, max_length=64)


@router.post("/api/now-playing")
def report_playing(body: PlayingReport, user: AuthContext = Depends(require_permission("library.stream"))):
    now_playing.report(f"{user.id}:{body.tab}", _playing_id(body.item_id, user))
    return {"ok": True}


def _playing_id(raw: Optional[str], user: AuthContext) -> Optional[str]:
    """What a report names: a finished library video, or (4.5.0) a Radar video -- the library's own when
    it's in the library. Anything unknown or unfinished counts as "stopped"."""
    if not raw:
        return None
    if raw.startswith(RADAR):
        rid = raw[len(RADAR):]
        if not rid or not user.has_permission("radar.view") or library_manager.radar_video(rid) is None:
            return None
        item = library_manager.get(rid)
        return item.id if item and item.status == "done" else RADAR + rid
    item = library_manager.get(raw)
    return item.id if item and item.status == "done" else None


def _radar_card(rid: str) -> Optional[dict]:
    data = library_manager.radar_video(rid)
    if data is None:
        return None
    thumb = (f"/api/radar/{quote(rid)}/thumb" if library_manager.radar_media_file(rid, "thumb")
             else data.get("thumbnail"))
    return {"id": rid, "title": data.get("title"), "uploader": data.get("uploader"), "seconds": data.get("seconds"),
            "thumbnail": thumb, "page": data.get("page"), "stars": list(data.get("stars") or [])[:8]}


@router.get("/api/now-playing")
def get_now_playing(user: AuthContext = Depends(require_permission("live.view"))):
    items, radar = [], []
    see_radar = user.has_permission("radar.view")
    for vid in now_playing.video_ids():
        if vid.startswith(RADAR):
            card = _radar_card(vid[len(RADAR):]) if see_radar else None
            if card:
                radar.append(card)
            continue
        item = library_manager.get_item_dict(vid)
        if item and item.get("status") == "done":
            items.append(scrub_item(item, user))
    return {"items": library_manager.with_watch(items, user), "radar": radar}
