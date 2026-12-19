"""Performer profiles from ThePornDB (2.7.0).

Every performer name in the library is matched once to a ThePornDB
profile, by its id (uuid), which is kept from then on -- so the right
person's data is always fetched, whatever the name looks like later:

  - a search on ThePornDB; a single exact hit on the name or one of the
    aliases links automatically; several possible people, or only near
    misses, wait in the review list (Maintenance -> Performers) for a pick;
  - when a profile is linked, other names in the library that ThePornDB
    lists as their aliases point to the same profile ("Luna P" -> Luna
    Prism). With Server Settings -> Performers -> merge aliases on, the app
    then shows them as one name everywhere (see spellings.py); a wrong
    merge is split on the profile page, and that name is never merged into
    it again;
  - the profile (bio, details, aliases, similar performers) and photos are
    fetched once and refreshed every `refresh_days`.

Matching new names and refreshing old profiles is the Scheduler system job
"performer_sync" (run_performer_sync; daily by default, editable there);
Maintenance -> Performers -> "Match now" runs that job.

Names are keyed by spellings.fold() (case and spacing don't matter).
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import shutil
import time
import uuid
from datetime import date
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Optional

from loguru import logger

from .idle import Reloaded
from ..i18n import L
from ..resources import JOB, resources
from .. import tpdb
from .. import stashbox
from .. import activity
from .core import JobBlockedError
from ..spellings import fold, spellings

JOB_KEY = "performer_sync"  # Scheduler system job (system_worker.SYSTEM_JOBS)
MAX_CANDIDATES = 6
REFRESH_MIN = 25          # 3.17.6: profiles read again per run at least (see refresh_quota)
REFRESH_STAMP = "perf_refresh_runs"   # app_state: {site: last refresh run}


def refresh_quota(total: int, refresh_days: int, days_since: float) -> int:
    """3.17.6: how many of `total` linked profiles one run reads again -- the oldest first. Twice the
    steady pace (every profile once per refresh_days) for the days since the last run, so profiles
    matched on the same day (a first pass) are spread over the following runs instead of all being
    read again on one day every refresh_days."""
    return max(REFRESH_MIN, -(-total * 2 * max(1.0, days_since) // refresh_days))
MAX_PHOTOS = 10  # from the sites per performer (2.18.0: was 8; 3.14.0: ThePornDB + FansDB + StashDB together), plus your own



# ---- free-text facts from ThePornDB -> filterable values (Performers page, 2.18.0)
_NONE_WORDS = {"", "none", "no", "n/a", "na", "unknown", "-", "0", "false"}


def _clean(value) -> Optional[str]:
    text = str(value or "").strip()
    return None if text.lower() in _NONE_WORDS else text[:1].upper() + text[1:]


def _yes_no(value) -> Optional[bool]:
    """True / False / None (not known): booleans, "Yes"/"No", or a description ("Left arm") = yes."""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in ("yes", "true", "1", "y"):
        return True
    return False if text in _NONE_WORDS else True


def _to_cm(value) -> Optional[int]:
    text = str(value or "").lower().replace(" ", "")
    if not text:
        return None
    m = re.match(r"^(\d)'(\d{1,2})?", text)  # 5'4" / 5'
    if m:
        return round(int(m.group(1)) * 30.48 + int(m.group(2) or 0) * 2.54)
    m = re.match(r"^(\d+(?:\.\d+)?)(cm|m)?", text)
    if not m:
        return None
    n = float(m.group(1))
    n = n * 100 if (m.group(2) == "m" or n < 3) else n
    return round(n) if 100 <= n <= 230 else None


def _to_kg(value) -> Optional[int]:
    text = str(value or "").lower().replace(" ", "")
    m = re.match(r"^(\d+(?:\.\d+)?)(kg|lbs?|pounds?)?", text)
    if not m:
        return None
    n = float(m.group(1)) * (0.4536 if m.group(2) and m.group(2).startswith(("lb", "pound")) else 1)
    return round(n) if 30 <= n <= 200 else None


# 3.9.0: what can be typed in for a performer not on ThePornDB -- the same names ThePornDB uses,
# so the profile page, the Performers page filters and the library filters treat both alike.
LOCAL_TEXT = ("birthplace", "nationality", "ethnicity", "hair_colour", "eye_colour", "measurements", "cupsize",
              "tattoos", "piercings", "disambiguation")
MAX_LINKS = 20


def clean_local_details(raw: dict) -> dict:
    """The details form, checked (PerformerError for anything that can't be kept)."""
    if not isinstance(raw, dict):
        raise PerformerError(L("Details must be a form"))
    out: dict = {}
    for k in LOCAL_TEXT:
        v = str(raw.get(k) or "").strip()
        if len(v) > 100:
            raise PerformerError(L("{field} is too long (100 characters at most)", field=k))
        if v:
            out[k] = v
    for k, lo, hi, unit in (("height", 100, 230, "cm"), ("weight", 30, 200, "kg")):
        v = raw.get(k)
        if v not in (None, ""):
            try:
                n = int(float(v))
            except (TypeError, ValueError):
                raise PerformerError(L("{field} is a number", field=k)) from None
            if not lo <= n <= hi:
                raise PerformerError(L("{field} is {lo} to {hi} {unit}", field=k, lo=lo, hi=hi, unit=unit))
            out[k] = f"{n} {unit}"
    for k in ("birthday", "deathday"):
        v = str(raw.get(k) or "").strip()
        if v:
            try:
                date.fromisoformat(v)
            except ValueError:
                raise PerformerError(L("{field} is a date like 1995-04-23", field=k)) from None
            out[k] = v
    for k in ("career_start_year", "career_end_year"):
        v = raw.get(k)
        if v not in (None, ""):
            try:
                n = int(v)
            except (TypeError, ValueError):
                raise PerformerError(L("{field} is a year", field=k)) from None
            if not 1950 <= n <= 2100:
                raise PerformerError(L("{field} is a year", field=k))
            out[k] = n
    if raw.get("fake_boobs") not in (None, ""):
        out["fake_boobs"] = bool(_yes_no(raw.get("fake_boobs")))
    aliases = [str(a).strip()[:80] for a in (raw.get("aliases") or []) if str(a).strip()]
    if aliases:
        out["aliases"] = list(dict.fromkeys(aliases))[:20]
    bio = str(raw.get("bio") or "").strip()
    if len(bio) > 5000:
        raise PerformerError(L("The bio is too long (5,000 characters at most)"))
    if bio:
        out["bio"] = bio
    links = []
    for link in raw.get("links") or []:
        if not isinstance(link, dict):
            continue
        url, label = str(link.get("url") or "").strip(), str(link.get("label") or "").strip()[:40]
        if not url:
            continue
        if not re.match(r"^https?://[^\s/$.?#][^\s]*$", url, re.I) or len(url) > 500:
            raise PerformerError(L("“{url}” isn't a web address (https://…)", url=url[:80]))
        links.append({"label": label or re.sub(r"^https?://(www\.)?", "", url, flags=re.I).split("/")[0], "url": url})
    if len(links) > MAX_LINKS:
        raise PerformerError(L("At most {n} links", n=MAX_LINKS))
    if links:
        out["links"] = links
    return out


def _editable(details: dict) -> dict:
    """Saved details back in the form's shape ("170 cm" -> 170), so they can be checked again."""
    out = dict(details)
    for k in ("height", "weight"):
        if isinstance(out.get(k), str):
            m = re.match(r"\s*(\d+)", out[k])
            out[k] = int(m.group(1)) if m else None
    return out


SITE_ADDED = ("FansDB", "StashDB", "Babepedia")   # created_by of photos a FansDB / StashDB link added to a name without a profile


# 3.17.11: the parts of a ThePornDB profile ("data", its whole answer, kept as it is in the database)
# the app uses; only these are kept in memory, for thousands of profiles the rest was ~10-30 KB each
PROFILE_KEYS = ("id", "name", "slug", "disambiguation", "bio", "rating", "aliases", "extras", "links",
                "image", "thumbnail", "face", "posters")


def kept_profile_data(data) -> dict:
    """What of a ThePornDB profile is kept in memory (PROFILE_KEYS; posters: their url and order)."""
    if not isinstance(data, dict):
        return {}
    out = {k: data[k] for k in PROFILE_KEYS if k in data}
    if isinstance(out.get("posters"), list):
        out["posters"] = [{"url": x.get("url"), "order": x.get("order")} for x in out["posters"] if isinstance(x, dict)]
    return out


def _safe_photo_name(name) -> bool:
    """A photo name a FansDB / StashDB link saved (3.12.0): never a path, never anything else."""
    return isinstance(name, str) and (
        re.fullmatch(r"sb-(fansdb|stashdb|pmvstash)-[0-9A-Za-z-]{1,64}-(\d{1,2}|[0-9a-f]{10})\.webp", name) is not None
        or re.fullmatch(r"bp-[0-9a-f]{10}-[0-9a-f]{10}\.webp", name) is not None)   # 3.15.0: Babepedia's


def _hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


# 3.14.0 (was a side-by-side comparison in 3.12.0): the details ThePornDB, FansDB and StashDB vote on --
# the value most of them give wins; a tie goes to ThePornDB, then FansDB. "Other" / "Unknown"
# don't count as an answer. Gender and nationality aren't voted on (the badge colour; a country code
# next to a country name): ThePornDB's, else the first site that gives one.
VOTED = ("birthday", "deathday", "ethnicity", "hair_colour", "eye_colour", "height", "measurements", "cupsize",
         "fake_boobs", "tattoos", "piercings", "career_start_year", "career_end_year")
NON_ANSWERS = {"other", "unknown", "n/a", "na", "not specified", "none given", "-", "?"}


def _vote_key(field: str, value):
    """What a value counts as in the vote (None: no answer)."""
    if field == "cupsize":
        return _cup(value, None)
    key = _compare_value(field, value)
    if isinstance(key, str) and key in NON_ANSWERS and field in ("ethnicity", "hair_colour", "eye_colour"):
        return None
    return key


def pick_value(field: str, given: list):
    """`given`: the sites' values, ThePornDB first. -> the one to show: the answer most sites give
    (heights within 2 cm count as the same), written the way most of those sites write it."""
    from collections import Counter
    votes = [(i, v, _vote_key(field, v)) for i, v in enumerate(given) if v not in (None, "", [])]
    answers = [x for x in votes if x[2] is not None]
    if not answers:
        return votes[0][1] if votes else None       # "Other" when that's all there is
    groups: list[list] = []
    for x in answers:
        for g in groups:
            k = g[0][2]
            if (abs(k - x[2]) <= 2) if field == "height" else (k == x[2]):
                g.append(x)
                break
        else:
            groups.append([x])
    best = max(groups, key=lambda g: (len(g), -g[0][0]))
    written = Counter(str(_shown_value(field, v)) for _i, v, _k in best)
    top = max(written.values())
    return next(v for _i, v, _k in best if written[str(_shown_value(field, v))] == top)


def _compare_value(field: str, value):
    """A value as it's compared in the vote (None: not given). Free text without case / spacing;
    tattoos and piercings by whether there are any (the sites word them differently)."""
    if value is None or value == "" or value == []:
        return None
    if field == "height":
        return _to_cm(value)
    if field in ("birthday", "deathday"):
        return str(value)[:10]
    if field in ("career_start_year", "career_end_year"):
        m = re.match(r"^\d{4}", str(value))
        return int(m.group(0)) if m else None
    if field in ("fake_boobs", "tattoos", "piercings"):
        return _yes_no(value)
    if field in ("measurements", "cupsize"):
        return re.sub(r"\s+", "", str(value)).upper() or None
    return " ".join(str(value).replace("-", " ").split()).casefold() or None


def _shown_value(field: str, value):
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return L("Yes") if value else L("No")
    if field == "height" and isinstance(value, int):
        return f"{value} cm"
    return str(value)


def _cup(cupsize, measurements) -> Optional[str]:
    for text in (cupsize, measurements):
        m = re.match(r"^\s*\d*\s*([A-Ka-k]{1,4})\b", str(text or ""))
        if m:
            return m.group(1).upper()
    return None

class PerformerError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


class PerformersMixin:
    # 3.17.13: read from the database the first time they're used, and again after leaving memory
    # while the app was idle (library_mixins/idle.py)
    _perf_loaded = False
    _perf_by_id = Reloaded("_wake_performers")
    _perf_custom = Reloaded("_wake_performers")  # owner id -> photos added by hand (2.16.0)
    _perf_local = Reloaded("_wake_performers")   # name key -> performer_local row (2.17.0)
    _perf_sb = Reloaded("_wake_performers")      # (name key, fansdb | stashdb) -> performer_stashbox row (3.9.0)
    _perf_sb_photos = Reloaded("_wake_performers")  # profile id -> FansDB / StashDB photos shown after ThePornDB's (3.12.0)
    _perf_picks = Reloaded("_wake_performers")   # owner id -> the photos you chose from the sites (3.15.0, photo_picks.py)
    _perf_bp = Reloaded("_wake_performers")      # name key -> performer_babepedia row (3.15.0, babepedia_links.py)
    _perf_bp_photos = Reloaded("_wake_performers")  # profile id -> Babepedia photos shown after the other sites' (3.15.0)
    _bp_by_pid = Reloaded("_wake_performers")    # (babepedia_links.py)
    _perf_by_tpdb = Reloaded("_wake_performers")
    _perf_names = Reloaded("_wake_performers")
    _perf_busy: Optional[str] = None
    _perf_running = False
    _perf_step: dict = {}
    _perf_last_error: Optional[str] = None

    # ---------------------------------------------------------------- state
    def _perf_load(self, force: bool = False) -> None:
        if self._perf_loaded and not force:
            return
        self._perf_apply(self._perf_read())

    async def _perf_reload(self) -> None:
        """3.17.8: _perf_load(force=True) for async code: the tables are read and decoded in a worker
        thread (with thousands of profiles that took ~0.2 s+, and checked photo files on disk), then
        swapped in here on the app's loop all at once -- so nothing ever sees half old, half new.
        Anything written to the database after the read is picked up by the next reload (every
        writer saves to the database first)."""
        self._perf_apply(await asyncio.to_thread(self._perf_read))

    def _perf_read(self) -> dict:
        """Everything _perf_apply keeps, read from the database -- reads only (3.17.8: may run in a thread)."""
        by_id = {}
        # 3.17.11: a profile's ThePornDB answer is read and decoded only when it changed since the last
        # read (fetched again); otherwise the kept part is reused -- reading thousands of them on every
        # reload kept hundreds of MB of the app's memory from going back to the system
        prev = self._perf_by_id if self._perf_loaded else {}
        rows = self.db.performer_rows_without_data()
        same = {r["id"]: prev[r["id"]] for r in rows if r["id"] in prev
                and (prev[r["id"]].get("fetched_at"), prev[r["id"]].get("data_len")) == (r.get("fetched_at"), r.get("data_len"))}
        texts = self.db.performer_data([r["id"] for r in rows if r["id"] not in same])
        for row in rows:
            old = same.get(row["id"])
            if old is not None:
                row["data"], row["similar"] = old["data"], old["similar"]
            else:
                row["data"] = kept_profile_data(json.loads(texts.get(row["id"]) or "{}"))   # only what's used
                row["similar"] = json.loads(row["similar"] or "[]")
            row["photos"] = json.loads(row.get("photos") or "[]")
            try:
                row["photo_info"] = json.loads(row.get("photo_info") or "{}")   # 3.14.0 (performer_photos.py)
            except ValueError:
                row["photo_info"] = {}
            by_id[row["id"]] = row
        names = {}
        for row in self.db.performer_name_rows():
            row["candidates"] = json.loads(row["candidates"] or "[]")
            row["blocked"] = json.loads(row["blocked"] or "[]")
            names[row["name_key"]] = row
        custom: dict[str, list[dict]] = {}
        for c in self.db.custom_photo_rows():
            custom.setdefault(c["performer_id"], []).append(c)
        local = {r["name_key"]: r for r in self.db.performer_local_rows()}
        sb: dict = {}
        for r in self.db.performer_stashbox_rows():
            try:
                r["data"] = json.loads(r["data"] or "{}")
            except ValueError:
                r["data"] = {}
            sb[(r["name_key"], r["box"])] = r
        # 3.12.0: photos of FansDB / StashDB for names linked to a ThePornDB profile (file names in
        # the performer-photos folder, kept in the link's row), FansDB first
        folder = self.performer_photos_dir()
        sb_photos: dict[str, list[str]] = {}
        rank = {s: i for i, s in enumerate(self.site_order())}   # 3.17.0: in the set order (was FansDB first)
        for (key, box), r in sorted(sb.items(), key=lambda kv: (rank.get(kv[0][1], 9), kv[0][0])):
            nrow = names.get(key)
            pid = nrow.get("performer_id") if nrow and nrow.get("status") == "linked" else None
            if pid not in by_id:
                continue
            for n in (r["data"] or {}).get("photos") or []:
                f = folder / n
                if _safe_photo_name(n) and str(f) not in sb_photos.get(pid, []) and f.is_file():
                    sb_photos.setdefault(pid, []).append(str(f))
        return {"by_id": by_id, "names": names, "custom": custom, "local": local, "sb": sb, "sb_photos": sb_photos,
                "picks": self._load_picks(),                    # 3.15.0 (photo_picks.py)
                "bp": self._read_babepedia(names, by_id)}       # 3.15.0 (babepedia_links.py)

    def _perf_apply(self, snap: dict) -> None:
        self._perf_custom = snap["custom"]
        self._perf_local = snap["local"]
        self._perf_sb = snap["sb"]
        self._perf_sb_photos = snap["sb_photos"]
        self._perf_picks = snap["picks"]
        self._perf_bp, self._perf_bp_photos, self._bp_by_pid = snap["bp"]
        self._perf_by_id = snap["by_id"]
        self._perf_by_tpdb = {r["tpdb_id"]: r for r in snap["by_id"].values() if r.get("tpdb_id")}
        self._perf_names = snap["names"]
        self._perf_loaded = True
        self._links_cache = None   # 3.14.0 (performer_photos._profile_links)
        spellings.set_resolver("performers", self._performer_display_name)
        spellings.invalidate()

    def invalidate_performer_names(self) -> None:
        """Settings changed (e.g. merge aliases): shown names must be worked out again."""
        spellings.invalidate()
        self.db._note_change(["performers"])

    def _performer_display_name(self, value: str) -> Optional[str]:
        """spellings.py hook: with merge_aliases on, a linked name shows as the main name."""
        if not self.settings.performers.merge_aliases:
            return None
        row = self._perf_names.get(fold(value))
        if row and row.get("status") == "linked" and row.get("performer_id"):
            p = self._perf_by_id.get(row["performer_id"])
            return p["name"] if p else None
        return None

    def _save_name(self, key: str, name: str, **fields) -> dict:
        row = {**self._perf_names.get(key, {"name_key": key, "name": name, "candidates": [], "blocked": []}), **fields}
        row["name"] = row.get("name") or name
        self.db.upsert_performer_name({
            "name_key": key, "name": row["name"], "performer_id": row.get("performer_id"), "status": row["status"],
            "source": row.get("source"), "candidates": json.dumps(row.get("candidates") or []),
            "blocked": json.dumps(row.get("blocked") or []), "checked_at": row.get("checked_at") or time.time(),
        })
        self._perf_names[key] = row
        self._links_cache = None   # 3.14.0 (performer_photos._profile_links)
        spellings.invalidate()
        if row["status"] == "linked" and row.get("performer_id"):
            # Photos added while the name wasn't on ThePornDB go with the profile now (2.17.0).
            local_id = self._local_id(key)
            self._move_picks(local_id, row["performer_id"])   # 3.15.0: the photos chosen for it too (photo_picks.py)
            if self._perf_custom.get(local_id) and self.db.move_custom_photos(local_id, row["performer_id"]):
                moved = self._perf_custom.pop(local_id)
                target = self._perf_custom.setdefault(row["performer_id"], [])
                if any(c["main"] for c in target):
                    for c in moved:
                        c["main"] = 0
                for c in moved:
                    c["performer_id"] = row["performer_id"]
                target.extend(moved)
        return row

    def _library_performer_names(self) -> dict[str, tuple[str, int]]:
        """folded name -> (a spelling seen, number of videos) for finished videos."""
        out: dict[str, list] = {}
        for item in self._items.values():
            if item.status != "done":
                continue
            for name in item.performers or []:
                key = fold(name)
                if key:
                    spot = out.setdefault(key, [name, 0])
                    spot[1] += 1
        return {k: (v[0], v[1]) for k, v in out.items()}

    # ---------------------------------------------------------------- job
    def performer_job(self) -> Optional[dict]:
        """The Scheduler system job that matches and refreshes performers."""
        return next((j for j in self.db.list_scheduled_jobs() if j.get("system_key") == JOB_KEY), None)

    async def run_performer_sync(self) -> dict:
        """Scheduler job: look up new performer names on ThePornDB, FansDB and StashDB (3.17.0: every
        site with a key, site_matching.py), refresh profiles older than refresh_days, fetch missing photos."""
        if not any(self.site_configured(s) for s in ("tpdb", "fansdb", "stashdb", "pmvstash")):
            raise PerformerError(L('No ThePornDB, FansDB or StashDB API key -- add one in Server Settings -> Credentials'))
        if self._perf_running:
            raise JobBlockedError(L('Performer matching is already running'))
        self._perf_running = True
        self._perf_last_error = None
        self._perf_step = {"stage": L('Starting')}
        try:
            async with activity.track(JOB_KEY, L('Matching performers'), progress=lambda: dict(self._perf_step),
                                      stop=True) as act:
                self._perf_load()
                tp = tpdb.configured()
                result = {"matched": await self.match_new_performers() if tp else 0,
                          "refreshed": await self.refresh_stale_performers() if tp else 0,
                          "linked": await self.auto_link_all(),               # 3.15.0: the sites list each other (site_links.py)
                          # 3.17.0: FansDB / StashDB by name too, and their links read again like ThePornDB's
                          "matched_elsewhere": sum((await self.match_sites_by_name()).values()),
                          "refreshed_elsewhere": await self.refresh_stale_site_links(),
                          "babepedia": await self.babepedia_all(),            # 3.15.0: pages due (babepedia_links.py)
                          "photos": await self.fill_all_performer_photos(),   # 3.14.0: all three sites (performer_photos.py)
                          "faces": await self.learn_faces_from_sites()}       # 3.15.0 (face_refs.py)
                act.summary = act.summary or activity.summarize(result)
                return result
        except tpdb.TPDBError as exc:
            self._perf_last_error = str(exc)
            raise
        finally:
            self._perf_running = False
            self._perf_busy = None

    async def match_new_performers(self, retry_none: bool = False) -> int:
        """Looks up every library name not handled yet. Returns how many were looked up."""
        self._perf_load()
        names = self._library_performer_names()
        todo = [(k, v[0]) for k, v in sorted(names.items(), key=lambda kv: -kv[1][1])
                if k not in self._perf_names or (retry_none and self._perf_names[k]["status"] == "none")]
        for n, (key, name) in enumerate(todo, 1):
            if self._shutting_down:
                break
            self._perf_busy = f"Matching performers… {n}/{len(todo)} ({name})"
            self._perf_step = {"stage": L('Looking up new names on ThePornDB'), "done": n - 1, "total": len(todo), "detail": name}
            await self._match_name(key, name)
        if todo:
            logger.info("Matched {} performer name(s) with ThePornDB", len(todo))
        return len(todo)

    def _refresh_cap(self, site: str, total: int) -> int:
        """3.17.6: refresh_quota for a site, from its last run (app_state); this run is noted."""
        runs = self.db.get_app_state(REFRESH_STAMP, {}) or {}
        last = runs.get(site) if isinstance(runs, dict) else None
        days = (time.time() - last) / 86400 if isinstance(last, (int, float)) else 1.0
        self.db.set_app_state(REFRESH_STAMP, {**(runs if isinstance(runs, dict) else {}), site: time.time()})
        return int(refresh_quota(total, self.settings.performers.refresh_days, days))

    async def refresh_stale_performers(self, force: bool = False) -> int:
        """ThePornDB profiles older than refresh_days are read again. 3.17.6: the oldest first, at
        most refresh_quota a run (force: all of them)."""
        self._perf_load()
        limit = time.time() - self.settings.performers.refresh_days * 86400
        linked = [p for p in self._perf_by_id.values() if p.get("tpdb_id")]
        stale = sorted((p for p in linked if force or (p.get("fetched_at") or 0) < limit), key=lambda p: p.get("fetched_at") or 0)
        if stale and not force:
            cap = self._refresh_cap("tpdb", len(linked))
            if len(stale) > cap:
                logger.info("ThePornDB: {} profiles due to be read again -- the {} oldest now, the rest in the next runs", len(stale), cap)
                stale = stale[:cap]
        for n, p in enumerate(stale, 1):
            if self._shutting_down:
                break
            self._perf_busy = f"Refreshing performer profiles… {n}/{len(stale)} ({p['name']})"
            self._perf_step = {"stage": L('Refreshing profiles'), "done": n - 1, "total": len(stale), "detail": p["name"]}
            try:
                await self._fetch_profile(p["tpdb_id"], p["id"])
            except tpdb.TPDBError as exc:
                logger.warning("Could not refresh performer {}: {}", p["name"], exc)
        return len(stale)

    # ---------------------------------------------------------------- matching
    async def _match_name(self, key: str, name: str) -> dict:
        row = self._perf_names.get(key, {})
        blocked = set(row.get("blocked") or [])
        results = await tpdb.search(name)
        blocked_tpdb = {self._perf_by_id[b]["tpdb_id"] for b in blocked if b in self._perf_by_id}
        results = [r for r in results if r.get("id") not in blocked_tpdb]
        exact = [r for r in results if fold(r.get("name") or "") == key or key in {fold(a) for a in tpdb.aliases(r)}]
        by_name = [r for r in exact if fold(r.get("name") or "") == key]
        pick = by_name[0] if len(by_name) == 1 else exact[0] if len(exact) == 1 else None
        if pick is not None:
            return await self._link(key, name, pick["id"], "auto")
        candidates = [tpdb.slim(r) for r in (exact or results)[:MAX_CANDIDATES]]
        status = "review" if candidates else "none"
        return self._save_name(key, name, status=status, performer_id=None, source=None, candidates=candidates,
                               checked_at=time.time())

    async def _link(self, key: str, name: str, tpdb_id: str, source: str) -> dict:
        p = self._perf_by_tpdb.get(tpdb_id)
        if p is None:
            p = await self._fetch_profile(tpdb_id)
        row = self._save_name(key, name, status="linked", performer_id=p["id"], source=source, candidates=[],
                              checked_at=time.time())
        self._link_aliases(p)
        return row

    def _link_aliases(self, p: dict) -> int:
        """Other library names that are this performer's aliases point to the profile too
        (unless one was split off from it before, or was linked by hand)."""
        names = self._library_performer_names()
        linked = 0
        for alias in [p["name"], *tpdb.aliases(p["data"])]:
            key = fold(alias)
            if key not in names:
                continue
            row = self._perf_names.get(key)
            if row and (row["status"] == "linked" or row["status"] == "skipped" or p["id"] in (row.get("blocked") or [])):
                continue
            self._save_name(key, names[key][0], status="linked", performer_id=p["id"], source="alias", candidates=[],
                            checked_at=time.time())
            linked += 1
        return linked

    async def _fetch_profile(self, tpdb_id: str, performer_id: Optional[str] = None) -> dict:
        data = await tpdb.performer(tpdb_id)
        existing = self._perf_by_id.get(performer_id) if performer_id else self._perf_by_tpdb.get(tpdb_id)
        pid = existing["id"] if existing else uuid.uuid4().hex
        sim = await tpdb.similar(tpdb_id)
        photos = self._photos_of(existing) if existing else []   # 3.14.0: checked and filled below (performer_photos.py)
        # 3.17.6: a profile read again whose photos ThePornDB lists the same way: its photos aren't
        # checked again (each kept one was read and compared with the others every time)
        same_photos = bool(existing) and self._tpdb_candidates(existing.get("data") or {}) == self._tpdb_candidates(data)
        row = {"id": pid, "tpdb_id": tpdb_id, "name": data.get("name") or (existing or {}).get("name") or "?",
               "data": json.dumps(data, ensure_ascii=False), "similar": json.dumps(sim),
               "photo_path": photos[0] if photos else None, "photos": json.dumps(photos),
               "fetched_at": time.time(), "created_at": (existing or {}).get("created_at") or time.time()}
        self.db.upsert_performer(row)
        row = {**row, "data": kept_profile_data(data), "similar": sim, "photos": photos, "photo_info": (existing or {}).get("photo_info") or {}}
        self._perf_by_id[pid] = row
        self._perf_by_tpdb[tpdb_id] = row
        spellings.invalidate()
        if not (same_photos and not self._profile_needs_photos(row)):
            await self.fill_profile_photos(pid)
        return self._perf_by_id.get(pid) or row

    # ---------------------------------------------------------------- admin actions
    async def link_performer(self, name: str, tpdb_id: str) -> dict:
        """The admin picked this ThePornDB profile for `name`."""
        self._perf_load()
        key = fold(name)
        row = self._perf_names.get(key, {})
        blocked = [b for b in (row.get("blocked") or []) if self._perf_by_id.get(b, {}).get("tpdb_id") != tpdb_id]
        if blocked != (row.get("blocked") or []):
            self._save_name(key, name, status=row.get("status", "review"), blocked=blocked)
        result = await self._link(key, name, tpdb_id, "manual")
        logger.info("Performer '{}' linked to ThePornDB {} by hand", name, tpdb_id)
        return result

    def skip_performer(self, name: str) -> dict:
        """Leave this name alone (no ThePornDB profile)."""
        self._perf_load()
        return self._save_name(fold(name), name, status="skipped", performer_id=None, source="manual", candidates=[])

    async def split_performer_name(self, name: str) -> dict:
        """Undo a wrong merge: this name stops pointing to its current performer,
        is never merged into that profile again, and is looked up on its own."""
        self._perf_load()
        key = fold(name)
        row = self._perf_names.get(key)
        if not row or not row.get("performer_id"):
            raise PerformerError(L("That name isn't linked to anyone"))
        blocked = sorted({*(row.get("blocked") or []), row["performer_id"]})
        self._save_name(key, row["name"], status="review", performer_id=None, source=None, candidates=[], blocked=blocked)
        logger.info("Performer name '{}' split off", row["name"])
        if tpdb.configured():
            try:
                return await self._match_name(key, row["name"])
            except tpdb.TPDBError as exc:
                self._perf_last_error = str(exc)
        return self._perf_names[key]

    async def search_tpdb(self, q: str) -> list[dict]:
        return [tpdb.slim(r) for r in await tpdb.search(q, limit=15)]

    async def refresh_performer(self, performer_id: str) -> dict:
        self._perf_load()
        p = self._perf_by_id.get(performer_id)
        if not p or not p.get("tpdb_id"):
            raise PerformerError(L('Unknown performer'), 404)
        await self._fetch_profile(p["tpdb_id"], performer_id)
        self._link_aliases(self._perf_by_id[performer_id])
        return {"ok": True}

    # ---------------------------------------------------------------- reading
    def _age(self, birthday: Optional[str], deathday: Optional[str]) -> Optional[int]:
        try:
            b = date.fromisoformat((birthday or "")[:10])
        except ValueError:
            return None
        end = date.today()
        if deathday:
            try:
                end = date.fromisoformat(deathday[:10])
            except ValueError:
                pass
        return end.year - b.year - ((end.month, end.day) < (b.month, b.day))

    def _key_for_shown_name(self, key: str, lib: dict) -> Optional[str]:
        """A name shown in the app that isn't in the library: a profile's own name (with merge
        aliases on, "Vana Rose" in the videos shows as ThePornDB's "Vanna Rose"; similar performers
        are listed by it too). The library name linked to that profile, the one most videos use."""
        best = None
        for k, r in self._perf_names.items():
            if r.get("status") != "linked" or k not in lib:
                continue
            p = self._perf_by_id.get(r.get("performer_id"))
            if p and fold(p["name"]) == key and (best is None or lib[k][1] > lib[best][1]):
                best = k
        return best

    def performer_profile(self, name: str) -> dict:
        """Everything the profile page shows for a performer name."""
        self._perf_load()
        key = fold(name)
        lib = self._library_performer_names()
        if key not in lib and key not in self._perf_names:
            key = self._key_for_shown_name(key, lib) or key
        row = self._perf_names.get(key)
        p = self._perf_by_id.get(row["performer_id"]) if row and row.get("performer_id") else None
        out: dict = {"name": name, "status": row["status"] if row else ("unchecked" if key in lib else "unknown"),
                     "configured": tpdb.configured(), "merge_aliases": self.settings.performers.merge_aliases,
                     "candidates": (row or {}).get("candidates") or [], "performer": None, "names": [], "similar": []}
        if not p:
            out["names"] = [{"name": lib[key][0] if key in lib else name, "videos": lib.get(key, (name, 0))[1],
                             "source": None, "main": True}]
            if key in lib:  # their own photos and placeholder (2.17.0)
                out["local"] = self._local_info(key, lib[key][0])
            out["stashbox"] = self._stashbox_links([key])
            out["stashbox_sites"] = stashbox.boxes()
            out["sites"] = self.site_states(key)       # 3.17.0: the three sites the same way (site_matching.py)
            out["babepedia"] = self._bp_info([key])   # 3.15.0
            out["babepedia_found"] = None if out["babepedia"] else self._bp_suggestion([key])   # 3.15.1
            return out
        d = p["data"]
        extras = d.get("extras") or {}
        out["name"] = p["name"]
        out["performer"] = {
            "id": p["id"], "tpdb_id": p["tpdb_id"], "name": p["name"], "disambiguation": d.get("disambiguation"),
            "gender": self._gender_of(p),
            "bio": d.get("bio"), "aliases": tpdb.aliases(d), "rating": d.get("rating"),
            "photo": f"/api/performers/{p['id']}/photo?v={self._photo_version(p)}" if self._all_photos(p) else None,
            "photos": [f"/api/performers/{p['id']}/photo?n={n}&v={self._photo_version(p)}" for n in range(len(self._all_photos(p)))],
            "photo_sources": self._photo_sources(p),   # 3.14.0: tpdb | fansdb | stashdb | own, for the badges
            "photos_chosen": p["id"] in self._perf_picks,   # 3.15.0: chosen by you, not by the app (photo_picks.py)
            "custom_photos": [{"id": c["id"], "main": bool(c["main"]), "by": c.get("created_by"),
                               "url": f"/api/performers/{p['id']}/custom-photo/{c['id']}"}
                              for c in self._perf_custom.get(p["id"], [])],
            "url": tpdb.SITE_URL + (d.get("slug") or p["tpdb_id"]), "fetched_at": p.get("fetched_at"),
            "age": self._age(extras.get("birthday"), extras.get("deathday")),
            # 3.14.0: what ThePornDB, FansDB and StashDB agree on (_profile_extras)
            "extras": {k: v for k, v in self._profile_extras(p).items() if k in (
                "gender", "birthday", "deathday", "birthplace", "nationality", "ethnicity", "astrology", "height", "weight",
                "measurements", "cupsize", "fake_boobs", "hair_colour", "eye_colour", "tattoos", "piercings",
                "career_start_year", "career_end_year")},
            "links": {k: v for k, v in (extras.get("links") or {}).items() if v} if isinstance(extras.get("links"), dict) else {},
        }
        names = [r for r in self._perf_names.values() if r.get("performer_id") == p["id"] and r["status"] == "linked"]
        out["names"] = sorted(
            [{"name": lib[r["name_key"]][0] if r["name_key"] in lib else r["name"],
              "videos": lib.get(r["name_key"], ("", 0))[1], "source": r.get("source"),
              "main": r["name_key"] == fold(p["name"])} for r in names],
            key=lambda n: (not n["main"], -n["videos"]))
        # 3.9.0: FansDB / StashDB linked by hand -- their page, their links, and what ThePornDB leaves empty
        keys = [r["name_key"] for r in names] or [key]
        out["stashbox"] = self._stashbox_links(keys)
        out["stashbox_sites"] = stashbox.boxes()
        out["sites"] = self.site_states(key)       # 3.17.0 (site_matching.py)
        out["babepedia"] = self._bp_info(keys)   # 3.15.0 (babepedia_links.py)
        out["babepedia_found"] = None if out["babepedia"] else self._bp_suggestion(keys)   # 3.15.1
        known = set(out["performer"]["links"].values())
        more = []
        for r in self._perf_sb.values():
            if r["name_key"] not in keys:
                continue
            sbd = (r["data"] or {}).get("details") or {}
            for link in sbd.get("links") or []:
                if link["url"] not in known:
                    known.add(link["url"])
                    more.append(link)
        out["performer"]["more_links"] = more[:MAX_LINKS]
        for s in p.get("similar") or []:
            other = self._perf_by_tpdb.get(s.get("tpdb_id"))
            if other and other["id"] != p["id"]:
                in_lib = any(r.get("performer_id") == other["id"] for r in self._perf_names.values())
                if in_lib:
                    out["similar"].append({"name": other["name"], "gender": self._gender_of(other),
                                           "photo": f"/api/performers/{other['id']}/photo?v={self._photo_version(other)}"
                                           if self._all_photos(other) else None})
        return out

    def _profile_extras(self, p: dict) -> dict:
        """3.14.0: a profile's details -- ThePornDB's, with FansDB's and StashDB's (their links to
        any of its names) voting on each one (pick_value); what only they give fills the gaps."""
        tp = dict((p.get("data") or {}).get("extras") or {})
        links = self._profile_links(p["id"])
        if not links:
            return tp
        by_site = {"tpdb": tp}
        for kb in links:
            d = dict(((self._perf_sb.get(kb) or {}).get("data") or {}).get("details") or {})
            if isinstance(d.get("height"), int):
                d["height"] = f"{d['height']} cm"
            by_site[kb[1]] = d
        ordered = [by_site[s] for s in self.site_order() if s in by_site]   # 3.17.0: the set order breaks ties
        extras = dict(tp)
        for k in VOTED:
            extras[k] = pick_value(k, [d.get(k) for d in ordered])
        for k in {k for d in ordered for k in d} - set(VOTED) - {"links", "aliases", "disambiguation"}:
            v = next((d.get(k) for d in ordered if d.get(k) not in (None, "", [])), None)   # the first site in the order that has it
            if v is not None:
                extras[k] = v
        return extras

    # ---------------------------------------------------------------- photos as WebP (2.15.0)
    def _photos_of(self, p: dict) -> list[str]:
        """The ThePornDB photos (saved in data/performers; before 3.2.0 cache/performers)."""
        return list(p.get("photos") or ([p["photo_path"]] if p.get("photo_path") else []))

    def _site_photos(self, p: dict) -> list[str]:
        """3.12.0: the ThePornDB photos, then those of FansDB / StashDB while there's room (MAX_PHOTOS).
        3.15.0: the photos you chose instead, when you did (photo_picks.py)."""
        if p["id"] in self._perf_picks:
            return self._picked_paths(p["id"])
        own = [f for _s, f in self._site_segments(p)]
        return own + self._perf_bp_photos.get(p["id"], [])[:max(0, MAX_PHOTOS - len(own))]   # 3.15.0: Babepedia's last

    def _site_segments(self, p: dict) -> list[tuple[str, str]]:
        """(site, photo) of ThePornDB / FansDB / StashDB, in the set site order (3.17.0; was always
        ThePornDB first), MAX_PHOTOS at most."""
        segs: dict = {"tpdb": [("tpdb", f) for f in self._photos_of(p)]}
        for f in self._perf_sb_photos.get(p["id"], []):
            name = Path(f).name
            box = next((b for b in ("fansdb", "pmvstash") if name.startswith(f"sb-{b}-")), "stashdb")   # 3.17.7: + PMVStash
            segs.setdefault(box, []).append((box, f))
        out: list = []
        for site in self.site_order():
            out += segs.get(site, [])
        return out[:MAX_PHOTOS]

    def _all_photos(self, p: dict) -> list[str]:
        """What the profile shows, in order (2.16.0): a photo added by hand marked
        "show first", the site photos (_site_photos), then the other photos added by hand."""
        custom = self._perf_custom.get(p["id"], [])
        return ([c["path"] for c in custom if c["main"]] + self._site_photos(p)
                + [c["path"] for c in custom if not c["main"]])

    def _photo_version(self, p: dict) -> int:
        """Changes whenever the list changes, so browsers don't show a cached photo for a moved index."""
        custom = self._perf_custom.get(p["id"], [])
        mark = (sum(hash((c["id"], c["main"])) for c in custom) + sum(hash(f) for f in self._perf_sb_photos.get(p["id"], []))
                + sum(hash(f) for f in self._photos_of(p)) + hash(tuple(self._picked_paths(p["id"])))
                + hash(tuple(self._perf_bp_photos.get(p["id"], [])))) & 0xFFFF   # 3.14.0: the ThePornDB photos change without a refresh
        return int(p.get("fetched_at") or 0) * 100000 + len(custom) * 65536 + mark

    def performer_photo_files(self) -> list[str]:
        """Every saved site photo of a performer (Maintenance -> Untracked files keeps them):
        ThePornDB's, and (3.12.0) those of FansDB / StashDB links -- shown or not."""
        self._perf_load()
        folder = self.performer_photos_dir()
        sb = [str(folder / n) for r in [*self._perf_sb.values(), *self._perf_bp.values()]   # 3.15.0: Babepedia's too
              for n in (r["data"] or {}).get("photos") or [] if _safe_photo_name(n)]
        picks = [str(f) for f in self._pick_files()]   # 3.15.0: in the own-photos folder (photo_picks.py)
        return [f for p in self._perf_by_id.values() for f in self._photos_of(p)] + sb + picks

    def performer_photos_to_convert(self) -> int:
        self._perf_load()
        return sum(1 for f in self.performer_photo_files() if not f.lower().endswith(".webp"))

    async def convert_performer_photos(self) -> dict:
        """Maintenance -> Performers -> Convert photos to WebP: every saved photo
        not in WebP yet (see backend/images.py). Several at once (half the
        cores), shown on Tasks, can be stopped; the database is updated per
        performer, so stopping halfway loses nothing."""
        import concurrent.futures
        from .. import images
        self._perf_load()
        todo = [p for p in self._perf_by_id.values() if any(not f.lower().endswith(".webp") for f in self._photos_of(p))]
        total = sum(1 for p in todo for f in self._photos_of(p) if not f.lower().endswith(".webp"))
        st = {"done": 0, "failed": 0, "before": 0, "after": 0}
        def mb(n: int) -> str:
            n = n / 1024 / 1024
            return f"{n / 1024:,.2f} GB" if n >= 1024 else f"{n:,.1f} MB" if n < 10 else f"{n:,.0f} MB"
        workers = resources.cpu_cores()   # 3.12.0: the background CPU share (Server Settings -> Background work)
        loop = asyncio.get_running_loop()

        def convert(path: str):
            try:
                return images.convert_file(path)
            except (OSError, ValueError) as exc:
                return exc

        async with activity.track("performer_photos", L('Converting performer photos to WebP'), stop=True,
                                  progress=lambda: {"stage": L('Converting'), "done": st["done"], "total": total,
                                                    "detail": f"{mb(st['before'])} → {mb(st['after'])}"}) as act:
            with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
                async def one(p: dict) -> None:
                    old = self._photos_of(p)
                    jobs = [loop.run_in_executor(pool, convert, f) if not f.lower().endswith(".webp") and os.path.isfile(f) else None
                            for f in old]
                    new = []
                    for f, job in zip(old, jobs):
                        if job is None:
                            if not f.lower().endswith(".webp"):
                                st["failed"] += 1  # file missing
                                st["done"] += 1
                            new.append(f)
                            continue
                        result = await job
                        st["done"] += 1
                        if isinstance(result, Exception):
                            st["failed"] += 1
                            logger.warning("Couldn't convert {} to WebP: {}", f, result)
                            new.append(f)
                        else:
                            path, before, after = result
                            st["before"] += before
                            st["after"] += after
                            new.append(path)
                    if new != old:
                        self.db.set_performer_photos(p["id"], new)
                        p["photos"], p["photo_path"] = new, new[0] if new else None

                for i in range(0, len(todo), workers):
                    # A few performers at once. Shielded: Stop waits for the ones being
                    # converted, so the database never points to a replaced original.
                    async with resources.use({"cpu"}, L('Converting performer photos to WebP'), JOB):   # 3.12.0: takes turns
                        batch = asyncio.gather(*(one(p) for p in todo[i:i + workers]))
                        try:
                            await asyncio.shield(batch)
                        except asyncio.CancelledError:
                            await batch
                            raise
            saved = st["before"] - st["after"]
            act.summary = (f"{st['done'] - st['failed']} photos converted, {mb(st['before'])} → {mb(st['after'])} "
                           f"({mb(saved)} saved)" + (f"; {st['failed']} couldn't be converted (see the log)" if st["failed"] else ""))
        logger.info("Performer photos to WebP: {}", act.summary)
        return {**st, "saved": saved}

    def performer_photo_path(self, performer_id: str, n: int = 0) -> Optional[str]:
        self._perf_load()
        p = self._perf_by_id.get(performer_id)
        photos = self._all_photos(p) if p else self._local_photos(performer_id)
        return photos[n] if 0 <= n < len(photos) else None

    # ---------------------------------------------------------------- performers not on ThePornDB (2.17.0)
    # A name with no profile is known by a local id made from the name ("n" + 31 hex),
    # used wherever a performer id is (photos added by hand, photo URLs). Its
    # placeholder gender, once set on its page, is kept in performer_local; when the
    # name gets linked to ThePornDB its photos move to the profile (_save_name).
    @staticmethod
    def _local_id(key: str) -> str:
        return "n" + hashlib.sha1(key.encode()).hexdigest()[:31]

    def _local_name(self, local_id: str) -> Optional[tuple[str, str]]:
        """(name key, name) of a local id: a performer in the library without a profile."""
        if not (len(local_id) == 32 and local_id.startswith("n")):
            return None
        row = next((r for r in self._perf_local.values() if r["local_id"] == local_id), None)
        if row:
            return row["name_key"], row["name"]
        for key, (name, _videos) in self._library_performer_names().items():
            if self._local_id(key) == local_id:
                return key, name
        return None

    def _local_photos(self, local_id: str) -> list[str]:
        """3.15.0: with photos chosen from the sites, those instead of the ones FansDB / StashDB added."""
        custom = self._local_custom(local_id)
        picked = self._picked_paths(local_id) if local_id in self._perf_picks else []
        return [c["path"] for c in custom if c["main"]] + picked + [c["path"] for c in custom if not c["main"]]

    def _local_custom(self, local_id: str) -> list[dict]:
        custom = self._perf_custom.get(local_id, [])
        if local_id in self._perf_picks:
            custom = [c for c in custom if (c.get("created_by") or "") not in SITE_ADDED]
        return custom

    def _local_version(self, local_id: str) -> int:
        custom = self._perf_custom.get(local_id, [])
        mark = sum(hash((c["id"], c["main"])) for c in custom) + hash(tuple(self._picked_paths(local_id)))
        return len(custom) * 65536 + (mark & 0xFFFF)

    @staticmethod
    def _gender_of(p: dict) -> str:
        """Placeholder silhouette for a profile without photos: ThePornDB's female / male,
        anything else (not given, trans, non-binary...) the neutral one ("unknown", 3.7.0)."""
        g = str(((p.get("data") or {}).get("extras") or {}).get("gender") or "").strip().lower()
        return g if g in ("female", "male") else "unknown"

    def _photo_owner_name(self, owner: str) -> Optional[str]:
        """The performer's name if `owner` is a profile id or a local id, else None."""
        self._perf_load()
        if owner in self._perf_by_id:
            return self._perf_by_id[owner]["name"]
        found = self._local_name(owner)
        return found[1] if found else None

    def _local_info(self, key: str, name: str) -> dict:
        local_id = self._local_id(key)
        photos = self._local_photos(local_id)
        v = self._local_version(local_id)
        details = self._local_details(key)
        return {"id": local_id, "gender": (self._perf_local.get(key) or {}).get("gender") or "unknown",
                # 3.9.0: typed in by hand (clean_local_details); "extras" like a ThePornDB profile's
                "details": details, "extras": {k: v for k, v in details.items() if k not in ("aliases", "bio", "links")},
                "aliases": details.get("aliases") or [], "bio": details.get("bio"), "links": details.get("links") or [],
                "age": self._age(details.get("birthday"), details.get("deathday")),
                "photo": f"/api/performers/{local_id}/photo?v={v}" if photos else None,
                "photos": [f"/api/performers/{local_id}/photo?n={n}&v={v}" for n in range(len(photos))],
                "photo_sources": self._local_photo_sources(local_id),   # 3.14.0
                "photos_chosen": local_id in self._perf_picks,          # 3.15.0
                "custom_photos": [{"id": c["id"], "main": bool(c["main"]), "by": c.get("created_by"),
                                   "url": f"/api/performers/{local_id}/custom-photo/{c['id']}"}
                                  for c in self._perf_custom.get(local_id, [])]}

    def _local_details(self, key: str) -> dict:
        row = self._perf_local.get(key) or {}
        try:
            d = json.loads(row.get("details") or "{}")
        except (TypeError, ValueError):
            d = {}
        return d if isinstance(d, dict) else {}

    def set_local_details(self, name: str, details: dict) -> dict:
        """3.9.0: details typed in for a performer not on ThePornDB (or FansDB / StashDB)."""
        self._perf_load()
        key = fold(name)
        lib = self._library_performer_names()
        if key not in lib:
            raise PerformerError(L('No videos with this performer'))
        row = self._perf_names.get(key)
        if row and row.get("status") == "linked" and row.get("performer_id") in self._perf_by_id:
            raise PerformerError(L("This performer has a ThePornDB profile: its details come from there"))
        clean = clean_local_details(details)
        self.db.set_performer_local_details(self._local_id(key), key, lib[key][0], clean)
        self._perf_load(force=True)
        return {"ok": True, "details": clean}

    # ---------------------------------------------------------------- FansDB / StashDB, by hand (3.9.0)
    def _stashbox_links(self, keys: list[str]) -> list[dict]:
        out = []
        for (key, box), r in sorted(self._perf_sb.items(), key=lambda kv: kv[0][1]):
            if key in keys and box in stashbox.BOXES and not any(o["box"] == box for o in out):
                try:
                    url = stashbox.site_url(box, r["sb_id"])
                except stashbox.StashBoxError:
                    url = None
                out.append({"box": box, "label": stashbox.BOXES[box]["label"], "id": r["sb_id"], "name": r["name"],
                            "name_key": key, "url": url, "fetched_at": r["fetched_at"], "by": r.get("linked_by")})
        return out

    async def stashbox_search(self, box: str, q: str) -> list[dict]:
        try:
            return await stashbox.search(box, q)
        except stashbox.StashBoxError as exc:
            raise PerformerError(str(exc), 502) from None

    async def stashbox_link(self, name: str, box: str, sb_id: str, user: str, photos: bool = True,
                            profile: Optional[dict] = None, reload: bool = True, lib: Optional[dict] = None) -> dict:
        """Links a name to a FansDB / StashDB profile. Not on ThePornDB: the profile's details
        fill what wasn't typed in (what was typed in is kept), its links are added, and its photos
        are saved as the performer's own (3.14.0: portrait ones, up to MAX_PHOTOS from the sites). On ThePornDB: only its
        page, links and what the ThePornDB profile leaves empty are shown.
        3.17.8: reload=False (many links in a row, photos=False): the performer tables aren't read
        again after this link (each reading took ~0.2 s with thousands of profiles, holding up the
        whole app) -- the caller reads them once at the end; lib = _library_performer_names()."""
        if box not in stashbox.BOXES:
            raise PerformerError(L("Unknown site"))
        self._perf_load()
        key = fold(name)
        lib = lib if lib is not None else self._library_performer_names()
        if key not in lib:
            raise PerformerError(L('No videos with this performer'))
        try:   # 3.17.3: profile = already read (refreshing many at once: stashbox.performers)
            p = profile if profile is not None else await stashbox.performer(box, sb_id)
        except stashbox.StashBoxError as exc:
            raise PerformerError(str(exc), 502) from None
        label = stashbox.BOXES[box]["label"]
        sbd = stashbox.details(p)
        before = self._perf_sb.get((key, box)) or {}
        same = before.get("sb_id") == p["id"]
        bd = before.get("data") or {}
        kept = [n for n in bd.get("photos") or [] if same and _safe_photo_name(n) and (self.performer_photos_dir() / n).is_file()]
        # 3.14.0: what was decided about its photos is kept when it's the same profile again (performer_photos.py)
        self.db.set_performer_stashbox(key, box, p["id"], p.get("name") or name,
                                       {"details": sbd, "images": stashbox.images(p)[:60], "gender": stashbox.gender(p),
                                        **({"photos": kept} if kept else {}),
                                        **({k: bd[k] for k in ("tried", "src", "rule") if k in bd} if same else {})}, user)
        if not reload:   # seen by the next links of the batch (the row as the reload would make it)
            self._perf_sb[(key, box)] = {"name_key": key, "box": box, "sb_id": p["id"], "name": p.get("name") or name,
                                         "data": {}, "fetched_at": time.time(), "linked_by": user}
        row = self._perf_names.get(key)
        on_tpdb = bool(row and row.get("status") == "linked" and row.get("performer_id") in self._perf_by_id)
        added_photos = filled = 0
        if not on_tpdb:
            have = self._local_details(key)
            merged = _editable(have)
            for k, v in sbd.items():
                if k == "links":
                    urls = {link["url"] for link in merged.get("links") or []}
                    merged["links"] = (merged.get("links") or []) + [link for link in v if link["url"] not in urls]
                    merged["links"] = merged["links"][:MAX_LINKS]
                elif k == "aliases":
                    merged["aliases"] = list(dict.fromkeys((merged.get("aliases") or []) + v))[:20]
                elif merged.get(k) in (None, ""):
                    merged[k] = v
                    filled += 1
            try:
                clean = clean_local_details(merged)
            except PerformerError as exc:  # a value from the site the form wouldn't take: keep what was there
                logger.warning("{} details for {} not all kept: {}", label, name, exc)
                clean = have
            self.db.set_performer_local_details(self._local_id(key), key, lib[key][0], clean)
            g = stashbox.gender(p)
            if g and (self._perf_local.get(key) or {}).get("gender") in (None, "unknown"):
                self.db.upsert_performer_local(self._local_id(key), key, lib[key][0], g)
            if reload or photos:
                await self._perf_reload()
            if photos:   # 3.14.0: portrait, not like one shown, up to MAX_PHOTOS from the sites (performer_photos.py)
                added_photos = (await self.fill_local_photos(key))["added"]
        else:
            if reload or photos:
                await self._perf_reload()
            old = [n for n in (before.get("data") or {}).get("photos") or [] if n not in kept]
            self._remove_sb_photo_files(old)       # an earlier link of this site to someone else
            if photos:   # 3.12.0: shown after ThePornDB's while there's room; 3.14.0: by the rules (performer_photos.py)
                added_photos = (await self.fill_profile_photos(row["performer_id"]))["added"]
        if reload:
            await self._perf_reload()
        logger.info("Performer {} linked to {} {} by {} ({} details filled, {} photos)", name, label, p["id"], user, filled, added_photos)
        return {"ok": True, "box": box, "id": p["id"], "name": p.get("name"), "filled": filled, "photos": added_photos,
                "on_tpdb": on_tpdb}

    def _remove_sb_photo_files(self, names: list[str]) -> None:
        """Only photos a FansDB / StashDB link saved (their recorded names), only in the photos folder."""
        folder = self.performer_photos_dir()
        for n in names:
            if _safe_photo_name(n):
                try:
                    (folder / n).unlink(missing_ok=True)
                except OSError as exc:
                    logger.warning("Couldn't delete the photo {}: {}", folder / n, exc)

    def stashbox_unlink(self, name: str, box: str) -> dict:
        """Forgets the link; details and photos copied as the performer's own stay (they can be
        edited / removed). 3.12.0: the site's photos shown with a ThePornDB profile go with it."""
        self._perf_load()
        key = fold(name)
        keys = [key]
        row = self._perf_names.get(key)
        if row and row.get("performer_id"):
            keys += [r["name_key"] for r in self._perf_names.values() if r.get("performer_id") == row["performer_id"]]
        photos = [n for k in dict.fromkeys(keys) for n in ((self._perf_sb.get((k, box)) or {}).get("data") or {}).get("photos") or []]
        gone = any([self.db.delete_performer_stashbox(k, box) for k in dict.fromkeys(keys)])
        if not gone:
            raise PerformerError(L("Not linked to that site"), 404)
        for k in dict.fromkeys(keys):   # 3.15.0: not linked again by itself (site_links.py)
            self.note_sb_unlinked(k, box, True)
        still = {n for (k, b), r in self._perf_sb.items() if (k, b) not in {(kk, box) for kk in keys}
                 for n in (r["data"] or {}).get("photos") or []}
        self._remove_sb_photo_files([n for n in photos if n not in still])
        self._perf_load(force=True)
        return {"ok": True}

    def set_performer_gender(self, name: str, gender: str) -> dict:
        """The placeholder of a performer without a ThePornDB profile."""
        if gender not in ("female", "male", "trans"):  # trans (3.5.0): badge colour; neutral silhouette
            raise PerformerError(L('Gender must be female, male or trans'))
        self._perf_load()
        key = fold(name)
        lib = self._library_performer_names()
        if key not in lib:
            raise PerformerError(L('No videos with this performer'))
        row = self._perf_names.get(key)
        if row and row.get("status") == "linked" and row.get("performer_id") in self._perf_by_id:
            raise PerformerError(L('The gender comes from the ThePornDB profile'))
        self.db.upsert_performer_local(self._local_id(key), key, lib[key][0], gender)
        self._perf_local[key] = {**(self._perf_local.get(key) or {}), "local_id": self._local_id(key), "name_key": key,
                                 "name": lib[key][0], "gender": gender}
        return {"ok": True, "gender": gender}

    def _browse_details(self, p: dict) -> dict:
        """ThePornDB's facts made filterable (Performers page, 2.18.0): free text like
        "5'4\"", "110lbs", "34B", "None" becomes cm, kg, cup letters, yes/no. None = not known."""
        e = self._profile_extras(p) if p.get("id") in self._perf_by_id else (p.get("data") or {}).get("extras") or {}   # 3.14.0
        start, end = e.get("career_start_year"), e.get("career_end_year")
        return {
            "age": self._age(e.get("birthday"), e.get("deathday")),
            "active": (not end) if (start or end) else None,
            "gender_label": _clean(e.get("gender")),
            "nationality": _clean(e.get("nationality")), "ethnicity": _clean(e.get("ethnicity")),
            "hair": _clean(e.get("hair_colour")), "eyes": _clean(e.get("eye_colour")),
            "height": _to_cm(e.get("height")), "weight": _to_kg(e.get("weight")),
            "cup": _cup(e.get("cupsize"), e.get("measurements")),
            "enhanced": _yes_no(e.get("fake_boobs")), "tattoos": _yes_no(e.get("tattoos")),
            "piercings": _yes_no(e.get("piercings")),
        }

    # ---------------------------------------------------------------- library filters (2.19.0)
    @staticmethod
    def badge_gender(raw: str) -> Optional[str]:
        """ThePornDB's gender -> the badge colour (3.5.0): female / male / trans (trans women and
        men, non-binary, intersex); None when it's not given."""
        g = " ".join(str(raw or "").replace("-", " ").lower().split())
        if not g:
            return None
        if "trans" in g or "non binary" in g or "nonbinary" in g or "intersex" in g:
            return "trans"
        return {"female": "female", "male": "male"}.get(g)

    def performer_genders(self) -> dict[str, str]:
        """folded name -> "female" / "male" / "trans" (3.5.0, performer badge colours): from the
        ThePornDB profile it's linked to, else the silhouette set on its page; unknown ones left out."""
        self._perf_load()
        out: dict[str, str] = {}
        for key, row in self._perf_local.items():
            if row.get("gender") in ("female", "male", "trans"):
                out[key] = row["gender"]
        for key, row in self._perf_names.items():
            if row.get("status") != "linked" or not row.get("performer_id"):
                continue
            p = self._perf_by_id.get(row["performer_id"])
            g = self.badge_gender(((p or {}).get("data") or {}).get("extras", {}).get("gender")) if p else None
            if g:
                out[key] = g
                out[fold(p["name"])] = g  # the badge may show the profile's own spelling (merge aliases)
            else:
                out.pop(key, None)  # linked: the profile decides, even when it doesn't say
        return out

    def performer_facts_by_name(self) -> dict[str, dict]:
        """folded performer name -> _browse_details() of the ThePornDB profile it's linked to
        (names not on ThePornDB are left out: nothing is known about them)."""
        self._perf_load()
        facts: dict[str, dict] = {}
        by_profile: dict[str, dict] = {}
        for key, row in self._perf_names.items():
            if row.get("status") != "linked" or not row.get("performer_id"):
                continue
            p = self._perf_by_id.get(row["performer_id"])
            if p:
                if p["id"] not in by_profile:
                    by_profile[p["id"]] = self._browse_details(p)
                facts[key] = by_profile[p["id"]]
        for key in self._perf_local:   # 3.9.0: details typed in by hand count too
            if key not in facts and self._local_details(key):
                facts[key] = self._browse_details({"data": {"extras": self._local_details(key)}})
        return facts

    def performer_filter_options(self) -> dict:
        """Library -> Filters -> Performer details: the cup sizes, hair and eye colours
        that performers in finished videos have, and their age range."""
        facts = self.performer_facts_by_name()
        seen = [facts[k] for k in self._library_performer_names() if k in facts]
        def values(field: str) -> list[str]:
            return sorted({str(f[field]) for f in seen if f.get(field)}, key=str.casefold)
        ages = [f["age"] for f in seen if f.get("age")]
        cups = sorted({f["cup"] for f in seen if f.get("cup")}, key=lambda c: (c[0], len(c), c))
        return {"cups": cups, "hair": values("hair"), "eyes": values("eyes"),
                "age_min": min(ages) if ages else None, "age_max": max(ages) if ages else None,
                "enhanced": any(f.get("enhanced") is not None for f in seen), "known": len(seen)}

    def performers_browse(self) -> list[dict]:
        """Performers page: everyone in the finished videos, one entry per person
        (names linked to the same ThePornDB profile together). The page sorts them,
        profiles first. 3.17.0: "sites" -- the profiles they're matched to (tpdb, stashdb,
        fansdb; any one makes them "matched", as not everyone is on every site and not every
        install has every site's key)."""
        self._perf_load()
        lib = self._library_performer_names()
        boxes: dict[str, set] = {}
        for (key, box) in self._perf_sb:
            boxes.setdefault(key, set()).add(box)
        people: dict[str, dict] = {}
        for key, (name, videos) in lib.items():
            row = self._perf_names.get(key)
            p = self._perf_by_id.get(row["performer_id"]) if row and row.get("status") == "linked" and row.get("performer_id") else None
            if p:
                e = people.get(p["id"])
                if e is None:
                    photos = self._all_photos(p)
                    e = people[p["id"]] = {
                        "name": p["name"], "link": name, "linked": True, "videos": 0, "names": 0, "gender": self._gender_of(p),
                        "photo": f"/api/performers/{p['id']}/photo?v={self._photo_version(p)}" if photos else None, "_best": -1,
                        "_sites": {"tpdb"}, **self._browse_details(p)}
                e["videos"] += videos
                e["names"] += 1
                e.setdefault("_names", []).append(name)
                e["_sites"] |= boxes.get(key, set())
                if videos > e["_best"]:  # link with the name most of the videos use
                    e["link"], e["_best"] = name, videos
            else:
                info = self._local_info(key, name)
                people[info["id"]] = {"name": name, "link": name, "linked": False, "videos": videos, "names": 1, "_names": [name],
                                      "_sites": set(boxes.get(key, set())),
                                      "gender": info["gender"], "photo": info["photo"],
                                      "status": row["status"] if row else "unchecked",
                                      # 3.9.0: what was typed in on their page (age, hair, cup...), if anything
                                      **self._browse_details({"data": {"extras": info["details"]}}),
                                      # the gender set on their page (else not known)
                                      "gender_label": None if info["gender"] == "unknown" else info["gender"].title()}
        out = self._merge_shown_alike(list(people.values()))   # 3.17.6
        self._count_like_the_filter(out)   # 3.17.6
        order = {"tpdb": 0, "stashdb": 1, "fansdb": 2, "pmvstash": 3}
        for e in out:
            e.pop("_best", None)
            e.pop("_names", None)
            e["sites"] = sorted(e.pop("_sites"), key=lambda b: order.get(b, 9))
            e["matched"] = bool(e["sites"])
        return out

    @staticmethod
    def _merge_shown_alike(entries: list[dict]) -> list[dict]:
        """3.17.6: names without a profile that the library shows as one name (a remembered name fix:
        "aurora vael" -> "aurora vale") are one entry, under the name shown; their pages list the same videos."""
        out, seen = [], {}
        for e in entries:
            if e["linked"]:
                out.append(e)
                continue
            k = spellings.key("performers", e["link"])
            kept = seen.get(k)
            if kept is None:
                seen[k] = e
                out.append(e)
                continue
            if fold(e["link"]) == k and fold(kept["link"]) != k:   # the entry of the name shown leads
                out[out.index(kept)] = e
                seen[k], e, kept = e, kept, e
            kept["names"] += 1
            kept["_names"] = kept.get("_names", []) + (e.get("_names") or [])
            kept["_sites"] |= e.get("_sites") or set()
        return out

    def _count_like_the_filter(self, entries: list[dict]) -> None:
        """3.17.6: each entry's "videos" = the finished videos its page lists -- the library's performer
        filter (core.py: spellings.key, so a remembered name fix and, with merge_aliases, an alias that
        shows as the name count too; a video naming two of a person's names counts once). The count
        by the exact name (_library_performer_names) said fewer than the page showed."""
        by_key: dict[str, list[int]] = {}
        for i, e in enumerate(entries):
            for n in e.get("_names") or [e["link"]]:
                by_key.setdefault(spellings.key("performers", n), []).append(i)
        counts = [0] * len(entries)
        for item in self._items.values():
            if item.status != "done":
                continue
            hit = {i for n in item.performers or [] for i in by_key.get(spellings.key("performers", n), ())}
            for i in hit:
                counts[i] += 1
        for e, n in zip(entries, counts):
            e["videos"] = n

    def performer_wall(self, user_id: Optional[str] = None) -> dict:
        """3.9.0 "The wall" (/wall): who appears with whom. Only performers someone has
        matched or filled in -- linked to ThePornDB, or with details, photos, a gender or a
        FansDB / StashDB link of their own -- and the finished videos they're in. Names linked
        to the same profile are one person. The page works out the pairs itself. Per video also (3.9.1)
        what "Pick for me" sorts by: rating, site views / likes, when it was added, and this
        user's plays and whether they started it. 3.14.0: the video entries come from
        WallMixin._wall_video (shared with The Wall's tags mode)."""
        plays, started = self._wall_user(user_id)
        self._perf_load()
        lib = self._library_performer_names()
        sb_keys = {k for k, _box in self._perf_sb}
        who: dict[str, str] = {}   # name key -> person id
        people: dict[str, dict] = {}
        for key, (name, videos) in lib.items():
            row = self._perf_names.get(key)
            p = self._perf_by_id.get(row["performer_id"]) if row and row.get("status") == "linked" and row.get("performer_id") else None
            if p:
                pid = p["id"]
                if pid not in people:
                    people[pid] = {"id": pid, "name": p["name"], "link": name, "gender": self._gender_of(p), "videos": 0,
                                   "photo": f"/api/performers/{pid}/photo?v={self._photo_version(p)}" if self._all_photos(p) else None,
                                   "_best": -1}
                if videos > people[pid]["_best"]:
                    people[pid]["link"], people[pid]["_best"] = name, videos
            else:
                local_id = self._local_id(key)
                local = self._perf_local.get(key) or {}
                edited = (self._local_details(key) or self._perf_custom.get(local_id) or key in sb_keys
                          or (local.get("gender") or "unknown") != "unknown")
                if not edited:
                    continue
                pid = local_id
                photos = self._local_photos(local_id)
                people[pid] = {"id": pid, "name": name, "link": name, "gender": local.get("gender") or "unknown", "videos": 0,
                               "photo": f"/api/performers/{pid}/photo?v={self._local_version(local_id)}" if photos else None}
            who[key] = pid
        videos = []
        for item in self._items.values():
            if item.status != "done":
                continue
            cast = list(dict.fromkeys(who[k] for k in (fold(n) for n in item.performers or []) if k in who))
            if not cast:
                continue
            for pid in cast:
                people[pid]["videos"] += 1
            videos.append(self._wall_video(item, cast, plays, started))
        out = [p for p in people.values() if p["videos"]]
        for p in out:
            p.pop("_best", None)
        return {"performers": out, "videos": videos}

    # ---------------------------------------------------------------- photos added by hand (2.16.0)
    MAX_CUSTOM_PHOTOS = 1  # 2.18.0: one of your own per ThePornDB profile; a new one replaces it
    MAX_LOCAL_PHOTOS = 30  # 3.9.0: a performer not on ThePornDB has only these, so several

    def _max_custom(self, owner: str) -> int:
        return self.MAX_LOCAL_PHOTOS if self._local_name(owner) else self.MAX_CUSTOM_PHOTOS

    def performer_photos_dir(self) -> Path:
        """ThePornDB photos (3.2.0): their own folder in the app's data folder.
        Before, they were in the cache folder's "performers" folder, among a folder
        per creator."""
        return self.settings.performer_photos_dir   # 3.12.0: its own folder setting

    def relocate_performer_photos(self) -> None:
        """At every start (3.2.0), quick when there's nothing to do:
        - moves ThePornDB photos from <cache folder>/performers to data/performers;
        - points saved photo paths whose file is gone at the same file in today's
          folders -- e.g. after a backup was restored with other folders (the
          paths in the database are those of the computer it came from).
        Never raises: a photo that can't be found or moved stays as it was.
        3.17.3: nothing while a photos folder you set can't be reached (nothing is moved into or
        pointed at the default folder used meanwhile)."""
        if any(self.settings.folder_unreachable(w) for w in ("performer photos", "your own performer photos")):
            return
        new_dir, old_dir = self.performer_photos_dir(), self.settings.cache_dir / "performers"
        custom_dir = self._custom_photo_dir()

        def name_of(value: str) -> str:  # a path of this or another computer (Windows / Linux)
            return PureWindowsPath(value).name if "\\" in value else PurePosixPath(value).name

        moved = repointed = 0
        try:
            for row in self.db.performer_photo_rows():
                photos = json.loads(row.get("photos") or "[]") or ([row["photo_path"]] if row.get("photo_path") else [])
                new = []
                for value in photos:
                    name, cur = name_of(value), Path(value)
                    dest = new_dir / name
                    try:
                        if cur.is_file() and cur.parent != new_dir:
                            new_dir.mkdir(parents=True, exist_ok=True)
                            if not dest.exists():
                                shutil.move(str(cur), str(dest))
                                moved += 1
                            new.append(str(dest) if dest.is_file() else value)
                        elif not cur.is_file() and dest.is_file():
                            new.append(str(dest))
                            repointed += 1
                        elif not cur.is_file() and (old_dir / name).is_file():
                            new_dir.mkdir(parents=True, exist_ok=True)
                            shutil.move(str(old_dir / name), str(dest))
                            new.append(str(dest))
                            moved += 1
                        else:
                            new.append(value)
                    except OSError as exc:
                        logger.warning("Performer photo {} couldn't be moved: {}", value, exc)
                        new.append(value)
                if new != photos:
                    self.db.set_performer_photos(row["id"], new)
            for c in self.db.custom_photo_rows():
                cand = custom_dir / name_of(c["path"])
                if not Path(c["path"]).is_file() and cand.is_file():
                    self.db.set_custom_photo_path(c["id"], str(cand))
                    repointed += 1
            if old_dir.is_dir() and not any(old_dir.iterdir()):
                old_dir.rmdir()
        except Exception:  # noqa: BLE001 -- never stop the start over photos
            logger.exception("Couldn't check the performer photos' folders")
        if moved or repointed:
            logger.info("Performer photos: {} moved to {}, {} found again after a folder change", moved, new_dir, repointed)

    def _custom_photo_dir(self):
        """In the app's data folder (not the cache): they can't be downloaded again,
        so they're in every backup (backup.py)."""
        return self.settings.own_photos_dir   # 3.12.0: its own folder setting

    def custom_photo_file(self, performer_id: str, photo_id: str) -> Optional[str]:
        self._perf_load()
        c = next((c for c in self._perf_custom.get(performer_id, []) if c["id"] == photo_id), None)
        return c["path"] if c else None

    async def add_custom_photo(self, performer_id: str, data: bytes, user: str) -> dict:
        """A photo from your computer, converted to WebP (backend/images.py)."""
        from .. import images
        self._perf_load()
        owner_name = self._photo_owner_name(performer_id)
        if owner_name is None:
            raise PerformerError(L('Performer not found'))
        try:
            webp = await asyncio.to_thread(images.to_webp, data)
        except ValueError:
            raise PerformerError(L("That file isn't a picture the app can read (JPEG, PNG, WebP, GIF, BMP, TIFF…)")) from None
        # Own photos are limited: a ThePornDB profile keeps one (a new one replaces it), a
        # performer not on ThePornDB up to MAX_LOCAL_PHOTOS. Never more than one is replaced:
        # photos that came along when a name got its profile are removed by hand, not here.
        old = list(self._perf_custom.get(performer_id, []))
        limit = self._max_custom(performer_id)
        if limit > 1 and len(old) >= limit:
            raise PerformerError(L("{n} photos at most -- remove one first", n=limit))
        if limit == 1 and len(old) > 1:
            raise PerformerError(L("This profile already has {n} of your photos (from before it was linked to ThePornDB) -- remove all but one first", n=len(old)))
        photo_id = uuid.uuid4().hex
        folder = self._custom_photo_dir()
        folder.mkdir(parents=True, exist_ok=True)
        dest = folder / f"{performer_id}_{photo_id}.webp"
        await asyncio.to_thread(dest.write_bytes, webp)
        keep_main = any(c["main"] for c in old)
        self.db.add_custom_photo(photo_id, performer_id, str(dest), user)
        for c in old[:max(0, len(old) + 1 - limit)]:
            self.db.delete_custom_photo(c["id"])
            try:
                os.unlink(c["path"])
            except OSError as exc:
                logger.warning("Couldn't delete the replaced photo {}: {}", c["path"], exc)
        if keep_main:  # the replacement stays "shown first" like the one it replaced
            self.db.set_custom_photo_main(performer_id, photo_id)
        await self._perf_reload()
        logger.debug("Photo added to performer {} by {} ({} KB → {} KB WebP)", owner_name, user,
                    len(data) // 1024, len(webp) // 1024)
        return {"id": photo_id, "size": len(webp), "original_size": len(data)}

    async def add_custom_photo_from_url(self, performer_id: str, url: str, user: str) -> dict:
        """3.9.0: a photo from a web address, fetched by the server (backend/safe_fetch.py:
        public addresses only, a size limit, pictures only), then saved like an uploaded one."""
        from .. import safe_fetch
        if self._photo_owner_name(performer_id) is None:
            raise PerformerError(L('Performer not found'))
        try:
            data = await safe_fetch.fetch_image(url)
        except safe_fetch.FetchRefused as exc:
            raise PerformerError(str(exc)) from None
        return await self.add_custom_photo(performer_id, data, user)

    def remove_custom_photo(self, performer_id: str, photo_id: str, reload: bool = True) -> None:
        """3.17.8: reload=False when removing several in a row -- the caller reads the tables once after."""
        path = self.custom_photo_file(performer_id, photo_id)
        if not path:
            raise PerformerError(L('Photo not found'))
        self.db.delete_custom_photo(photo_id)
        try:
            os.unlink(path)
        except OSError as exc:
            logger.warning("Couldn't delete the removed photo {}: {}", path, exc)
        if reload:
            self._perf_load(force=True)

    def set_main_custom_photo(self, performer_id: str, photo_id: Optional[str]) -> None:
        if photo_id and not self.custom_photo_file(performer_id, photo_id):
            raise PerformerError(L('Photo not found'))
        self.db.set_custom_photo_main(performer_id, photo_id)
        self._perf_load(force=True)

    def performers_overview(self) -> dict:
        """Maintenance -> Performers: counts, the review list, what's running."""
        self._perf_load()
        lib = self._library_performer_names()
        counts = {"linked": 0, "review": 0, "none": 0, "skipped": 0, "unchecked": 0}
        review = []
        for key, (name, videos) in lib.items():
            row = self._perf_names.get(key)
            status = row["status"] if row else "unchecked"
            counts[status] = counts.get(status, 0) + 1
            if status == "review":
                review.append({"name": name, "videos": videos, "candidates": row.get("candidates") or []})
        review.sort(key=lambda r: -r["videos"])
        return {"configured": tpdb.configured(), "counts": counts, "total": len(lib), "review": review,
                "sites": self.sites_overview(),          # 3.17.0: every site the same way (site_matching.py)
                "any_configured": any(self.site_configured(s) for s in ("tpdb", "fansdb", "stashdb", "pmvstash")),
                "photos_to_convert": self.performer_photos_to_convert(),
                "links_running": self.link_pass_running(),   # 3.15.1 (site_links.py)
                "profiles": len(self._perf_by_id), "busy": self._perf_busy, "error": self._perf_last_error,
                "job": self._performer_job_info()}

    def _performer_job_info(self) -> Optional[dict]:
        job = self.performer_job()
        if not job:
            return None
        return {"id": job["id"], "enabled": bool(job.get("enabled")), "next_run_at": job.get("next_run_at"),
                "last_run_at": job.get("last_run_at"), "last_run_status": job.get("last_run_status"),
                "running": job["id"] in self._scheduler_active_jobs}
