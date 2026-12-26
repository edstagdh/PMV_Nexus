"""
4.3.0, a video's files (library_mixins/thumbnails.py, library_mixins/naming.py):

  GET  /api/maintenance/thumbnails          how many thumbnails aren't WebP yet (maintenance.run)
  POST /api/maintenance/thumbnails          convert them, in the background (on Tasks)
  GET  /api/maintenance/naming?pattern=     how many files the naming pattern renames (a pattern not
                                            saved yet too), with examples (maintenance.run)
  POST /api/maintenance/naming              rename them to the saved pattern, in the background
The pattern itself is saved with the Download settings (POST /api/settings/download).
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException

from ..library_manager import library_manager
from ..library_mixins.core import JobBlockedError
from ..security import AuthContext, require_permission

router = APIRouter()
_maint = require_permission("maintenance.run")


@router.get("/api/maintenance/thumbnails")
def thumbnails_overview(user: AuthContext = Depends(_maint)):
    return library_manager.thumbnails_overview()


@router.post("/api/maintenance/thumbnails")
async def thumbnails_convert(user: AuthContext = Depends(_maint)):
    try:
        library_manager.start_convert_thumbnails()
    except JobBlockedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"ok": True}


@router.get("/api/maintenance/naming")
def naming_overview(pattern: Optional[str] = None, user: AuthContext = Depends(_maint)):
    return library_manager.naming_overview(pattern if pattern is None else pattern[:400])


@router.post("/api/maintenance/naming")
async def naming_rename(user: AuthContext = Depends(_maint)):
    try:
        library_manager.start_rename_files()
    except JobBlockedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"ok": True}
