"""Performers linked to their Babepedia page (3.15.0; reading it: backend/babepedia.py).

A link is per name (performer_babepedia), made by you on the performer page (FansDB / StashDB /
Babepedia panel) or by itself when ThePornDB, FansDB or StashDB list the page (site_links.py).
A link you removed isn't made again by itself (app_state "bp_unlinked"; linking by hand clears it).

What it gives, once read:
- Faces: every photo on the page and in its galleries (face_refs.py, _extra_ref_urls);
- the profile's photos: after ThePornDB's, FansDB's and StashDB's while there's room (up to 10),
  by the same rules (portrait, no duplicates, one face): the profile photos, the uploads, then
  the portrait photos of the galleries (performer_photos.py); for a name without a profile they
  are added as its photos ("Babepedia");
- Choose photos: all of them (photo_picks.py, _extra_choice_urls).

Reading: right after linking (in the background), then with the daily performer job and at
start -- a new link, a page read more than REREAD_DAYS ago, or one that failed / asked for a
browser check more than RETRY_HOURS ago; at most PER_RUN pages a run.
"""
from __future__ import annotations

import asyncio
import hashlib
import time
from typing import Optional

from loguru import logger

from ..i18n import L
from ..spellings import fold
from .. import babepedia
from .performers import PerformerError, _safe_photo_name

REREAD_DAYS = 30
RETRY_HOURS = 24
PER_RUN = 15


def bp_prefix(key: str) -> str:
    return "bp-" + hashlib.sha1(key.encode()).hexdigest()[:10]


