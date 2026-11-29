"""
Performer profiles (ThePornDB): the profile page, photos, and for the
admin the review list and the matching actions. See library_mixins/performers.py.
"""
from __future__ import annotations

import asyncio

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from ..i18n import L
from .. import activity, tpdb
from ..config import save_overrides
from ..library_manager import library_manager
from ..library_mixins.performers import PerformerError
from ..security import AuthContext, require_permission
from ..spellings import spellings

router = APIRouter()
_viewer = require_permission("library.view")
_manager = require_permission("performers.manage")


class NameBody(BaseModel):
    name: str


class LinkBody(BaseModel):
    name: str
    tpdb_id: str


class PerformerSettings(BaseModel):
    merge_aliases: bool = True
    refresh_days: int = 30
    tpdb_timeout: int = 60   # 3.9.0
    tpdb_retries: int = 2


async def _run(coro):
    try:
        return await coro
    except PerformerError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    except tpdb.TPDBError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


class FavoriteBody(BaseModel):
    names: list[str] = Field(..., min_length=1, max_length=50)  # every name they have in the library
    on: bool = True


@router.get("/api/performers/badges")
def performer_badges(user: AuthContext = Depends(_viewer)):
    """3.5.0: what performer badges show -- each known performer's gender (folded name ->
    female / male / trans; others are unknown, grey) and your favourite performers."""
    favorites = list(library_manager.db.favorite_performers(user.id).values())
    # 3.9.0: also as the badges show them (a linked name may show in its profile's spelling)
    shown = [spellings.canonical("performers", n) for n in favorites]
    return {"genders": library_manager.performer_genders(), "favorites": list(dict.fromkeys(favorites + shown))}


@router.post("/api/performers/favorites")
def performer_favorite(body: FavoriteBody, user: AuthContext = Depends(_viewer)):
    """3.5.0: adds / removes a favourite performer (yours only), with all their names."""
    from ..spellings import fold
    for raw in body.names:
        name = " ".join(str(raw).split())[:200]
        if name:
            library_manager.db.set_favorite_performer(user.id, fold(name), name, body.on)
    return {"favorite": body.on, "favorites": list(library_manager.db.favorite_performers(user.id).values())}


@router.get("/api/performers/profile")
def performer_profile(name: str, user: AuthContext = Depends(_viewer)):
    """The profile by any of the performer's names: details, photo, names in the library, similar performers."""
    return library_manager.performer_profile(name)


@router.get("/api/performers/{performer_id}/photo")
def performer_photo(performer_id: str, n: int = Query(0, ge=0, le=80), user: AuthContext = Depends(_viewer)):
    path = library_manager.performer_photo_path(performer_id, n)
    if not path or not Path(path).is_file():  # a missing file is a 404, not an error (3.2.0)
        raise HTTPException(status_code=404, detail=L('No photo'))
    return FileResponse(path, headers={"Cache-Control": "private, max-age=86400"})


@router.get("/api/performers/browse")
def performers_browse(user: AuthContext = Depends(_viewer)):
    """The Performers page (2.17.0): everyone in the library, with photo or placeholder gender."""
    return {"performers": library_manager.performers_browse(), "configured": tpdb.configured()}


@router.get("/api/performers/wall")
def performers_wall(user: AuthContext = Depends(_viewer)):
    """3.9.0 The wall: matched / filled-in performers and the videos they share."""
    return library_manager.performer_wall(user.id)


@router.get("/api/performers/site-icon/{site}")
async def performer_site_icon(site: str, user: AuthContext = Depends(_viewer)):
    """3.14.0: the icon of ThePornDB / FansDB / StashDB shown on a performer's photos (where it
    came from), fetched from the site once and kept (library_mixins/performer_photos.py)."""
    data = await library_manager.site_icon(site)
    if not data:
        raise HTTPException(status_code=404, detail=L("Not found"))
    return Response(data, media_type="image/png", headers={"Cache-Control": "private, max-age=86400"})


