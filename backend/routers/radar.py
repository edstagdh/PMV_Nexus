"""
Radar (4.0.0, library_mixins/radar.py) and writing details into the video files (4.0.0,
library_mixins/embed_meta.py).

  GET  /api/radar?hidden=1                the user's new videos with their favourite performers (radar.view)
  GET  /api/radar/{video_id}/thumb|preview  its saved thumbnail / hover preview (radar.view)
  POST /api/radar/{video_id}/hide         {"on": bool} (radar.view)
  POST /api/radar/{video_id}/add          into the library (videos.add)
  POST /api/radar/run                     the Radar job now (settings.manage)
  POST /api/settings/radar                Server Settings -> Radar (settings.manage)
  POST /api/settings/embed                Server Settings -> Downloads: details in the files (settings.manage)
  GET  /api/maintenance/embed             how many files carry their details (maintenance.run)
  POST /api/maintenance/embed             write them into every file that needs it (maintenance.run)
"""
from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ..config import EmbedConfig, RadarConfig, save_overrides
from ..i18n import L
from ..library_manager import library_manager
from ..library_mixins.core import JobBlockedError
from ..security import AuthContext, require_permission

router = APIRouter()
_ID = re.compile(r"^[A-Za-z0-9_-]{6,64}$")


def _video_id(video_id: str) -> str:
    if not _ID.match(video_id):
        raise HTTPException(400, L("Not a video id"))
    return video_id


class HideBody(BaseModel):
    on: bool = True


@router.get("/api/radar")
def radar_list(hidden: bool = False, user: AuthContext = Depends(require_permission("radar.view"))):
    return library_manager.radar_list(user.id, show_hidden=hidden)


@router.get("/api/radar/{video_id}/{kind}")
def radar_media(video_id: str, kind: str, user: AuthContext = Depends(require_permission("radar.view"))):
    """A Radar video's thumbnail or preview saved by the Radar job (settings.radar.save_media)."""
    if kind not in ("thumb", "preview"):
        raise HTTPException(404)
    path = library_manager.radar_media_file(_video_id(video_id), kind)
    if path is None:
        raise HTTPException(404, L("Not saved (any more)"))
    return FileResponse(path, headers={"Cache-Control": "private, max-age=86400"})


@router.post("/api/radar/{video_id}/hide")
def radar_hide(video_id: str, body: HideBody, user: AuthContext = Depends(require_permission("radar.view"))):
    library_manager.db.set_radar_hidden(user.id, _video_id(video_id), body.on)
    library_manager.db._note_change(["radar"])
    return {"ok": True, "hidden": body.on}


@router.post("/api/radar/{video_id}/add")
async def radar_add(video_id: str, user: AuthContext = Depends(require_permission("videos.add"))):
    data = library_manager.radar_video(_video_id(video_id))
    if not data or not data.get("page"):
        raise HTTPException(404, L("That video isn't on the Radar any more"))
    try:
        item, outcome = await library_manager.add_with_outcome(data["page"], added_by=user.id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    library_manager.db._note_change(["radar"])
    return {"id": item.id, "outcome": outcome}


@router.post("/api/radar/run")
async def radar_run(user: AuthContext = Depends(require_permission("settings.manage"))):
    try:
        library_manager.request_radar_now()
    except KeyError:
        raise HTTPException(404, L("The Radar job isn't in the Scheduler")) from None
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"ok": True}


@router.post("/api/settings/radar")
def set_radar_settings(payload: RadarConfig, user: AuthContext = Depends(require_permission("settings.manage"))):
    save_overrides(radar=payload.model_dump())
    if not payload.save_media:   # switched off: the saved pictures go now
        library_manager._radar_tidy_media()
    library_manager.db._note_change(["radar"])
    return {"ok": True}


@router.post("/api/settings/embed")
def set_embed_settings(payload: EmbedConfig, user: AuthContext = Depends(require_permission("settings.manage"))):
    save_overrides(embed=payload.model_dump())
    return {"ok": True}


@router.get("/api/maintenance/embed")
def embed_overview(user: AuthContext = Depends(require_permission("maintenance.run"))):
    return library_manager.embed_overview()


@router.post("/api/maintenance/embed")
async def embed_start(user: AuthContext = Depends(require_permission("maintenance.run"))):
    try:
        library_manager.start_embed_meta()
    except JobBlockedError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"ok": True}
