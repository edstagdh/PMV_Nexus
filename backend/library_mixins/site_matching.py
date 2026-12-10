"""ThePornDB, FansDB and StashDB treated the same (3.17.0).

Before, ThePornDB was the automatic match (by name, with a review list) and FansDB / StashDB
were searched by hand only. Now every site with a key in Server Settings -> Credentials:
  - matches new library names by name in the daily "Match & refresh performers" job: one
    profile whose name or alias is exactly the name -> linked; several -> "to review" (the
    candidates kept to pick from); none -> "not found";
  - has the same actions on a performer's page and in Maintenance -> Performers: find / pick
    ("This is the one"), Wrong person? (pick another), Refresh, Unlink, "Not on <site>" (skip);
  - is counted the same way (linked, to review, not found, skipped, not looked up yet).
Not everyone is on every site, and not every install has every site's key: a performer is
"matched" when any site has them (performers_browse).

Storage stays as it was: ThePornDB's state in performer_names / performers, a FansDB / StashDB
link in performer_stashbox; the other states of FansDB / StashDB in performer_site_status.
Unlinking (any site) leaves that name alone on that site from then on ("skipped", the old
profile blocked) until you pick one again. The order the sites are listed in (Server Settings
-> Performers, settings.performers.site_order) decides whose details win a tie and whose
photos come first. Babepedia is read from its pages and keeps its own panel (babepedia_links.py).
"""
from __future__ import annotations

import asyncio
import time
from typing import Optional

from loguru import logger

from ..i18n import L
from .. import stashbox, tpdb
from ..spellings import fold

SITES = ("tpdb", "fansdb", "stashdb", "pmvstash")   # 3.17.7: + PMVStash
LABELS = {"tpdb": "ThePornDB", "fansdb": "FansDB", "stashdb": "StashDB", "pmvstash": "PMVStash"}
MAX_CANDIDATES = 8
STATUSES = ("linked", "review", "none", "skipped", "unchecked")


def site_label(site: str) -> str:
    return LABELS.get(site, site)


def _sb_candidate(c: dict) -> dict:
    """A FansDB / StashDB search result in the same shape as ThePornDB's (tpdb.slim)."""
    return {"site": c.get("box"), "id": c.get("id"), "name": c.get("name"), "disambiguation": c.get("disambiguation"),
            "image": c.get("image"), "aliases": c.get("aliases") or [], "gender": c.get("gender"),
            "birthday": c.get("birthday"), "birthplace": c.get("country"), "scenes": c.get("scenes"), "url": c.get("url")}


def _tpdb_candidate(c: dict) -> dict:
    return {"site": "tpdb", "id": c.get("tpdb_id"), "name": c.get("name"), "disambiguation": c.get("disambiguation"),
            "image": c.get("image"), "aliases": c.get("aliases") or [], "gender": c.get("gender"),
            "birthday": c.get("birthday"), "birthplace": c.get("birthplace"), "scenes": None, "url": c.get("url")}