@router.get("/api/tags/wall")
def tags_wall(user: AuthContext = Depends(_viewer)):
    """3.14.0 The Wall's tags mode: the library's tags and the videos with them."""
    return library_manager.tag_wall(user.id)


class GenderBody(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    gender: str = Field(..., pattern="^(female|male|trans)$")  # trans: 3.5.0 (badge colour)


@router.post("/api/performers/gender")
def performers_set_gender(body: GenderBody, user: AuthContext = Depends(_manager)):
    """Placeholder silhouette of a performer without a ThePornDB profile."""
    try:
        return library_manager.set_performer_gender(body.name, body.gender)
    except PerformerError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


class LocalDetails(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    details: dict


@router.post("/api/performers/local")
def performers_local_details(body: LocalDetails, user: AuthContext = Depends(_manager)):
    """3.9.0: details typed in for a performer not on ThePornDB (birthday, hair, links...)."""
    try:
        return library_manager.set_local_details(body.name, body.details)
    except PerformerError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


# 3.9.0: FansDB / StashDB, searched and linked by hand (backend/stashbox.py)
_BOX = "^(fansdb|stashdb)$"


@router.get("/api/performers/stashbox/search")
async def performers_stashbox_search(box: str = Query(..., pattern=_BOX), q: str = Query(..., min_length=1, max_length=100),
                                     user: AuthContext = Depends(_manager)):
    return {"results": await _run(library_manager.stashbox_search(box, q))}


class StashBoxLink(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    box: str = Field(..., pattern=_BOX)
    id: str = Field(..., min_length=8, max_length=64)
    photos: bool = True


@router.post("/api/performers/stashbox/link")
async def performers_stashbox_link(body: StashBoxLink, user: AuthContext = Depends(_manager)):
    return await _run(library_manager.stashbox_link(body.name, body.box, body.id, user.username, body.photos))


class StashBoxUnlink(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    box: str = Field(..., pattern=_BOX)


@router.post("/api/performers/stashbox/unlink")
def performers_stashbox_unlink(body: StashBoxUnlink, user: AuthContext = Depends(_manager)):
    try:
        return library_manager.stashbox_unlink(body.name, body.box)
    except PerformerError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


@router.get("/api/performers/overview")
def performers_overview(user: AuthContext = Depends(_manager)):
    return library_manager.performers_overview()


@router.get("/api/performers/search")
async def performers_search(q: str = Query(min_length=1), user: AuthContext = Depends(_manager)):
    """ThePornDB search, for picking a profile by hand."""
    return {"results": await _run(library_manager.search_tpdb(q))}


@router.post("/api/performers/link")
async def performers_link(body: LinkBody, user: AuthContext = Depends(_manager)):
    await _run(library_manager.link_performer(body.name, body.tpdb_id))
    return library_manager.performer_profile(body.name)


@router.post("/api/performers/skip")
def performers_skip(body: NameBody, user: AuthContext = Depends(_manager)):
    library_manager.skip_performer(body.name)
    return {"ok": True}


@router.post("/api/performers/split")
async def performers_split(body: NameBody, user: AuthContext = Depends(_manager)):
    """Undo a wrong alias merge for this name."""
    await _run(library_manager.split_performer_name(body.name))
    return library_manager.performer_profile(body.name)


@router.post("/api/performers/{performer_id}/refresh")
async def performers_refresh(performer_id: str, user: AuthContext = Depends(_manager)):
    return await _run(library_manager.refresh_performer(performer_id))


# ---- photos added by hand (2.16.0): the raw image as the body, converted to WebP
_MAX_PHOTO_BYTES = 30 * 1024 * 1024


@router.put("/api/performers/{performer_id}/photos/upload")
async def performers_add_photo(performer_id: str, request: Request, user: AuthContext = Depends(_manager)):
    if not (request.headers.get("content-type") or "").lower().startswith("image/"):
        raise HTTPException(status_code=415, detail=L('Send a picture'))
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > _MAX_PHOTO_BYTES:
            raise HTTPException(status_code=413, detail=L('That picture is too big (30 MB at most)'))
    try:
        return await library_manager.add_custom_photo(performer_id, bytes(data), user.username)
    except PerformerError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


class PhotoUrl(BaseModel):
    url: str = Field(..., min_length=8, max_length=2000)


@router.post("/api/performers/{performer_id}/photos/url")
async def performers_add_photo_url(performer_id: str, body: PhotoUrl, user: AuthContext = Depends(_manager)):
    """3.9.0: a photo from a web address, fetched by the server (backend/safe_fetch.py)."""
    try:
        return await library_manager.add_custom_photo_from_url(performer_id, body.url, user.username)
    except PerformerError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


@router.get("/api/performers/{performer_id}/custom-photo/{photo_id}")
def performers_custom_photo(performer_id: str, photo_id: str, user: AuthContext = Depends(_viewer)):
    path = library_manager.custom_photo_file(performer_id, photo_id)
    if not path or not Path(path).is_file():
        raise HTTPException(status_code=404, detail=L('No photo'))
    return FileResponse(path, media_type="image/webp", headers={"Cache-Control": "private, max-age=86400"})


@router.delete("/api/performers/{performer_id}/photos/{photo_id}")
def performers_remove_photo(performer_id: str, photo_id: str, user: AuthContext = Depends(_manager)):
    try:
        library_manager.remove_custom_photo(performer_id, photo_id)
    except PerformerError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    return {"ok": True}


class MainPhoto(BaseModel):
    photo_id: str | None = None


@router.post("/api/performers/{performer_id}/photos/main")
def performers_main_photo(performer_id: str, body: MainPhoto, user: AuthContext = Depends(_manager)):
    """A photo added by hand shown first (the main photo); none: ThePornDB's again."""
    try:
        library_manager.set_main_custom_photo(performer_id, body.photo_id)
    except PerformerError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    return {"ok": True}


@router.post("/api/performers/photos/convert")
async def performers_convert_photos(user: AuthContext = Depends(_manager)):
    """Converts the saved photos to WebP (2.15.0), in the background (Tasks)."""
    count = library_manager.performer_photos_to_convert()
    if not count:
        return {"ok": True, "count": 0}
    if any(a.get("kind") == "performer_photos" for a in activity.running()):
        raise HTTPException(status_code=409, detail=L('Already converting — see Tasks'))
    asyncio.get_running_loop().create_task(_convert_quietly())
    return {"ok": True, "count": count}


async def _convert_quietly() -> None:
    try:
        await library_manager.convert_performer_photos()
    except BaseException:  # noqa: BLE001 -- Tasks and the log show it
        pass


@router.post("/api/performers/match-now")
async def performers_match_now(retry_none: bool = False, user: AuthContext = Depends(_manager)):
    """Runs the Scheduler job "Match & refresh performers" now (with retry_none
    the names not found before are looked up again too)."""
    if not tpdb.configured():
        raise HTTPException(status_code=400, detail=L('Add the ThePornDB API key in Server Settings → Credentials first'))
    if retry_none:
        library_manager._perf_load()
        for row in list(library_manager._perf_names.values()):
            if row["status"] == "none":
                library_manager._perf_names.pop(row["name_key"], None)
    job = library_manager.performer_job()
    if not job:
        raise HTTPException(status_code=404, detail=L('The performer job is missing from the Scheduler — restart the app'))
    try:
        library_manager.request_scheduled_job_run_now(job["id"])
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"ok": True}


@router.post("/api/settings/performers")
def performer_settings(body: PerformerSettings, user: AuthContext = Depends(require_permission("settings.manage"))):
    save_overrides(performers={**body.model_dump(), "refresh_days": max(7, min(365, body.refresh_days)),
                               "tpdb_timeout": max(10, min(600, body.tpdb_timeout)),
                               "tpdb_retries": max(0, min(5, body.tpdb_retries))})
    library_manager.invalidate_performer_names()
    return {"ok": True}
