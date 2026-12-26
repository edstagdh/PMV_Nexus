"""4.6.0: the Android app from the server itself (backend/android_app.py).

  GET  /api/android/app            signed in        the APK kept here (version, size, SHA-256), the server's
                                                     version and what the server's own update check knows of GitHub
  GET  /api/android/app.apk        signed in        the APK (for the app's updates, or a phone's browser)
  POST /api/android/app/fetch      settings.manage  get the server's version of the APK from GitHub now
"""
from __future__ import annotations

import asyncio

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from .. import activity, android_app
from ..app_info import APP_VERSION, RELEASES_URL
from ..i18n import L
from ..library_manager import library_manager
from ..security import AuthContext, get_current_user, require_permission

router = APIRouter()


@router.get("/api/android/app")
async def android_app_info(user: AuthContext = Depends(get_current_user)):
    have = await asyncio.to_thread(android_app.bundled)
    upd = library_manager.get_update_status() or {}
    return {
        "server_version": APP_VERSION,
        "app": android_app.public(have),
        "download": "/api/android/app.apk" if have else None,
        # the server's own (daily) update check: phones without internet learn of new releases here
        "github": {"latest": upd.get("latest"), "release_url": upd.get("release_url") or RELEASES_URL,
                   "published_at": upd.get("published_at"), "checked_at": upd.get("checked_at"), "error": upd.get("error")},
        "can_fetch": user.has_permission("settings.manage"),
    }


@router.get("/api/android/app.apk")
async def android_app_file(user: AuthContext = Depends(get_current_user)):
    have = await asyncio.to_thread(android_app.bundled)
    if not have:
        raise HTTPException(status_code=404, detail=L("The server doesn't have the Android app"))
    return FileResponse(str(have["path"]), media_type="application/vnd.android.package-archive", filename=have["name"],
                        headers={"X-Content-SHA256": have["sha256"], "Cache-Control": "no-cache"})


@router.post("/api/android/app/fetch")
async def android_app_fetch(user: AuthContext = Depends(require_permission("settings.manage"))):
    async with activity.track("android_app", L("Getting the Android app from GitHub"), stage=APP_VERSION):
        try:
            have = await android_app.fetch_from_github(APP_VERSION)
        except (RuntimeError, httpx.HTTPError, OSError) as exc:
            raise HTTPException(status_code=502, detail=L("Couldn't get the Android app: {why}", why=str(exc)))
    return {"ok": True, "app": android_app.public(have)}
