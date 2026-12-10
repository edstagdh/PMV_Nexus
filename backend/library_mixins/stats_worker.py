"""
Backend for the Admin Portal's Stats page -- System stats (disk, process,
background-worker activity) and Library stats (item counts, storage,
codec/resolution/tag/performer breakdowns, re-encode/repair/duplicate/
activity), plus daily historical snapshots for trend charts.

Two distinct things live here:
  - compute_system_stats() / compute_library_stats(): always a fresh,
    live computation from current in-memory state -- cheap (no file
    reads beyond a couple of stat() calls and shutil.disk_usage()), safe
    to call on every page load.
  - capture_stats_snapshot(): combines both into one dict and PERSISTS it
    to the stats_snapshots table -- this is what trend charts read from.
    Nothing calls this automatically; it's triggered by the Stats page's
    "Capture now" button, or a Scheduler job of type "stats_snapshot"
    (registered as "non_invasive" -- pure read-only aggregation, safe to
    run alongside anything else, including an invasive job).
"""
from __future__ import annotations

import asyncio
import os
import shutil
import time
from collections import Counter
from pathlib import Path
from typing import Optional

from loguru import logger

from ..i18n import L
from ._helpers import parse_filesize_mb
from ..spellings import spellings
from .. import activity
from ..config import ROOT_DIR


def _mount_of(p: Path) -> str:
    """The drive (Windows: "G:\\") or mount point a folder is on."""
    try:
        p = p.resolve()
        while not os.path.ismount(p) and p.parent != p:
            p = p.parent
        return str(p)
    except OSError:
        return str(p.anchor or p)

try:
    import psutil
except ImportError:  # pragma: no cover -- see requirements.txt
    psutil = None


