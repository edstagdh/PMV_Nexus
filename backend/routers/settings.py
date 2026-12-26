"""
Admin-only app-wide configuration: download/re-encode settings, the
folder-browser modal's backing routes, "sync database from files", and
bulk repair-all. Everything here is settings.manage-gated -- app
configuration, not a per-user preference (those live in routers/me.py).

Slated to relocate under the Admin Portal (as /admin/download and
friends) in a later roadmap step -- these routes themselves won't change,
just where the frontend links to them from.
"""
from __future__ import annotations

import asyncio
import time

import os
import string
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from loguru import logger

from ..i18n import L
from .. import upload_safety
from .. import ip_privacy, proxy
from ..config import PmvStashConfig, TasksConfig, get_settings, save_overrides
from .. import activity
from ..logging_setup import apply_logging
from ..library_manager import library_manager
from ..media_tools import UPLOAD_ENCODERS, available_encoders
from ..models import (
    DownloadDirRequest, DownloadSettingsRequest, ReencodeSettingsRequest, UploadSettingsRequest, PlaybackSettingsRequest, LoggingSettingsRequest, ProxySettingsRequest,
    RepairSyncRequest, BrowseMkdirRequest, DuplicateScanSettingsRequest,
    FeaturesSettingsRequest, TraySettingsRequest,
)
from ..security import require_permission, AuthContext
from ._common import safe_folder_name

router = APIRouter()


@router.get("/api/settings")
def get_app_settings(request: Request, user: AuthContext = Depends(require_permission("settings.manage"))):
    settings = get_settings()
    return {
        "tray": {**settings.tray.model_dump(), "browser_editable": on_this_computer(request)},
        "download": {
            "output_dir": str(settings.output_dir),
            "cache_dir": str(settings.cache_dir),
            **library_manager.app_folders(),   # 3.12.0: performer_photos, own_photos, generated
            "max_concurrent_downloads": settings.download.max_concurrent_downloads,
            "max_retries": settings.download.max_retries,
            "chunk_size_kb": settings.download.chunk_size_kb,
            "download_funscripts": settings.download.download_funscripts,
            "save_metadata_json": settings.download.save_metadata_json,
            "thumbnails_webp": settings.download.thumbnails_webp,   # 4.3.0
            "naming_pattern": library_manager.naming_pattern(),     # 4.3.0
            "min_free_percent": settings.download.min_free_percent,
        },
        "disk": library_manager.disk_guard_status(),
        "reencode": settings.reencode.model_dump(),
        "features": settings.features.model_dump(),
        "playback": settings.playback.model_dump(),
        "upload": {**settings.upload.model_dump(), "scanner": (upload_safety.scanner() or {}).get("name"),
                   "virustotal_configured": bool(settings.virustotal_api_key)},
        "performers": {**settings.performers.model_dump(), "tpdb_configured": bool(settings.tpdb_api_key)},
        "logging": {**settings.logging.model_dump(), "log_dir": str(settings.log_dir)},
        "proxy": {**settings.proxy.model_dump(exclude={"url", "username", "password"}),
                  "url": settings.proxy.url or "", "username": settings.proxy.username or "",
                  "password_set": bool(settings.proxy.password)},
        "duplicate_scan": settings.duplicate_scan.model_dump(),
        "tasks": settings.tasks.model_dump(),   # 3.12.0: Background work
        "pmvstash": settings.pmvstash.model_dump(),   # 3.17.10
        "embed": settings.embed.model_dump(),         # 4.0.0
        "radar": settings.radar.model_dump(),         # 4.0.0
        "system": {
            "cpu_count": os.cpu_count() or 1,
            # Which re-encode codecs the installed ffmpeg can produce.
            "encoders": {codec: enc in available_encoders() for codec, enc in UPLOAD_ENCODERS.items()},
        },
    }


def on_this_computer(request: Request) -> bool:
    """Is the request from the computer the app runs on (and not passed on by a reverse proxy)?
    The browser command is a program the app starts, so it's only changed from there."""
    host = (request.client.host if request.client else "") or ""
    name = (request.headers.get("host") or "").rsplit(":", 1)[0].strip("[]").lower()
    forwarded = any(h in request.headers for h in ("x-forwarded-for", "x-real-ip", "forwarded"))
    return (host in ("127.0.0.1", "::1", "localhost") and name in ("localhost", "127.0.0.1", "::1")
            and not forwarded)


