"""ThePornDB, FansDB and StashDB linked to each other by themselves (3.15.0).

The sites list each other: a ThePornDB profile often has its StashDB / FansDB page among its
links, and a FansDB / StashDB profile its ThePornDB page. auto_link_sites(name) follows them:
- a FansDB / StashDB page in any linked profile's links -> that site is linked (stashbox_link),
  when its key is set (Server Settings -> Credentials);
- a ThePornDB page in a FansDB / StashDB profile's links, for a name not on ThePornDB yet ->
  that profile is linked (link_performer), when the address leads to exactly that profile.
A new link can list more, so it looks again (at most 3 rounds).

- (also) a Babepedia performer page in any of their links -> linked to it (babepedia_links.py;
  read later, no key needed).

Your decisions stay: a name you marked "not on ThePornDB" isn't linked to it, nor a profile you
split off it (blocked); a site you unlinked from a name isn't linked again by this
(app_state "sb_unlinked": {name key: [sites]}, "bp_unlinked": [name keys]; linking it by hand
clears that).

Runs: after you link something on a performer's page (routers/performers.py), with the daily
performer job, at start before the photo check, and from Maintenance -> Performers -> "Check the
sites' links now" (auto_link_all; only API calls when there's something new to link).

3.17.3: the pass only looks at names with a link it could still make (a site listed but not
linked, not unlinked by you, not tried in vain in the last RETRY_DAYS -- app_state "link_tries");
before, every start walked every performer whose sites list anything (minutes on Tasks) and
repeated the same failing look-ups each time. Nothing to do -> no Tasks entry.

3.15.1: the pass is a job on Tasks ("Linking the sites to each other": progress, Stop) and only
links -- the new links' photos are fetched and checked by "Checking performer photos" (on Tasks)
afterwards, not here; it pauses a little between performers so the app stays responsive.
"""
from __future__ import annotations

import asyncio
import re
import time
from typing import Optional

from loguru import logger

from ..i18n import L
from ..spellings import fold
from .. import activity, babepedia, stashbox, tpdb

PAUSE = 0.2          # seconds between two performers in the pass (the app stays responsive)
RETRY_DAYS = 7       # 3.17.3: a link that couldn't be made is tried again after this
TRIES_KEY = "link_tries"   # app_state {"<name key>|<what>": time it failed}

TPDB_PAGE = re.compile(r"^https?://(?:www\.)?theporndb\.net/performers?/([A-Za-z0-9][A-Za-z0-9_-]{0,120})/?(?:[?#].*)?$", re.I)
UUID = r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})"


def _urls_in(obj, out: Optional[list] = None, depth: int = 0) -> list[str]:
    """Every http(s) address in a profile's links (a dict, a list, nested a little)."""
    out = [] if out is None else out
    if depth > 3:
        return out
    if isinstance(obj, str):
        s = obj.strip()
        if re.match(r"^https?://", s, re.I):
            out.append(s)
        elif re.match(r"^(?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)+/\S", s, re.I):   # 3.15.1: typed in without https://
            out.append("https://" + s)
    elif isinstance(obj, dict):
        for v in obj.values():
            _urls_in(v, out, depth + 1)
    elif isinstance(obj, list):
        for v in obj:
            _urls_in(v, out, depth + 1)
    return out


def _box_page(box: str) -> Optional[re.Pattern]:
    """The address of a performer on that FansDB / StashDB (its configured host)."""
    try:
        base = stashbox.site_url(box, "x")[:-len("/performers/x")]
    except stashbox.StashBoxError:
        return None
    host = re.sub(r"^https?://(www\.)?", "", base).rstrip("/")
    return re.compile(r"^https?://(?:www\.)?" + re.escape(host) + r"/performers?/" + UUID + r"/?(?:[?#].*)?$", re.I)


