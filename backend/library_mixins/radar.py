"""
Radar (4.0.0): new PMVHaven videos with the users' favourite performers.

A Scheduler job ("Radar: new videos with favourite performers", daily; Look now on the Radar page
for admins) reads PMVHaven's public API:
  1. GET /api/videos?sort=-createdAt&limit=100&page=N -- the site's newest uploads, page after page,
     until they're older than the window (settings.radar.days, plus MARGIN for videos released
     after moderation) or settings.radar.max_pages. 4.0.1: the API's performer filter
     (/api/videos/search?stars=) answers nothing at all, so the performers are matched here: each
     upload's starsTags against every user's favourites, like the library compares names
     (spellings.key: case, accents, remembered fixes, merged aliases) and, with
     settings.radar.other_names, the favourite's profile aliases (_radar_people). After the first
     look only what's new since the last one is read (app state "radar_scan"; a full read again when
     the favourites, the days or other_names change).
  2. GET /api/videos/bulk?ids=... (up to 100 per request) for the full details of the matches,
which are kept when they went up within the window, are long enough and list a favourite.
Requests go through the site's own client (pmv_client: your API key when set, the proxy when it's
on, a pause between requests and waiting out "too many requests"). What a look read and found is
logged (per performer) and kept for the page (app state "radar_last").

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
from .. import tpdb
from ..spellings import fold, spellings

SITE = "pmvhaven"
PAGE = 100                 # the API's most per page
BULK = 100                 # the API's most ids per bulk request
MARGIN = 2 * 86400         # read this much past the window: a video can be released days after it was created
OVERLAP = 86400            # a daily look reads back this far past the newest upload it saw last time
MIN_ALIAS = 6              # shorter one-word aliases ("Mia") aren't matched: too many strangers share them
NAMES_PER_LOOK = 3         # a one-performer look asks PMVHaven for at most this many of their names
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
        "hls": d.get("hlsMasterPlaylistUrl"),
        # 4.0.2: the file on PMVHaven's storage (videoUrl) when given -- the /download link can need the API key
        "original": d.get("videoUrl") if str(d.get("videoUrl") or "").startswith(("https://", "http://")) else meta.video_url,
        "uploader": meta.creator_name, "creators": list(meta.creators or []),
        "stars": [m["name"] for m in meta.models], "tags": list(meta.tags or [])[:40],
        "music": [m["label"] for m in meta.music][:20],
        "views": d.get("views"), "likes": d.get("likes"), "favorites": d.get("favorites"),
        "rating": d.get("bayesianRating"), "uploaded": d.get("uploadDate") or d.get("createdAt"),
        "seizure": bool(d.get("seizureWarning")),
    }


class RadarMixin:
    _radar_looks: dict = {}   # 4.2.0: the looks running now ("all" / "performer:<key>")

    # ------------------------------------------------------------------ who to look for
    def _radar_people(self, user_id: Optional[str] = None) -> dict[str, dict]:
        """{performer key: {"name": shown name, "names": [spellings favourited], "folds": {names it
        matches}}} -- every user's favourites (or one user's). One entry per person, however many
        spellings were favourited. With other_names: also the names of the performer profile the
        name is linked to (its name, aliases and the library spellings linked to it)."""
        rows = self.db.all_favorite_performers()
        people: dict[str, dict] = {}
        for uid, _key, name in rows:
            if user_id is not None and uid != user_id:
                continue
            key = spellings.key("performers", name)
            p = people.setdefault(key, {"name": spellings.canonical("performers", name), "names": [], "folds": set()})
            for n in (p["name"], name):
                if n and fold(n) not in p["folds"]:
                    p["names"].append(n)
                    p["folds"].add(fold(n))
        if user_id is None and self.settings.radar.other_names and people:
            for p in people.values():
                for n in list(p["names"]):
                    p["folds"] |= self._radar_aliases(n)
        return people

    def _radar_aliases(self, name: str) -> set[str]:
        """The other names of the performer profile a name is linked to (folded), long enough to match."""
        try:
            self._perf_load()
            row = self._perf_names.get(fold(name))
            pid = row.get("performer_id") if row and row.get("status") == "linked" else None
            if not pid:
                return set()
            prof = self._perf_by_id.get(pid) or {}
            names = [prof.get("name") or ""] + tpdb.aliases(prof)
            names += [k for k, r in self._perf_names.items() if r.get("performer_id") == pid and r.get("status") == "linked"]
        except Exception:  # noqa: BLE001 -- no profile tables: the favourited spellings still match
            return set()
        return {fold(n) for n in names if n and (" " in n.strip() or len(n.strip()) >= MIN_ALIAS)}

    def _radar_user_keys(self, user_id: str) -> set[str]:
        return {spellings.key("performers", n) for n in self.db.favorite_performers(user_id).values()}

    @staticmethod
    def _radar_matcher(people: dict[str, dict]):
        """-> match(stars, *texts) -> (keys by the performer list, keys only by a name in the text).
        4.1.0: a favourite's whole name or alias written in the title / description counts too --
        exactly that name (any case, any spaces between its words), never part of a word or of
        the name ("Angela White", not "Angela" or "Angel White"); one-word names shorter than
        MIN_ALIAS letters only count in the performer list."""
        index: dict[str, set[str]] = {}
        for key, p in people.items():
            for f in p["folds"]:
                index.setdefault(f, set()).add(key)
        texty = sorted((f for f in index if " " in f or len(f) >= MIN_ALIAS), key=len, reverse=True)
        pattern = (re.compile(r"(?<!\w)(" + "|".join(r"\s+".join(map(re.escape, f.split())) for f in texty) + r")(?!\w)")
                   if texty else None)

        def match(stars, *texts) -> tuple[set[str], set[str]]:
            listed: set[str] = set()
            for s in stars or ():
                if not isinstance(s, str) or not s.strip():
                    continue
                k = spellings.key("performers", s)
                if k in people:
                    listed.add(k)
                listed |= index.get(fold(s), set())
            written: set[str] = set()
            if pattern is not None:
                for text in texts:
                    if isinstance(text, str) and text:
                        for m in pattern.finditer(fold(text)):
                            written |= index.get(fold(m.group(1)), set())
            return listed, written - listed
        return match

    # ------------------------------------------------------------------ the job
    async def run_radar(self, source: str = "schedule") -> dict:
        """The daily look (and Look now): PMVHaven's newest uploads, every user's favourites."""
        return await self._radar_run(source)

    async def run_radar_performer(self, user_id: str, name: str) -> dict:
        """4.1.0: a look for one of a user's favourites, through PMVHaven's performer filter
        (GET /api/videos?stars=<name>&sort=-releaseDate -- /api/videos/search ignores stars), over
        the Radar's days. Their other names too (with Other names). Doesn't move the daily look's
        place in the uploads, and doesn't notify: the page says what it found."""
        key = spellings.key("performers", name)
        if key not in self._radar_user_keys(user_id):
            raise ValueError(L("Add them to your favourite performers first"))
        return await self._radar_run("performer", only=key)

    async def _radar_run(self, source: str, only: Optional[str] = None) -> dict:
        """4.2.0: while a look runs, the Radar page knows (radar_list "scanning") and sweeps its scope."""
        look_key = f"performer:{only}" if only else "all"
        name = (self._radar_people().get(only) or {}).get("name") if only else None
        self._radar_looks[look_key] = {"what": "performer" if only else "all", "name": name}
        self.db._note_change(["radar"])
        try:
            return await self._radar_look(source, only)
        finally:
            self._radar_looks.pop(look_key, None)
            self.db._note_change(["radar"])

    async def _radar_look(self, source: str, only: Optional[str] = None) -> dict:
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
        if only is not None:
            people = {k: v for k, v in people.items() if k == only}
        if not people:
            return {"skipped": L("Nobody has favourite performers yet")}
        match = self._radar_matcher(people)
        client = get_client(SITE)
        now = time.time()
        window = now - cfg.days * 86400
        # a daily look reads only what's new since the last one, unless what to look for changed
        mark = {"days": cfg.days, "other_names": cfg.other_names, "people": sorted(people)}
        scan = (self.db.get_app_state("radar_scan") or {}) if only is None else {}
        incremental = bool(scan.get("newest") and all(scan.get(k) == v for k, v in mark.items())
                           and scan.get("at", 0) > window)
        stop_at = window - MARGIN
        if incremental:
            stop_at = max(stop_at, float(scan["newest"]) - OVERLAP)
        who = people[only]["name"] if only else ""
        state = {"stage": (L("Reading {name}'s videos on PMVHaven", name=who) if only
                           else L("Reading PMVHaven's newest uploads")),
                 "page": 0, "read": 0, "found": 0, "back_to": None}
        stop = {"now": False}

        def progress() -> dict:
            back = datetime.fromtimestamp(state["back_to"]).strftime("%Y-%m-%d %H:%M") if state["back_to"] else "…"
            return {"stage": state["stage"], "done": state.get("done"), "total": state.get("total"),
                    "detail": L("page {page} · {read} uploads, back to {back} · {found} with favourites",
                                page=state["page"], read=state["read"], back=back, found=state["found"])}

        def stop_now() -> None:
            stop["now"] = True

        errors, limited = 0, False
        seen: set[str] = set()
        candidates: dict[str, set[str]] = {}
        newest = oldest = None
        rows, new, per_person = [], 0, {}

        def take(items, date_keys) -> bool:
            """One page: note what lists (or names) a favourite. -> True when past the window."""
            nonlocal newest, oldest
            reached = False
            for it in items:
                vid = it.get("_id") if isinstance(it, dict) else None
                if not vid or vid in seen:
                    continue          # uploads arriving while we read shift the pages: seen twice
                seen.add(vid)
                state["read"] += 1
                when = next((t for t in (_ts(it.get(k)) for k in date_keys) if t is not None), None)
                if when is not None:
                    newest = max(newest or when, when)
                    oldest = min(oldest or when, when)
                    state["back_to"] = oldest
                    if when < stop_at:
                        reached = True
                        continue
                stars = it.get("starsTags", it.get("stars"))
                if stars is None:
                    keys = {"?"}      # no performers listed here: check its details
                else:
                    listed, written = match(stars, it.get("title"), it.get("description"))
                    keys = listed | written
                if keys:
                    candidates[vid] = keys
                    state["found"] = len(candidates)
            return reached

        def more_pages(answer, items) -> bool:
            more = (answer.get("pagination") or {}).get("hasNext") if isinstance(answer, dict) else None
            return bool(items) and more is not False and len(items) >= PAGE

        title = L("Radar: looking for {name}", name=who) if only else L("Radar: looking for new videos")
        async with activity.track("radar", title, progress=progress, stop=stop_now):
            if only is None:
                for page in range(1, cfg.max_pages + 1):
                    if stop["now"] or self._shutting_down:
                        break
                    try:
                        answer = await client.fetch_json(f"{base}/api/videos?sort=-createdAt&limit={PAGE}&page={page}")
                    except Exception as exc:  # noqa: BLE001 -- what was read so far still counts
                        errors += 1
                        logger.warning("Radar: reading page {} of PMVHaven's uploads failed: {}", page, exc)
                        break
                    items = (answer.get("data") or answer.get("videos") or []) if isinstance(answer, dict) else []
                    state["page"] = page
                    if take(items, ("createdAt", "uploadDate", "releaseDate")) or not more_pages(answer, items):
                        break
                else:
                    limited = True
            else:
                names = people[only]["names"][:NAMES_PER_LOOK]
                for name in names:
                    for page in range(1, cfg.max_pages + 1):
                        if stop["now"] or self._shutting_down:
                            break
                        url = f"{base}/api/videos?stars={quote(name)}&sort=-releaseDate&limit={PAGE}&page={page}"
                        try:
                            answer = await client.fetch_json(url)
                        except Exception as exc:  # noqa: BLE001
                            errors += 1
                            logger.warning("Radar: reading {}'s videos failed: {}", name, exc)
                            break
                        items = (answer.get("data") or answer.get("videos") or []) if isinstance(answer, dict) else []
                        state["page"] += 1
                        if take(items, ("releaseDate", "uploadDate", "createdAt")) or not more_pages(answer, items):
                            break
            ids = list(candidates)
            state.update(stage=L("Reading the videos' details"), done=0, total=max(1, -(-len(ids) // BULK)))
            known = await asyncio.to_thread(self.derived.radar_ids)
            before = ({r["id"]: r for r in await asyncio.to_thread(self.derived.radar_rows, 0)} if only is not None else {})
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
                    if uploaded is None or uploaded < window:
                        continue
                    if cfg.min_minutes and (slim["seconds"] or 0) < cfg.min_minutes * 60:
                        continue
                    listed, written = match(slim["stars"], slim["title"], slim["description"])
                    matched = sorted(listed | written)
                    if not matched:      # its details don't list or name a favourite after all
                        continue
                    if written:          # found by a name in the title / description only
                        slim["named"] = sorted(written)
                    for key in matched:
                        per_person[people[key]["name"]] = per_person.get(people[key]["name"], 0) + 1
                    if self._radar_downloaded(slim["id"]):
                        slim = {k: slim.get(k) for k in KEPT} | {"kept": True}
                    if only is not None:   # the daily look may know this video for more people: keep them
                        slim, matched = self._radar_merge_people(slim, matched, before.get(slim["id"]))
                    rows.append((slim["id"], slim, matched, uploaded))
                    new += slim["id"] not in known
                state["done"] += 1
            if rows:
                await asyncio.to_thread(self.derived.put_radar, rows)
            pruned = await asyncio.to_thread(self.derived.prune_radar, time.time() - cfg.keep_days * 86400)
            if cfg.save_media and not stop["now"]:
                state.update(stage=L("Saving thumbnails and previews"), done=0, total=max(1, len(rows)))
                await self._radar_save_media([r[1] for r in rows if not r[1].get("kept")], client, state, stop)
            await asyncio.to_thread(self._radar_tidy_media)
            self.radar_hosts_changed()
            if only is None:
                if not errors and not stop["now"] and newest:
                    self.db.set_app_state("radar_scan", mark | {"newest": max(newest, float(scan.get("newest") or 0)), "at": now})
                last = {"at": now, "read": state["read"], "pages": state["page"], "back_to": oldest, "found": len(rows),
                        "new": new, "limited": limited, "incremental": incremental, "errors": errors,
                        "stopped": stop["now"], "favourites": len(people), "per_performer": per_person}
                self.db.set_app_state("radar_last", last)
            self.db._note_change(["radar"])
        if cfg.notify and rows and only is None:
            self._radar_notify([r for r in rows if r[0] not in known])
        back = datetime.fromtimestamp(oldest).strftime("%Y-%m-%d %H:%M") if oldest else "-"
        found = ", ".join(f"{n} {c}" for n, c in sorted(per_person.items(), key=lambda x: (-x[1], x[0].casefold())))
        if only is None:
            logger.info("Radar: read {} uploads on {} page(s) back to {} ({}) for {} favourite(s) -- {} found{}",
                        state["read"], state["page"], back, "since the last look" if incremental else "the whole window",
                        len(people), len(rows), f": {found}" if found else "")
        else:
            logger.info("Radar: looked for {} ({} uploads on {} page(s), back to {}) -- {} found, {} new",
                        who, state["read"], state["page"], back, len(rows), new)
        if limited:
            logger.warning("Radar: stopped at the page limit ({} pages) before reaching {} days back -- raise "
                           "'Pages per look' (Server Settings -> Radar) to read further", cfg.max_pages, cfg.days)
        result = {"read": state["read"], "videos": len(rows), "new": new}
        if pruned:
            result["forgotten"] = pruned
        if limited:
            result["limited"] = True
        if errors:
            result["errors"] = errors
        if stop["now"]:
            result["stopped"] = True
        return result

    @staticmethod
    def _radar_merge_people(slim: dict, matched: list[str], old: Optional[dict]) -> tuple[dict, list[str]]:
        """A one-performer look must not drop the other favourites the daily look found this video
        for. "named" stays the people found only by a name in the title / description."""
        if not old:
            return slim, matched
        new_named, old_named = set(slim.get("named") or []), set(old["data"].get("named") or [])
        listed = (set(matched) - new_named) | (set(old["people"]) - old_named)
        people = sorted(set(matched) | set(old["people"]))
        named = (new_named | old_named) - listed
        slim = {k: v for k, v in slim.items() if k != "named"} | ({"named": sorted(named)} if named else {})
        return slim, people

    def _radar_notify(self, new_rows: list[tuple]) -> None:
        """After a look: one notification per user with new videos of their favourites -- how many,
        and for whom (4.1.0). Server Settings -> Radar -> Notifications; each user's toasts in
        My Settings -> Notifications -> Radar."""
        if not new_rows:
            return
        names = {k: p["name"] for k, p in self._radar_people().items()}
        users = {uid for uid, _k, _n in self.db.all_favorite_performers()}
        for uid in users:
            keys = self._radar_user_keys(uid)
            mine = [r for r in new_rows if keys & set(r[2]) and r[0] not in self._items]
            if not mine:
                continue
            per: dict[str, int] = {}
            for r in mine:
                for k in sorted(keys & set(r[2])):
                    per[names.get(k, k)] = per.get(names.get(k, k), 0) + 1
            who = " · ".join(f"{n} {c}" for n, c in sorted(per.items(), key=lambda x: (-x[1], x[0].casefold())))
            title = (L("New on the Radar: {title}", title=mine[0][1]["title"]) if len(mine) == 1
                     else L("{n} new videos with your favourite performers on the Radar", n=len(mine)))
            notify("radar", "info", title, body=who, link="/radar", user_id=uid)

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
        hidden = self.db.radar_hidden(user_id)          # 4.2.0: video id -> why ("" when not said)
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
                 "people": [names.get(k, k) for k in mine], "in_library": in_library, "hidden": is_hidden,
                 "hidden_reason": hidden.get(row["id"]) or "" if is_hidden else "",
                 # 4.1.0: whose name is only in the title / description (not in its performer list)
                 "named": [names.get(k, k) for k in mine if k in set(row["data"].get("named") or ())]}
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
            "favourites": len(keys), "hidden": len(hidden.keys() & {r for r in self.derived.radar_ids()}),
            # 4.2.0: the looks running now (the daily / Look now one, and one-performer looks)
            "scanning": list(self._radar_looks.values()),
            "settings": {"enabled": cfg.enabled, "days": cfg.days, "in_library": cfg.in_library,
                         "start_quality": cfg.start_quality, "play_via": cfg.play_via},
            "last": self.db.get_app_state("radar_last"),   # 4.0.1: what the last look read and found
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