class StatsWorkerMixin:

    def _app_folder_list(self) -> list[tuple[str, Path]]:
        """3.16.0: every folder of the app, for the drives on the Stats page."""
        s = self.settings
        out = [("app", ROOT_DIR), ("database", s.library_db_file.parent), ("videos", s.output_dir), ("cache", s.cache_dir)]
        if s.download.generated_dir:
            out.append(("generated", s.generated_dir))
        out += [("performer_photos", s.performer_photos_dir), ("own_photos", s.own_photos_dir), ("backups", s.backup_dir),
                ("logs", s.log_dir)]
        return out

    def app_drives(self) -> list[dict]:
        """BLOCKING (stat calls). 3.16.0: the drives the app's folders are on, each once, with the
        folders on it: [{key (device), mount, total_bytes, used_bytes, free_bytes, free_percent,
        folders: [{key, path}]}]. A folder not made yet counts for the drive it will be on."""
        drives: dict = {}
        for key, path in self._app_folder_list():
            p = Path(path)
            while not p.exists() and p.parent != p:
                p = p.parent
            try:
                dev = str(os.stat(p).st_dev)
                d = drives.get(dev)
                if d is None:
                    usage = shutil.disk_usage(p)
                    d = drives[dev] = {"key": dev, "mount": _mount_of(p), "total_bytes": usage.total, "used_bytes": usage.used,
                                       "free_bytes": usage.free,
                                       "free_percent": round(usage.free / usage.total * 100, 1) if usage.total else None,
                                       "folders": []}
            except OSError:
                continue
            d["folders"].append({"key": key, "path": str(path)})
        return sorted(drives.values(), key=lambda d: d["mount"].lower())

    def compute_system_stats(self) -> dict:
        stats: dict = {"uptime_seconds": round(time.time() - self._start_time, 1)}
        stats["drives"] = self.app_drives()   # 3.16.0

        for label, path in (("output_dir", self.settings.output_dir), ("cache_dir", self.settings.cache_dir)):
            try:
                usage = shutil.disk_usage(path)
                stats[f"{label}_disk"] = {
                    "total_bytes": usage.total, "used_bytes": usage.used, "free_bytes": usage.free,
                    "free_percent": round(usage.free / usage.total * 100, 1) if usage.total else None,
                    "device": os.stat(path).st_dev,  # same number = same drive (the Stats page shows it once)
                }
            except Exception:
                stats[f"{label}_disk"] = None

        try:
            stats["database_size_bytes"] = self.settings.library_db_file.stat().st_size
        except OSError:
            stats["database_size_bytes"] = None

        stats["ffmpeg_available"] = shutil.which("ffmpeg") is not None

        if psutil is not None:
            try:
                proc = psutil.Process(os.getpid())
                stats["process"] = {
                    "memory_rss_bytes": proc.memory_info().rss,
                    # A first-ever call returns 0.0 (psutil needs a prior
                    # call to compare against) -- meaningful from the
                    # second Stats page load onward within the same
                    # process lifetime.
                    "cpu_percent": proc.cpu_percent(interval=None),
                }
            except Exception:
                stats["process"] = None
        else:
            stats["process"] = None
        stats["psutil_available"] = psutil is not None

        stats["workers"] = {
            "downloading": sum(1 for i in self._items.values() if i.status == "downloading"),
            "fetching_metadata": sum(1 for i in self._items.values() if i.status == "fetching"),
            "pending_download": sum(1 for i in self._items.values() if i.status == "pending"),
            "repairing_active": len(self._active_repair_tasks),
            "repair_queue_len": len(self._repair_queue),
            "reencoding_active": 1 if self._current_reencode_id else 0,
            "reencode_queue_len": len(self._reencode_queue),
            "duplicate_scan_running": self._duplicate_scan_running,
            "scheduler_jobs_running": len(self._scheduler_active_jobs),
        }
        return stats

    def compute_library_stats(self) -> dict:
        # "merged" items are resolved/terminal bookkeeping, not real
        # library entries -- excluded here for the same reason
        # get_summary() already excludes them from total_items.
        items = [i for i in self._items.values() if i.status != "merged"]

        status_counts = Counter(i.status for i in items)

        total_size_bytes = 0
        items_with_known_size = 0
        for i in items:
            mb = parse_filesize_mb(i.tech_filesize)
            if mb is not None:
                total_size_bytes += int(mb * 1024 * 1024)
                items_with_known_size += 1

        codec_counts = Counter(i.tech_codec for i in items if i.tech_codec)
        resolution_counts = Counter(i.tech_resolution for i in items if i.tech_resolution)

        tag_counts: Counter = Counter()
        performer_counts: Counter = Counter()
        for i in items:
            tag_counts.update(spellings.canon_list("tags", i.tags))
            performer_counts.update(spellings.canon_list("performers", i.performers))

        reencoded_count = sum(1 for i in items if i.reencode_status == "done")

        duplicate_groups = self._find_duplicate_groups(75.0)  # from IssuesMixin

        return {
            "total_items": len(items),
            "status_counts": dict(status_counts),
            "total_size_bytes": total_size_bytes,
            "items_with_known_size": items_with_known_size,
            "top_codecs": codec_counts.most_common(10),
            "top_resolutions": resolution_counts.most_common(10),
            "top_tags": tag_counts.most_common(15),
            "top_performers": performer_counts.most_common(15),
            "reencoded_count": reencoded_count,
            # Cumulative counters -- see the increment_counter() call
            # sites in reencode_worker.py/repair_worker.py for exactly
            # what feeds each of these, and why they only reflect
            # activity from when that tracking was added onward, not the
            # library's full history.
            "cumulative_reencode_bytes_saved": self.db.get_counter("stat_total_reencode_bytes_saved"),
            "cumulative_reencodes_performed": self.db.get_counter("stat_total_reencodes_performed"),
            "cumulative_repairs_performed": self.db.get_counter("stat_total_repairs_performed"),
            "cumulative_repair_fixes_applied": self.db.get_counter("stat_total_repair_fixes_applied"),
            "duplicate_group_count": len(duplicate_groups),
        }

    def compute_library_details(self) -> dict:
        """3.16.0, Stats -> Now: performers, faces and songs in the library (counts only)."""
        self._perf_load()
        done = [i for i in self._items.values() if i.status == "done"]
        with_perf = sum(1 for i in done if i.performers)
        # one entry per person: a ThePornDB profile (all its names), else the name
        people: dict = {}
        for key, (_name, _videos) in self._library_performer_names().items():
            row = self._perf_names.get(key) or {}
            pid = row.get("performer_id") if row.get("status") == "linked" and row.get("performer_id") in self._perf_by_id else None
            e = people.setdefault(pid or ("n:" + key), {"tpdb": bool(pid), "keys": set(), "pid": pid})
            e["keys"].add(key)
        sites = {"tpdb": 0, "fansdb": 0, "stashdb": 0, "pmvstash": 0, "babepedia": 0, "none": 0}
        photos = chosen = 0
        for owner, e in people.items():
            keys = set(e["keys"])
            if e["pid"]:
                keys |= {k for k, _b in self._profile_links(e["pid"])}
                keys |= {k for k, r in self._perf_names.items() if r.get("performer_id") == e["pid"]}
            fans = any((k, "fansdb") in self._perf_sb for k in keys)
            stash = any((k, "stashdb") in self._perf_sb for k in keys)
            pmv = any((k, "pmvstash") in self._perf_sb for k in keys)   # 3.17.7
            bp = any(k in self._perf_bp for k in keys)
            sites["tpdb"] += e["tpdb"]
            sites["fansdb"] += fans
            sites["stashdb"] += stash
            sites["pmvstash"] += pmv
            sites["babepedia"] += bp
            sites["none"] += not (e["tpdb"] or fans or stash or pmv or bp)
            if e["pid"]:
                p = self._perf_by_id[e["pid"]]
                photos += bool(self._all_photos(p))
                chosen += e["pid"] in self._perf_picks
            else:
                local = self._local_id(next(iter(e["keys"])))
                photos += bool(self._local_photos(local))
                chosen += local in self._perf_picks
        extra = self.db.stats_face_song_extras()
        fm = self.db.face_match_counts()
        fc = self.derived.face_counts()
        decided = fm["approved"] + fm["rejected"]
        sc = self.db.song_counts()
        heard_decided = sc["added"] + sc["dismissed"]
        return {
            "videos": len(done),
            "performers": {"videos_with": with_perf, "videos_without": len(done) - with_perf, "people": len(people),
                           "sites": sites, "with_photos": photos, "photos_chosen": chosen},
            "faces": {"enabled": self.settings.faces.enabled, "videos_read": fc["videos"], "faces_found": fc["faces"],
                      "performers_with_faces": fc["performers"], "site_faces": fc["site_faces"],
                      "waiting": fm["suggested"], "approved": fm["approved"], "approved_auto": extra["faces_auto_approved"],
                      "rejected": fm["rejected"], "right_percent": round(fm["approved"] / decided * 100, 1) if decided else None,
                      "videos_added_to": extra["faces_videos_added"]},
            "songs": {"videos_listened": sc["scanned"], "videos_heard": extra["songs_videos_heard"],
                      "heard": sc["pending"] + sc["added"] + sc["dismissed"], "added": sc["added"], "dismissed": sc["dismissed"],
                      "waiting": sc["pending"], "right_percent": round(sc["added"] / heard_decided * 100, 1) if heard_decided else None,
                      "videos_with_music": sum(1 for i in done if i.music), "videos_without_music": sum(1 for i in done if not i.music),
                      "by_source": extra["songs_by_source"], "added_by_source": extra["songs_added_by_source"]},
        }

    async def capture_stats_snapshot(self) -> dict:
        """Computes both System and Library stats right now and persists
        the combined result as one row in stats_snapshots -- this is what
        actually feeds trend charts (see get_stats_trends() below).
        Registered in the Scheduler's JOB_REGISTRY as "stats_snapshot",
        category "non_invasive" (pure read-only aggregation -- never
        contends with an invasive job like duplicate scan or bulk
        repair). `async def` purely for consistency with every other
        registered job runner's signature; nothing here actually awaits
        anything, since every input is already in memory or a cheap
        stat() call."""
        async with activity.track("stats_snapshot", L('Saving a stats snapshot')):
            system = await asyncio.to_thread(self.compute_system_stats)   # 3.16.0: drives may be slow to answer
            library = self.compute_library_stats()
            snapshot = self.db.create_stats_snapshot({"system": system, "library": library})
        logger.info(
            "Stats snapshot captured: {} items, {} bytes total",
            library["total_items"], library["total_size_bytes"],
        )
        return {"captured_at": snapshot["captured_at"]}

    def get_stats_trends(self, days: int = 30) -> list[dict]:
        since = time.time() - days * 86400
        return self.db.list_stats_snapshots(since=since, limit=400)

    # ------------------------------------------------------------ 2.11.0 history
    def record_watch(self, user_id: str, item_id: str, seconds: float, started: bool) -> None:
        """The player reports watched time in small pieces (at most a couple of minutes each)."""
        item = self._items.get(item_id)
        if item is None or item.status != "done":
            raise KeyError(item_id)
        seconds = max(0.0, min(float(seconds), 180.0))
        if seconds or started:
            from .. import stats_store
            self.db.add_watch(stats_store.today(), user_id, item_id, round(seconds, 1), 1 if started else 0)

    def stats_history(self, range_key: str = "30d") -> dict:
        """The Stats page: library growth, activity and watching over a range,
        bucketed by day (<= 92 days), week (<= 2 years) or month."""
        from datetime import date, datetime, timedelta
        today = date.today()
        items = [i for i in self._items.values() if i.status != "merged"]

        def item_day(i) -> Optional[date]:
            raw = i.download_datetime
            try:
                if raw:
                    return datetime.fromisoformat(str(raw).replace("Z", "+00:00")).astimezone().date()
            except ValueError:
                pass
            return datetime.fromtimestamp(i.created_at).date() if i.created_at else None

        days = {"7d": 7, "30d": 30, "90d": 90, "1y": 365}.get(range_key)
        done = [(item_day(i), i) for i in items if i.status == "done"]
        first = min((d for d, _ in done if d), default=today)
        start = today - timedelta(days=days - 1) if days else first
        span = (today - start).days + 1
        unit = "day" if span <= 92 else "week" if span <= 730 else "month"

        def bucket(d: date) -> str:
            if unit == "day":
                return d.isoformat()
            if unit == "week":
                return (d - timedelta(days=d.weekday())).isoformat()
            return d.strftime("%Y-%m-01")

        labels, d = [], start
        while d <= today:
            b = bucket(d)
            if not labels or labels[-1] != b:
                labels.append(b)
            d += timedelta(days=1)
        index = {b: n for n, b in enumerate(labels)}

        def series() -> list:
            return [0] * len(labels)

        # Library growth (whole history, from the videos themselves): totals at the end of each bucket.
        sizes = {i.id: int((parse_filesize_mb(i.tech_filesize) or 0) * 1024 * 1024) for _, i in done}
        before = [i for d0, i in done if d0 and d0 < start]
        count, size = len(before), sum(sizes[i.id] for i in before)
        added_n, added_b = series(), series()
        for d0, i in done:
            if d0 and d0 >= start:
                k = index[bucket(d0)]
                added_n[k] += 1
                added_b[k] += sizes[i.id]
        total_n, total_b = [], []
        for k in range(len(labels)):
            count += added_n[k]
            size += added_b[k]
            total_n.append(count)
            total_b.append(size)

        # Activity counters (from 2.11.0 on) -- downloads come from the videos (full history).
        metrics = ("download_failures", "reencodes", "reencode_failures", "reencode_saved_bytes", "repairs",
                   "repair_failures", "uploads", "upload_failures", "jobs", "job_failures")
        activity_s = {m: series() for m in metrics}
        for row in self.db.daily_stats(start.isoformat()):
            if row["metric"] in activity_s:
                k = index.get(bucket(date.fromisoformat(row["day"])))
                if k is not None:
                    activity_s[row["metric"]][k] += row["value"]
        local = {i.id for _, i in done if i.site == "local"}
        downloads = series()
        for d0, i in done:
            if d0 and d0 >= start and i.id not in local:
                downloads[index[bucket(d0)]] += 1

        # Watching.
        users = {u.id: u.username for u in self.db.list_users()}
        watch_s, plays_s = series(), series()
        per_item: Counter = Counter()
        plays_item: Counter = Counter()
        per_user: dict[str, list] = {}
        for row in self.db.watch_rows(start.isoformat()):
            k = index.get(bucket(date.fromisoformat(row["day"])))
            if k is None:
                continue
            watch_s[k] += row["seconds"]
            plays_s[k] += row["plays"]
            per_item[row["item_id"]] += row["seconds"]
            plays_item[row["item_id"]] += row["plays"]
            u = per_user.setdefault(row["user_id"], [0.0, 0])
            u[0] += row["seconds"]
            u[1] += row["plays"]
        perf_w: Counter = Counter()
        tag_w: Counter = Counter()
        top_videos = []
        for item_id, secs in per_item.most_common():
            item = self._items.get(item_id)
            if item is None:
                continue
            for p in spellings.canon_list("performers", item.performers):
                perf_w[p] += secs
            for t in spellings.canon_list("tags", item.tags):
                tag_w[t] += secs
            if len(top_videos) < 10:
                top_videos.append({"id": item_id, "title": item.title, "creator": item.creator,
                                   "seconds": round(secs), "plays": plays_item[item_id]})

        # Disk space over time (from the daily snapshots). 3.16.0: per drive -- every drive with a
        # folder of the app; snapshots from before only have the download folder's drive.
        disk = []
        drive_points: dict = {}
        current = {d["key"]: d for d in self.app_drives()}
        for snap in self.db.list_stats_snapshots(since=datetime.combine(start, datetime.min.time()).timestamp(), limit=2000):
            system = snap.get("system") or {}
            dd = system.get("output_dir_disk") or {}
            if dd.get("total_bytes"):
                disk.append({"t": snap["captured_at"], "free_bytes": dd["free_bytes"], "total_bytes": dd["total_bytes"]})
            drives = system.get("drives")
            if not drives and dd.get("total_bytes"):
                drives = [{"key": str(dd.get("device")), "mount": None, **dd}]
            for d in drives or []:
                if d.get("total_bytes"):
                    e = drive_points.setdefault(str(d.get("key")), {"key": str(d.get("key")), "mount": d.get("mount"), "points": []})
                    e["mount"] = e["mount"] or d.get("mount")
                    e["points"].append({"t": snap["captured_at"], "free_bytes": d["free_bytes"], "total_bytes": d["total_bytes"]})
        for k, e in drive_points.items():
            if k in current:
                e["mount"] = current[k]["mount"]

        return {
            "range": range_key, "unit": unit, "labels": labels, "since": start.isoformat(),
            "growth": {"videos": total_n, "bytes": total_b, "added": added_n, "added_bytes": added_b},
            "activity": {"downloads": downloads, **activity_s},
            "watch": {"seconds": [round(x) for x in watch_s], "plays": plays_s},
            "top_watched": top_videos,
            "top_performers": [{"name": n, "seconds": round(s)} for n, s in perf_w.most_common(10)],
            "top_tags": [{"name": n, "seconds": round(s)} for n, s in tag_w.most_common(10)],
            "per_user": sorted(({"user": users.get(uid, "(deleted user)"), "seconds": round(v[0]), "plays": v[1]}
                                for uid, v in per_user.items()), key=lambda r: -r["seconds"]),
            "disk": disk,
            "drives": sorted(drive_points.values(), key=lambda e: (e["key"] not in current, (e["mount"] or "~").lower())),
            "counters_since": self.db.get_app_state("stats_daily_since", None),
        }

    def live_machine(self) -> dict:
        """Whole-machine CPU / memory / network for the Stats page (updated every few seconds)."""
        if psutil is None:
            return {}
        now = time.monotonic()
        out = {"cpu_percent": psutil.cpu_percent(interval=None)}
        vm = psutil.virtual_memory()
        out["memory"] = {"total": vm.total, "used": vm.total - vm.available, "percent": vm.percent}
        try:
            net = psutil.net_io_counters()
            prev = getattr(self, "_net_prev", None)
            if prev and now > prev[0]:
                dt = now - prev[0]
                out["net"] = {"rx_per_s": max(0, (net.bytes_recv - prev[1]) / dt), "tx_per_s": max(0, (net.bytes_sent - prev[2]) / dt)}
            self._net_prev = (now, net.bytes_recv, net.bytes_sent)
        except Exception:  # noqa: BLE001
            pass
        out["app"] = self._app_usage()
        out["downloading"] = [{"title": i.title, "speed": i.speed, "percent": i.progress_percent}
                              for i in self._items.values() if i.status == "downloading"]
        return out

    def _app_usage(self) -> dict:
        """This app's share of the machine: its own process plus everything it
        started (FFmpeg for downloads, re-encodes, previews...). CPU is scaled
        to the whole machine (0-100 %, like the CPU gauge), not one core."""
        if psutil is None:
            return {}
        cache = getattr(self, "_proc_cache", None)
        if cache is None:
            cache = self._proc_cache = {}
        try:
            me = psutil.Process(os.getpid())
            procs = [me, *me.children(recursive=True)]
        except Exception:  # noqa: BLE001
            return {}
        cores = psutil.cpu_count() or 1
        total_mem = psutil.virtual_memory().total
        app_cpu = helpers_cpu = 0.0
        app_mem = helpers_mem = 0
        helpers = 0
        alive = set()
        for p in procs:
            alive.add(p.pid)
            proc = cache.setdefault(p.pid, p)  # cpu_percent() compares with this object's previous call
            try:
                cpu = proc.cpu_percent(interval=None) / cores
                mem = proc.memory_info().rss
            except Exception:  # noqa: BLE001 -- it just ended
                continue
            if p.pid == me.pid:
                app_cpu, app_mem = cpu, mem
            else:
                helpers += 1
                helpers_cpu += cpu
                helpers_mem += mem
        for pid in [k for k in cache if k not in alive]:
            cache.pop(pid, None)
        mem = app_mem + helpers_mem
        return {"cpu_percent": round(app_cpu + helpers_cpu, 1), "memory_bytes": mem,
                "memory_percent": round(mem / total_mem * 100, 1) if total_mem else None,
                "self": {"cpu_percent": round(app_cpu, 1), "memory_bytes": app_mem},
                "helpers": {"count": helpers, "cpu_percent": round(helpers_cpu, 1), "memory_bytes": helpers_mem}}