@router.post("/api/settings/tray")
def set_tray_settings(payload: TraySettingsRequest, request: Request,
                      user: AuthContext = Depends(require_permission("settings.manage"))):
    """Opening the app (2.31.0): open the browser when a shortcut starts the app, and which browser."""
    values = {"open_browser": payload.open_browser}
    if payload.browser is not None:
        browser = payload.browser.strip()
        if browser != get_settings().tray.browser:
            if not on_this_computer(request):
                raise HTTPException(status_code=403, detail=L('The browser can only be changed on the computer the app runs on (open the app there at http://localhost)'))
            if "\n" in browser or "\r" in browser:
                raise HTTPException(status_code=400, detail=L('The browser must be one line'))
            values["browser"] = browser
    save_overrides(tray=values)
    return {"ok": True}


@router.post("/api/settings/duplicate-scan")
def set_duplicate_scan_settings(payload: DuplicateScanSettingsRequest, user: AuthContext = Depends(require_permission("duplicates.manage"))):
    """Duplicate-scan settings: matcher tuning plus which events start a
    scan (scan_after_*). The recurring scan is a Scheduler system job; the
    explicit "Run scan now" action always works."""
    values = payload.model_dump(exclude_none=True)
    legacy = values.pop("auto_enabled", None)
    if legacy is not None:
        for key in ("scan_after_download", "scan_after_reencode", "scan_after_repair"):
            values.setdefault(key, legacy)
    save_overrides(duplicate_scan=values)
    return {"ok": True}


@router.post("/api/settings/download")
async def set_download_settings(payload: DownloadSettingsRequest, user: AuthContext = Depends(require_permission("settings.manage"))):
    from ..library_mixins.naming import pattern_problem
    payload.naming_pattern = " ".join(payload.naming_pattern.split())
    problem = pattern_problem(payload.naming_pattern)
    if problem:
        raise HTTPException(status_code=400, detail=problem)
    before = library_manager.naming_pattern()
    save_overrides(download=payload.model_dump())
    if library_manager.naming_pattern() != before:
        logger.info("File names: pattern '{}' (was '{}') set by {}", library_manager.naming_pattern(), before, user.username)
    library_manager.check_disk_space()  # the limit may have changed
    library_manager._ensure_worker()  # "Downloads at once" changed: start any new lanes
    return {"ok": True}


@router.post("/api/settings/proxy")
async def set_proxy_settings(payload: ProxySettingsRequest, user: AuthContext = Depends(require_permission("settings.manage"))):
    """Where the proxy is used (its address is a credential, saved with PUT /api/credentials)."""
    save_overrides(proxy=payload.model_dump())
    library_manager._ensure_worker()  # start (or let finish) download lanes for the new mode
    return {"ok": True}


@router.get("/api/settings/proxy/status")
def proxy_status(user: AuthContext = Depends(require_permission("settings.manage"))):
    return {**proxy.status(), "lanes": library_manager.download_lanes_status(), "mode": proxy.for_sites()}


@router.post("/api/settings/proxy/test")
async def proxy_test(user: AuthContext = Depends(require_permission("settings.manage"))):
    """Direct connection vs proxy: works?, address seen, latency, speed (takes up to ~40 s)."""
    return await proxy.speed_test()


@router.post("/api/settings/logging")
def set_logging_settings(payload: LoggingSettingsRequest, user: AuthContext = Depends(require_permission("settings.manage"))):
    """Applied at once, no restart. With logging switched off, nothing --
    this change included -- is recorded."""
    save_overrides(logging=payload.model_dump())
    ip_privacy.reset()
    active = apply_logging()
    if payload.enabled:
        logger.info("Logging settings changed by {}: level {}, outputs {}", user.username, payload.level,
                    ", ".join(k for k, on in active.items() if on) or "none")
    return {"ok": True, "active": active}


@router.post("/api/settings/upload/scanner-test")
async def test_upload_scanner(user: AuthContext = Depends(require_permission("settings.manage"))):
    """Scans a small harmless file and shows exactly what the antivirus answered."""
    return await asyncio.to_thread(upload_safety.scanner_test)


@router.post("/api/settings/upload")
def set_upload_settings(payload: UploadSettingsRequest, user: AuthContext = Depends(require_permission("settings.manage"))):
    save_overrides(upload=payload.model_dump())
    return {"ok": True}


@router.post("/api/settings/playback")
def set_playback_settings(payload: PlaybackSettingsRequest, user: AuthContext = Depends(require_permission("settings.manage"))):
    save_overrides(playback=payload.model_dump())
    library_manager.db._note_change(["playback"])   # 4.0.1: open players show / hide ⚙ → 720p right away
    return {"ok": True}


