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

4.3.0, watch lists: besides their favourites (which can be switched off), each user can watch
performers who aren't favourites, tags, uploaders and creators, and combinations of them -- a rule
is a set of conditions that must ALL match ("Ellie Nova" + tag "BBC"); rules are alternatives. What
they exclude (a performer, tag, uploader or creator) never shows for them, favourites included
(library.db radar_watch; normalize_watch). A look reads for everyone's lists at once; the page
works out per user what each video was found for (_radar_hits). 4.4.0: each rule has its own
name, colour and on/off switch, and shows as its own chip on the page.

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
import hashlib
import json
import re
import secrets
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
# what a downloaded video's row keeps (4.3.0: what watch lists match on too)
KEPT = ("id", "title", "page", "seconds", "uploaded", "stars", "tags", "uploader", "creators")
# 4.3.0: watch lists
FIELDS = ("performer", "tag", "uploader", "creator")
MAX_RULES = 100
MAX_PARTS = 6              # conditions in one rule
MAX_EXCLUDE = 200
MAX_VALUE = 100
MAX_NAME = 60              # 4.4.0: a rule's name
RULE_COLORS = ("amber", "rose", "sky", "violet", "lime", "teal", "orange", "pink", "red", "indigo")   # 4.4.0
_RULE_ID = re.compile(r"^[a-z0-9]{1,16}$")


def _clean_part(part) -> Optional[dict]:
    if not isinstance(part, dict):
        return None
    field, value = part.get("field"), part.get("value")
    if field not in FIELDS or not isinstance(value, str):
        return None
    value = " ".join(value.split())[:MAX_VALUE]
    return {"field": field, "value": value} if value else None


def _part_key(part: dict) -> tuple[str, str]:
    """What a condition compares: a performer by the library's name rules, the rest folded."""
    if part["field"] == "performer":
        return "performer", spellings.key("performers", part["value"])
    return part["field"], fold(part["value"])


def normalize_watch(raw) -> dict:
    """4.3.0: a watch list as stored: {"favourites": bool, "rules": [{"id", "name", "color", "on",
    "all": [parts]}], "exclude": [parts]}, a part being {"field": performer|tag|uploader|creator,
    "value": text}. 4.4.0: name ("" = shown as its parts), color (one of RULE_COLORS, "" = the
    default) and on (a switched-off rule is kept but finds nothing). Unknown fields and empty
    values are dropped, repeated conditions / rules / exclusions kept once, and the counts capped."""
    raw = raw if isinstance(raw, dict) else {}
    out = {"favourites": raw.get("favourites") is not False, "rules": [], "exclude": []}
    seen_rules, ids = set(), set()
    for rule in raw.get("rules") or []:
        if not isinstance(rule, dict) or len(out["rules"]) >= MAX_RULES:
            continue
        parts, keys = [], set()
        for part in rule.get("all") or []:
            part = _clean_part(part)
            if part and _part_key(part) not in keys and len(parts) < MAX_PARTS:
                keys.add(_part_key(part))
                parts.append(part)
        sig = frozenset(keys)
        if not parts or sig in seen_rules:
            continue
        seen_rules.add(sig)
        rid = rule.get("id") if isinstance(rule.get("id"), str) and _RULE_ID.match(rule.get("id")) else ""
        while not rid or rid in ids:
            rid = secrets.token_hex(4)
        ids.add(rid)
        name = " ".join(str(rule.get("name") or "").split())[:MAX_NAME]
        color = rule.get("color") if rule.get("color") in RULE_COLORS else ""
        out["rules"].append({"id": rid, "name": name, "color": color, "on": rule.get("on") is not False, "all": parts})
    keys = set()
    for part in raw.get("exclude") or []:
        part = _clean_part(part)
        if part and _part_key(part) not in keys and len(out["exclude"]) < MAX_EXCLUDE:
            keys.add(_part_key(part))
            out["exclude"].append(part)
    return out


def live_rules(watch: dict) -> list[dict]:
    """4.4.0: the rules that look for something (switched-off ones are only kept)."""
    return [r for r in watch["rules"] if r.get("on", True)]


def _view(data: dict, people) -> dict[str, set]:
    """What a video offers watch lists: performer keys (the ones it was found for -- listed or named
    in the title -- and every one in its performer list), folded tags, uploaders and creators."""
    stars = data.get("stars") or []
    return {
        "performer": set(people or ()) | {spellings.key("performers", n) for n in stars if isinstance(n, str) and n.strip()},
        "tag": {fold(x) for x in data.get("tags") or [] if isinstance(x, str)},
        "uploader": {fold(x) for x in (data.get("uploader"), data.get("uploader_username")) if isinstance(x, str) and x},
        "creator": {fold(x) for x in data.get("creators") or [] if isinstance(x, str)},
    }