class SiteLinksMixin:
    def _sb_unlinked(self) -> dict:
        v = self.db.get_app_state("sb_unlinked", {})
        return v if isinstance(v, dict) else {}

    def note_sb_unlinked(self, key: str, box: str, unlinked: bool) -> None:
        """stashbox_unlink / stashbox_link (by hand): remember / forget "don't link this again"."""
        state = self._sb_unlinked()
        boxes = set(state.get(key) or [])
        boxes = boxes | {box} if unlinked else boxes - {box}
        if boxes:
            state[key] = sorted(boxes)
        else:
            state.pop(key, None)
        self.db.set_app_state("sb_unlinked", state)

    # ---------------------------------------------------- 3.17.3: what's left to try
    def _link_tries(self) -> dict:
        v = self.db.get_app_state(TRIES_KEY, {})
        return v if isinstance(v, dict) else {}

    def _tried_lately(self, key: str, what: str) -> bool:
        at = self._link_tries().get(f"{key}|{what}")
        return bool(at) and time.time() - at < RETRY_DAYS * 86400

    def _note_link_failed(self, key: str, what: str) -> None:
        tries = {k: v for k, v in self._link_tries().items() if time.time() - (v or 0) < RETRY_DAYS * 86400}
        tries[f"{key}|{what}"] = time.time()
        self.db.set_app_state(TRIES_KEY, tries)

    def _links_to_try(self, key: str) -> list[str]:
        """What the pass could still link for this name, without asking any site: "sb:<box>:<id>",
        "bp", "tpdb:<ref>" -- not linked yet, not unlinked by you, not tried in vain lately."""
        urls = self._known_urls(key)
        if not urls:
            return []
        row = self._perf_names.get(key) or {}
        pid = row.get("performer_id") if row.get("status") == "linked" and row.get("performer_id") in self._perf_by_id else None
        unlinked = set(self._sb_unlinked().get(key) or [])
        have = {b for _k, b in self._profile_links(pid)} if pid else {b for b in stashbox.BOXES if (key, b) in self._perf_sb}
        out = []
        for box in stashbox.BOXES:
            if box in have or box in unlinked or not stashbox.configured(box):
                continue
            pattern = _box_page(box)
            sb_id = next((m.group(1).lower() for u in urls if pattern and (m := pattern.match(u))), None)
            if sb_id and not self._tried_lately(key, f"sb:{box}:{sb_id}"):
                out.append(f"sb:{box}:{sb_id}")
        has_bp = (pid and self._bp_of(pid)) or key in self._perf_bp
        if not has_bp and key not in self._bp_unlinked() and any(babepedia.slug_of(u) for u in urls) \
                and not self._tried_lately(key, "bp"):
            out.append("bp")
        if not pid and row.get("status") != "skipped" and tpdb.configured():
            out += [f"tpdb:{m.group(1)}" for u in urls if (m := TPDB_PAGE.match(u))
                    and not self._tried_lately(key, f"tpdb:{m.group(1)}")]
        return out

    def _known_urls(self, key: str) -> list[str]:
        """The addresses the linked profiles of a name list (ThePornDB's, FansDB's, StashDB's)."""
        urls: list[str] = []
        row = self._perf_names.get(key) or {}
        pid = row.get("performer_id") if row.get("status") == "linked" else None
        p = self._perf_by_id.get(pid) if pid else None
        keys = [key]
        if p:
            data = p.get("data") or {}
            _urls_in((data.get("extras") or {}).get("links"), urls)
            _urls_in(data.get("links"), urls)
            keys += [k for k, _b in self._profile_links(pid)]
        for k in dict.fromkeys(keys):
            for box in stashbox.BOXES:
                r = self._perf_sb.get((k, box))
                if r:
                    _urls_in(((r.get("data") or {}).get("details") or {}).get("links"), urls)
        return list(dict.fromkeys(urls))

    async def auto_link_sites(self, name: str, user: str = "auto", photos: bool = False) -> list[str]:
        """Follows the links between the sites for one name. -> what was linked (site labels).
        photos=False (3.15.1): the new links' photos are left to the photo check (on Tasks)."""
        self._perf_load()
        key = fold(name)
        done: list[str] = []
        for _round in range(3):
            changed = False
            row = self._perf_names.get(key) or {}
            pid = row.get("performer_id") if row.get("status") == "linked" and row.get("performer_id") in self._perf_by_id else None
            urls = self._known_urls(key)
            unlinked = set(self._sb_unlinked().get(key) or [])
            have = {b for _k, b in self._profile_links(pid)} if pid else {b for b in stashbox.BOXES if (key, b) in self._perf_sb}
            for box in stashbox.BOXES:
                if box in have or box in unlinked or not stashbox.configured(box):
                    continue
                pattern = _box_page(box)
                sb_id = next((m.group(1).lower() for u in urls if pattern and (m := pattern.match(u))), None)
                if not sb_id or self._tried_lately(key, f"sb:{box}:{sb_id}"):
                    continue
                try:
                    await self.stashbox_link(name, box, sb_id, user, photos=photos)
                except Exception as exc:  # noqa: BLE001 -- a site down, a profile gone: the others go on
                    logger.info("Performer '{}': {} page {} not linked: {} (tried again in {} days)", name, box, sb_id, exc, RETRY_DAYS)
                    self._note_link_failed(key, f"sb:{box}:{sb_id}")
                    continue
                label = stashbox.BOXES[box]["label"]
                logger.info("Performer '{}' linked to {} {} (listed by another site)", name, label, sb_id)
                done.append(label)
                changed = True
            has_bp = (pid and self._bp_of(pid)) or key in self._perf_bp
            if not has_bp and key not in self._bp_unlinked() and not self._tried_lately(key, "bp"):   # 3.15.0: Babepedia (read later)
                page = next((u for u in urls if babepedia.slug_of(u)), None)
                if page:
                    try:
                        self.babepedia_link(name, page, user, read=False, reload=False)
                        await self._perf_reload()
                        done.append("Babepedia")
                        changed = True
                    except Exception as exc:  # noqa: BLE001
                        logger.info("Performer '{}': Babepedia page {} not linked: {}", name, page, exc)
                        self._note_link_failed(key, "bp")
            if not pid and row.get("status") != "skipped" and tpdb.configured():
                blocked = set(row.get("blocked") or [])
                for u in urls:
                    m = TPDB_PAGE.match(u)
                    if not m:
                        continue
                    ref = m.group(1)
                    if self._tried_lately(key, f"tpdb:{ref}"):
                        continue
                    try:
                        prof = await tpdb.performer(ref)
                    except tpdb.TPDBError as exc:
                        logger.info("Performer '{}': ThePornDB page {} not found: {}", name, ref, exc)
                        self._note_link_failed(key, f"tpdb:{ref}")
                        continue
                    if ref not in (str(prof.get("id")), str(prof.get("slug") or "")):
                        self._note_link_failed(key, f"tpdb:{ref}")
                        continue      # the address led somewhere else: not linked
                    if any(self._perf_by_id.get(b, {}).get("tpdb_id") == prof["id"] for b in blocked):
                        self._note_link_failed(key, f"tpdb:{ref}")
                        continue      # split off by you
                    try:
                        await self.link_performer(name, prof["id"])
                    except Exception as exc:  # noqa: BLE001
                        logger.info("Performer '{}': ThePornDB {} not linked: {}", name, prof["id"], exc)
                        self._note_link_failed(key, f"tpdb:{ref}")
                        continue
                    logger.info("Performer '{}' linked to ThePornDB {} (listed by FansDB / StashDB)", name, prof["id"])
                    done.append("ThePornDB")
                    changed = True
                    self._perf_load()
                    break
            if not changed:
                break
        return done

    def _link_pass_todo(self) -> list[str]:
        """The names to follow the links of: one per profile, only those with a link left to make
        (3.17.3: _links_to_try; was every name whose sites list any address)."""
        self._perf_load()
        todo, seen_profiles = [], set()
        for key, (name, _videos) in sorted(self._library_performer_names().items()):
            row = self._perf_names.get(key) or {}
            pid = row.get("performer_id") if row.get("status") == "linked" else None
            if pid:                       # a profile with several names: once
                if pid in seen_profiles:
                    continue
                seen_profiles.add(pid)
            if self._links_to_try(key):
                todo.append(name)
        return todo

    def start_link_pass(self) -> None:
        """Maintenance -> Performers -> "Check the sites' links now": the pass, then the Babepedia
        pages due and the photo check -- each on Tasks."""
        if self.link_pass_running() or (getattr(self, "_link_pass_task", None) and not self._link_pass_task.done()):
            raise ValueError(L("The sites' links are being checked already -- see Tasks"))

        async def run() -> None:
            try:
                self.db.set_app_state(TRIES_KEY, {})   # 3.17.3: asked by you -- links that failed are tried again too
                await self.auto_link_all(source="manual")
                await self.babepedia_all(source="manual")
                await self.fill_all_performer_photos()
            except Exception:  # noqa: BLE001 -- shown in the log; each step's entry says how far it got
                logger.exception("Checking the sites' links failed")

        self._link_pass_task = asyncio.get_running_loop().create_task(run())

    def _bp_suggestion(self, keys: list[str]) -> Optional[str]:
        """A Babepedia page the linked sites list for these names, not linked (performer page hint)."""
        unlinked = set(self._bp_unlinked())
        for k in keys:
            if k in unlinked:
                continue
            for u in self._known_urls(k):
                slug = babepedia.slug_of(u)
                if slug:
                    return babepedia.page_url(slug)
        return None

    def link_pass_running(self) -> bool:
        return any(a.get("kind") == "site_links" for a in activity.running())

    async def auto_link_all(self, source: str = "auto") -> int:
        """Every performer in the library (daily job, start, Maintenance). Shown on Tasks
        ("Linking the sites to each other", stoppable). -> links made."""
        todo = self._link_pass_todo()
        st = {"done": 0, "made": {}, "name": "", "stop": False}
        if not todo:
            return 0

        def stop(by=None) -> None:
            st["stop"] = True

        async with activity.track("site_links", L("Linking the sites to each other"), source=source, stop=stop,
                                  progress=lambda: {"stage": L("Following the links the sites list"), "done": st["done"],
                                                    "total": len(todo), "detail": st["name"]}) as act:
            for name in todo:
                if st["stop"] or self._shutting_down:
                    break
                st["name"] = name
                try:
                    for label in await self.auto_link_sites(name):
                        st["made"][label] = st["made"].get(label, 0) + 1
                except Exception as exc:  # noqa: BLE001 -- one performer never stops the rest
                    logger.warning("Performer '{}': the sites' links not followed: {}", name, exc)
                st["done"] += 1
                await asyncio.sleep(PAUSE)
            made = ", ".join(f"{n} {label}" for label, n in sorted(st["made"].items()))
            if act.kind == "site_links":   # not inside the daily job's own entry
                act.summary = L("{n} performers looked at: {made} linked", n=st["done"], made=made) if made \
                    else L("{n} performers looked at: nothing new to link", n=st["done"])
        total = sum(st["made"].values())
        if total:
            logger.info("Linking the sites to each other: {} performers looked at, {} linked", st["done"], made)
        return total
