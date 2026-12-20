"""
PMVStash scenes (3.17.7, library_mixins/scene_matching.py):

  GET  /api/library/{id}/scene              the video's match: linked scene / candidates / state (library.view)
  GET  /api/library/{id}/scene/search?q=    by hand: scenes by title or a pasted scene address, closest length first
  POST /api/library/{id}/scene/link         {"scene": id or address} this video is that scene
  POST /api/library/{id}/scene/unlink       undo (its tags / performers go; never matched with that scene again)
  POST /api/library/{id}/scene/confirm      an inexact match looked at: "Looks right"
  POST /api/library/{id}/scene/match        look this video up now (link + hash)
  GET  /api/maintenance/scenes              counts, to review, not exact (maintenance.run)
  POST /api/maintenance/scenes/match        {"again"?} the Scheduler job's work, now, in the background
Changing a match needs videos.edit.

4.2.0, sending to PMVStash -- by hand, admins only, when switched on (library_mixins/scene_contrib.py):
  GET  /api/library/{id}/scene/draft        look PMVStash up again + the draft to review
  POST /api/library/{id}/scene/draft        send the reviewed draft -> {draft_id, url} (opened on PMVStash)
  POST /api/library/{id}/scene/fingerprints {"phash", "oshash", "md5"} a matched video's fingerprints
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from ..i18n import L
from .. import activity, stashbox
from ..library_manager import library_manager
from ..library_mixins.scene_matching import SceneError
from ..security import AuthContext, require_admin, require_permission

router = APIRouter()
_viewer = require_permission("library.view")
_editor = require_permission("videos.edit")
_maint = require_permission("maintenance.run")


class SceneBody(BaseModel):
    scene: str = Field(..., min_length=8, max_length=300)


class MatchBody(BaseModel):
    again: bool = False


class DraftEntity(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    id: Optional[str] = Field(default=None, max_length=64)


class DraftBody(BaseModel):
    """4.2.0: the reviewed scene draft (what the admin left ticked)."""
    title: str = Field(..., min_length=1, max_length=500)
    date: str = Field(default="", max_length=10)
    details: str = Field(default="", max_length=20000)
    url: str = Field(default="", max_length=1000)
    studio: Optional[DraftEntity] = None
    performers: list[DraftEntity] = Field(default_factory=list, max_length=40)
    tags: list[str] = Field(default_factory=list, max_length=200)
    cover: bool = False
    phash: bool = True
    oshash: bool = False
    md5: bool = False


class FingerprintsBody(BaseModel):
    phash: bool = True
    oshash: bool = False
    md5: bool = False


async def _run(coro_or_value):
    try:
        if hasattr(coro_or_value, "__await__"):
            return await coro_or_value
        return coro_or_value
    except SceneError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    except stashbox.StashBoxError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


def _call(fn, *args):
    try:
        return fn(*args)
    except SceneError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


@router.get("/api/library/{video_id}/scene")
def video_scene(video_id: str, user: AuthContext = Depends(_viewer)):
    return _call(library_manager.scene_state, video_id)


@router.get("/api/library/{video_id}/scene/search")
async def video_scene_search(video_id: str, q: str = Query(..., min_length=1, max_length=300),
                             user: AuthContext = Depends(_editor)):
    return {"results": await _run(library_manager.scene_search(video_id, q.strip()))}


@router.post("/api/library/{video_id}/scene/link")
async def link_video_scene(video_id: str, body: SceneBody, user: AuthContext = Depends(_editor)):
    return await _run(library_manager.scene_link(video_id, body.scene.strip(), user.username))


@router.post("/api/library/{video_id}/scene/unlink")
async def unlink_video_scene(video_id: str, user: AuthContext = Depends(_editor)):
    return await _run(library_manager.scene_unlink(video_id, user.username))


@router.post("/api/library/{video_id}/scene/confirm")
async def confirm_video_scene(video_id: str, user: AuthContext = Depends(_editor)):
    return await _run(library_manager.scene_confirm(video_id, user.username))


@router.post("/api/library/{video_id}/scene/match")
async def match_video_scene(video_id: str, user: AuthContext = Depends(_editor)):
    return await _run(library_manager.scene_match_one(video_id))


@router.get("/api/maintenance/scenes")
def scenes_overview(user: AuthContext = Depends(_maint)):
    return library_manager.scenes_overview()


@router.post("/api/maintenance/scenes/match")
async def match_scenes_now(body: MatchBody = MatchBody(), user: AuthContext = Depends(_maint)):
    if not stashbox.configured("pmvstash"):
        raise HTTPException(status_code=400, detail=L("No {site} API key (Server Settings → Credentials → {site})", site="PMVStash"))
    if library_manager._scene_busy:
        raise HTTPException(status_code=409, detail=L("Matching with PMVStash is already running"))
    activity.spawn(library_manager.run_scene_match(source="manual", again=body.again), name="scene_match")
    return {"ok": True}


# ---- 4.2.0: sending to PMVStash (by hand, admins only) ----
@router.get("/api/library/{video_id}/scene/draft")
async def video_scene_draft(video_id: str, user: AuthContext = Depends(require_admin)):
    return await _run(library_manager.scene_draft_preview(video_id))


@router.post("/api/library/{video_id}/scene/draft")
async def video_scene_draft_send(video_id: str, body: DraftBody, user: AuthContext = Depends(require_admin)):
    return await _run(library_manager.scene_draft_submit(video_id, body.model_dump(), user.username))


@router.post("/api/library/{video_id}/scene/fingerprints")
async def video_scene_fingerprints(video_id: str, body: FingerprintsBody, user: AuthContext = Depends(require_admin)):
    return await _run(library_manager.scene_fingerprints_submit(video_id, body.model_dump(), user.username))