def _radar_hits(watch: dict, fav_keys: set[str], view: dict[str, set]) -> list[tuple[str, str]]:
    """Why one user sees a video: [("fav", performer key) ..., ("rule", rule id) ...]; [] when
    nothing of theirs matches or one of their exclusions does."""
    def has(part) -> bool:
        field, key = _part_key(part)
        return bool(key) and key in view.get(field, ())
    if any(has(p) for p in watch["exclude"]):
        return []
    hits = [("fav", k) for k in sorted(fav_keys & view["performer"])] if watch["favourites"] else []
    hits += [("rule", r["id"]) for r in live_rules(watch) if all(has(p) for p in r["all"])]
    return hits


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
    # ------------------------------------------------------------------ watch lists (4.3.0)
    def radar_watch(self, user_id: str) -> dict:
        """The user's watch list (favourites only when they never saved one)."""
        return normalize_watch(self.db.radar_watch(user_id) or {})

    def set_radar_watch(self, user_id: str, raw) -> dict:
        watch = normalize_watch(raw)
        self.db.set_radar_watch(user_id, watch)
        self.db._note_change(["radar"])
        return watch

    def _radar_watchers(self) -> dict[str, dict]:
        """user id -> watch list, for everyone with favourites or a saved list."""
        saved = self.db.all_radar_watches()
        users = {uid for uid, _k, _n in self.db.all_favorite_performers()} | set(saved)
        return {uid: normalize_watch(saved.get(uid) or {}) for uid in users}

    def _radar_fav_names(self, user_id: Optional[str] = None) -> list[tuple[str, str]]:
        """(user id, name) of the favourites that count: users who switched favourites off are left out."""
        watchers = self._radar_watchers()
        return [(uid, name) for uid, _k, name in self.db.all_favorite_performers()
                if (user_id is None or uid == user_id) and watchers.get(uid, {}).get("favourites", True)]

    def _radar_watch_mark(self, watchers: dict[str, dict]) -> str:
        """Changes when what the lists look for changes (rules or exclusions): a full read then."""
        parts = sorted({json.dumps([sorted(_part_key(p) for p in r["all"]) for r in live_rules(w)] +
                                   [["x"] + list(_part_key(p)) for p in w["exclude"]]) for w in watchers.values()
                        if live_rules(w) or w["exclude"]})
        return hashlib.sha1("\n".join(parts).encode()).hexdigest()[:16] if parts else ""

    def _radar_people(self, user_id: Optional[str] = None) -> dict[str, dict]:
        """{performer key: {"name": shown name, "names": [spellings watched], "folds": {names it
        matches}}} -- the performers every user watches (or one user's): their favourites (unless
        switched off) and, 4.3.0, the performers in their watch lists. One entry per person, however
        many spellings. With other_names: also the names of the performer profile the name is linked
        to (its name, aliases and the library spellings linked to it)."""
        names = list(self._radar_fav_names(user_id))
        saved = self.db.all_radar_watches()
        for uid, raw in saved.items():
            if user_id is not None and uid != user_id:
                continue
            for rule in live_rules(normalize_watch(raw)):
                names += [(uid, p["value"]) for p in rule["all"] if p["field"] == "performer"]
        people: dict[str, dict] = {}
        for uid, name in names:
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
        """The user's favourite performers' keys (empty when they switched favourites off)."""
        if not self.radar_watch(user_id)["favourites"]:
            return set()
        return {spellings.key("performers", n) for n in self.db.favorite_performers(user_id).values()}

    def _radar_user_performers(self, user_id: str) -> set[str]:
        """4.3.0: every performer the user watches: favourites and the ones in their rules."""
        keys = self._radar_user_keys(user_id)
        for rule in live_rules(self.radar_watch(user_id)):
            keys |= {_part_key(p)[1] for p in rule["all"] if p["field"] == "performer"}
        return keys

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
        if key not in self._radar_user_performers(user_id):
            raise ValueError(L("Add them to your favourite performers or to what you watch first"))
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
        watchers = self._radar_watchers()
        if only is not None:
            people = {k: v for k, v in people.items() if k == only}
            if not people:
                return {"skipped": L("Nobody has favourite performers yet")}
        elif not people and not any(live_rules(w) for w in watchers.values()):
            return {"skipped": L("Nobody watches anything on the Radar yet")}
        match = self._radar_matcher(people)
        favs: dict[str, set[str]] = {}
        for uid, name in self._radar_fav_names():
            favs.setdefault(uid, set()).add(spellings.key("performers", name))

        def wanted(data: dict, found: set[str]) -> bool:
            """Someone's list takes this video (their exclusions applied)."""
            if only is not None:
                return bool(found)
            view = _view(data, found)
            return any(_radar_hits(w, favs.get(uid, set()), view) for uid, w in watchers.items())
        client = get_client(SITE)
        now = time.time()
        window = now - cfg.days * 86400
        # a daily look reads only what's new since the last one, unless what to look for changed
        mark = {"days": cfg.days, "other_names": cfg.other_names, "people": sorted(people)}
        watch_mark = self._radar_watch_mark(watchers)
        if watch_mark:         # 4.3.0 (only when someone has rules: a 4.2 scan state still counts)
            mark["watch"] = watch_mark
        scan = (self.db.get_app_state("radar_scan") or {}) if only is None else {}
        incremental = bool(scan.get("newest") and all(scan.get(k) == v for k, v in mark.items())
                           and scan.get("watch", "") == mark.get("watch", "") and scan.get("at", 0) > window)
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
                    "detail": L("page {page} · {read} uploads, back to {back} · {found} found",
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
                if stars is None or (only is None and it.get("tags") is None):
                    keys = {"?"}      # no performers (or tags) listed here: check its details
                else:
                    listed, written = match(stars, it.get("title"), it.get("description"))
                    keys = listed | written
                    uploader = it.get("uploader") if isinstance(it.get("uploader"), str) else ""
                    data = {"stars": stars, "tags": it.get("tags"), "uploader": uploader,
                            "uploader_username": it.get("uploaderUsername"), "creators": it.get("creator")}
                    if not wanted(data, keys):
                        keys = set()
                    elif not keys:
                        keys = {"!"}  # wanted for a tag / uploader / creator rule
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
                    if not wanted(slim, set(matched)):   # nobody's list takes it after all
                        continue
                    if written:          # found by a name in the title / description only
                        slim["named"] = sorted(written)
                    for key in matched:
                        per_person[people[key]["name"]] = per_person.get(people[key]["name"], 0) + 1
                    if not matched:
                        per_person[""] = per_person.get("", 0) + 1   # found by a tag / uploader / creator rule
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
                        "stopped": stop["now"], "favourites": len(people), "per_performer": per_person,
                        "rules": sum(len(live_rules(w)) for w in watchers.values())}
                self.db.set_app_state("radar_last", last)
            self.db._note_change(["radar"])
        if cfg.notify and rows and only is None:
            self._radar_notify([r for r in rows if r[0] not in known])
        back = datetime.fromtimestamp(oldest).strftime("%Y-%m-%d %H:%M") if oldest else "-"
        found = ", ".join(f"{n or 'other rules'} {c}" for n, c in sorted(per_person.items(), key=lambda x: (-x[1], x[0].casefold())))
        if only is None:
            logger.info("Radar: read {} uploads on {} page(s) back to {} ({}) for {} performer(s) and {} rule(s) -- {} found{}",
                        state["read"], state["page"], back, "since the last look" if incremental else "the whole window",
                        len(people), sum(len(live_rules(w)) for w in watchers.values()), len(rows), f": {found}" if found else "")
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

    def _radar_names(self, keys, user_id: str) -> dict[str, str]:
        """Shown names of performer keys: the spelling the user watches, else the library's own name."""
        watched = {k: p["name"] for k, p in self._radar_people(user_id).items()}
        return {k: watched.get(k) or spellings.canonical("performers", k) or k for k in keys}

    @staticmethod
    def _rule_label(rule: dict, names: dict[str, str]) -> str:
        """"Ellie Nova + Tag: BBC" -- a rule as the page and the notifications show it (4.4.0: its
        name when it has one)."""
        if rule.get("name"):
            return rule["name"]
        kinds = {"tag": L("Tag"), "uploader": L("Uploader"), "creator": L("Creator")}
        out = []
        for p in rule["all"]:
            if p["field"] == "performer":
                out.append(names.get(_part_key(p)[1]) or p["value"])
            else:
                out.append(f"{kinds[p['field']]}: {p['value']}")
        return " + ".join(out)

    def _radar_user_hits(self, user_id: str, rows: list) -> list[tuple[dict, list[tuple[str, str]]]]:
        """(row, hits) for the rows one user's list takes."""
        watch = self.radar_watch(user_id)
        favs = self._radar_user_keys(user_id)
        out = []
        for row in rows:
            data, people = (row["data"], row["people"]) if isinstance(row, dict) else (row[1], row[2])
            hits = _radar_hits(watch, favs, _view(data, people))
            if hits:
                out.append((row, hits))
        return out

    def _radar_notify(self, new_rows: list[tuple]) -> None:
        """After a look: one notification per user with new videos on their Radar -- how many, and
        what for (4.1.0; 4.3.0: their watch list too). Server Settings -> Radar -> Notifications;
        each user's toasts in My Settings -> Notifications -> Radar."""
        if not new_rows:
            return
        for uid, watch in self._radar_watchers().items():
            mine = [(r, hits) for r, hits in self._radar_user_hits(uid, new_rows) if r[0] not in self._items]
            if not mine:
                continue
            names = self._radar_names({k for _r, hits in mine for kind, k in hits if kind == "fav"}
                                      | {_part_key(p)[1] for rule in watch["rules"] for p in rule["all"] if p["field"] == "performer"}, uid)
            rules = {r["id"]: self._rule_label(r, names) for r in watch["rules"]}
            per: dict[str, int] = {}
            for _r, hits in mine:
                for label in sorted({names.get(k, k) if kind == "fav" else rules.get(k, "") for kind, k in hits} - {""}):
                    per[label] = per.get(label, 0) + 1
            who = " · ".join(f"{n} {c}" for n, c in sorted(per.items(), key=lambda x: (-x[1], x[0].casefold())))
            only_favs = all(kind == "fav" for _r, hits in mine for kind, _k in hits)
            title = (L("New on the Radar: {title}", title=mine[0][0][1]["title"]) if len(mine) == 1
                     else L("{n} new videos with your favourite performers on the Radar", n=len(mine)) if only_favs
                     else L("{n} new videos on your Radar", n=len(mine)))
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
        watch = self.radar_watch(user_id)
        keys = self._radar_user_keys(user_id)
        since = time.time() - cfg.days * 86400
        hidden = self.db.radar_hidden(user_id)          # 4.2.0: video id -> why ("" when not said)
        rows = self.derived.radar_rows(since)
        self._radar_settle(rows)
        mine_rows = self._radar_user_hits(user_id, rows)
        names = self._radar_names({k for _r, hits in mine_rows for kind, k in hits if kind == "fav"}
                                  | {_part_key(p)[1] for r in watch["rules"] for p in r["all"] if p["field"] == "performer"}, user_id)
        rule_by_id = {r["id"]: r for r in watch["rules"]}
        labels = {rid: self._rule_label(r, names) for rid, r in rule_by_id.items()}
        rule_info = {rid: {"id": rid, "label": labels[rid], "color": r.get("color") or ""} for rid, r in rule_by_id.items()}
        videos, counts = [], {}
        for row, hits in mine_rows:
            item = self._items.get(row["id"])
            in_library = item is not None and item.status != "failed"
            if in_library and cfg.in_library == "hide":
                continue
            is_hidden = row["id"] in hidden
            if is_hidden and not show_hidden:
                continue
            # 4.3.0: "watch" = the chips it counts for: "p:<name>" a favourite performer, "r:<rule id>"
            # each rule it matched (4.4.0: every rule is its own chip, performers-only ones too)
            fav = [k for kind, k in hits if kind == "fav"]
            rule_people = {_part_key(p)[1] for kind, rid in hits if kind == "rule"
                           for p in rule_by_id[rid]["all"] if p["field"] == "performer"}
            shown = sorted(set(fav) | rule_people, key=lambda k: names.get(k, k).casefold())
            chips = [f"p:{names.get(k, k)}" for k in sorted(fav, key=lambda k: names.get(k, k).casefold())]
            chips += [f"r:{rid}" for kind, rid in hits if kind == "rule"]
            for c in chips:
                counts[c] = counts.get(c, 0) + 1
            named = set(row["data"].get("named") or ())
            v = {**row["data"], "found_at": row["found_at"], "uploaded_ts": row["uploaded"],
                 "people": [names.get(k, k) for k in shown], "in_library": in_library, "hidden": is_hidden,
                 "hidden_reason": hidden.get(row["id"]) or "" if is_hidden else "",
                 # 4.1.0: whose name is only in the title / description (not in its performer list)
                 "named": [names.get(k, k) for k in shown if k in named],
                 "favs": [names.get(k, k) for k in fav],                       # 4.3.0: ♥ only for favourites
                 "why": [labels[rid] for kind, rid in hits if kind == "rule"],   # 4.3.0: the rules it matched
                 "rules": [rule_info[rid] for kind, rid in hits if kind == "rule"],   # 4.4.0: with their colours
                 "watch": chips}
            if in_library:
                v.update(self._radar_from_library(item))
            if v.get("library_state") != "done":
                for kind, field in MEDIA_KINDS.items():   # the saved copy when there is one
                    if self.radar_media_file(row["id"], kind):
                        v[field] = f"/api/radar/{quote(row['id'])}/{kind}"
            videos.append(v)
        watched = [{"key": c, "label": c[2:], "performer": c[2:], "count": n} for c, n in counts.items() if c.startswith("p:")]
        watched.sort(key=lambda w: (-w["count"], w["label"].casefold()))
        # 4.4.0: then every rule that's on, in the order of the list (found nothing yet: 0), with its colour;
        # a rule of one performer can be looked for on its own
        for r in live_rules(watch):
            one = r["all"][0] if len(r["all"]) == 1 and r["all"][0]["field"] == "performer" else None
            watched.append({"key": f"r:{r['id']}", "label": labels[r["id"]], "rule": r["id"], "color": r.get("color") or "",
                            "count": counts.get(f"r:{r['id']}", 0),
                            **({"performer": names.get(_part_key(one)[1]) or one["value"]} if one else {})})
        job = next((j for j in self.db.list_scheduled_jobs() if j.get("system_key") == "radar"), None)
        return {
            "videos": videos,
            "watched": watched,
            # kept for 4.2 pages still open: the performers it found
            "people": [{"name": w["performer"], "count": w["count"]} for w in watched if w.get("performer")],
            "favourites": len(keys),
            "watching": bool(keys or live_rules(watch)),                  # 4.3.0: anything to look for
            "rules": len(watch["rules"]), "excluded": len(watch["exclude"]),
            "hidden": len(hidden.keys() & {r for r in self.derived.radar_ids()}),
            # 4.2.0: the looks running now (the daily / Look now one, and one-performer looks)
            "scanning": list(self._radar_looks.values()),
            "settings": {"enabled": cfg.enabled, "days": cfg.days, "in_library": cfg.in_library,
                         "start_quality": cfg.start_quality, "play_via": cfg.play_via},
            "last": self.db.get_app_state("radar_last"),   # 4.0.1: what the last look read and found
            "job": {"enabled": bool(job and job.get("enabled")), "last_run_at": job and job.get("last_run_at"),
                    "last_run_status": job and job.get("last_run_status"), "next_run_at": job and job.get("next_run_at"),
                    "running": any(a.get("kind") == "radar" for a in activity.running())} if job else None,
        }

    def radar_watch_page(self, user_id: str) -> dict:
        """4.3.0: the watch list editor: the list, the user's favourites, and names to pick from (the
        library's and the Radar's own)."""
        values: dict[str, dict[str, str]] = {f: {} for f in FIELDS}

        def add(field, value):
            if isinstance(value, str) and value.strip():
                values[field].setdefault(fold(value), value.strip())
        for row in self.derived.radar_rows(0):
            d = row["data"]
            for n in d.get("stars") or []:
                add("performer", n)
            for n in d.get("tags") or []:
                add("tag", n)
            add("uploader", d.get("uploader"))
            for n in d.get("creators") or []:
                add("creator", n)
        for item in list(self._items.values()):
            for n in item.performers or []:
                add("performer", n)
            for n in item.tags or []:
                add("tag", n)
            if item.site != "local":
                add("uploader", item.creator)
            for n in item.creators or []:
                add("creator", n)
        suggest = {f: sorted(v.values(), key=str.casefold)[:3000] for f, v in values.items()}
        return {"watch": self.radar_watch(user_id),
                "favourites": sorted(self.db.favorite_performers(user_id).values(), key=str.casefold),
                "suggest": suggest, "limits": {"rules": MAX_RULES, "parts": MAX_PARTS, "exclude": MAX_EXCLUDE, "name": MAX_NAME},
                "colors": list(RULE_COLORS)}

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