class BabepediaMixin:
    _bp_tasks: set = set()

    # ---------------------------------------------------------------- state (performers._perf_load)
    def _load_babepedia(self, names: dict, by_id: dict) -> None:
        import json
        rows = {}
        for r in self.db.performer_babepedia_rows():
            try:
                r["data"] = json.loads(r["data"] or "{}")
            except ValueError:
                r["data"] = {}
            rows[r["name_key"]] = r
        folder = self.performer_photos_dir()
        photos: dict = {}
        for key, r in sorted(rows.items()):
            nrow = names.get(key)
            pid = nrow.get("performer_id") if nrow and nrow.get("status") == "linked" else None
            if pid not in by_id or pid in photos:
                continue           # one Babepedia page per profile: the first name's
            photos[pid] = [str(folder / n) for n in (r["data"].get("photos") or []) if _safe_photo_name(n) and (folder / n).is_file()]
        self._perf_bp = rows
        self._perf_bp_photos = photos

    def _bp_of(self, owner: str) -> Optional[tuple[str, dict]]:
        """(name key, row) of the Babepedia link of a profile (any of its names) or of a local id."""
        if owner in self._perf_by_id:
            keys = sorted(k for k, r in self._perf_names.items() if r.get("performer_id") == owner and r.get("status") == "linked")
        else:
            named = self._local_name(owner)
            keys = [named[0]] if named else []
        for k in keys:
            if k in self._perf_bp:
                return k, self._perf_bp[k]
        return None

    @staticmethod
    def _bp_urls(row: dict, display: bool = False) -> list[str]:
        """Its photos: the profile's, the uploads, the galleries' (display: portrait ones only)."""
        d = row.get("data") or {}
        urls = list(d.get("profile") or []) + list(d.get("uploads") or [])
        for g in d.get("galleries") or []:
            urls += [i["url"] for i in g.get("images") or [] if isinstance(i, dict) and (i.get("portrait") or not display)]
        return [u for u in dict.fromkeys(urls) if isinstance(u, str) and babepedia.picture_url(u) == u]

    def _extra_ref_urls(self, pid: str) -> list[tuple[str, str]]:
        """face_refs.py: every Babepedia photo of the performer but those shown (read from their files)."""
        found = self._bp_of(pid)
        if not found:
            return []
        tried = (found[1].get("data") or {}).get("tried") or {}
        shown = "kept" if pid not in self._perf_picks else None
        return [("babepedia", u) for u in self._bp_urls(found[1]) if tried.get(u) != shown]

    def _extra_choice_urls(self, owner: str) -> list[tuple[str, str]]:
        """photo_picks.py: Choose photos lists them all (a landscape one can be cropped)."""
        found = self._bp_of(owner)
        return [("babepedia", u) for u in self._bp_urls(found[1])] if found else []

    def _bp_info(self, keys: list[str]) -> Optional[dict]:
        """For the performer page."""
        for k in keys:
            r = self._perf_bp.get(k)
            if r:
                d = r.get("data") or {}
                return {"name_key": k, "url": babepedia.page_url(r["slug"]), "slug": r["slug"], "status": r["status"],
                        "note": r.get("note"), "checked_at": r.get("checked_at"), "read_at": d.get("read_at"),
                        "photos": len(self._bp_urls(r)), "galleries": len(d.get("galleries") or [])}
        return None

    # ---------------------------------------------------------------- linking
    def _bp_unlinked(self) -> list:
        v = self.db.get_app_state("bp_unlinked", [])
        return v if isinstance(v, list) else []

    def _note_bp_unlinked(self, key: str, unlinked: bool) -> None:
        keys = set(self._bp_unlinked())
        keys = keys | {key} if unlinked else keys - {key}
        self.db.set_app_state("bp_unlinked", sorted(keys))

    def babepedia_link(self, name: str, url: str, user: str, *, read: bool = True) -> dict:
        """Links a name to its Babepedia page (by hand, or by site_links.py with user "auto").
        The page is read in the background (read=True) or by the next run of babepedia_all."""
        self._perf_load()
        slug = babepedia.slug_of(url)
        if not slug:
            raise PerformerError(L("Not a Babepedia performer page (https://www.babepedia.com/babe/…)"))
        key = fold(name)
        if key not in self._library_performer_names() and key not in self._perf_names:
            raise PerformerError(L('Performer not found'), 404)
        old = self._perf_bp.get(key)
        if old and old["slug"] == slug:
            row = old
        else:
            if old:
                self._remove_sb_photo_files((old.get("data") or {}).get("photos") or [])
            row = {"name_key": key, "slug": slug, "data": {}, "status": "new", "note": None, "checked_at": None,
                   "linked_by": user, "linked_at": time.time()}
            self.db.set_performer_babepedia(row)
        if user != "auto":
            self._note_bp_unlinked(key, False)
        self._perf_load(force=True)
        logger.info("Performer '{}' linked to Babepedia {} by {}", name, slug, user)
        if read:
            task = asyncio.get_running_loop().create_task(self.read_babepedia(key))
            self._bp_tasks.add(task)
            task.add_done_callback(self._bp_tasks.discard)
        return {"ok": True, "url": babepedia.page_url(slug), "slug": slug}

    def babepedia_unlink(self, name: str) -> dict:
        """Forgets the link; the photos it added to a profile go with it (a name without a profile
        keeps them as its own, like FansDB / StashDB)."""
        self._perf_load()
        key = fold(name)
        keys = [key]
        row = self._perf_names.get(key)
        if row and row.get("performer_id"):
            keys += [k for k, r in self._perf_names.items() if r.get("performer_id") == row["performer_id"]]
        gone = False
        for k in dict.fromkeys(keys):
            r = self._perf_bp.get(k)
            if r and self.db.delete_performer_babepedia(k):
                self._remove_sb_photo_files((r.get("data") or {}).get("photos") or [])
                self._note_bp_unlinked(k, True)
                gone = True
        if not gone:
            raise PerformerError(L("Not linked to Babepedia"), 404)
        self._perf_load(force=True)
        logger.info("Performer '{}' unlinked from Babepedia", name)
        return {"ok": True}

    # ---------------------------------------------------------------- reading
    async def read_babepedia(self, key: str) -> str:
        """Reads one linked page (and its galleries), then fills the photos. -> its status."""
        self._perf_load()
        row = self._perf_bp.get(key)
        if not row:
            return "gone"
        try:
            got = await babepedia.read_performer(babepedia.page_url(row["slug"]))
            status, note = "ok", None
        except babepedia.Challenged as exc:
            got, status, note = None, "challenged", str(exc)
        except babepedia.BabepediaError as exc:
            got, status, note = None, "error", str(exc)
        self._perf_load()
        row = self._perf_bp.get(key)
        if not row:                       # unlinked meanwhile
            return "gone"
        data = dict(row.get("data") or {})
        if got:
            data.update({k: got[k] for k in ("name", "profile", "uploads", "galleries", "read_at")})
        self.db.set_performer_babepedia({**row, "data": data, "status": status, "note": note, "checked_at": time.time()})
        self._perf_load(force=True)
        if status != "ok":
            logger.info("Babepedia page of '{}' not read: {}", row["slug"], note)
            return status
        logger.info("Babepedia page of '{}' read: {} photos, {} galleries", row["slug"], len(self._bp_urls(self._perf_bp[key])),
                    len(data.get("galleries") or []))
        try:
            nrow = self._perf_names.get(key) or {}
            pid = nrow.get("performer_id") if nrow.get("status") == "linked" else None
            if pid in self._perf_by_id:
                await self.fill_profile_photos(pid)
            else:
                await self.fill_local_photos(key)
        except Exception:  # noqa: BLE001 -- the photo check tries again later
            logger.exception("Photos from Babepedia not filled for '{}'", row["slug"])
        return status

    def _bp_due(self) -> list[str]:
        now = time.time()
        due = []
        for k, r in sorted(self._perf_bp.items(), key=lambda kr: kr[1].get("checked_at") or 0):
            last = r.get("checked_at") or 0
            if (r["status"] == "new" or (r["status"] == "ok" and now - last > REREAD_DAYS * 86400)
                    or (r["status"] in ("challenged", "error") and now - last > RETRY_HOURS * 3600)):
                due.append(k)
        return due[:PER_RUN]

    async def babepedia_all(self) -> int:
        """Daily job / start: the pages due (see above). -> how many were read."""
        self._perf_load()
        n = 0
        for key in self._bp_due():
            if self._shutting_down:
                break
            if await self.read_babepedia(key) == "challenged":
                break                      # it asks for a browser check: the rest wait too
            n += 1
        return n
