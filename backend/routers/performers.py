"""
Performer profiles (ThePornDB): the profile page, photos, and for the
admin the review list and the matching actions. See library_mixins/performers.py.
"""
from __future__ import annotations

import re

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response
from loguru import logger
from pydantic import BaseModel, Field
from typing import Optional

from ..i18n import L
from .. import activity, tpdb
from ..config import get_settings, save_overrides
from ..library_manager import library_manager
from ..spellings import fold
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
    site_order: Optional[list[str]] = None   # 3.17.0: tpdb / fansdb / stashdb, first wins a tie
    animated_tags: Optional[list[str]] = None   # 3.17.4: videos with one of these: no faces looked for


class SiteAction(BaseModel):
    """3.17.0: one of ThePornDB / FansDB / StashDB, the same way (site_matching.py)."""
    name: str = Field(..., min_length=1, max_length=200)
    site: str = Field(..., pattern="^(tpdb|fansdb|stashdb|pmvstash)$")
    id: Optional[str] = Field(None, max_length=100)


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
_BOX = "^(fansdb|stashdb|pmvstash)$"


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
    out = await _run(library_manager.stashbox_link(body.name, body.box, body.id, user.username, body.photos))
    library_manager.note_sb_unlinked(fold(body.name), body.box, False)   # 3.15.0: linked by hand again
    out["also_linked"] = await _also_linked(body.name, user.username)
    return out


async def _also_linked(name: str, user: str) -> list[str]:
    """3.15.0: the sites the new link lists, linked too (library_mixins/site_links.py); never fails the request."""
    try:
        return await library_manager.auto_link_sites(name, user)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Linking the other sites of '{}' failed: {}", name, exc)
        return []


class StashBoxUnlink(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    box: str = Field(..., pattern=_BOX)


@router.post("/api/performers/stashbox/unlink")
def performers_stashbox_unlink(body: StashBoxUnlink, user: AuthContext = Depends(_manager)):
    try:
        return library_manager.stashbox_unlink(body.name, body.box)
    except PerformerError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


@router.post("/api/performers/link-sites")
async def performers_link_sites(user: AuthContext = Depends(_manager)):
    """3.15.1: Maintenance -> Performers -> "Check the sites' links now" (runs on Tasks)."""
    try:
        library_manager.start_link_pass()
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"ok": True}


