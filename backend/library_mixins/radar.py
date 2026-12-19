"""
Radar (4.0.0): new PMVHaven videos with the users' favourite performers.

A Scheduler job ("Radar: new videos with favourite performers", daily; Run now on the Radar page
for admins) looks every favourite performer up on PMVHaven's public API:
  1. GET /api/videos/search?stars=<name>&sort=-createdAt&limit=100 (more pages while they're
     still new enough; settings.radar.pages_per_performer at most),
  2. GET /api/videos/bulk?ids=... (up to 100 per request) for the full details of the videos found,
and keeps the ones that went up within settings.radar.days and really list that performer
(compared like the library compares names: spellings.key, so remembered fixes and merged
aliases count). Requests go through the site's own client (pmv_client: your API key when set,
the proxy when it's on, a pause between requests and waiting out "too many requests").

What's found is kept in derived.db (radar_videos; can always be found again), forgotten after
settings.radar.keep_days -- the page reads it from there, not from PMVHaven. With
settings.radar.save_media each video's thumbnail and hover preview are saved too (generated files,
.radar/<id>.thumb.<ext> / <id>.preview.<ext>) and served by the app. Each user sees the videos with
THEIR favourites; what they hide stays hidden for them (library.db radar_hidden).

Videos in the library (settings.radar.in_library: mark / hide): while one is being added it keeps
its Radar details; once it's downloaded its saved pictures go and its row keeps only what the
Radar needs to list it -- the page shows the library's title and pictures and opens the library's
page (_radar_settle). The page plays a video straight from PMVHaven (its HLS streams, or the
original file) -- the app's server isn't in between; the Content-Security-Policy allows the hosts
of the streams found here (hardening.set_media_hosts).
"""
from __future__ import annotations

import asyncio
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Optional
from urllib.parse import quote, urlsplit

from loguru import logger

from ..i18n import L
from .. import activity, hardening
from ..notifications import notify
from ..pmv_details import parse_metadata_from_json
from ..spellings import fold, spellings

SITE = "pmvhaven"
PAGE = 100                 # the API's most per page
BULK = 100                 # the API's most ids per bulk request
NAMES_PER_PERSON = 3       # a performer's names looked up at most (with "other names" on)
MEDIA_FOLDER = ".radar"    # saved thumbnails and previews, in the generated files folder
MEDIA_MAX = 40 * 2**20     # a bigger "preview" isn't kept
MEDIA_KINDS = {"thumb": "thumbnail", "preview": "preview"}   # file name part -> the data field it replaces
_SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
KEPT = ("id", "title", "page", "seconds", "uploaded", "stars")   # what a downloaded video's row keeps


def _ts(value) -> Optional[float]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _ext(url: str, kind: str) -> str:
    ext = Path(urlsplit(url).path).suffix.lower().lstrip(".")
    if kind == "thumb":
        return ext if ext in ("jpg", "jpeg", "png", "webp", "gif", "avif") else "jpg"
    return ext if ext in ("mp4", "webm", "m4v", "mov") else "mp4"


def _slim(d: dict, base: str) -> dict:
    """What the Radar page needs of one video's API details."""
    meta = parse_metadata_from_json(d, f"{base}/video/{d.get('_id', '')}")
    secs = d.get("durationSeconds")
    if secs is None and isinstance(d.get("duration"), (int, float)):
        secs = d["duration"]
    return {
        "id": d.get("_id"), "title": meta.title, "page": f"{base}/video/{d.get('_id', '')}",
        "description": (meta.description or "")[:3000],
        "seconds": float(secs) if isinstance(secs, (int, float)) else None,
        "width": d.get("width"), "height": d.get("height"),
        "thumbnail": meta.thumbnail_url, "preview": d.get("previewUrl"),
        "hls": d.get("hlsMasterPlaylistUrl"), "original": meta.video_url,
        "uploader": meta.creator_name, "creators": list(meta.creators or []),
        "stars": [m["name"] for m in meta.models], "tags": list(meta.tags or [])[:40],
        "music": [m["label"] for m in meta.music][:20],
        "views": d.get("views"), "likes": d.get("likes"), "favorites": d.get("favorites"),
        "rating": d.get("bayesianRating"), "uploaded": d.get("uploadDate") or d.get("createdAt"),
        "seizure": bool(d.get("seizureWarning")),
    }


