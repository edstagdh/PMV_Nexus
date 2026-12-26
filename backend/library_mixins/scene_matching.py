"""Videos matched with PMVStash scenes (3.17.7).

PMVStash (pmvstash.org) is a stash-box -- the same software as StashDB / FansDB -- for PMVs. Every
scene there links to its PMVHaven page, and PMVHaven's perceptual hashes (sidecar "phash") are
StashBox-compatible, so a video is matched by itself in two ways only:
  - its PMVHaven link: a scene whose addresses hold the video's PMVHaven id;
  - its perceptual hash: exactly one scene within PHASH_MAX bits whose length agrees
    (max(2 s, 2 %), as re-encodes are checked).
Anything else -- two scenes, the link and the hash pointing at different scenes, a scene that
links another PMVHaven video, lengths that differ -- goes to "To review" (Maintenance -> PMVStash
and the video page). Searching by title (lengths shown) and linking a pasted scene are by hand only.

A match that isn't exact (hash difference above 0, or lengths more than a second apart) is
applied and reported: one notification per run ("scenes:inexact", resolved once each one is
looked at -- "Looks right" -- or undone).

A linked scene adds its tags and performers on top of the video's own (LibraryItem.meta_values:
a tag you remove by hand isn't added again), fills the title, date, description and creator
only where the video has none, and links its performers to their PMVStash profiles (by id, no
name guessing). Undoing a match takes that back and leaves the video alone from then on (the
scene blocked); picking a scene by hand undoes that.

3.17.10: "Prefer PMVStash's" (Server Settings -> PMVStash, or an upload's own choice, kept in
LibraryItem.stash_prefer): the scene's title / description / date / studio (creator) are used
instead of PMVHaven's (models.LibraryItem.meta_prefer; your own edits still win) -- for a match
picked by hand, an exact one, or one marked "Looks right". A video that isn't from PMVHaven
(an upload) gets the scene's cover as its thumbnail on the same terms, unless you picked one.
Undoing the match puts back both.

Rows: library.db video_scenes. Daily Scheduler job "Match videos with PMVStash" (scene_match):
videos not looked up yet, "not found" ones again after RECHECK_DAYS, linked scenes read again
after the performers' refresh_days (capped like the performer refresh, 3.17.6).
"""
from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Optional

from loguru import logger

from ..config import get_settings
from ..i18n import L
from .. import activity, notifications, stashbox
from ..media_tools import phash_hamming_distance
from ..spellings import fold
from ..video_meta import ID_RE
from ._helpers import parse_duration_seconds

BOX = "pmvstash"
PHASH_MAX = 8          # PMVHaven: up to ~8 bits often means a re-encode, crop or small edit
RECHECK_DAYS = 14      # "not found" looked up again (PMVStash keeps growing)
NOTICE_REF = "scenes:inexact"
MATCH_JOB = "scene_match"
_REFRESH_SITE = "pmvstash_scenes"   # performers._refresh_cap's key for the linked scenes
_HEX = set("0123456789abcdef")


class SceneError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def length_tolerance(seconds: Optional[int]) -> float:
    return max(2.0, 0.02 * (seconds or 0))


def pmv_ids_in(urls: list[str]) -> set[str]:
    return {m.group(1).lower() for u in urls if "pmvhaven" in u.lower() and (m := ID_RE.search(u))}