# ---- 3.15.0 Babepedia (backend/babepedia.py, library_mixins/babepedia_links.py)
class BabepediaLink(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    url: str = Field(..., min_length=10, max_length=500)


@router.post("/api/performers/babepedia/link")
async def performers_babepedia_link(body: BabepediaLink, user: AuthContext = Depends(_manager)):
    """Links a name to its Babepedia page; the page is read in the background."""
    try:
        return library_manager.babepedia_link(body.name, body.url, user.username)
    except PerformerError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


@router.post("/api/performers/babepedia/unlink")
def performers_babepedia_unlink(body: NameBody, user: AuthContext = Depends(_manager)):
    try:
        return library_manager.babepedia_unlink(body.name)
    except PerformerError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


@router.post("/api/performers/babepedia/read")
async def performers_babepedia_read(body: NameBody, user: AuthContext = Depends(_manager)):
    """Reads the linked page again now (and fills the photos)."""
    library_manager._perf_load()
    key = fold(body.name)
    row = library_manager._perf_names.get(key) or {}
    found = library_manager._bp_of(row["performer_id"]) if row.get("status") == "linked" and row.get("performer_id") else None
    key = found[0] if found else key
    if key not in library_manager._perf_bp:
        raise HTTPException(status_code=404, detail=L("Not linked to Babepedia"))
    status = await library_manager.read_babepedia(key)
    return {"status": status, "babepedia": library_manager._bp_info([key])}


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
    also = await _also_linked(body.name, user.username)
    return {**library_manager.performer_profile(body.name), "also_linked": also}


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


# ---- 3.15.0 choosing the photos yourself (library_mixins/photo_picks.py)
class PickOne(BaseModel):
    id: str = Field(..., pattern=r"^[0-9a-f]{16}$")
    crop: list[float] | None = Field(None, min_length=4, max_length=4)


class PicksBody(BaseModel):
    picks: list[PickOne] = Field(..., min_length=1, max_length=10)


@router.get("/api/performers/{performer_id}/photo-choices")
def performers_photo_choices(performer_id: str, user: AuthContext = Depends(_manager)):
    """Every photo the sites have for a performer (ids, not addresses) and what you chose."""
    try:
        return library_manager.photo_choices(performer_id)
    except PerformerError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


@router.get("/api/performers/{performer_id}/photo-choices/{choice_id}")
async def performers_photo_choice(performer_id: str, choice_id: str, user: AuthContext = Depends(_manager)):
    """One of them: fetched by the server, only from the addresses the sites list for this performer."""
    if not re.fullmatch(r"[0-9a-f]{16}", choice_id):
        raise HTTPException(status_code=404, detail=L('Photo not found'))
    data, kind = await _run(library_manager.photo_choice_image(performer_id, choice_id))
    return Response(data, media_type=kind, headers={"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"})


@router.post("/api/performers/{performer_id}/photo-choices")
async def performers_choose_photos(performer_id: str, body: PicksBody, user: AuthContext = Depends(_manager)):
    return await _run(library_manager.set_photo_picks(performer_id, [p.model_dump() for p in body.picks], user.username))


@router.delete("/api/performers/{performer_id}/photo-choices/cache")
async def performers_photo_choices_done(performer_id: str, user: AuthContext = Depends(_manager)):
    """3.16.0: the dialog was closed -- the pictures fetched to choose from are deleted."""
    if not re.fullmatch(r"[0-9A-Za-z]{1,64}", performer_id):
        raise HTTPException(status_code=404, detail=L('Performer not found'))
    return {"removed": await library_manager.clear_choice_cache(performer_id)}


@router.delete("/api/performers/{performer_id}/photo-choices")
async def performers_auto_photos(performer_id: str, user: AuthContext = Depends(_manager)):
    """Back to the photos the app chooses."""
    return await _run(library_manager.clear_photo_picks(performer_id, user.username))


@router.post("/api/performers/photos/convert")
async def performers_convert_photos(user: AuthContext = Depends(_manager)):
    """Converts the saved photos to WebP (2.15.0), in the background (Tasks)."""
    count = library_manager.performer_photos_to_convert()
    if not count:
        return {"ok": True, "count": 0}
    if any(a.get("kind") == "performer_photos" for a in activity.running()):
        raise HTTPException(status_code=409, detail=L('Already converting — see Tasks'))
    activity.spawn(_convert_quietly(), "performer_photos_webp")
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
    if not any(library_manager.site_configured(s) for s in ("tpdb", "fansdb", "stashdb", "pmvstash")):
        raise HTTPException(status_code=400, detail=L('Add a ThePornDB, FansDB, StashDB or PMVStash API key in Server Settings → Credentials first'))
    if retry_none:
        library_manager._perf_load()
        for row in list(library_manager._perf_names.values()):
            if row["status"] == "none":
                library_manager._perf_names.pop(row["name_key"], None)
        # 3.17.0: FansDB / StashDB's "not found" are looked up again too
        for row in library_manager.db.site_status_rows():
            if row["status"] == "none":
                library_manager.db._conn.execute("DELETE FROM performer_site_status WHERE name_key = ? AND box = ?",
                                                 (row["name_key"], row["box"]))
        library_manager.db._conn.commit()
    job = library_manager.performer_job()
    if not job:
        raise HTTPException(status_code=404, detail=L('The performer job is missing from the Scheduler — restart the app'))
    try:
        library_manager.request_scheduled_job_run_now(job["id"])
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"ok": True}


@router.get("/api/performer-sites/search")
async def site_search(site: str = Query(..., pattern="^(tpdb|fansdb|stashdb|pmvstash)$"), q: str = Query(..., min_length=1, max_length=100),
                      user: AuthContext = Depends(_manager)):
    """3.17.0: search ThePornDB, FansDB or StashDB the same way (one result shape)."""
    try:
        return {"results": await _run(library_manager.site_search(site, q.strip()))}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/performer-sites/{action}")
async def site_action(action: str, body: SiteAction, user: AuthContext = Depends(_manager)):
    """3.17.0: link (with id) / unlink / skip ("Not on <site>") / refresh, for any of the three sites."""
    try:
        if action == "link":
            if not body.id:
                raise ValueError(L("Pick a profile"))
            result = await _run(library_manager.site_link(body.name, body.site, body.id, user.username))
        elif action == "unlink":
            result = library_manager.site_unlink(body.name, body.site)
        elif action == "skip":
            result = library_manager.site_skip(body.name, body.site)
        elif action == "refresh":
            result = await _run(library_manager.site_refresh(body.name, body.site, user.username))
        else:
            raise HTTPException(status_code=404, detail=L("Not found"))
    except PerformerError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    library_manager.invalidate_performer_names()
    return result


@router.post("/api/settings/performers")
def performer_settings(body: PerformerSettings, user: AuthContext = Depends(require_permission("settings.manage"))):
    if body.site_order is None:
        body.site_order = list(get_settings().performers.site_order)
    if body.animated_tags is None:
        body.animated_tags = list(get_settings().performers.animated_tags)
    save_overrides(performers={**body.model_dump(), "refresh_days": max(7, min(365, body.refresh_days)),
                               "tpdb_timeout": max(10, min(600, body.tpdb_timeout)),
                               "tpdb_retries": max(0, min(5, body.tpdb_retries))})
    library_manager.invalidate_performer_names()
    library_manager._perf_load(force=True)   # 3.17.0: the site order changes whose photos / details come first
    return {"ok": True}