@router.post("/api/settings/features")
def set_features(payload: FeaturesSettingsRequest, user: AuthContext = Depends(require_permission("settings.manage"))):
    """Switches re-encoding / sharing on or off everywhere (2.22.0)."""
    changes = payload.model_dump(exclude_none=True)
    save_overrides(features=changes)
    library_manager.db._note_change(["features"])  # open pages hide / show it right away
    for name, on in changes.items():
        logger.info("{} switched {} by {}", "Re-encoding" if name == "reencode" else "Sharing", "on" if on else "off", user.username)
    return {"ok": True, "features": get_settings().features.model_dump()}


@router.post("/api/settings/tasks")
def set_tasks_settings(payload: TasksConfig, user: AuthContext = Depends(require_permission("settings.manage"))):
    """3.12.0: Background work -- the CPU share of background ffmpeg, heavy steps at once."""
    save_overrides(tasks=payload.model_dump())
    logger.info("Background work set by {}: {}% of the CPU, {} CPU / {} disk step(s) at once; memory limit {} MB, "
                "library out of memory after {} idle minute(s), restart when idle above {} MB",
                user.username, payload.cpu_percent, payload.cpu_slots, payload.disk_slots, payload.memory_limit_mb or "none",
                payload.unload_idle_minutes or "never", payload.restart_idle_above_mb or "never")
    from ..resources import resources
    with resources._mutex:   # more slots: let waiting steps go now
        resources._grant_waiting()
    return {"ok": True, "tasks": get_settings().tasks.model_dump()}


@router.post("/api/settings/pmvstash")
async def set_pmvstash_settings(payload: PmvStashConfig, user: AuthContext = Depends(require_permission("settings.manage"))):
    """3.17.10: which details a matched PMVStash scene's are preferred for; matched videos follow
    in the background (Tasks: "Applying PMVStash's details")."""
    before = get_settings().pmvstash.prefer
    # 4.2.0: only what was sent changes (the page saves "prefer" and "contribute" separately)
    current = get_settings().pmvstash.model_dump()
    sent = payload.model_dump(exclude_unset=True)
    if "contribute" in sent:
        sent["contribute"] = {**current["contribute"], **sent["contribute"]}
    save_overrides(pmvstash={**current, **sent})
    after = get_settings().pmvstash.prefer
    if after != before:
        logger.info("PMVStash preferred for {} by {} (was {})", ", ".join(after) or "nothing", user.username, ", ".join(before) or "nothing")
        activity.spawn(library_manager.reapply_scene_preferences(), name="scene_prefer")
    return {"ok": True, "pmvstash": get_settings().pmvstash.model_dump()}


@router.post("/api/settings/reencode")
def set_reencode_settings(payload: ReencodeSettingsRequest, user: AuthContext = Depends(require_permission("settings.manage"))):
    save_overrides(reencode=payload.model_dump())
    return {"ok": True}


@router.post("/api/settings/download-dir")
async def set_download_dir(payload: DownloadDirRequest, user: AuthContext = Depends(require_permission("settings.manage"))):
    try:
        result = await library_manager.change_download_dir(payload.new_dir, payload.move_existing)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return result


@router.post("/api/settings/cache-dir")
async def set_cache_dir(payload: DownloadDirRequest, user: AuthContext = Depends(require_permission("settings.manage"))):
    """Moves settings.download.cache_dir (thumbnails/previews/metadata
    JSON) to a new location. Reuses DownloadDirRequest ({new_dir,
    move_existing}) since the shape is identical to the download-dir
    endpoint above -- see library_manager.change_cache_dir() for the actual
    move logic, which mirrors change_download_dir()."""
    try:
        result = await library_manager.change_cache_dir(payload.new_dir, payload.move_existing)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return result


class AppFolderRequest(BaseModel):
    kind: str = Field(..., pattern="^(performer_photos|own_photos|generated|backups)$")   # 3.16.0: backups
    new_dir: str = Field("", max_length=1000)   # generated: "" = back into the cache folder
    move_existing: bool = True


@router.post("/api/settings/app-folder")
async def set_app_folder(payload: AppFolderRequest, user: AuthContext = Depends(require_permission("settings.manage"))):
    """3.12.0: performer photos (from the sites / your own) and generated files get folders of their own."""
    try:
        return await library_manager.change_app_folder(payload.kind, payload.new_dir, payload.move_existing)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/settings/sync-metadata")
async def sync_metadata(user: AuthContext = Depends(require_permission("settings.manage"))):
    """Re-reads each completed video's metadata JSON on disk and backfills
    tags/performers/tech info onto its library entry -- for videos that were
    downloaded before those fields existed, or with metadata saving off."""
    return await library_manager.sync_metadata_from_disk()


