"""More faces per performer, from the sites' photos that aren't shown (3.15.0).

A profile shows at most 10 photos, but ThePornDB, FansDB and StashDB often have many more. For
Faces, each of those is read once: when it has exactly ONE face (another face at least half its
size makes it "many") and that face is sharp enough (variance of the Laplacian of the aligned face,
FacesConfig.ref_min_sharpness), the face's 128 numbers are kept in data/derived.db
(face_site_refs) -- the photo itself isn't. Photos shown on the profile are read from their
files as before (library_mixins/faces.py), so they're skipped here.

When videos are compared (Finding faces), a performer's faces = their photos' + these, then:
- consistent_refs: a face that doesn't look like the performer's other faces (the median of its
  similarity to them under OUTLIER) is left out -- a wrong photo on a site, someone else;
- at most FacesConfig.max_refs, their photos first, then the sharpest site faces.
A change in these (face_site_refs_mark) makes the next Finding faces compare every video again.

"Learning faces from the sites' photos" runs after the photo check at start and with the daily
performer job (Tasks, can be stopped). Each photo is fetched once with backend/safe_fetch.py
(the same rules as photos by link), a pause between photos; a failed one is tried again after a
week. Only while Faces is on, the models are there and FacesConfig.site_refs is on.
"""
from __future__ import annotations

import asyncio
import hashlib
import time
from typing import Optional

from loguru import logger

from ..i18n import L
from .. import activity, faces, workers
from ..resources import AUTO, resources

OUTLIER = 0.3        # median similarity to the performer's other faces below this: not them
FAIL_RETRY = 7 * 86400
PAUSE = 0.4          # seconds between two photos from the sites
MAX_URLS = 80        # photos looked at per performer (all sites together)
SOURCE_ORDER = ("tpdb", "fansdb", "stashdb", "pmvstash", "babepedia")


def url_id(url: str) -> str:
    return hashlib.sha1(url.encode()).hexdigest()[:16]