class RadarMixin:

    # ------------------------------------------------------------------ who to look for
    def _radar_people(self, user_id: Optional[str] = None) -> dict[str, dict]:
        """{performer key: {"name": shown name, "names": [names to look up]}} -- every user's
        favourites (or one user's). One entry per person, however many spellings were favourited."""
        rows = self.db.all_favorite_performers()
        people: dict[str, dict] = {}
        for uid, _key, name in rows:
            if user_id is not None and uid != user_id:
                continue
            key = spellings.key("performers", name)
            p = people.setdefault(key, {"name": spellings.canonical("performers", name), "names": []})
            for n in (p["name"], name):
                if n and fold(n) not in {fold(x) for x in p["names"]}:
                    p["names"].append(n)
        return people

    def _radar_user_keys(self, user_id: str) -> set[str]:
        return {spellings.key("performers", n) for n in self.db.favorite_performers(user_id).values()}

    # ------------------------------------------------------------------ the job
    async def run_radar(self, source: str = "schedule") -> dict:
        cfg = self.settings.radar
        if not cfg.enabled:
            return {"skipped": L("Radar is switched off (Server Settings → Radar)")}
        from ..pmv_client import get_client
        from ..sites import get_site
        try:
            base = get_site(SITE).base_url.rstrip("/")
        except KeyError:
            return {"skipped": L("PMVHaven isn't set up as a site")}
        people = self._radar_people()
        if not people:
            return {"skipped": L("Nobody has favourite performers yet")}
        client = get_client(SITE)
        cutoff = time.time() - cfg.days * 86400
        todo = list(people.items())[:cfg.max_performers]
        state = {"done": 0, "total": len(todo), "found": 0, "current": None, "stage": L("Looking up performers")}
        stop = {"now": False}
        mode = {"param": "stars"}
        hits: dict[str, set[str]] = {}

        def progress() -> dict:
            return {"stage": state["stage"], "done": state["done"], "total": state["total"],
                    "detail": f"{state['found']} new videos" + (f" · {state['current']}" if state["current"] else "")}

        def stop_now() -> None:
            stop["now"] = True

        async def search(name: str, page: int) -> list:
            url = (f"{base}/api/videos/search?{mode['param']}={quote(name)}&sort=-createdAt"
                   f"&limit={PAGE}&page={page}")
            try:
                answer = await client.fetch_json(url)
            except Exception as exc:  # noqa: BLE001
                if mode["param"] == "stars" and state["done"] == 0 and page == 1:
                    # the API refused the performer filter: look the name up as plain text (still checked below)
                    logger.info("Radar: search by performer refused ({}); searching by text", exc)
                    mode["param"] = "q"
                    return await search(name, page)
                raise
            return answer.get("data") or answer.get("videos") or []

        errors = 0
        looked = {"n": 0}
        async with activity.track("radar", L("Radar: looking for new videos"), progress=progress, stop=stop_now):
            for key, person in todo:
                if stop["now"] or self._shutting_down:
                    break
                state["current"] = person["name"]
                names = person["names"][:NAMES_PER_PERSON if cfg.other_names else 1]
                for name in names:
                    for page in range(1, cfg.pages_per_performer + 1):
                        try:
                            items = await search(name, page)
                        except Exception as exc:  # noqa: BLE001 -- one performer mustn't stop the rest
                            errors += 1
                            logger.warning("Radar: looking up '{}' failed: {}", name, exc)
                            items = []
                        older = False
                        for it in items:
                            vid = it.get("_id") if isinstance(it, dict) else None
                            if not vid:
                                continue
                            when = _ts(it.get("uploadDate") or it.get("createdAt"))
                            if when is not None and when < cutoff:
                                older = True
                                continue
                            hits.setdefault(vid, set()).add(key)
                        if older or len(items) < PAGE:
                            break
                state["done"] += 1
                looked["n"] += 1
            state.update(stage=L("Reading the videos' details"), current=None, done=0,
                         total=max(1, -(-len(hits) // BULK)))
            known = await asyncio.to_thread(self.derived.radar_ids)
            rows, new = [], 0
            ids = list(hits)
            for k in range(0, len(ids), BULK):
                if stop["now"] or self._shutting_down:
                    break
                chunk = ids[k:k + BULK]
                try:
                    answer = await client.fetch_json(f"{base}/api/videos/bulk?ids={','.join(chunk)}")
                except Exception as exc:  # noqa: BLE001
                    errors += 1
                    logger.warning("Radar: reading {} videos' details failed: {}", len(chunk), exc)
                    continue
                for d in answer.get("data") or []:
                    if not isinstance(d, dict) or not d.get("_id"):
                        continue
                    slim = _slim(d, base)
                    uploaded = _ts(slim["uploaded"])
                    if uploaded is None or uploaded < cutoff:
                        continue
                    if cfg.min_minutes and (slim["seconds"] or 0) < cfg.min_minutes * 60:
                        continue
                    listed = {spellings.key("performers", s) for s in slim["stars"]}
                    matched = sorted(listed & hits.get(slim["id"], set()))
                    if not matched:      # the search found it, but it doesn't list the performer
                        continue
                    if self._radar_downloaded(slim["id"]):
                        slim = {k: slim.get(k) for k in KEPT} | {"kept": True}
                    rows.append((slim["id"], slim, matched, uploaded))
                    new += slim["id"] not in known
                state["done"] += 1
                state["found"] = new
            if rows:
                await asyncio.to_thread(self.derived.put_radar, rows)
            pruned = await asyncio.to_thread(self.derived.prune_radar, time.time() - cfg.keep_days * 86400)
            if cfg.save_media and not stop["now"]:
                state.update(stage=L("Saving thumbnails and previews"), current=None, done=0, total=max(1, len(rows)))
                await self._radar_save_media([r[1] for r in rows if not r[1].get("kept")], client, state, stop)
            await asyncio.to_thread(self._radar_tidy_media)
            self.radar_hosts_changed()
            self.db._note_change(["radar"])
        if cfg.notify and rows:
            self._radar_notify([r for r in rows if r[0] not in known])
        result = {"performers": looked["n"], "videos": len(rows), "new": new}
        if pruned:
            result["forgotten"] = pruned
        if errors:
            result["errors"] = errors
        if stop["now"]:
            result["stopped"] = True
        logger.info("Radar: {}", result)
        return result

    def _radar_notify(self, new_rows: list[tuple]) -> None:
        """One notification per user with new videos of their favourites."""
        if not new_rows:
            return
        users = {uid for uid, _k, _n in self.db.all_favorite_performers()}
        for uid in users:
            keys = self._radar_user_keys(uid)
            mine = [r for r in new_rows if keys & set(r[2]) and r[0] not in self._items]
            if not mine:
                continue
            title = (L("Radar: {title}", title=mine[0][1]["title"]) if len(mine) == 1
                     else L("Radar: {n} new videos with your favourite performers", n=len(mine)))
            notify("radar", "info", title, link="/radar", user_id=uid)

    def request_radar_now(self) -> None:
        """Run now (Radar page, admins): the system job, so it shows on the Scheduler and Tasks."""
        job = next((j for j in self.db.list_scheduled_jobs() if j.get("system_key") == "radar"), None)
        if job is None:
            raise KeyError("radar")
        self.request_scheduled_job_run_now(job["id"])

    # ------------------------------------------------------------------ saved pictures
    def _radar_media_dir(self) -> Path:
        return Path(self.settings.generated_dir) / MEDIA_FOLDER

    def radar_media_file(self, video_id: str, kind: str) -> Optional[Path]:
        """The saved thumbnail ("thumb") or preview ("preview") of a Radar video, if there is one."""
        if kind not in MEDIA_KINDS or not _SAFE_ID.match(video_id or ""):
            return None
        folder = self._radar_media_dir()
        if not folder.is_dir():
            return None
        return next((p for p in folder.glob(f"{video_id}.{kind}.*") if not p.name.endswith(".part")), None)

    async def _radar_save_media(self, videos: list[dict], client, state: dict, stop: dict) -> None:
        """Thumbnails and previews of what's found, through the site's client (the proxy when
        it's on). Ones already saved are kept; a failure only means the page loads that one from
        PMVHaven."""
        folder = self._radar_media_dir()
        for v in videos:
            if stop["now"] or self._shutting_down:
                return
            vid = v.get("id") or ""
            for kind, field in MEDIA_KINDS.items():
                url = v.get(field)
                if not url or not _SAFE_ID.match(vid) or urlsplit(url).scheme not in ("http", "https"):
                    continue
                if self.radar_media_file(vid, kind):
                    continue
                dest = folder / f"{vid}.{kind}.{_ext(url, kind)}"
                try:
                    await client.stream_download(url, dest)
                    if dest.stat().st_size > MEDIA_MAX or dest.stat().st_size == 0:
                        dest.unlink(missing_ok=True)
                except Exception as exc:  # noqa: BLE001
                    logger.debug("Radar: saving the {} of {} failed: {}", kind, vid, exc)
                    dest.unlink(missing_ok=True)
                    dest.with_name(dest.name + ".part").unlink(missing_ok=True)
            state["done"] += 1

    def _radar_drop_media(self, video_id: str) -> None:
        for kind in MEDIA_KINDS:
            p = self.radar_media_file(video_id, kind)
            if p:
                p.unlink(missing_ok=True)

    def _radar_tidy_media(self) -> int:
        """BLOCKING. Saved pictures of videos no longer on the Radar, or downloaded since, go."""
        folder = self._radar_media_dir()
        if not folder.is_dir():
            return 0
        keep = {r["id"] for r in self.derived.radar_rows(0) if not r["data"].get("kept")}
        gone = 0
        for p in folder.iterdir():
            if p.is_file() and (p.name.split(".", 1)[0] not in keep or not self.settings.radar.save_media):
                p.unlink(missing_ok=True)
                gone += 1
        return gone

    def _radar_downloaded(self, video_id: str):
        """The library item when this video is in the library and downloaded, else None."""
        item = self._items.get(video_id)
        return item if item is not None and item.status == "done" else None

    def _radar_settle(self, rows: list[dict]) -> None:
        """Downloaded since the last look: drop its saved pictures and the details the library now
        has (the row keeps what the Radar needs to list it)."""
        changed = []
        for row in rows:
            if row["data"].get("kept") or not self._radar_downloaded(row["id"]):
                continue
            self._radar_drop_media(row["id"])
            row["data"] = {k: row["data"].get(k) for k in KEPT} | {"kept": True}
            changed.append((row["id"], row["data"], row["people"], row["uploaded"]))
        if changed:
            self.derived.put_radar(changed)

    # ------------------------------------------------------------------ the page
    def radar_list(self, user_id: str, show_hidden: bool = False) -> dict:
        cfg = self.settings.radar
        keys = self._radar_user_keys(user_id)
        since = time.time() - cfg.days * 86400
        hidden = self.db.radar_hidden(user_id)
        names = {k: p["name"] for k, p in self._radar_people(user_id).items()}
        videos, counts = [], {}
        rows = self.derived.radar_rows(since)
        self._radar_settle(rows)
        for row in rows:
            mine = [k for k in row["people"] if k in keys]
            if not mine:
                continue
            item = self._items.get(row["id"])
            in_library = item is not None and item.status != "failed"
            if in_library and cfg.in_library == "hide":
                continue
            is_hidden = row["id"] in hidden
            if is_hidden and not show_hidden:
                continue
            for k in mine:
                counts[k] = counts.get(k, 0) + 1
            v = {**row["data"], "found_at": row["found_at"], "uploaded_ts": row["uploaded"],
                 "people": [names.get(k, k) for k in mine], "in_library": in_library, "hidden": is_hidden}
            if in_library:
                v.update(self._radar_from_library(item))
            if v.get("library_state") != "done":
                for kind, field in MEDIA_KINDS.items():   # the saved copy when there is one
                    if self.radar_media_file(row["id"], kind):
                        v[field] = f"/api/radar/{quote(row['id'])}/{kind}"
            videos.append(v)
        job = next((j for j in self.db.list_scheduled_jobs() if j.get("system_key") == "radar"), None)
        return {
            "videos": videos,
            "people": sorted(({"name": names.get(k, k), "count": n} for k, n in counts.items()),
                             key=lambda p: (-p["count"], p["name"].casefold())),
            "favourites": len(keys), "hidden": len(hidden & {r for r in self.derived.radar_ids()}),
            "settings": {"enabled": cfg.enabled, "days": cfg.days, "in_library": cfg.in_library,
                         "start_quality": cfg.start_quality},
            "job": {"enabled": bool(job and job.get("enabled")), "last_run_at": job and job.get("last_run_at"),
                    "last_run_status": job and job.get("last_run_status"), "next_run_at": job and job.get("next_run_at"),
                    "running": any(a.get("kind") == "radar" for a in activity.running())} if job else None,
        }

    @staticmethod
    def _radar_from_library(item) -> dict:
        """A Radar card of a video in the library: the library's title and pictures, its page."""
        v = quote(item.id)
        out = {"library_id": item.id, "library_state": "done" if item.status == "done" else "adding"}
        if item.status == "done":
            out.update(title=item.title or None, uploader=item.creator or None,
                       thumbnail=(f"/api/library/{v}/thumbnail?v={quote(str(item.thumbnail_updated_at or ''))}"
                                  if item.thumbnail_path else None),
                       preview=(f"/api/library/{v}/preview?v={quote(str(getattr(item, 'preview_updated_at', '') or ''))}"
                                if getattr(item, "preview_path", None) else None))
            out = {k: val for k, val in out.items() if val is not None or k in ("thumbnail", "preview")}
        return out

    def radar_video(self, video_id: str) -> Optional[dict]:
        for row in self.derived.radar_rows(0):
            if row["id"] == video_id:
                return row["data"]
        return None

    def radar_hosts_changed(self) -> None:
        """The stream hosts of what's found, for the Content-Security-Policy (the page plays them)."""
        hosts = set()
        try:
            from ..sites import get_site
            hosts.add(get_site(SITE).base_url)
        except KeyError:
            pass
        for row in self.derived.radar_rows(0):
            for key in ("hls", "original", "preview"):
                url = row["data"].get(key)
                if url:
                    parts = urlsplit(url)
                    if parts.scheme == "https" and parts.netloc:
                        hosts.add(f"https://{parts.netloc}")
        hardening.set_media_hosts(hosts)