class SceneMatchingMixin:
    _scene_busy: bool = False
    _scene_step: dict = {}

    # ------------------------------------------------------------ what a video has
    def _video_pmv_id(self, item) -> Optional[str]:
        if (item.site or "pmvhaven") != "pmvhaven":
            return None
        m = ID_RE.search(item.url or "")
        return m.group(1).lower() if m else None

    @staticmethod
    def _video_phashes(item) -> list[str]:
        """PMVHaven's own hash of the file it hosts (the sidecar) first, then ours of the file on disk."""
        out = []
        if item.metadata_path:
            try:
                data = json.loads(Path(item.metadata_path).read_text(encoding="utf-8"))
                out.append(data.get("phash") if isinstance(data, dict) else None)
            except (OSError, ValueError):
                pass
        out.append(item.local_phash)
        clean = []
        for h in out:
            h = str(h or "").strip().lower()
            if 1 <= len(h) <= 16 and set(h) <= _HEX and h not in clean:
                clean.append(h)
        return clean

    @staticmethod
    def _video_seconds(item) -> Optional[int]:
        return parse_duration_seconds(item.tech_duration)

    def _scene_judge(self, item, slim: dict, hashes: Optional[list[str]] = None) -> dict:
        """{"distance": closest hash difference | None, "duration_diff": seconds | None, "exact": bool}."""
        hashes = self._video_phashes(item) if hashes is None else hashes
        dists = [d for a in hashes for b in slim.get("phashes") or [] if (d := phash_hamming_distance(a, b)) is not None]
        dist = min(dists) if dists else None
        ours, theirs = self._video_seconds(item), slim.get("duration")
        diff = abs(ours - theirs) if ours and theirs else None
        return {"distance": dist, "duration_diff": diff,
                "exact": (dist is None or dist == 0) and (diff is None or diff <= 1)}

    # ------------------------------------------------------------ rows
    def _scene_rows(self) -> dict[str, dict]:
        return {r["item_id"]: r for r in self.db.video_scene_rows(BOX)}

    def forget_video_scene(self, video_id: str) -> None:
        try:
            self.db.delete_video_scene(video_id)
        except Exception:  # noqa: BLE001 -- a removal must not fail on this
            logger.opt(exception=True).warning("Couldn't forget the PMVStash match of [{}]", video_id)

    @staticmethod
    def _inexact(row: dict) -> bool:
        if row.get("status") != "linked" or row.get("confirmed") or row.get("matched_by") == "manual":
            return False
        d, diff = row.get("distance"), row.get("duration_diff")
        return bool((d is not None and d > 0) or (diff is not None and diff > 1)
                    or (row.get("matched_by") == "phash" and diff is None))

    def scenes_inexact_open(self) -> int:
        return sum(1 for r in self._scene_rows().values() if self._inexact(r) and r["item_id"] in self._items)

    def _check_scene_box(self) -> None:
        if not stashbox.configured(BOX):
            raise SceneError(L("No {site} API key (Server Settings → Credentials → {site})", site="PMVStash"))

    # ------------------------------------------------------------ applying a scene to a video
    # ------------------------------------------------------------ 3.17.10: preferred details, cover
    def _prefer_fields(self, item) -> list[str]:
        return list(item.stash_prefer) if item.stash_prefer is not None else list(self.settings.pmvstash.prefer)

    def _trusted(self, row: dict) -> bool:
        """A match safe to take details from: picked by hand, exact, or looked at."""
        return row.get("status") == "linked" and not self._inexact(row)

    def _set_prefer(self, item, slim: Optional[dict], trusted: bool) -> bool:
        """item.meta_prefer from the scene (the save applies it) -> changed?"""
        values = {}
        if slim and trusted:
            scene = {"title": slim.get("title"), "description": slim.get("details"), "upload_date": slim.get("date"),
                     "creator": slim.get("studio")}
            values = {f: str(scene[f]).strip() for f in self._prefer_fields(item) if str(scene.get(f) or "").strip()}
        if values != item.meta_prefer:
            item.meta_prefer = values
            return True
        return False

    async def _scene_cover(self, item, slim: Optional[dict], trusted: bool) -> None:
        """A video not from PMVHaven gets the scene's cover unless its thumbnail was picked by hand;
        it goes back to its own when the match doesn't hold any more."""
        try:
            if item.site == "local" and trusted and slim and slim.get("image") and item.thumbnail_source == "original":
                await self.set_thumbnail(item.id, "pmvstash")
            elif item.thumbnail_source == "pmvstash" and not (trusted and slim):
                await self.set_thumbnail(item.id, "original")
        except Exception as exc:  # noqa: BLE001 -- the match holds without the picture
            logger.warning("PMVStash cover for '{}' [{}]: {}", item.title, item.id, exc)

    async def reapply_scene_preferences(self, ids: Optional[list[str]] = None) -> int:
        """After "Prefer PMVStash's" changed (or a match was looked at): every matched video
        follows. -> how many changed."""
        rows = self._scene_rows()
        targets = [r for r in rows.values() if (ids is None or r["item_id"] in ids)]
        changed = []
        async with activity.track("scene_prefer", L("Applying PMVStash's details"),
                                  progress=lambda: {"done": len(changed), "total": len(targets)}):
            async with self._lock:
                for r in targets:
                    item = self._items.get(r["item_id"])
                    if item is not None and self._set_prefer(item, r.get("data") if r["status"] == "linked" else None,
                                                             self._trusted(r)):
                        item.touch()
                        changed.append(item)
                for n in range(0, len(changed), 200):
                    self.db.save_items(changed[n:n + 200])
                    await asyncio.sleep(0)
        logger.info("PMVStash's preferred details applied: {} video(s) changed", len(changed))
        return len(changed)

    async def _apply_scene(self, item, slim: dict, *, matched_by: str, judged: dict, user: str,
                           confirmed: bool = False, blocked: Optional[list] = None) -> None:
        trusted = self._trusted({"status": "linked", "matched_by": matched_by, "confirmed": confirmed, **judged})
        async with self._lock:
            if item.id not in self._items:
                return
            self._set_prefer(item, slim, trusted)   # 3.17.10
            item.meta_values.setdefault("tags", {})[BOX] = list(slim.get("tags") or [])
            item.meta_values.setdefault("performers", {})[BOX] = list(dict.fromkeys(p["name"] for p in slim.get("performers") or []))
            filled = []
            if not (item.title or "").strip() and slim.get("title"):
                item.title = slim["title"]
                filled.append("title")
            if not item.upload_date and slim.get("date"):
                item.upload_date = slim["date"]
                filled.append("date")
            if not (item.description or "").strip() and slim.get("details") and "description" not in item.user_edits:
                item.description = slim["details"]
                filled.append("description")
            if not item.creators and "creators" not in item.user_edits and slim.get("studio"):
                item.creators = [slim["studio"]]
                filled.append("creator")
            item.touch()
            self.db.save_item(item)
        self.db.set_video_scene(item.id, BOX, status="linked", scene_id=slim["id"], matched_by=matched_by,
                                distance=judged.get("distance"), duration_diff=judged.get("duration_diff"),
                                confirmed=confirmed, data=slim, blocked=blocked or [], linked_by=user)
        logger.info("Video '{}' [{}] matched with PMVStash scene {} ({}; hash difference {}, length difference {}){}{}",
                    item.title, item.id, slim["id"], matched_by, judged.get("distance"), judged.get("duration_diff"),
                    f"; filled {', '.join(filled)}" if filled else "",
                    f"; PMVStash's used for {', '.join(item.meta_prefer)}" if item.meta_prefer else "")
        await self._scene_cover(item, slim, trusted)

    async def _take_scene_back(self, item) -> None:
        async with self._lock:
            changed = self._set_prefer(item, None, False)   # 3.17.10: PMVHaven's details back
            for field in ("tags", "performers"):
                if BOX in (item.meta_values.get(field) or {}):
                    item.meta_values[field].pop(BOX)
                    if not item.meta_values[field]:
                        item.meta_values.pop(field)
                    changed = True
            if changed and item.id in self._items:
                item.touch()
                self.db.save_item(item)
        await self._scene_cover(item, None, False)

    async def _link_scene_performers(self, scenes: list[dict]) -> int:
        """The scenes' performers linked to their PMVStash profiles -- by id, only names in the
        library not linked to PMVStash yet and not left alone there. -> how many linked."""
        if not scenes:
            return 0
        self._perf_load()
        self._load_site_status()
        self._index_people()
        lib = self._library_performer_names()
        unlinked = self._sb_unlinked()
        want: dict[str, tuple[str, str]] = {}   # key -> (name, profile id)
        for s in scenes:
            for p in s.get("performers") or []:
                key = fold(p.get("name") or "")
                if not key or key not in lib or key in want or BOX in (unlinked.get(key) or []):
                    continue
                if self._sb_link_of(self._person_keys(key), BOX):
                    continue
                st = self._site_status.get((key, BOX)) or {}
                if st.get("status") == "skipped" or p["id"] in (st.get("blocked") or []):
                    continue
                want[key] = (lib[key][0], p["id"])
        if not want:
            return 0
        # 3.17.8: this step's own progress (it showed the step before's 100 % all along)
        self._scene_step.update(stage=L("Reading the performers' PMVStash profiles"), done=0, total=len(want), detail=None)
        try:
            profiles = await stashbox.performers(BOX, [pid for _n, pid in want.values()])
        except stashbox.StashBoxError as exc:
            logger.warning("PMVStash: the scenes' performers couldn't be read: {}", exc)
            return 0
        n = 0
        self._scene_step.update(stage=L("Linking performers"), done=0, total=len(want))
        try:
            for key, (name, pid) in want.items():
                self._scene_step.update(done=self._scene_step.get("done", 0) + 1, detail=name)
                p = profiles.get(pid.lower())
                if p is None:
                    continue
                try:   # the performer tables are read again once, at the end (not after each link)
                    await self.stashbox_link(name, BOX, pid, "auto", photos=False, profile=p, reload=False, lib=lib)
                    self.db.delete_site_status(key, BOX)
                    n += 1
                except Exception as exc:  # noqa: BLE001 -- one performer mustn't stop the rest
                    logger.warning("PMVStash: couldn't link performer {}: {}", name, exc)
                await asyncio.sleep(0)   # the app keeps answering between links
        finally:
            await self._perf_reload()
        self._load_site_status()
        if n:
            logger.info("PMVStash: linked {} performer(s) from matched scenes", n)
        return n

    # ------------------------------------------------------------ deciding
    def _decide(self, item, by_link: list[dict], by_hash: list[dict], blocked: set, hashes: Optional[list[str]] = None) -> dict:
        """-> {"status": linked | review | none, "scene", "matched_by", "judged", "candidates"}."""
        pid = self._video_pmv_id(item)
        hashes = self._video_phashes(item) if hashes is None else hashes
        link_hits = {s["id"]: s for s in by_link if s["id"] not in blocked and pid and pid in pmv_ids_in(s.get("urls") or [])}
        hash_hits = {}
        for s in by_hash:
            if s["id"] in blocked:
                continue
            j = self._scene_judge(item, s, hashes)
            if j["distance"] is not None and j["distance"] <= PHASH_MAX:
                hash_hits[s["id"]] = s

        def candidates(*groups) -> list[dict]:
            seen: dict = {}
            for g in groups:
                for s in g.values():
                    seen.setdefault(s["id"], {**s, **self._scene_judge(item, s, hashes)})
            return list(seen.values())[:8]

        if link_hits:
            if len(link_hits) == 1:
                s = next(iter(link_hits.values()))
                if hash_hits and s["id"] not in hash_hits:   # the hash says another scene
                    return {"status": "review", "candidates": candidates(link_hits, hash_hits)}
                return {"status": "linked", "scene": s, "matched_by": "link", "judged": self._scene_judge(item, s, hashes)}
            return {"status": "review", "candidates": candidates(link_hits, hash_hits)}
        if hash_hits:
            if len(hash_hits) == 1:
                s = next(iter(hash_hits.values()))
                j = self._scene_judge(item, s, hashes)
                other_pmv = pid and (ids := pmv_ids_in(s.get("urls") or [])) and pid not in ids
                if not other_pmv and (j["duration_diff"] is None or j["duration_diff"] <= length_tolerance(self._video_seconds(item))):
                    return {"status": "linked", "scene": s, "matched_by": "phash", "judged": j}
            return {"status": "review", "candidates": candidates(hash_hits)}
        return {"status": "none"}

    async def _settle(self, item, decision: dict, row: Optional[dict], user: str = "auto") -> str:
        blocked = list((row or {}).get("blocked") or [])
        status = decision["status"]
        if status == "linked":
            await self._apply_scene(item, decision["scene"], matched_by=decision["matched_by"], judged=decision["judged"],
                                    user=user, blocked=blocked)
        else:
            if row and row.get("status") == "linked":
                await self._take_scene_back(item)
            self.db.set_video_scene(item.id, BOX, status=status, candidates=decision.get("candidates") or [], blocked=blocked)
        return status

    # ------------------------------------------------------------ the run (daily job, Maintenance, a video)
    def _scene_todo(self, rows: dict, ids: Optional[list[str]], again: bool) -> list:
        now = time.time()
        out = []
        for item in self._items.values():
            if item.status != "done" or (ids is not None and item.id not in ids):
                continue
            r = rows.get(item.id)
            if r is None:
                out.append(item)
            elif r["status"] == "none" and (again or ids is not None or now - (r.get("checked_at") or 0) > RECHECK_DAYS * 86400):
                out.append(item)
            elif r["status"] == "review" and (again or ids is not None):
                out.append(item)
            elif r["status"] == "unlinked" and ids is not None:   # looked up by hand (blocked scenes stay out)
                out.append(item)
        return out

    async def match_scenes(self, ids: Optional[list[str]] = None, again: bool = False) -> dict:
        """Looks up videos not matched yet. ids: only these (a video's "Match now"; then a review
        is looked at again too); again: "not found" and "to review" ones too. Linked and undone
        ones are left as they are."""
        self._check_scene_box()
        rows = self._scene_rows()
        todo = self._scene_todo(rows, ids, again)
        step = {"stage": L("Looking up perceptual hashes"), "done": 0, "total": len(todo)}
        self._scene_step = step
        results = {"linked": 0, "review": 0, "none": 0, "inexact": 0, "performers": 0, "refreshed": 0}
        by_hash: dict[str, list] = {}
        # the metadata files are read in a worker thread (thousands of them, maybe on a slow disk),
        # once per run -- not on the app's main loop, and not again for each comparison
        all_hashes = await asyncio.to_thread(lambda: {i.id: self._video_phashes(i) for i in todo})
        hashed = [(i, h) for i in todo if (h := all_hashes.get(i.id))]
        for n in range(0, len(hashed), stashbox.FP_BATCH):
            if self._shutting_down:
                return results
            chunk = hashed[n:n + stashbox.FP_BATCH]
            found = await stashbox.scenes_by_fingerprints(BOX, [h for _i, h in chunk])
            for (item, _h), scenes in zip(chunk, found):
                by_hash[item.id] = [stashbox.scene_slim(BOX, s) for s in scenes]
            step["done"] = min(len(todo), n + len(chunk))
        step.update(stage=L("Looking up PMVHaven links"), done=0)
        applied: list[dict] = []
        for item in todo:
            if self._shutting_down:
                break
            step["detail"] = item.title
            row = rows.get(item.id)
            blocked = set((row or {}).get("blocked") or [])
            pid = self._video_pmv_id(item)
            hits = by_hash.get(item.id) or []
            by_link: list = []
            if pid and not any(pid in pmv_ids_in(s.get("urls") or []) for s in hits if s["id"] not in blocked):
                by_link = [stashbox.scene_slim(BOX, s) for s in await stashbox.scenes_by_url(BOX, pid)]
            else:   # the hash's scene already links this video
                by_link = [s for s in hits if pid and pid in pmv_ids_in(s.get("urls") or [])]
            decision = self._decide(item, by_link, hits, blocked, all_hashes.get(item.id) or [])
            status = await self._settle(item, decision, row)
            results[status] += 1
            if status == "linked":
                applied.append(decision["scene"])
                if self._inexact({"status": "linked", "matched_by": decision["matched_by"], **decision["judged"]}):
                    results["inexact"] += 1
            step["done"] += 1
            await asyncio.sleep(0)   # videos matched by hash alone make no request: let the app answer
        results["performers"] = await self._link_scene_performers(applied)
        if ids is None:
            results["refreshed"] = await self._refresh_linked_scenes(rows)
        self._notify_inexact(results["inexact"])
        logger.info("PMVStash: {} video(s) looked up -- {} matched ({} not exact), {} to review, {} not found; "
                    "{} performer(s) linked, {} scene(s) read again", len(todo), results["linked"], results["inexact"],
                    results["review"], results["none"], results["performers"], results["refreshed"])
        return results

    async def _refresh_linked_scenes(self, rows: dict) -> int:
        """Linked scenes older than the performers' refresh_days are read again (oldest first, capped)."""
        limit = time.time() - self.settings.performers.refresh_days * 86400
        linked = [r for r in rows.values() if r["status"] == "linked" and r.get("scene_id") and r["item_id"] in self._items]
        due = sorted((r for r in linked if (r.get("checked_at") or 0) < limit), key=lambda r: r.get("checked_at") or 0)
        if not due:
            return 0
        due = due[:self._refresh_cap(_REFRESH_SITE, len(linked))]
        self._scene_step.update(stage=L("Reading matched scenes again"), done=0, total=len(due), detail=None)
        try:
            found = await stashbox.scenes(BOX, [r["scene_id"] for r in due])
        except stashbox.StashBoxError as exc:
            logger.warning("PMVStash: matched scenes couldn't be read again: {}", exc)
            return 0
        n = 0
        fresh = []
        for r in due:
            item = self._items.get(r["item_id"])
            s = found.get(str(r["scene_id"]).lower())
            if item is None:
                continue
            if s is None:
                logger.warning("PMVStash: scene {} of '{}' isn't there any more -- kept as it was", r["scene_id"], item.title)
                self.db.set_video_scene(item.id, BOX, **{**r, "checked_at": time.time()})
                continue
            slim = stashbox.scene_slim(BOX, s)
            judged = await asyncio.to_thread(self._scene_judge, item, slim)   # reads the metadata file
            await self._apply_scene(item, slim, matched_by=r.get("matched_by") or "link", judged=judged,
                                    user=r.get("linked_by") or "auto", confirmed=r.get("confirmed", False), blocked=r.get("blocked"))
            fresh.append(slim)
            n += 1
            self._scene_step["done"] = n
            await asyncio.sleep(0)
        await self._link_scene_performers(fresh)
        return n

    def _notify_inexact(self, new: int) -> None:
        open_now = self.scenes_inexact_open()
        if not open_now:
            notifications.resolve(NOTICE_REF)
            return
        if new:
            notifications.resolve(NOTICE_REF)   # one open notice, with the count of now
            notifications.notify("job", "warning", L("{n} PMVStash matches aren't exact", n=open_now),
                                 L("Matched by a perceptual hash that differs a little, or lengths that differ. "
                                   "Check them in Maintenance → PMVStash: “Looks right” or “Undo”."),
                                 link="/admin/portal/maintenance", ref=NOTICE_REF)

    async def run_scene_match(self, source: Optional[str] = None, again: bool = False) -> dict:
        """Scheduler job "Match videos with PMVStash" (also Maintenance → Match now; again: the
        "not found" and "to review" ones looked up again too)."""
        if not stashbox.configured(BOX):
            logger.info("PMVStash: no API key -- videos not matched")
            return {"skipped": L("No PMVStash API key")}
        if self._scene_busy:
            from .core import JobBlockedError
            raise JobBlockedError(L("Matching with PMVStash is already running"))
        self._scene_busy = True
        try:
            async with activity.track(MATCH_JOB, L("Matching videos with PMVStash"), progress=lambda: dict(self._scene_step),
                                      stop=True, source=source or "manual") as act:
                try:
                    res = await self.match_scenes(again=again)
                except stashbox.StashBoxError as exc:
                    raise SceneError(str(exc), 502) from None
                fp = await self.send_auto_fingerprints()   # 4.3.0: only when switched on
                if act.kind == MATCH_JOB:
                    act.summary = L("{linked} matched ({inexact} not exact), {review} to review, {none} not found, "
                                    "{performers} performers linked", **res)
                    if fp.get("sent"):
                        act.summary += " · " + L("fingerprints of {n} sent", n=fp["sent"])
                if fp.get("sent"):
                    res["fingerprints_sent"] = fp["sent"]
                return res
        finally:
            self._scene_busy = False
            self._scene_step = {}

    def scene_job(self) -> Optional[dict]:
        return next((j for j in self.db.list_scheduled_jobs() if j.get("system_key") == MATCH_JOB), None)

    # ------------------------------------------------------------ a video's page
    def _item_or_raise(self, video_id: str):
        item = self._items.get(video_id)
        if not item or item.status == "merged":
            raise SceneError(L("Not found"), 404)
        return item

    def scene_state(self, video_id: str) -> dict:
        item = self._item_or_raise(video_id)
        row = self._scene_rows().get(video_id) or {}
        hashes = self._video_phashes(item)
        out = {"box": BOX, "label": "PMVStash", "configured": stashbox.configured(BOX),
               "status": row.get("status") or "unchecked", "matched_by": row.get("matched_by"),
               "distance": row.get("distance"), "duration_diff": row.get("duration_diff"),
               "confirmed": bool(row.get("confirmed")), "inexact": self._inexact(row) if row else False,
               "checked_at": row.get("checked_at"), "linked_by": row.get("linked_by"),
               "scene": row.get("data") if row.get("status") == "linked" else None,
               "candidates": [{**c, **self._scene_judge(item, c, hashes)} for c in row.get("candidates") or []]
               if row.get("status") == "review" else [],
               "duration": self._video_seconds(item), "has_hash": bool(hashes), "pmv_id": self._video_pmv_id(item),
               "removed_tags": list(item.meta_removed.get("tags") or []),
               "added": {f: list(item.meta_added.get(f) or []) for f in ("tags", "performers")},
               # 4.2.0: sending to PMVStash (by hand, admins; library_mixins/scene_contrib.py)
               "contribute": bool(get_settings().pmvstash.contribute.enabled) and stashbox.configured(BOX),
               "draft": self.db.get_app_state("pmvstash_draft:" + video_id),
               "edit": self.db.get_app_state("pmvstash_edit:" + video_id),                       # 4.3.0
               "fingerprints": (self.db.get_app_state("pmvstash_fingerprints") or {}).get(video_id),   # 4.3.0
               "fp_defaults": {k: getattr(get_settings().pmvstash.contribute, k) for k in ("phash", "oshash", "md5")}}
        return out

    async def scene_search(self, video_id: str, q: str) -> list[dict]:
        """By hand: scenes by title (or a pasted scene address / id), closest length first."""
        item = self._item_or_raise(video_id)
        self._check_scene_box()
        hashes = await asyncio.to_thread(self._video_phashes, item)
        try:
            sid = stashbox.scene_id_of(q)
            found = [await stashbox.scene(BOX, sid)] if sid else await stashbox.search_scenes(BOX, q)
        except stashbox.StashBoxError as exc:
            raise SceneError(str(exc), 404 if "Not found" in str(exc) else 502) from None
        out = [{**(slim := stashbox.scene_slim(BOX, s)), **self._scene_judge(item, slim, hashes)} for s in found]
        out.sort(key=lambda r: (r["duration_diff"] is None, r["duration_diff"] or 0))
        return out

    async def scene_link(self, video_id: str, scene_ref: str, user: str) -> dict:
        """By hand: this video is that scene (a pasted address / id, or a pick). Not reported, not blocked."""
        item = self._item_or_raise(video_id)
        self._check_scene_box()
        try:
            s = await stashbox.scene(BOX, scene_ref)
        except stashbox.StashBoxError as exc:
            raise SceneError(str(exc), 404 if "Not found" in str(exc) else 502) from None
        slim = stashbox.scene_slim(BOX, s)
        row = self._scene_rows().get(video_id) or {}
        blocked = [b for b in row.get("blocked") or [] if b != slim["id"]]
        await self._apply_scene(item, slim, matched_by="manual", judged=self._scene_judge(item, slim), user=user,
                                confirmed=True, blocked=blocked)
        await self._link_scene_performers([slim])
        self._notify_inexact(0)
        return self.scene_state(video_id)

    async def scene_unlink(self, video_id: str, user: str) -> dict:
        """Undo: its tags / performers go, the scene is never matched with this video again, and the
        video is left alone by the automatic matching (until a pick by hand)."""
        item = self._item_or_raise(video_id)
        row = self._scene_rows().get(video_id) or {}
        if row.get("status") not in ("linked", "review"):
            raise SceneError(L("Not matched with {site}", site="PMVStash"))
        blocked = sorted({*(row.get("blocked") or []), *([row["scene_id"]] if row.get("scene_id") else []),
                          *(c["id"] for c in row.get("candidates") or [] if row.get("status") == "review")})
        await self._take_scene_back(item)
        self.db.set_video_scene(video_id, BOX, status="unlinked", blocked=blocked, linked_by=user)
        logger.info("PMVStash match of '{}' [{}] undone by {}", item.title, video_id, user)
        self._notify_inexact(0)
        return self.scene_state(video_id)

    async def scene_confirm(self, video_id: str, user: str) -> dict:
        self._item_or_raise(video_id)
        row = self._scene_rows().get(video_id)
        if not row or row["status"] != "linked":
            raise SceneError(L("Not matched with {site}", site="PMVStash"))
        self.db.set_video_scene(video_id, BOX, **{**{k: row[k] for k in self.db._SCENE_COLS}, "confirmed": True})
        logger.info("PMVStash match of [{}] confirmed by {}", video_id, user)
        self._notify_inexact(0)
        # 3.17.10: looked at -> its preferred details and cover now apply
        await self.reapply_scene_preferences([video_id])
        item = self._items.get(video_id)
        if item is not None:
            await self._scene_cover(item, row.get("data"), True)
        return self.scene_state(video_id)

    async def scene_match_one(self, video_id: str) -> dict:
        item = self._item_or_raise(video_id)
        if item.status != "done":
            raise SceneError(L("Only finished videos can be matched"))
        try:
            await self.match_scenes(ids=[video_id])
        except stashbox.StashBoxError as exc:
            raise SceneError(str(exc), 502) from None
        return self.scene_state(video_id)

    # ------------------------------------------------------------ Maintenance -> PMVStash
    def scenes_overview(self) -> dict:
        rows = self._scene_rows()
        counts = {s: 0 for s in ("linked", "review", "none", "unlinked", "unchecked")}
        review, inexact, none = [], [], []
        for item in self._items.values():
            if item.status != "done":
                continue
            r = rows.get(item.id)
            st = r["status"] if r else "unchecked"
            counts[st] = counts.get(st, 0) + 1
            if st == "none":   # 4.2.0: the "Not found" list (Submit to PMVStash…)
                none.append({"id": item.id, "title": item.title, "checked_at": r.get("checked_at"),
                             "draft": bool(self.db.get_app_state("pmvstash_draft:" + item.id))})
            if st == "review":
                review.append({"id": item.id, "title": item.title, "candidates": len(r.get("candidates") or [])})
            elif r and self._inexact(r):
                inexact.append({"id": item.id, "title": item.title, "scene": {k: (r.get("data") or {}).get(k) for k in ("id", "title", "url")},
                                "matched_by": r.get("matched_by"), "distance": r.get("distance"), "duration_diff": r.get("duration_diff")})
        return {"configured": stashbox.configured(BOX), "running": self._scene_busy, "counts": counts,
                "review": review[:300], "review_total": len(review), "inexact": inexact[:300], "inexact_total": len(inexact),
                "none": none[:300], "none_total": len(none),
                "contribute": bool(get_settings().pmvstash.contribute.enabled) and stashbox.configured(BOX)}
