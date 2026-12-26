"""
Radar (4.0.0, library_mixins/radar.py) and writing details into the video files (4.0.0,
library_mixins/embed_meta.py).

  GET  /api/radar?hidden=1                the user's new videos with their favourite performers (radar.view)
  GET  /api/radar/{video_id}/thumb|preview  its saved thumbnail / hover preview (radar.view)
  GET  /api/radar/{video_id}/via/hls/<file>  its PMVHaven streams relayed by the app (radar.view, 4.0.2)
  GET  /api/radar/{video_id}/via/file       its original file relayed by the app, with Range (radar.view, 4.0.2)
  POST /api/radar/{video_id}/hide         {"on": bool, "reason"?: str} (radar.view; 4.2.0: why)
  POST /api/radar/{video_id}/add          into the library (videos.add)
  POST /api/radar/run                     the Radar job now (settings.manage)
  POST /api/radar/performer               {"name"}: look for one of your favourites now (radar.view, 4.1.0)
  POST /api/settings/radar                Server Settings -> Radar (settings.manage)
  POST /api/settings/embed                Server Settings -> Downloads: details in the files (settings.manage)
  GET  /api/maintenance/embed             how many files carry their details (maintenance.run)
  POST /api/maintenance/embed             write them into every file that needs it (maintenance.run)
"""
from __future__ import annotations

import re
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, Response, StreamingResponse
from starlette.background import BackgroundTask
from urllib.parse import quote
from pydantic import BaseModel, Field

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
    # 4.2.0: why ("duplicate", "not_pmv", "not_interested" or the user's own words)
    reason: Optional[str] = Field(default=None, max_length=100)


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


# ---- 4.0.2: playing a Radar video through the app. A browser on the app's address may not load
# PMVHaven's storage directly (its CORS allows pmvhaven.com's pages; the app's Content-Security-Policy
# needs a reload to allow a newly found host). The player tries PMVHaven first and falls back to
# these. Only that video's own files: its HLS folder (from the stored hlsMasterPlaylistUrl) and its
# original file -- never an address the browser chooses.
_PASS = ("content-type", "content-length", "content-range", "accept-ranges", "content-encoding",
         "last-modified", "etag")


def _radar_data(video_id: str) -> dict:
    data = library_manager.radar_video(_video_id(video_id))
    if not data:
        raise HTTPException(404, L("That video isn't on the Radar any more"))
    return data


def _playlist(text: str, base: str) -> str:
    """Addresses in a playlist that point into the same folder become relative, so the browser
    asks the app for them too (PMVHaven's are relative already)."""
    def local(ref: str) -> str:
        return ref[len(base):] if ref.startswith(base) else ref
    out = []
    for line in text.splitlines():
        if line.startswith("#"):
            line = re.sub(r'URI="([^"]+)"', lambda m: f'URI="{local(m.group(1))}"', line)
        elif line.strip():
            line = local(line.strip())
        out.append(line)
    return "\n".join(out) + "\n"


async def _relay(url: str, request: Request, playlist: bool = False, base: str = "") -> Response:
    from ..pmv_client import get_client
    headers = {}
    if request.headers.get("range") and not playlist:
        headers["Range"] = request.headers["range"]
    try:
        upstream = await get_client("pmvhaven").open_stream(url, headers)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, L("PMVHaven's storage didn't answer: {error}", error=str(exc)[:200])) from exc
    if upstream.status_code >= 400:
        await upstream.aclose()
        raise HTTPException(502, L("PMVHaven's storage answered {status}", status=upstream.status_code))
    if playlist:
        try:
            body = await upstream.aread()
        finally:
            await upstream.aclose()
        return Response(_playlist(body.decode("utf-8", "replace"), base), media_type="application/vnd.apple.mpegurl",
                        headers={"Cache-Control": "no-store"})
    keep = {k: v for k, v in upstream.headers.items() if k.lower() in _PASS}
    return StreamingResponse(upstream.aiter_raw(), status_code=upstream.status_code, headers=keep,
                             background=BackgroundTask(upstream.aclose))


@router.get("/api/radar/{video_id}/via/hls/{path:path}")
async def radar_via_hls(video_id: str, path: str, request: Request,
                        user: AuthContext = Depends(require_permission("radar.view"))):
    hls = _radar_data(video_id).get("hls") or ""
    if "/" not in hls or not hls.startswith(("https://", "http://")):
        raise HTTPException(404, L("This video has no streams"))
    base = hls.rsplit("/", 1)[0] + "/"
    if (not path or len(path) > 300 or path.startswith("/") or "\\" in path or "://" in path
            or ".." in path.split("/")):
        raise HTTPException(404)
    return await _relay(base + quote(path, safe="/~._-"), request, playlist=path.lower().endswith(".m3u8"), base=base)


@router.get("/api/radar/{video_id}/via/file")
async def radar_via_file(video_id: str, request: Request, user: AuthContext = Depends(require_permission("radar.view"))):
    original = _radar_data(video_id).get("original") or ""
    if not original.startswith(("https://", "http://")):
        raise HTTPException(404, L("This video has no file to play"))
    return await _relay(original, request)


@router.post("/api/radar/{video_id}/hide")
def radar_hide(video_id: str, body: HideBody, user: AuthContext = Depends(require_permission("radar.view"))):
    reason = " ".join((body.reason or "").split())[:100] or None
    library_manager.db.set_radar_hidden(user.id, _video_id(video_id), body.on, reason)
    library_manager.db._note_change(["radar"])
    return {"ok": True, "hidden": body.on}


class WatchPart(BaseModel):
    field: str = Field(..., pattern="^(performer|tag|uploader|creator)$")
    value: str = Field(..., min_length=1, max_length=200)


class WatchRule(BaseModel):
    id: str = Field("", max_length=32)
    name: str = Field("", max_length=200)     # 4.4.0 (cut to 60 when saved)
    color: str = Field("", max_length=20)     # 4.4.0: one of radar.RULE_COLORS
    on: bool = True                           # 4.4.0
    all: list[WatchPart] = Field(..., min_length=1, max_length=20)


class WatchBody(BaseModel):
    favourites: bool = True
    rules: list[WatchRule] = Field(default_factory=list, max_length=500)
    exclude: list[WatchPart] = Field(default_factory=list, max_length=1000)


@router.get("/api/radar/watch")
def radar_watch(user: AuthContext = Depends(require_permission("radar.view"))):
    """4.3.0: what you watch on the Radar besides (or instead of) your favourites."""
    return library_manager.radar_watch_page(user.id)


@router.put("/api/radar/watch")
def set_radar_watch(body: WatchBody, user: AuthContext = Depends(require_permission("radar.view"))):
    """Saved as given (repeats kept once, counts capped); the next look reads for it."""
    return {"watch": library_manager.set_radar_watch(user.id, body.model_dump())}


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


class PerformerBody(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)


_looking: set[str] = set()   # one look per performer at a time


@router.post("/api/radar/performer")
async def radar_performer(body: PerformerBody, user: AuthContext = Depends(require_permission("radar.view"))):
    """4.1.0: PMVHaven's videos of one of your favourites, over the Radar's days, now."""
    name = body.name.strip()
    if name.casefold() in _looking:
        raise HTTPException(409, L("Already looking for {name}", name=name))
    _looking.add(name.casefold())
    try:
        result = await library_manager.run_radar_performer(user.id, name)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    finally:
        _looking.discard(name.casefold())
    if result.get("skipped"):
        raise HTTPException(409, result["skipped"])
    return result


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