@router.post("/api/settings/repair")
async def repair_all(payload: RepairSyncRequest, user: AuthContext = Depends(require_permission("videos.maintain"))):
    """Triggers a BULK repair-all pass, mutually exclusive with any other
    INVASIVE operation currently running (e.g. a duplicate scan) -- see
    CoreMixin._try_acquire_invasive_lock(). Returns 409 specifically for
    that case, so the frontend can show a clear "something else is
    running" message rather than a generic error."""
    try:
        count = library_manager.start_guarded_repair_all(payload.max_concurrent)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"queued": count}


@router.get("/api/settings/browse-dirs")
def browse_dirs(path: str = "", user: AuthContext = Depends(require_permission("settings.manage"))):
    """Server-side folder listing that backs the folder-browser modal
    (browse.js) -- used for both the download folder and the cache folder.
    No path yet -> show drive roots on Windows, or "/" on POSIX. A path can
    be anything Path() understands, including a UNC network path like
    "\\\\NAS\\Media" on Windows (resolved and listed the same way as a
    local path -- no special-casing needed, pathlib already handles UNC).
    Note this only *lists* a share you already know the path to; it can't
    discover/browse available network shares the way Explorer's network
    neighborhood can."""
    if not path:
        if os.name == "nt":
            drives = [f"{d}:\\" for d in string.ascii_uppercase if Path(f"{d}:\\").exists()]
            return {"current": "", "parent": None, "entries": drives}
        else:
            path = "/"

    try:
        current = Path(path).expanduser().resolve()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=L('Invalid path: {error}', error=exc)) from exc

    if not current.exists() or not current.is_dir():
        raise HTTPException(status_code=400, detail=L('Path does not exist or is not a directory'))

    try:
        entries = sorted(
            (str(p) for p in current.iterdir() if p.is_dir() and not p.name.startswith(".")),
            key=str.lower,
        )
    except PermissionError:
        entries = []

    parent = str(current.parent) if current.parent != current else None
    return {"current": str(current), "parent": parent, "entries": entries}


@router.post("/api/settings/browse-dirs/mkdir")
def browse_dirs_mkdir(payload: BrowseMkdirRequest, user: AuthContext = Depends(require_permission("settings.manage"))):
    """Creates a new subfolder inside parent_path -- backs the "+ New
    folder" button in the folder-browser modal (browse.js), so a download
    or cache folder that doesn't exist yet can be created without leaving
    the app. parent_path must already exist; the new folder must not
    already exist (no silent no-op / merge into an existing folder)."""
    try:
        parent = Path(payload.parent_path).expanduser().resolve()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=L('Invalid parent path: {error}', error=exc)) from exc
    if not parent.exists() or not parent.is_dir():
        raise HTTPException(status_code=400, detail=L('Parent folder does not exist'))

    try:
        safe_name = safe_folder_name(payload.name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    new_dir = parent / safe_name
    if new_dir.exists():
        raise HTTPException(status_code=400, detail=L('A folder with that name already exists'))

    try:
        new_dir.mkdir(parents=False, exist_ok=False)
    except OSError as exc:
        raise HTTPException(status_code=400, detail=L('Could not create folder: {error}', error=exc)) from exc

    return {"created": str(new_dir)}


# ---- 4.3.0: the setup wizard (ui/src/views/admin/SetupWizardView.vue) ----
WIZARD_STATE = "setup_wizard"
WIZARD_STEPS = ("welcome", "keys", "downloads", "people", "upkeep", "done")


class WizardBody(BaseModel):
    status: str = Field("open", pattern="^(open|done|skipped)$")
    step: str = Field("welcome", max_length=20)


@router.get("/api/setup-wizard")
def setup_wizard_state(user: AuthContext = Depends(require_permission("settings.manage"))):
    """Where the wizard is; "offer": open it after signing in -- only for a new library that never
    finished or skipped it (an existing one was set up already; Server Settings starts it any time)."""
    state = library_manager.db.get_app_state(WIZARD_STATE)
    offer = state is None and library_manager.db.count_items() == 0
    return {"state": state, "offer": offer, "steps": list(WIZARD_STEPS)}


@router.post("/api/setup-wizard")
def set_setup_wizard_state(body: WizardBody, user: AuthContext = Depends(require_permission("settings.manage"))):
    step = body.step if body.step in WIZARD_STEPS else "welcome"
    state = {"status": body.status, "step": step, "at": time.time(), "by": user.username}
    library_manager.db.set_app_state(WIZARD_STATE, state)
    if body.status != "open":
        logger.info("Setup wizard {} by {}", "finished" if body.status == "done" else "skipped", user.username)
    return {"state": state}
