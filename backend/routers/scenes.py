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
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from ..i18n import L
from .. import activity, stashbox
from ..library_manager import library_manager
from ..library_mixins.scene_matching import SceneError
from ..security import AuthContext, require_permission

router = APIRouter()
_viewer = require_permission("library.view")
_editor = require_permission("videos.edit")
_maint = require_permission("maintenance.run")


class SceneBody(BaseModel):
    scene: str = Field(..., min_length=8, max_length=300)


class MatchBody(BaseModel):
    again: bool = False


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
