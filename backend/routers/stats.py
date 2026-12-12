"""
Admin-only Stats routes -- backs the Admin Portal's Stats page (System +
Library breakdowns, plus historical trend data). See backend/
library_mixins/stats_worker.py for what each of these actually computes.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from ..library_manager import library_manager
from ..security import require_permission, AuthContext

router = APIRouter()


def _counted(fn):
    """3.17.11: these run on a worker thread while the app keeps changing the library; a list that
    changed size while being counted ("dictionary changed size during iteration") is counted again
    instead of failing the whole Stats page."""
    for attempt in range(3):
        try:
            return fn()
        except RuntimeError as exc:
            if "changed size during iteration" not in str(exc) or attempt == 2:
                raise


@router.get("/api/stats/live")
def get_live_stats(user: AuthContext = Depends(require_permission("stats.view"))):
    return {
        "system": _counted(library_manager.compute_system_stats),
        "library": _counted(library_manager.compute_library_stats),
        "details": _counted(library_manager.compute_library_details),   # 3.16.0: performers, faces, songs
    }


@router.get("/api/stats/history")
def get_stats_history(range: str = Query("30d", pattern="^(7d|30d|90d|1y|all)$"),
                      user: AuthContext = Depends(require_permission("stats.view"))):
    """Library growth, activity per day, watching (top videos / performers / tags, per user) and disk space over a range."""
    return _counted(lambda: library_manager.stats_history(range))


@router.get("/api/stats/machine")
def get_machine_stats(user: AuthContext = Depends(require_permission("stats.view"))):
    """The quick part of the Stats page, polled every few seconds: CPU, memory, network, disks, workers."""
    return {"system": library_manager.compute_system_stats(), "machine": library_manager.live_machine()}


@router.get("/api/monitoring/memory")
def get_memory_monitoring(user: AuthContext = Depends(require_permission("stats.view"))):
    """3.17.13: Management -> Monitoring: the app's memory (itself, the worker process, FFmpeg), the
    limit, the worker process, and whether the library is in memory."""
    from .. import app_control, memory, workers
    from ..resources import resources
    cfg = library_manager.settings.tasks
    return {
        "usage": memory.last_usage(), "limit_mb": cfg.memory_limit_mb, "waiting": resources.memory_tight,
        "tight_at": memory.TIGHT_AT, "worker": workers.status(), "idle": library_manager.idle_status(),
        "unload_idle_minutes": cfg.unload_idle_minutes, "restart_idle_above_mb": cfg.restart_idle_above_mb,
        "can_restart": app_control.can_restart(),
    }


@router.get("/api/stats/trends")
def get_stats_trends(days: int = Query(30, ge=1, le=365), user: AuthContext = Depends(require_permission("stats.view"))):
    return library_manager.get_stats_trends(days)


@router.post("/api/stats/snapshot")
async def capture_snapshot_now(user: AuthContext = Depends(require_permission("stats.view"))):
    result = await library_manager.capture_stats_snapshot()
    return {"ok": True, **result}