class SiteMatchingMixin:
    _site_status: dict = {}       # (name_key, box) -> row of performer_site_status
    _pid_keys: dict = {}          # ThePornDB profile id -> its linked library name keys (_index_people)

    # ------------------------------------------------------------ basics
    def site_order(self) -> list[str]:
        return list(self.settings.performers.site_order)

    @staticmethod
    def site_configured(site: str) -> bool:
        return tpdb.configured() if site == "tpdb" else site in stashbox.BOXES and stashbox.configured(site)

    def _load_site_status(self) -> None:
        self._site_status = {(r["name_key"], r["box"]): r for r in self.db.site_status_rows()}

    def _index_people(self) -> None:
        """Profile id -> its names, once per call that looks at many names (not once per name)."""
        idx: dict = {}
        for k, r in self._perf_names.items():
            if r.get("status") == "linked" and r.get("performer_id"):
                idx.setdefault(r["performer_id"], []).append(k)
        self._pid_keys = idx

    def _person_keys(self, key: str) -> list[str]:
        """Every library name of the same person: the names linked to one ThePornDB profile."""
        row = self._perf_names.get(key)
        pid = row.get("performer_id") if row and row.get("status") == "linked" else None
        if not pid:
            return [key]
        return [key] + [k for k in self._pid_keys.get(pid, []) if k != key]

    def _sb_link_of(self, keys: list[str], box: str) -> Optional[dict]:
        for k in keys:
            r = self._perf_sb.get((k, box))
            if r:
                return r
        return None

    def site_state(self, key: str, site: str) -> dict:
        """{"site", "label", "configured", "status", "profile" (linked), "candidates" (review)} of one name."""
        keys = self._person_keys(key)
        out = {"site": site, "label": site_label(site), "configured": self.site_configured(site),
               "status": "unchecked", "profile": None, "candidates": []}
        if site == "tpdb":
            row = self._perf_names.get(key)
            p = self._perf_by_id.get(row["performer_id"]) if row and row.get("performer_id") else None
            if row and row.get("status") == "linked" and p:
                d = p.get("data") or {}
                out.update(status="linked", profile={"id": p["tpdb_id"], "name": p["name"], "fetched_at": p.get("fetched_at"),
                                                      "url": tpdb.SITE_URL + (d.get("slug") or p["tpdb_id"])})
            elif row:
                out.update(status=row["status"] if row["status"] in STATUSES else "unchecked",
                           candidates=[_tpdb_candidate(c) for c in row.get("candidates") or []])
            return out
        link = self._sb_link_of(keys, site)
        if link:
            try:
                url = stashbox.site_url(site, link["sb_id"])
            except stashbox.StashBoxError:
                url = None
            out.update(status="linked", profile={"id": link["sb_id"], "name": link["name"], "fetched_at": link.get("fetched_at"),
                                                  "url": url, "name_key": link["name_key"]})
            return out
        st = self._site_status.get((key, site))
        if st and st["status"] in ("review", "none", "skipped"):
            out.update(status=st["status"], candidates=list(st.get("candidates") or []))
        return out

    def site_states(self, key: str) -> list[dict]:
        self._perf_load()
        self._load_site_status()
        self._index_people()
        return [self.site_state(key, s) for s in self.site_order()]

    # ------------------------------------------------------------ actions (performer page, Maintenance)
    def _lib_key(self, name: str) -> str:
        self._load_site_status()
        self._index_people()
        key = fold(name)
        lib = self._library_performer_names()
        if key not in lib and key not in self._perf_names:
            key = self._key_for_shown_name(key, lib) or key
        return key

    def _check_site(self, site: str) -> None:
        if site not in SITES:
            raise ValueError(L("Unknown site"))
        if not self.site_configured(site):
            raise ValueError(L("No {site} API key (Server Settings → Credentials → {site})", site=site_label(site)))

    async def site_search(self, site: str, q: str) -> list[dict]:
        self._check_site(site)
        if site == "tpdb":
            return [_tpdb_candidate(c) for c in await self.search_tpdb(q)]
        return [_sb_candidate(c) for c in await self.stashbox_search(site, q)]

    async def site_link(self, name: str, site: str, profile_id: str, user: str) -> dict:
        """"This is the one": link the name to that profile (it replaces another one of that site)."""
        self._check_site(site)
        self._perf_load()
        key = self._lib_key(name)
        lib = self._library_performer_names()
        shown = lib[key][0] if key in lib else name
        if site == "tpdb":
            await self.link_performer(shown, profile_id)
            return {"ok": True, "site": site}
        st = self._site_status.get((key, site)) or {}
        if profile_id in (st.get("blocked") or []):   # picked by hand: not blocked any more
            self.db.set_site_status(key, site, st.get("status") or "review", st.get("candidates") or [],
                                    [b for b in st["blocked"] if b != profile_id])
        result = await self.stashbox_link(shown, site, profile_id, user)
        self.note_sb_unlinked(key, site, False)
        self.db.delete_site_status(key, site)
        self._load_site_status()
        return {**result, "site": site}

    def site_unlink(self, name: str, site: str) -> dict:
        """Unlink, and leave the name alone on that site (the profile blocked) until a pick by hand."""
        self._check_known(site)
        self._perf_load()
        key = self._lib_key(name)
        if site == "tpdb":
            row = self._perf_names.get(key)
            if not row or row.get("status") != "linked" or not row.get("performer_id"):
                raise ValueError(L("Not linked to {site}", site=site_label(site)))
            blocked = sorted({*(row.get("blocked") or []), row["performer_id"]})
            self._save_name(key, row["name"], status="skipped", performer_id=None, source="manual", candidates=[], blocked=blocked)
            logger.info("Performer name '{}' unlinked from ThePornDB", row["name"])
            return {"ok": True}
        link = self._sb_link_of(self._person_keys(key), site)
        if not link:
            raise ValueError(L("Not linked to {site}", site=site_label(site)))
        self.stashbox_unlink(link["name_key"], site)   # by its library name key (fold() leaves a key as it is)
        st = self._site_status.get((key, site)) or {}
        self.db.set_site_status(key, site, "skipped", [], sorted({*(st.get("blocked") or []), link["sb_id"]}))
        self._load_site_status()
        logger.info("Performer name '{}' unlinked from {}", name, site_label(site))
        return {"ok": True}

    def site_skip(self, name: str, site: str) -> dict:
        """"Not on <site>": leave the name alone there."""
        self._check_known(site)
        self._perf_load()
        key = self._lib_key(name)
        if site == "tpdb":
            lib = self._library_performer_names()
            self.skip_performer(lib[key][0] if key in lib else name)
            return {"ok": True}
        if self._sb_link_of(self._person_keys(key), site):
            raise ValueError(L("Linked to {site} -- unlink it instead", site=site_label(site)))
        st = self._site_status.get((key, site)) or {}
        self.db.set_site_status(key, site, "skipped", [], st.get("blocked") or [])
        self._load_site_status()
        return {"ok": True}

    async def site_refresh(self, name: str, site: str, user: str) -> dict:
        self._check_site(site)
        self._perf_load()
        key = self._lib_key(name)
        if site == "tpdb":
            row = self._perf_names.get(key)
            if not row or not row.get("performer_id"):
                raise ValueError(L("Not linked to {site}", site=site_label(site)))
            return await self.refresh_performer(row["performer_id"])
        link = self._sb_link_of(self._person_keys(key), site)
        if not link:
            raise ValueError(L("Not linked to {site}", site=site_label(site)))
        lib = self._library_performer_names()
        shown = lib[link["name_key"]][0] if link["name_key"] in lib else name
        return await self.stashbox_link(shown, site, link["sb_id"], link.get("linked_by") or user, photos=False)

    def _check_known(self, site: str) -> None:
        if site not in SITES:
            raise ValueError(L("Unknown site"))

    # ------------------------------------------------------------ matching by name (daily job)
    async def match_sites_by_name(self, retry_none: bool = False) -> dict:
        """FansDB / StashDB: every library name not linked there and not looked up yet (or, with
        retry_none, not found before). Returns {box: names looked up}. 3.17.3: the sites are
        looked up at the same time (each keeps its own gap between requests -- they're different
        servers), so the first pass over a big library takes about half as long."""
        self._perf_load()
        self._load_site_status()
        self._index_people()
        names = self._library_performer_names()
        unlinked = self._sb_unlinked()
        lists: dict[str, list] = {}
        for box in [s for s in self.site_order() if s != "tpdb"]:
            if not self.site_configured(box):
                continue
            todo = []
            people = set()   # one look-up per person (the name with the most videos), not per alias
            for key, (name, videos) in sorted(names.items(), key=lambda kv: -kv[1][1]):
                keys = self._person_keys(key)
                if len(keys) > 1:
                    if tuple(sorted(keys)) in people:
                        continue
                    people.add(tuple(sorted(keys)))
                if self._sb_link_of(keys, box) or box in (unlinked.get(key) or []):
                    continue
                st = self._site_status.get((key, box))
                if st and not (retry_none and st["status"] == "none"):
                    continue
                todo.append((key, name))
            if todo:
                lists[box] = todo
        state = {box: {"done": 0, "name": ""} for box in lists}

        def show() -> None:
            sites = " · ".join(f"{site_label(b)} {state[b]['done']}/{len(lists[b])}" for b in lists)
            self._perf_busy = f"Matching performers… {sites}"
            self._perf_step = {"stage": L("Looking up new names on {site}", site=" + ".join(site_label(b) for b in lists)),
                               "done": sum(st["done"] for st in state.values()), "total": sum(len(t) for t in lists.values()),
                               "detail": " · ".join(f"{site_label(b)}: {state[b]['name']}" for b in lists if state[b]["name"])}

        async def one_site(box: str) -> None:
            for key, name in lists[box]:
                if self._shutting_down:
                    break
                state[box]["name"] = name
                show()
                try:
                    await self._match_name_on(box, key, name, lib=names)
                except stashbox.StashBoxError as exc:
                    logger.warning("{}: looking up '{}' failed: {}", site_label(box), name, exc)
                    break   # the site isn't answering: the rest next time
                state[box]["done"] += 1
                await asyncio.sleep(0)
            show()
            logger.info("Matched {} of {} performer name(s) with {}", state[box]["done"], len(lists[box]), site_label(box))

        if lists:
            try:
                await asyncio.gather(*(one_site(b) for b in lists))
            finally:
                await self._perf_reload()   # 3.17.8: once at the end, not after each link
        return {box: state[box]["done"] for box in lists}

    async def _match_name_on(self, box: str, key: str, name: str, lib: Optional[dict] = None) -> str:
        st = self._site_status.get((key, box)) or {}
        blocked = set(st.get("blocked") or [])
        results = [r for r in await stashbox.search(box, name, limit=MAX_CANDIDATES + 2) if r.get("id") not in blocked]
        exact = [r for r in results if fold(r.get("name") or "") == key or key in {fold(a) for a in r.get("aliases") or []}]
        by_name = [r for r in exact if fold(r.get("name") or "") == key]
        pick = by_name[0] if len(by_name) == 1 else exact[0] if len(exact) == 1 else None
        if pick is not None:
            # photos: the photo check (on Tasks); 3.17.8: in a run (lib given) the tables are read again at its end
            await self.stashbox_link(name, box, pick["id"], "auto", photos=False, reload=lib is None, lib=lib)
            self.db.delete_site_status(key, box)
            self._load_site_status()
            return "linked"
        candidates = [_sb_candidate(r) for r in (exact or results)[:MAX_CANDIDATES]]
        status = "review" if candidates else "none"
        self.db.set_site_status(key, box, status, candidates, sorted(blocked))
        self._site_status[(key, box)] = {"name_key": key, "box": box, "status": status, "candidates": candidates,
                                         "blocked": sorted(blocked), "checked_at": time.time()}
        return status

    async def refresh_stale_site_links(self, force: bool = False) -> int:
        """FansDB / StashDB links older than refresh_days are read again (like ThePornDB's profiles).
        3.17.3: stashbox.BATCH profiles per request (was one request each)."""
        self._perf_load()
        limit = time.time() - self.settings.performers.refresh_days * 86400
        lib = self._library_performer_names()
        linked = [r for r in list(self._perf_sb.values())
                  if r["box"] in stashbox.BOXES and stashbox.configured(r["box"]) and r["name_key"] in lib]
        stale = []
        for box in stashbox.BOXES:   # 3.17.6: the oldest first, at most refresh_quota a run (performers.py)
            due = sorted((r for r in linked if r["box"] == box and (force or (r.get("fetched_at") or 0) < limit)),
                         key=lambda r: r.get("fetched_at") or 0)
            if due and not force:
                cap = self._refresh_cap(box, sum(1 for r in linked if r["box"] == box))
                if len(due) > cap:
                    logger.info("{}: {} profiles due to be read again -- the {} oldest now, the rest in the next runs",
                                site_label(box), len(due), cap)
                    due = due[:cap]
            stale += due
        try:
            return await self._refresh_site_rows(stale, lib)
        finally:
            if stale:
                await self._perf_reload()   # 3.17.8: once at the end, not after each profile

    async def _refresh_site_rows(self, stale: list, lib: dict) -> int:
        n = done = 0
        for box in stashbox.BOXES:
            rows = [r for r in stale if r["box"] == box]
            for start in range(0, len(rows), stashbox.BATCH):
                if self._shutting_down:
                    return n
                chunk = rows[start:start + stashbox.BATCH]
                self._perf_step = {"stage": L("Refreshing {site} profiles", site=site_label(box)), "done": done,
                                   "total": len(stale), "detail": chunk[0]["name"]}
                try:
                    found = await stashbox.performers(box, [r["sb_id"] for r in chunk])
                except stashbox.StashBoxError as exc:
                    logger.warning("Couldn't refresh {} profiles: {} -- the rest next time", site_label(box), exc)
                    break   # the site isn't answering
                for r in chunk:
                    done += 1
                    p = found.get(str(r["sb_id"]).lower())
                    if p is None:
                        logger.warning("Couldn't refresh the {} profile of {}: {} doesn't have it any more",
                                       site_label(box), r["name"], site_label(box))
                        continue
                    try:
                        await self.stashbox_link(lib[r["name_key"]][0], box, r["sb_id"], r.get("linked_by") or "auto",
                                                 photos=False, profile=p, reload=False, lib=lib)
                        n += 1
                        await asyncio.sleep(0)
                    except Exception as exc:  # noqa: BLE001 -- one profile mustn't stop the rest
                        logger.warning("Couldn't refresh the {} profile of {}: {}", site_label(box), r["name"], exc)
        if stale:
            logger.info("Refreshed {} of {} FansDB / StashDB profile(s)", n, len(stale))
        return n

    # ------------------------------------------------------------ Maintenance -> Performers
    def sites_overview(self) -> list[dict]:
        """Per site, in the set order: key set?, counts by status, the names waiting for a pick."""
        self._perf_load()
        self._load_site_status()
        self._index_people()
        lib = self._library_performer_names()
        out = []
        for site in self.site_order():
            counts = {s: 0 for s in STATUSES}
            review = []
            for key, (name, videos) in lib.items():
                st = self.site_state(key, site)
                counts[st["status"]] = counts.get(st["status"], 0) + 1
                if st["status"] == "review":
                    review.append({"name": name, "videos": videos, "candidates": st["candidates"]})
            review.sort(key=lambda r: -r["videos"])
            out.append({"site": site, "label": site_label(site), "configured": self.site_configured(site),
                        "counts": counts, "review": review[:200], "review_total": len(review)})
        return out
