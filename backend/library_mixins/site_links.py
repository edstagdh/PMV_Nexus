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
performer job and at start before the photo check (auto_link_all; only API calls when there's
something new to link).
"""
from __future__ import annotations

import re
from typing import Optional

from loguru import logger

from ..spellings import fold
from .. import babepedia, stashbox, tpdb

TPDB_PAGE = re.compile(r"^https?://(?:www\.)?theporndb\.net/performers?/([A-Za-z0-9][A-Za-z0-9_-]{0,120})/?(?:[?#].*)?$", re.I)
UUID = r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})"


def _urls_in(obj, out: Optional[list] = None, depth: int = 0) -> list[str]:
    """Every http(s) address in a profile's links (a dict, a list, nested a little)."""
    out = [] if out is None else out
    if depth > 3:
        return out
    if isinstance(obj, str):
        if re.match(r"^https?://", obj, re.I):
            out.append(obj.strip())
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

    async def auto_link_sites(self, name: str, user: str = "auto") -> list[str]:
        """Follows the links between the sites for one name. -> what was linked (site labels)."""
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
                if not sb_id:
                    continue
                try:
                    await self.stashbox_link(name, box, sb_id, user, photos=True)
                except Exception as exc:  # noqa: BLE001 -- a site down, a profile gone: the others go on
                    logger.info("Performer '{}': {} page {} not linked: {}", name, box, sb_id, exc)
                    continue
                label = stashbox.BOXES[box]["label"]
                logger.info("Performer '{}' linked to {} {} (listed by another site)", name, label, sb_id)
                done.append(label)
                changed = True
            has_bp = (pid and self._bp_of(pid)) or key in self._perf_bp
            if not has_bp and key not in self._bp_unlinked():   # 3.15.0: Babepedia (read later)
                page = next((u for u in urls if babepedia.slug_of(u)), None)
                if page:
                    try:
                        self.babepedia_link(name, page, user, read=False)
                        done.append("Babepedia")
                        changed = True
                    except Exception as exc:  # noqa: BLE001
                        logger.info("Performer '{}': Babepedia page {} not linked: {}", name, page, exc)
            if not pid and row.get("status") != "skipped" and tpdb.configured():
                blocked = set(row.get("blocked") or [])
                for u in urls:
                    m = TPDB_PAGE.match(u)
                    if not m:
                        continue
                    ref = m.group(1)
                    try:
                        prof = await tpdb.performer(ref)
                    except tpdb.TPDBError as exc:
                        logger.info("Performer '{}': ThePornDB page {} not found: {}", name, ref, exc)
                        continue
                    if ref not in (str(prof.get("id")), str(prof.get("slug") or "")):
                        continue      # the address led somewhere else: not linked
                    if any(self._perf_by_id.get(b, {}).get("tpdb_id") == prof["id"] for b in blocked):
                        continue      # split off by you
                    try:
                        await self.link_performer(name, prof["id"])
                    except Exception as exc:  # noqa: BLE001
                        logger.info("Performer '{}': ThePornDB {} not linked: {}", name, prof["id"], exc)
                        continue
                    logger.info("Performer '{}' linked to ThePornDB {} (listed by FansDB / StashDB)", name, prof["id"])
                    done.append("ThePornDB")
                    changed = True
                    self._perf_load()
                    break
            if not changed:
                break
        return done

    async def auto_link_all(self) -> int:
        """Every performer in the library (daily job, start). -> links made."""
        self._perf_load()
        n = 0
        seen_profiles: set = set()
        for key, (name, _videos) in sorted(self._library_performer_names().items()):
            if self._shutting_down:
                break
            row = self._perf_names.get(key) or {}
            pid = row.get("performer_id") if row.get("status") == "linked" else None
            if pid:                       # a profile with several names: once
                if pid in seen_profiles:
                    continue
                seen_profiles.add(pid)
            if not self._known_urls(key):
                continue
            n += len(await self.auto_link_sites(name))
        return n