def read_site_face(data: bytes, min_px: int, min_quality: float, min_sharp: float) -> tuple:
    """BLOCKING (the faces thread). -> (verdict, embedding blob, quality, sharpness):
    ok | none (no face) | many (two or more about as big) | blurry | bad (not a picture)."""
    import cv2
    import numpy as np
    img = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return "bad", None, None, None
    found = faces.find_faces(img, min_size=min_px, min_quality=min_quality, max_faces=10)
    if not found:
        return "none", None, None, None
    big = max(f["box"][3] for f in found)
    if sum(1 for f in found if f["box"][3] >= big * 0.5) != 1:
        return "many", None, None, None
    face = found[0]                         # biggest first
    sharp = None
    if face.get("crop"):
        g = cv2.imdecode(np.frombuffer(face["crop"], dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
        if g is not None:
            sharp = float(cv2.Laplacian(g, cv2.CV_64F).var())
    if sharp is not None and sharp < min_sharp:   # its numbers are kept: a lower line later uses it without fetching again
        return "blurry", faces.to_blob(face["embedding"]), face["quality"], sharp
    return "ok", faces.to_blob(face["embedding"]), face["quality"], sharp


def consistent_refs(rows: list, most: int) -> list:
    """rows: [(name, embedding)] (their photos first, then site faces, sharpest first). -> the
    ones that look like the rest (OUTLIER), at most `most`. With fewer than 4 there's no "rest"
    to go by: all are kept."""
    import numpy as np
    if len(rows) >= 4:
        E = np.stack([e for _n, e in rows]).astype(np.float32)
        sim = E @ E.T
        np.fill_diagonal(sim, np.nan)
        med = np.nanmedian(sim, axis=1)
        keep = [r for r, m in zip(rows, med) if m >= OUTLIER]
        if len(keep) < 2:                    # no clear majority: the two most typical
            order = np.argsort(-med)[:2]
            keep = [rows[i] for i in sorted(order)]
        rows = keep
    return rows[:most]


class FaceRefsMixin:
    def _site_ref_urls(self, pid: str) -> list[tuple[str, str]]:
        """(source, url) of a performer's site photos not shown on the profile, ThePornDB first."""
        out: list[tuple[str, str]] = []
        shown = "kept" if pid not in self._perf_picks else None   # 3.15.0: with photos you chose, the app's aren't shown
        p = self._perf_by_id.get(pid)
        if p:
            data = p.get("data") or {}
            tried = (p.get("photo_info") or {}).get("tried") or {}
            urls = [data.get("image"), data.get("thumbnail"), data.get("face")]
            posters = [x for x in (data.get("posters") or []) if isinstance(x, dict) and x.get("url")]
            urls += [x["url"] for x in sorted(posters, key=lambda x: x.get("order") or 0)]
            out += [("tpdb", u) for u in urls if isinstance(u, str) and u.startswith("https://") and tried.get(u) != shown]
            links = self._profile_links(pid)
        else:
            named = self._local_name(pid)
            links = [(named[0], b) for b in ("fansdb", "stashdb", "pmvstash") if named and (named[0], b) in self._perf_sb]
        for key, box in links:
            d = (self._perf_sb.get((key, box)) or {}).get("data") or {}
            tried = d.get("tried") or {}
            out += [(box, u) for u in d.get("images") or [] if isinstance(u, str) and tried.get(u) != shown]
        out += [(src, u) for src, u in self._extra_ref_urls(pid)]   # Babepedia's (babepedia_links.py)
        seen: set = {pk["url"] for pk in self._perf_picks.get(pid, [])}   # 3.15.0: chosen ones are read from their files
        uniq = []
        for src, u in out:
            if u not in seen:
                seen.add(u)
                uniq.append((src, u))
        return uniq[:MAX_URLS]

    def _site_refs_todo(self, pid: str, rows: Optional[dict] = None) -> list[tuple[str, str]]:
        """The site photos of a performer still to read (new, a newer face model, a failed one's week over)."""
        have = rows if rows is not None else {r["url_id"]: r for r in self.derived.face_site_ref_rows(pid)}
        now = time.time()
        ok = sum(1 for r in have.values() if r["verdict"] == "ok" and r["version"] == faces.MODEL_VERSION)
        if ok >= self.settings.faces.max_refs:
            return []
        todo = []
        for src, u in self._site_ref_urls(pid):
            r = have.get(url_id(u))
            if r and r["version"] == faces.MODEL_VERSION:
                v = r["verdict"]
                if not v.startswith("failed:") or now - float(v[7:] or 0) < FAIL_RETRY:
                    continue
            todo.append((src, u))
        return todo

    async def learn_faces_from_sites(self, *, title: Optional[str] = None) -> int:
        """Reads the site photos of every performer in the library that has some to read.
        -> faces learnt. Shown on Tasks (3.15.1: always; inside the daily job, as its step),
        stoppable; what's read is kept."""
        cfg = self.settings.faces
        if not (cfg.site_refs and self.faces_ready()):
            return 0
        from .. import safe_fetch
        people = self._face_people()

        def plan() -> list:
            # 3.17.14: in a worker thread, the site faces read once for everyone (it was one database read
            # per performer on the app's loop: thousands, holding the app up for a second or more)
            by_pid: dict = {}
            for r in self.derived.face_site_ref_rows():
                by_pid.setdefault(r["performer_id"], {})[r["url_id"]] = r
            out = []
            for pid, person in people.items():
                urls = self._site_refs_todo(pid, by_pid.get(pid, {}))
                if urls:
                    out.append((pid, person["name"], urls))
            return out
        todo = await asyncio.to_thread(plan)
        if not todo:
            return 0
        st = {"done": 0, "photos": 0, "learnt": 0, "name": "", "stop": False}

        async def run() -> None:
            for pid, name, urls in todo:
                if st["stop"] or self._shutting_down or not self.faces_ready():
                    break
                st["name"] = name
                have = {r["url_id"]: r for r in await asyncio.to_thread(self.derived.face_site_ref_rows, pid)}   # 3.17.14
                for src, u in urls:
                    if st["stop"] or self._shutting_down:
                        break
                    ok = sum(1 for r in have.values() if r["verdict"] == "ok")
                    if ok >= cfg.max_refs:
                        break
                    uid = url_id(u)
                    try:
                        data = await safe_fetch.fetch_image(u)
                    except safe_fetch.FetchRefused as exc:
                        logger.debug("Face photo of {} not fetched ({}): {}", name, src, exc)
                        self.derived.set_face_site_ref(pid, uid, src, u, faces.MODEL_VERSION, f"failed:{int(time.time())}",
                                                       None, None, None, time.time())
                        continue
                    try:
                        async with resources.use({"cpu"}, L("Faces: photos of {name}", name=name), AUTO, None):
                            verdict, emb, quality, sharp = await workers.call(read_site_face, data, cfg.photo_min_face_px,
                                                                              cfg.min_quality, cfg.ref_min_sharpness)   # 3.17.13
                    except Exception as exc:  # noqa: BLE001 -- 3.17.15: this photo only (tried again in a week)
                        logger.warning("Face photo of {} ({}) not read: {}", name, src, exc)
                        verdict, emb, quality, sharp = f"failed:{int(time.time())}", None, None, None
                    self.derived.set_face_site_ref(pid, uid, src, u, faces.MODEL_VERSION, verdict, emb, quality, sharp, time.time())
                    have[uid] = {"verdict": verdict}
                    st["photos"] += 1
                    st["learnt"] += verdict == "ok"
                    await asyncio.sleep(PAUSE)
                st["done"] += 1

        def stop(by=None) -> None:
            st["stop"] = True

        async with activity.track("face_refs", title or L("Learning faces from the sites' photos"), stop=stop, source="auto",
                                  progress=lambda: {"stage": L("Reading photos"), "done": st["done"], "total": len(todo),
                                                    "detail": st["name"]}) as act:
            await run()
            if act.kind == "face_refs":   # not inside the daily job's own entry
                act.summary = L("{n} performers: {photos} photos read, {learnt} faces learnt", n=st["done"],
                                photos=st["photos"], learnt=st["learnt"])
        if st["learnt"]:
            logger.info("Faces: {} more faces learnt from {} site photos of {} performers", st["learnt"], st["photos"], st["done"])
            self.request_face_scan("auto", [], rematch=True)   # the videos read so far compared again with them (no video read)
        return st["learnt"]

    def _site_refs_mark(self) -> str:
        """What the site faces in use depend on (Finding faces compares again when it changes)."""
        cfg = self.settings.faces
        return f"{self.derived.face_site_refs_mark()}:{cfg.site_refs}:{cfg.max_refs}:{cfg.ref_min_sharpness}"

    def _site_ref_embeddings(self) -> dict:
        """BLOCKING. {performer id: [(name, embedding bytes)]} of the usable site faces (sharp enough by
        today's setting), sharpest first."""
        out: dict = {}
        line = self.settings.faces.ref_min_sharpness
        rows = [r for r in self.derived.face_site_ref_rows()
                if r["verdict"] in ("ok", "blurry") and r["embedding"] and r["version"] == faces.MODEL_VERSION
                and (r["sharp"] is None or r["sharp"] >= line)]
        rows.sort(key=lambda r: (SOURCE_ORDER.index(r["source"]) if r["source"] in SOURCE_ORDER else 9, -(r["sharp"] or 0)))
        for r in rows:
            emb = bytes(r["embedding"])
            if len(emb) == faces.EMBED_DIM * 4:   # 3.17.13: kept as bytes (compared in the worker process)
                out.setdefault(r["performer_id"], []).append((f"site:{r['url_id']}", emb))
        return out

    def face_ref_count(self, pid: str) -> dict:
        """For the performer page: their photos with a face, faces learnt from the sites."""
        photos = sum(1 for r in self.derived.face_ref_rows() if r["performer_id"] == pid and r["embedding"])
        site = sum(1 for r in self.derived.face_site_ref_rows(pid) if r["verdict"] == "ok")
        return {"photos": photos, "site": site}
