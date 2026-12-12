"""Performer photos from the sites, 3.14.0: ThePornDB, FansDB and StashDB together.

A profile shows up to MAX_PHOTOS (10) site photos: ThePornDB's first, then FansDB's, then
StashDB's, as many as there's room for. Only portrait photos are kept (the photo frame is 2:3,
a landscape one would sit in it with wide bands) -- 3.17.1: and square ones (FansDB / StashDB
often have a single 400 x 400 photo), shown whole in the frame -- and a photo that is one already shown --
from any site, or one of your own -- is left out (same_picture): the same at another size or
quality (64-bit difference hash, at most SAME_BITS of 64 different), or (3.14.1) cropped / zoomed
(OpenCV feature points that map one onto the other, and the pixels where they overlap alike).

What was decided about each site photo is kept, so it isn't downloaded again:
- ThePornDB: performers.photo_info = {"rule", "tried": {url: kept | wide | same}, "src": {file name: url}};
- FansDB / StashDB: in the link's row (performer_stashbox.data): "photos" (file names), "tried", "src", "rule".
A download that failed is recorded with its time ("failed:<time>") and tried again after a week.

3.17.16: checking a profile again doesn't read every kept photo again. Each saved photo's size and
hash (photo_looks) and every pair already compared (photo_pairs) are remembered in derived.db, so
only a new photo, or a pair not compared yet, is read and compared.

When the face models are there (backend/faces.py), a photo with two or more faces of about the
same size is left out too ("faces"): a performer's reference faces for Faces must be theirs. A
photo without a face found is kept (a turned head, a body shot). Without the models this check
is skipped.

Photos you added yourself are never removed by this. The only files it deletes are site photos
it can name: files listed for this profile, in the performer-photos folder, named after the
profile ("<profile id>..."), or FansDB / StashDB names a link recorded (_safe_photo_name); and,
for performers not on ThePornDB, the photos a FansDB / StashDB link added as theirs
(created_by "FansDB" / "StashDB").

The first start of 3.14.0 checks every profile once ("Checking performer photos" on Tasks):
landscape photos and duplicates go, and the gaps are filled from each site's other
photos when they can be downloaded. The daily performer job fills gaps later on.

Also here: the site icons shown on the photos (site_icon), fetched from each site once.
"""
from __future__ import annotations

import asyncio
import hashlib
import io
import json
import os
import re
import time
from pathlib import Path
from typing import Optional

from loguru import logger

from ..i18n import L
from .. import activity, stashbox, tpdb, workers
from .performers import MAX_PHOTOS, _hamming, _safe_photo_name

RELOAD_EVERY = 100   # 3.17.11: fill_all_performer_photos reads the performer tables again this often
RULE = 4            # photo_info["rule"]: 2 = the 3.14.0 rules (faces counted); 3 = 3.14.1, crops of a photo too;
                    # 4 = 3.17.1, square photos too (the "wide" ones of before are tried again: RECHECK_WIDE)
PORTRAIT = 1.1      # height / width at least this: a portrait photo
SQUARE = 0.9        # 3.17.1: height / width at least this is kept too (about square); below it: "wide"
RECHECK_WIDE = 4    # a "wide" verdict made by a rule before this is tried again
SAME_BITS = 6       # of 64: this close or closer = the same picture (about 90 % alike)
MAX_CANDIDATES = 30  # ThePornDB photos looked at per profile (main image + posters)
SITE_LABELS = {"FansDB": "fansdb", "StashDB": "stashdb", "PMVStash": "pmvstash", "Babepedia": "babepedia"}   # created_by of photos a link added -> site


def look(data: bytes) -> Optional[tuple[int, int, int]]:
    """BLOCKING. (width, height, 64-bit difference hash) of a picture, None if it can't be read."""
    from PIL import Image, ImageOps
    try:
        with Image.open(io.BytesIO(data)) as im:
            im = ImageOps.exif_transpose(im)
            w, h = im.size
            g = im.convert("L").resize((9, 8))
            px = list(g.getdata())
    except Exception:  # noqa: BLE001 -- anything Pillow can't read
        return None
    bits = 0
    for r in range(8):
        for c in range(8):
            bits = (bits << 1) | (px[r * 9 + c] > px[r * 9 + c + 1])
    return w, h, bits


def landscape_by_header(data: bytes) -> bool:
    """3.17.4: True when the picture's header alone says it's landscape ("wide": not shown) -- read
    without decoding it (about 0.02 ms, against ~200 ms to convert it to WebP and save it first, as
    before). The EXIF orientation counts (a turned photo swaps width and height). Anything unsure
    -> False, and the photo gets the full look as before."""
    from PIL import Image
    try:
        with Image.open(io.BytesIO(data)) as im:
            w, h = im.size
            if im.getexif().get(0x0112) in (5, 6, 7, 8):
                w, h = h, w
    except Exception:  # noqa: BLE001 -- not readable here: the full look decides
        return False
    return bool(w and h) and not shown_shape((w, h))


def look_file(path) -> Optional[tuple[int, int, int]]:
    try:
        return look(Path(path).read_bytes())
    except OSError:
        return None


PAIR_VERSION = 1     # 3.17.16: photo_pairs rows compared by other rules (same_picture) are compared again


def look_cached(memo, path) -> Optional[tuple[int, int, int]]:
    """BLOCKING. look_file, remembered in derived.db (3.17.16) while the file's size and time stay
    the same: a kept photo isn't read again every time its profile is checked."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    if memo is not None:
        row = memo.photo_look(str(path))
        if row and row[0] == st.st_size and row[1] == st.st_mtime_ns:
            return row[2], row[3], int(row[4], 16)
    lk = look_file(path)
    if lk and memo is not None:
        memo.set_photo_look(str(path), st.st_size, st.st_mtime_ns, lk[0], lk[1], f"{lk[2]:016x}")
    return lk


def portrait(lk) -> bool:
    return bool(lk) and lk[1] >= lk[0] * PORTRAIT


def shown_shape(lk) -> bool:
    """3.17.1: a photo shown in the 2:3 frame -- portrait or about square (not landscape)."""
    return bool(lk) and lk[1] >= lk[0] * SQUARE


def fresh_tried(tried: dict, rule) -> dict:
    """3.17.1: the verdicts still good under the current rule -- "wide" ones from before square
    photos were kept are dropped, so those photos are looked at again."""
    if (rule or 0) >= RECHECK_WIDE:
        return dict(tried or {})
    return {u: v for u, v in (tried or {}).items() if v != "wide"}


class Pic:
    """A photo already shown (or one being judged): its hash, and for the crop check its feature
    points, worked out the first time they're needed. 3.17.16: a saved photo is read from its file
    only when the crop check needs it (`path`); `key` (hash + size) names it in photo_pairs."""
    __slots__ = ("hash", "_data", "_feat", "path", "key")

    def __init__(self, h: int, data: Optional[bytes] = None, path=None, size: Optional[tuple] = None):
        self.hash, self._data, self._feat, self.path = h, data, None, path
        self.key = f"{h:016x}-{size[0]}x{size[1]}" if size else None

    @property
    def data(self) -> bytes:
        """BLOCKING when read from the file (OSError if it's gone)."""
        if self._data is None and self.path is not None:
            self._data = Path(self.path).read_bytes()
        return self._data

    def feat(self):
        """BLOCKING. (grey picture, keypoints, descriptors) at most 480 px, or False."""
        if self._feat is None:
            self._feat = _features(self.data) or False
        return self._feat


def _features(data: bytes):
    import cv2
    import numpy as np
    img = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    if img is None:
        return None
    k = 480 / max(img.shape)
    if k < 1:
        img = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    kp, des = cv2.ORB_create(nfeatures=1000).detectAndCompute(img, None)
    if des is None or len(kp) < 20:
        return None
    return img, kp, des


CROP_POINTS = 20     # feature points that must agree on one mapping
CROP_ALIKE = 0.8     # each part of the overlap at least this alike (correlation of the pixels)


def same_picture(a: Pic, b: Pic) -> bool:
    """BLOCKING. The same photo: at another size / quality (the hashes), or cropped / zoomed /
    shifted -- many feature points of one land on the other by one move + zoom (RANSAC; no
    mirroring, squashing or turning), they overlap on a good part of the smaller one, and the
    pixels there are alike part by part (another photo of the same shoot, the person moved, isn't)."""
    import cv2
    import numpy as np
    if _hamming(a.hash, b.hash) <= SAME_BITS:
        return True
    fa, fb = a.feat(), b.feat()
    if not fa or not fb:
        return False
    (ia, ka, da), (ib, kb, db) = fa, fb
    pairs = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(da, db, k=2)
    good = [x[0] for x in pairs if x and (len(x) < 2 or x[0].distance < 0.75 * x[1].distance)]
    if len(good) < CROP_POINTS:
        return False
    src = np.float32([ka[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
    dst = np.float32([kb[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
    # a crop / zoom is a plain move + zoom (no mirroring, squashing or tilting): fit just that
    m2, mask = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC, ransacReprojThreshold=4.0)
    if m2 is None or int(mask.sum()) < CROP_POINTS:
        return False
    zoom = float(np.hypot(m2[0, 0], m2[1, 0]))
    turn = abs(float(np.degrees(np.arctan2(m2[1, 0], m2[0, 0]))))
    if not (0.3 < zoom < 3.5) or turn > 3:
        return False
    if zoom < 1:                           # compare by enlarging, never shrinking (thin lines blur away)
        ia, ib, m2 = ib, ia, cv2.invertAffineTransform(m2)
        zoom = 1 / zoom
    size = (ib.shape[1], ib.shape[0])
    warped = cv2.GaussianBlur(cv2.warpAffine(ia, m2, size), (0, 0), 1.5)
    inside = cv2.warpAffine(np.full(ia.shape, 255, np.uint8), m2, size)
    inside = cv2.erode(inside, np.ones((5, 5), np.uint8)) > 0
    if inside.sum() < 0.5 * min(ia.size * zoom * zoom, ib.size):
        return False
    ib = cv2.GaussianBlur(ib, (0, 0), 1.5)
    # alike everywhere, not just mostly: the overlap in a 4 x 4 grid, nearly every part with
    # something in it alike (a photo of the same shoot where the person moved differs in some)
    ys, xs = np.nonzero(inside)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    parts = alike = 0
    for gy in range(4):
        for gx in range(4):
            sl = (slice(y0 + (y1 - y0) * gy // 4, y0 + (y1 - y0) * (gy + 1) // 4),
                  slice(x0 + (x1 - x0) * gx // 4, x0 + (x1 - x0) * (gx + 1) // 4))
            m = inside[sl]
            if m.mean() < 0.6:
                continue
            x, y = warped[sl][m].astype(np.float32), ib[sl][m].astype(np.float32)
            if x.std() < 3 or y.std() < 3:
                continue                   # a plain part (sky, a wall): says nothing
            parts += 1
            alike += float(np.corrcoef(x, y)[0, 1]) >= CROP_ALIKE
    return parts >= 4 and alike >= parts * 0.9


def same_as(pic: Pic, seen: list) -> bool:
    """BLOCKING. Is it one of the photos already shown?"""
    return any(same_picture(pic, o) for o in seen)


def same_pairs_data(h: int, data: bytes, seen: list) -> list[bool]:
    """WORKER (3.17.13; 3.17.16 one answer per photo, to remember). The photo against each of the
    ones shown, as [(hash, data)], in order, up to the first that is the same."""
    pic, out = Pic(h, data), []
    for sh, sd in seen:
        out.append(same_picture(pic, Pic(sh, sd)))
        if out[-1]:
            break
    return out


def _loaded(pic: Pic, others: list) -> tuple[Optional[bytes], list]:
    """BLOCKING. The bytes for the crop check: (photo, [(other, hash, data)]); a file gone -> left out."""
    try:
        data = pic.data
    except OSError:
        return None, []
    out = []
    for o in others:
        try:
            out.append((o, o.hash, o.data))
        except OSError:
            continue
    return data, out


async def same_as_any(pic: Pic, seen: list, memo=None) -> bool:
    """Is it one of the photos already shown? A close hash answers here; the crop check (OpenCV)
    runs in the worker process (3.17.13). 3.17.16: pairs compared before are answered from
    derived.db (`memo`), so only new pairs are read and compared."""
    if any(_hamming(pic.hash, o.hash) <= SAME_BITS for o in seen):
        return True
    if not seen:
        return False
    others = list(seen)
    if memo is not None and pic.key:
        known = await asyncio.to_thread(memo.photo_pairs, pic.key, [o.key for o in others if o.key], PAIR_VERSION)
        if any(known.get(o.key) for o in others if o.key):
            return True
        others = [o for o in others if not (o.key and o.key in known)]
        if not others:
            return False
    data, loaded = await asyncio.to_thread(_loaded, pic, others)
    if data is None or not loaded:
        return False
    answers = await workers.call(same_pairs_data, pic.hash, data, [(h, d) for _o, h, d in loaded])
    if memo is not None and pic.key:
        rows = [(pic.key, o.key, bool(a)) for (o, _h, _d), a in zip(loaded, answers) if o.key and o.key != pic.key]
        await asyncio.to_thread(memo.set_photo_pairs, rows, PAIR_VERSION)
    return any(answers)


def count_faces(data: bytes, min_px: int, min_quality: float) -> Optional[int]:
    """BLOCKING (the faces thread). Faces in a photo at least half as tall as its biggest one
    (a small face far behind doesn't count). None if the picture can't be read."""
    import cv2
    import numpy as np
    from .. import faces
    img = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return None
    found = faces.find_faces(img, min_size=min_px, min_quality=min_quality, max_faces=10)
    if not found:
        return 0
    big = max(f["box"][3] for f in found)
    return sum(1 for f in found if f["box"][3] >= big * 0.5)


FAIL_RETRY = 7 * 86400


def skip(verdict) -> bool:
    """A photo not to fetch again: decided against, or failed less than a week ago."""
    if verdict in ("wide", "same", "faces"):
        return True
    if isinstance(verdict, str) and verdict.startswith("failed:"):
        try:
            return time.time() - float(verdict[7:]) < FAIL_RETRY
        except ValueError:
            return False
    return False


def _open(verdict) -> bool:
    """Not tried yet, or its week after a failure is over."""
    return verdict is None or (verdict != "kept" and not skip(verdict))


def failed() -> str:
    return f"failed:{int(time.time())}"


def _url_id(url: str) -> str:
    return hashlib.sha1(url.encode()).hexdigest()[:10]


class PerformerPhotosMixin:
    _photo_lock_obj: Optional[asyncio.Lock] = None

    def _photo_lock(self) -> asyncio.Lock:
        if self._photo_lock_obj is None:
            self._photo_lock_obj = asyncio.Lock()
        return self._photo_lock_obj

    async def _faces_in(self, data: bytes) -> Optional[int]:
        """How many faces (count_faces), or None when the face models aren't there."""
        from .. import faces
        if not faces.models_status()["ok"]:
            return None
        cfg = self.settings.faces
        try:
            return await workers.call(count_faces, data, cfg.photo_min_face_px, cfg.min_quality)   # 3.17.13
        except Exception as exc:  # noqa: BLE001 -- the check is a bonus: never blocks the photos
            logger.debug("Faces in a performer photo not counted: {}", exc)
            return None

    async def _judge(self, data: bytes, seen: list, checked: bool = False) -> tuple[Optional[str], Optional[tuple], Optional[Pic]]:
        """-> (verdict, look, Pic): "kept", "wide" (landscape; 3.17.1: square is kept), "same" (one shown, maybe
        cropped), "faces" (two or more), None (not a picture). `checked`: its faces were counted before."""
        lk = await asyncio.to_thread(look, data)
        if not lk:
            return None, None, None
        return await self._judge_pic(Pic(lk[2], data, size=lk[:2]), lk, seen, checked)

    async def _judge_file(self, path, seen: list, checked: bool = False) -> tuple[Optional[str], Optional[tuple], Optional[Pic]]:
        """_judge for a saved photo (3.17.16): its look and its comparisons come from derived.db when
        known, so a kept photo checked again is usually not read at all."""
        lk = await asyncio.to_thread(look_cached, self._photo_memo(), path)
        if not lk:
            return None, None, None
        return await self._judge_pic(Pic(lk[2], path=Path(path), size=lk[:2]), lk, seen, checked)

    def _photo_memo(self):
        return getattr(self, "derived", None)

    async def _judge_pic(self, pic: Pic, lk: tuple, seen: list, checked: bool) -> tuple[Optional[str], Optional[tuple], Optional[Pic]]:
        if not shown_shape(lk):
            return "wide", lk, pic
        if await same_as_any(pic, seen, self._photo_memo()):
            return "same", lk, pic
        if not checked:
            try:
                data = await asyncio.to_thread(lambda: pic.data)
            except OSError:
                return None, None, None
            n = await self._faces_in(data)
            if n is not None and n >= 2:
                return "faces", lk, pic
        return "kept", lk, pic

    # ---------------------------------------------------------------- where each photo comes from
    @staticmethod
    def _tpdb_candidates(data: dict, limit: Optional[int] = MAX_CANDIDATES) -> list[str]:
        """ThePornDB's main image, then its posters in their order (at most `limit`: MAX_CANDIDATES
        for the automatic choice; None = all of them, for Choose photos -- 3.15.2)."""
        urls = [data.get("image"), data.get("thumbnail")]
        posters = [p for p in (data.get("posters") or []) if isinstance(p, dict) and p.get("url")]
        urls += [p["url"] for p in sorted(posters, key=lambda p: p.get("order") or 0)]
        out: list[str] = []
        for u in urls:
            if isinstance(u, str) and u and u not in out:
                out.append(u)
        return out[:limit] if limit else out

    @staticmethod
    def _legacy_tpdb_urls(data: dict) -> list[str]:
        """How photos were picked before 3.14.0 (file <id>.ext = [0], <id>_<n>.ext = [n])."""
        urls = [data.get("image") or data.get("thumbnail") or data.get("face")]
        posters = [p for p in (data.get("posters") or []) if isinstance(p, dict) and p.get("url")]
        urls += [p["url"] for p in sorted(posters, key=lambda p: p.get("order") or 0)]
        out: list[str] = []
        for u in urls:
            if u and u not in out:
                out.append(u)
        return out[:MAX_PHOTOS]

    def _photo_sources(self, p: dict) -> list[str]:
        """Next to _all_photos(p): tpdb | fansdb | stashdb | own, for the badges."""
        custom = self._perf_custom.get(p["id"], [])
        own = lambda c: SITE_LABELS.get(c.get("created_by") or "", "own")   # noqa: E731
        if p["id"] in self._perf_picks:   # 3.15.0: chosen by you
            site = self._picked_sources(p["id"])
        else:
            site = [src for src, _f in self._site_segments(p)]   # 3.17.0: in the set site order
            site += ["babepedia"] * len(self._perf_bp_photos.get(p["id"], []))   # 3.15.0: after them (_site_photos)
        return [own(c) for c in custom if c["main"]] + site[:len(self._site_photos(p))] + [own(c) for c in custom if not c["main"]]

    def _local_photo_sources(self, local_id: str) -> list[str]:
        custom = self._local_custom(local_id)   # 3.15.0: without the sites' when you chose photos
        own = lambda c: SITE_LABELS.get(c.get("created_by") or "", "own")   # noqa: E731
        picked = self._picked_sources(local_id) if local_id in self._perf_picks else []
        return [own(c) for c in custom if c["main"]] + picked + [own(c) for c in custom if not c["main"]]

    # ---------------------------------------------------------------- filling a profile
    def _own_pics(self, owner: str, site_too: bool = False) -> list:
        """BLOCKING. The photos added by hand (a site photo that is one of them isn't shown)."""
        out = []
        for c in self._perf_custom.get(owner, []):
            if not site_too and (c.get("created_by") or "") in SITE_LABELS:
                continue
            lk = look_cached(self._photo_memo(), c["path"])   # 3.17.16: read only if the crop check needs it
            if lk:
                out.append(Pic(lk[2], path=Path(c["path"]), size=lk[:2]))
        return out

    def _ours(self, profile_id: str, f: Path) -> bool:
        """A ThePornDB photo file this profile may delete: in the photos folder, named after it."""
        try:
            return f.parent.resolve() == self.performer_photos_dir().resolve() and f.name.startswith(profile_id)
        except OSError:
            return False

    async def _fill_tpdb_photos(self, p: dict, seen: list, room: int = MAX_PHOTOS) -> dict:
        """The profile's ThePornDB photos by the rules above, `room` at most (3.17.0: another site can
        come first in the set order). -> {"kept", "removed", "added"}."""
        pid, data = p["id"], p.get("data") or {}
        cands = self._tpdb_candidates(data)
        info = p.get("photo_info") or {}
        tried: dict = fresh_tried(info.get("tried"), info.get("rule"))
        src: dict = dict(info.get("src") or {})
        legacy = self._legacy_tpdb_urls(data)
        folder = self.performer_photos_dir()
        kept: list[tuple[Path, str]] = []
        gone: list[Path] = []
        st = {"removed": 0, "added": 0}
        for path in self._photos_of(p):
            f = Path(path)
            if not f.is_file():
                continue
            url = src.get(f.name)
            if url is None:
                m = re.fullmatch(re.escape(pid) + r"(?:_(\d+))?\.\w+", f.name)
                n = int(m.group(1) or 0) if m else None
                url = legacy[n] if n is not None and n < len(legacy) else f"file:{f.name}"
            if not url.startswith("file:") and url not in cands:
                gone.append(f)       # ThePornDB doesn't list it any more
                continue
            verdict, lk, pic = await self._judge_file(f, seen, checked=(info.get("rule") or 0) >= 2 and tried.get(url) == "kept")
            if verdict in ("wide", "same", "faces"):
                tried[url] = verdict
                gone.append(f)
                continue
            if len(kept) >= room:      # no room left (sites before it in the order): not shown, made again when there is
                gone.append(f)
                continue
            kept.append((f, url))
            tried[url] = "kept"
            if lk:
                seen.append(pic)
        used = {u for _f, u in kept}
        for url in cands:
            if len(kept) >= room or self._shutting_down:
                break
            if url in used or skip(tried.get(url)):
                continue
            raw = await tpdb.fetch_photo(url)
            if raw is None:
                tried[url] = failed()   # tried again in a week
                continue
            if landscape_by_header(raw):   # 3.17.4: not converted and saved first just to be deleted
                tried[url] = "wide"
                continue
            saved = await asyncio.to_thread(tpdb.save_photo, raw, folder / f"{pid}_{_url_id(url)}")
            verdict, lk, pic = await self._judge_file(saved, seen)
            if verdict != "kept":
                saved.unlink(missing_ok=True)
                tried[url] = verdict or failed()
                continue
            kept.append((saved, url))
            used.add(url)
            tried[url] = "kept"
            seen.append(pic)
            st["added"] += 1
        order = {u: i for i, u in enumerate(cands)}
        kept.sort(key=lambda fu: order.get(fu[1], len(order)))
        keep_names = {f.name for f, _u in kept}
        for f in gone:
            if f.name not in keep_names and self._ours(pid, f):
                try:
                    f.unlink(missing_ok=True)
                    st["removed"] += 1
                except OSError as exc:
                    logger.warning("Couldn't delete the performer photo {}: {}", f, exc)
        photos = [str(f) for f, _u in kept]
        new_info = {"rule": RULE, "tried": {u: v for u, v in tried.items() if u in order},
                    "src": {f.name: u for f, u in kept}}
        if photos != self._photos_of(p) or new_info != info:
            self.db.set_performer_photos(pid, photos, new_info)
            p["photos"], p["photo_path"], p["photo_info"] = photos, photos[0] if photos else None, new_info
        st["kept"] = len(photos)
        return st

    async def _fill_link_photos(self, key: str, box: str, room: int, seen: list, label: str) -> dict:
        """One FansDB / StashDB link of a profile: its photos after ThePornDB's, `room` at most."""
        row = self._perf_sb.get((key, box))
        if not row:
            return {"kept": 0, "removed": 0, "added": 0}
        data = dict(row.get("data") or {})
        urls = [u for u in (data.get("images") or []) if isinstance(u, str)]
        sid = re.sub(r"[^0-9A-Za-z-]", "", str(row["sb_id"]))[:64] or "x"
        new, st = await self._fill_site_photos(data, urls, room, seen, label, f"sb-{box}-{sid}")
        if new != data:
            self.db.set_performer_stashbox(key, box, row["sb_id"], row["name"], new, row.get("linked_by"))
            row["data"] = new
        return st

    async def _fill_site_photos(self, data: dict, urls: list[str], room: int, seen: list, label: str, prefix: str) -> tuple[dict, dict]:
        """3.15.0 (was _fill_link_photos): the photos of one site's link -- FansDB, StashDB,
        Babepedia -- after the others', `room` at most. data: the link's "photos" (file names),
        "tried", "src", "rule". Files are "<prefix>-<url id>.webp" in the photos folder; only the
        link's own recorded names are ever removed (_remove_sb_photo_files). -> (new data, counts)."""
        from .. import images, safe_fetch
        st = {"kept": 0, "removed": 0, "added": 0}
        tried: dict = fresh_tried(data.get("tried"), data.get("rule"))
        src: dict = dict(data.get("src") or {})
        folder = self.performer_photos_dir()
        names: list[str] = []
        gone: list[str] = []
        for name in data.get("photos") or []:
            if not _safe_photo_name(name) or not (folder / name).is_file():
                continue
            url = src.get(name)
            if url is None:
                m = re.search(r"-(\d{1,2})\.webp$", name)
                url = urls[int(m.group(1))] if m and int(m.group(1)) < len(urls) else f"file:{name}"
            if len(names) >= room:
                tried.pop(url, None)       # no room any more (more from ThePornDB): may come back later
                gone.append(name)
                continue
            verdict, lk, pic = await self._judge_file(folder / name, seen, checked=(data.get("rule") or 0) >= 2 and tried.get(url) == "kept")
            if verdict in ("wide", "same", "faces"):
                tried[url] = verdict
                gone.append(name)
                continue
            names.append(name)
            src[name] = url
            tried[url] = "kept"
            if lk:
                seen.append(pic)
        used = {src[n] for n in names}
        for url in urls:
            if len(names) >= room or self._shutting_down:
                break
            if url in used or skip(tried.get(url)):
                continue
            try:
                raw = await safe_fetch.fetch_image(url)
                if landscape_by_header(raw):   # 3.17.4: not converted first just to be left out
                    tried[url] = "wide"
                    continue
                webp = await asyncio.to_thread(images.to_webp, raw)
            except (safe_fetch.FetchRefused, ValueError) as exc:
                logger.warning("{} photo not saved: {}", label, exc)
                tried[url] = failed()
                continue
            verdict, lk, pic = await self._judge(webp, seen)
            if verdict is None:
                tried[url] = failed()
                continue
            if verdict != "kept":
                tried[url] = verdict
                continue
            name = f"{prefix}-{_url_id(url)}.webp"
            folder.mkdir(parents=True, exist_ok=True)
            tmp = folder / (name + ".part")
            await asyncio.to_thread(tmp.write_bytes, webp)
            os.replace(tmp, folder / name)
            names.append(name)
            used.add(url)
            src[name] = url
            tried[url] = "kept"
            seen.append(pic)
            st["added"] += 1
        self._remove_sb_photo_files([n for n in gone if n not in names])
        st["removed"] = len([n for n in gone if n not in names])
        new = {**data, "photos": names, "rule": RULE, "tried": {u: v for u, v in tried.items() if u in urls},
               "src": {n: src[n] for n in names}}
        st["kept"] = len(names)
        return new, st

    async def _fill_bp_photos(self, key: str, room: int, seen: list) -> dict:
        """3.15.0: the Babepedia link of a profile, like a FansDB / StashDB one (its portrait photos)."""
        row = self._perf_bp.get(key)
        if not row:
            return {"kept": 0, "removed": 0, "added": 0}
        from .babepedia_links import bp_prefix
        data = dict(row.get("data") or {})
        new, st = await self._fill_site_photos(data, self._bp_urls(row, display=True), room, seen, "Babepedia", bp_prefix(key))
        if new != data:
            self.db.set_performer_babepedia({**row, "data": new})
            row["data"] = new
        return st

    _links_cache: Optional[dict] = None

    def _profile_links(self, profile_id: str) -> list[tuple[str, str]]:
        """(name key, site) of the FansDB / StashDB links of a profile's names: FansDB first, one per
        site. Worked out for every profile at once (the Performers page asks for thousands); dropped
        whenever performer names or links are loaded or saved."""
        if self._links_cache is None:
            by_pid: dict[str, list] = {}
            rank = {s: i for i, s in enumerate(self.site_order())}   # 3.17.0: the set order (was FansDB first)
            for (k, box) in sorted(self._perf_sb, key=lambda kb: (rank.get(kb[1], 9), kb[0])):
                row = self._perf_names.get(k)
                pid = row.get("performer_id") if row and row.get("status") == "linked" else None
                if pid and box not in {b for _k, b in by_pid.get(pid, [])}:
                    by_pid.setdefault(pid, []).append((k, box))
            self._links_cache = by_pid
        return list(self._links_cache.get(profile_id, []))

    async def fill_profile_photos(self, profile_id: str, reload: bool = True) -> dict:
        """ThePornDB's photos, then each FansDB / StashDB link's while there's room. reload=False
        (3.17.11): the caller reads the performer tables again itself, once for many (the rows used
        here are updated in memory as they're saved; reading every table again after each
        performer kept hundreds of MB of the app's memory from going back to the system)."""
        async with self._photo_lock():
            self._perf_load()
            p = self._perf_by_id.get(profile_id)
            if not p:
                return {"kept": 0, "removed": 0, "added": 0}
            if profile_id in self._perf_picks:   # 3.15.0: you chose its photos -- left alone (photo_picks.py)
                made = await self.renew_picks(profile_id)
                if made and reload:
                    await self._perf_reload()
                return {"kept": len(self._picked_paths(profile_id)), "removed": 0, "added": made}
            seen = await asyncio.to_thread(self._own_pics, profile_id, True)
            st = {"kept": 0, "removed": 0, "added": 0}
            room = MAX_PHOTOS
            links = {box: key for key, box in self._profile_links(profile_id)}
            for site in self.site_order():   # 3.17.0: in the set order (ThePornDB first by default, as before)
                if site == "tpdb":
                    one = await self._fill_tpdb_photos(p, seen, max(0, room))
                elif site in links:
                    one = await self._fill_link_photos(links[site], site, max(0, room), seen, stashbox.BOXES.get(site, {}).get("label", site))
                else:
                    continue
                room -= one["kept"]
                st["kept"] += one["kept"]
                st["removed"] += one["removed"]
                st["added"] += one["added"]
            bp = self._bp_of(profile_id)      # 3.15.0: Babepedia's last (babepedia_links.py)
            if bp:
                one = await self._fill_bp_photos(bp[0], max(0, room), seen)
                st["removed"] += one["removed"]
                st["added"] += one["added"]
            if reload:
                await self._perf_reload()
            return st

    async def fill_local_photos(self, key: str, reload: bool = True) -> dict:
        """A performer not on ThePornDB: the photos its FansDB / StashDB links added (as theirs),
        by the same rules, up to MAX_PHOTOS from the sites; photos added by hand are untouched.
        reload=False: as fill_profile_photos (3.17.11)."""
        from .. import safe_fetch
        st = {"kept": 0, "removed": 0, "added": 0}
        async with self._photo_lock():
            self._perf_load()
            owner = self._local_id(key)
            if owner in self._perf_picks:   # 3.15.0: you chose its photos -- left alone (photo_picks.py)
                made = await self.renew_picks(owner)
                if made and reload:
                    await self._perf_reload()
                return {**st, "kept": len(self._picked_paths(owner)), "added": made}
            seen = await asyncio.to_thread(self._own_pics, owner)
            site = [c for c in self._perf_custom.get(owner, []) if (c.get("created_by") or "") in SITE_LABELS]
            kept = 0
            boxes = [b for b in self.site_order() if b != "tpdb" and (key, b) in self._perf_sb]   # 3.17.0: the set order
            rules = [((self._perf_sb[(key, b)].get("data") or {}).get("rule")) or 0 for b in boxes]
            if key in self._perf_bp:          # 3.15.0
                rules.append((self._perf_bp[key].get("data") or {}).get("rule") or 0)
            checked = bool(rules) and all(r >= 2 for r in rules)
            for c in site:
                verdict, lk, pic = await self._judge_file(c["path"], seen, checked=checked)
                if kept >= MAX_PHOTOS or verdict in ("wide", "same", "faces"):
                    self.remove_custom_photo(owner, c["id"], reload=False)   # read once at the end
                    st["removed"] += 1
                    continue
                kept += 1
                if lk:
                    seen.append(pic)
            for box in ("fansdb", "stashdb", "pmvstash", "babepedia"):   # 3.15.0: Babepedia's last
                row = self._perf_bp.get(key) if box == "babepedia" else self._perf_sb.get((key, box))
                if not row:
                    continue
                data = dict(row.get("data") or {})
                tried: dict = fresh_tried(data.get("tried"), data.get("rule"))
                label = "Babepedia" if box == "babepedia" else stashbox.BOXES.get(box, {}).get("label", box)
                urls = self._bp_urls(row, display=True) if box == "babepedia" else data.get("images") or []
                for url in [u for u in urls if isinstance(u, str)]:
                    if kept >= MAX_PHOTOS or self._shutting_down:
                        break
                    if tried.get(url) == "kept" or skip(tried.get(url)):
                        continue
                    try:
                        raw = await safe_fetch.fetch_image(url)
                    except safe_fetch.FetchRefused as exc:
                        logger.warning("{} photo not saved: {}", label, exc)
                        tried[url] = failed()
                        continue
                    verdict, lk, pic = await self._judge(raw, seen)
                    if verdict is None:
                        tried[url] = failed()
                        continue
                    if verdict != "kept":
                        tried[url] = verdict
                        continue
                    try:
                        await self.add_custom_photo(owner, raw, label)
                    except Exception as exc:  # noqa: BLE001 -- the photo limit, a bad file: the next one
                        logger.warning("{} photo not saved: {}", label, exc)
                        tried[url] = failed()
                        continue
                    tried[url] = "kept"
                    seen.append(pic)
                    kept += 1
                    st["added"] += 1
                new = {**data, "rule": RULE, "tried": tried}
                if new != data:
                    if box == "babepedia":
                        self.db.set_performer_babepedia({**row, "data": new})
                    else:
                        self.db.set_performer_stashbox(key, box, row["sb_id"], row["name"], new, row.get("linked_by"))
                    row["data"] = new
            st["kept"] = kept
            if reload:
                await self._perf_reload()
            return st

    # ---------------------------------------------------------------- what needs doing
    def _profile_needs_photos(self, p: dict) -> str:
        """Why the profile's photos are checked ("" = they aren't): "rules" -- not checked by these
        rules yet; "untried" -- room left and a site photo not tried yet (or a failed one's week is
        over); "chosen" (3.15.0) -- photos you chose, one's file is missing and can be fetched again."""
        if p["id"] in self._perf_picks:
            return "chosen" if self._picks_missing(p["id"]) else ""
        if (p.get("photo_info") or {}).get("rule") != RULE:
            return "rules"
        if any(((self._perf_sb.get(kb) or {}).get("data") or {}).get("rule") != RULE for kb in self._profile_links(p["id"])):
            return "rules"
        bp = self._bp_of(p["id"])   # 3.15.0
        if bp and (bp[1].get("data") or {}).get("rule") != RULE and self._bp_urls(bp[1], display=True):
            return "rules"
        if len(self._site_photos(p)) >= MAX_PHOTOS:
            return ""
        tried = (p.get("photo_info") or {}).get("tried") or {}
        if any(_open(tried.get(u)) for u in self._tpdb_candidates(p.get("data") or {})):
            return "untried"
        for kb in self._profile_links(p["id"]):
            d = (self._perf_sb.get(kb) or {}).get("data") or {}
            if any(_open((d.get("tried") or {}).get(u)) for u in d.get("images") or []):
                return "untried"
        if bp and any(_open(((bp[1].get("data") or {}).get("tried") or {}).get(u)) for u in self._bp_urls(bp[1], display=True)):
            return "untried"
        return ""

    def _local_keys_with_site_photos(self) -> list[tuple[str, str]]:
        """(name key, why) of performers not on ThePornDB with a FansDB / StashDB / Babepedia link
        not checked by these rules yet, or with room and a photo not tried yet (see _profile_needs_photos)."""
        out: dict[str, str] = {}
        linked = {k for k, r in self._perf_names.items() if r.get("status") == "linked" and r.get("performer_id") in self._perf_by_id}
        for (key, _box), r in self._perf_sb.items():
            if key in linked or key in out:
                continue
            if self._local_id(key) in self._perf_picks:   # 3.15.0: chosen by you
                if self._picks_missing(self._local_id(key)):
                    out[key] = "chosen"
                continue
            d = r.get("data") or {}
            site = sum(1 for c in self._perf_custom.get(self._local_id(key), []) if (c.get("created_by") or "") in SITE_LABELS)
            if d.get("rule") != RULE:
                out[key] = "rules"
            elif site < MAX_PHOTOS and any(_open((d.get("tried") or {}).get(u)) for u in d.get("images") or []):
                out[key] = "untried"
        for key, r in self._perf_bp.items():   # 3.15.0: Babepedia, the same way
            if key in linked or key in out or self._local_id(key) in self._perf_picks:
                continue
            d, urls = r.get("data") or {}, self._bp_urls(r, display=True)
            site = sum(1 for c in self._perf_custom.get(self._local_id(key), []) if (c.get("created_by") or "") in SITE_LABELS)
            if urls and d.get("rule") != RULE:
                out[key] = "rules"
            elif urls and site < MAX_PHOTOS and any(_open((d.get("tried") or {}).get(u)) for u in urls):
                out[key] = "untried"
        return list(out.items())

    async def fill_all_performer_photos(self, *, title: Optional[str] = None) -> int:
        """Every profile / performer that needs it (see above). Shown on Tasks (3.15.1: always;
        inside the daily job, as its step), stoppable; what's done is kept. -> how many changed."""
        title = title or L("Checking performer photos")
        # 3.17.3: the performer photos folder you set isn't there (a drive unplugged): wait for it --
        # checking now would download every photo again into the default folder instead
        for what in ("performer photos", "your own performer photos"):
            if (gone := self.settings.folder_unreachable(what)):
                logger.warning("Performer photos not checked: the folder for {} ({}) can't be reached", what, gone)
                return 0
        self._perf_load()
        todo = [("p", p["id"], p["name"], why) for p in self._perf_by_id.values() if (why := self._profile_needs_photos(p))]
        todo += [("l", k, (self._perf_local.get(k) or {}).get("name") or k, why) for k, why in self._local_keys_with_site_photos()]
        if not todo:
            return 0
        # 3.17.2: why each one is checked, on Tasks and in the log (user: "why does it run every start?")
        why: dict[str, list[str]] = {"rules": [], "untried": [], "chosen": []}
        for _kind, _ident, name, reason in todo:
            why[reason].append(name)
        logger.info("Performer photos to check: {} ({})", len(todo), "; ".join(
            f"{reason}: {len(names)} -- {', '.join(names[:10])}{' ...' if len(names) > 10 else ''}" for reason, names in why.items() if names))
        st = {"done": 0, "changed": 0, "removed": 0, "added": 0, "name": ""}

        async def run() -> None:
            # 3.17.11: the performer tables are read again every RELOAD_EVERY performers and at the end,
            # not after each one (with thousands of profiles that kept ~150 MB+ from the system)
            try:
                for n, (kind, ident, name, _why) in enumerate(todo, 1):
                    if self._shutting_down:
                        break
                    st["name"] = name
                    self._perf_step = {"stage": L("Checking photos"), "detail": name}
                    await one_performer(kind, ident, name)
                    if n % RELOAD_EVERY == 0:
                        await self._perf_reload()
            finally:
                await self._perf_reload()

        async def one_performer(kind: str, ident: str, name: str) -> None:
            try:
                one = await (self.fill_profile_photos(ident, reload=False) if kind == "p"
                             else self.fill_local_photos(ident, reload=False))
            except Exception as exc:  # noqa: BLE001 -- one performer never stops the rest
                logger.warning("Photos of {} not checked: {}", name, exc)
                one = {"removed": 0, "added": 0}
            st["done"] += 1
            st["removed"] += one["removed"]
            st["added"] += one["added"]
            st["changed"] += bool(one["removed"] or one["added"])

        async with activity.track("performer_photos_check", title, stop=True, source="auto",
                                  progress=lambda: {"stage": L("Checking photos"), "done": st["done"], "total": len(todo),
                                                    "detail": st["name"]}) as act:
            await run()
            if act.kind == "performer_photos_check":   # not inside the daily job's own entry
                act.summary = L("{n} performers checked ({rules} not checked by the current photo rules yet, {untried} with "
                                "site photos not tried yet or due again, {chosen} with a chosen photo to make again): {removed} photos "
                                "removed (landscape, the same as another, or more than one face), {added} added",
                                n=st["done"], rules=len(why["rules"]), untried=len(why["untried"]), chosen=len(why["chosen"]),
                                removed=st["removed"], added=st["added"])
        if st["removed"] or st["added"]:
            logger.info("Performer photos: {} checked, {} removed, {} added", st["done"], st["removed"], st["added"])
        await asyncio.to_thread(self._forget_gone_photo_looks)
        return st["changed"]

    def _forget_gone_photo_looks(self) -> None:
        """BLOCKING. 3.17.16: remembered looks of photo files that are gone (removed, replaced)."""
        memo = self._photo_memo()
        if memo is None:
            return
        try:
            gone = [p for p in memo.photo_look_paths() if not os.path.isfile(p)]
            if gone:
                memo.delete_photo_looks(gone)
        except Exception as exc:  # noqa: BLE001 -- only tidying
            logger.debug("Remembered photo looks not tidied: {}", exc)

    async def check_performer_photos_at_start(self) -> None:
        """The first start of 3.14.0 / 3.14.1 (and after a stop halfway): every profile by the new rules."""
        await asyncio.sleep(30)    # after the app has settled
        try:   # 3.15.0: first the links the sites list to each other (site_links.py)
            await self.auto_link_all()
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            logger.exception("Linking the sites to each other failed")
        try:   # 3.16.0: pictures left from choosing photos (photo_picks.py)
            await self.prune_choice_caches()
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            logger.exception("Removing pictures left from choosing performer photos failed")
        try:   # 3.15.0: the Babepedia pages due (babepedia_links.py)
            await self.babepedia_all()
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            logger.exception("Reading Babepedia pages failed")
        try:
            await self.fill_all_performer_photos(title=L("Checking performer photos"))
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            logger.exception("Checking performer photos failed")
        try:   # 3.15.0: then the faces in the sites' other photos (face_refs.py; only with Faces on)
            await self.learn_faces_from_sites(title=L("Learning faces from the sites' photos"))
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            logger.exception("Learning faces from the sites' photos failed")

    # ---------------------------------------------------------------- the sites' icons (badges)
    ICON_SITES = ("tpdb", "fansdb", "stashdb", "pmvstash", "babepedia")
    ICON_KEEP = 30 * 86400     # fetched again after this
    ICON_RETRY = 86400         # a site that gave none: asked again after this

    def _icon_origin(self, site: str) -> Optional[str]:
        from urllib.parse import urlsplit
        if site == "tpdb":
            base = tpdb.SITE_URL
        elif site == "babepedia":   # 3.15.0
            base = "https://www.babepedia.com/"
        else:
            try:
                base = stashbox.site_url(site, "x")
            except stashbox.StashBoxError:
                return None
        parts = urlsplit(base)
        return f"{parts.scheme}://{parts.netloc}" if parts.scheme in ("http", "https") and parts.netloc else None

    async def site_icon(self, site: str) -> Optional[bytes]:
        """The site's own icon (its /favicon.ico) as a 64 px PNG, fetched once by the server
        (backend/safe_fetch.py rules) and kept in data/site_icons; None when it has none."""
        if site not in self.ICON_SITES:
            return None
        folder = self.settings.library_db_file.parent / "site_icons"
        png, miss = folder / f"{site}.png", folder / f"{site}.none"
        now = time.time()
        if png.is_file() and now - png.stat().st_mtime < self.ICON_KEEP:
            return png.read_bytes()
        if miss.is_file() and now - miss.stat().st_mtime < self.ICON_RETRY:
            return png.read_bytes() if png.is_file() else None
        origin = self._icon_origin(site)
        data = None
        if origin:
            from .. import safe_fetch
            try:
                data = await asyncio.to_thread(_icon_png, await safe_fetch.fetch_image(origin + "/favicon.ico"))
            except (safe_fetch.FetchRefused, ValueError) as exc:
                logger.info("No icon from {} ({})", origin, exc)
        folder.mkdir(parents=True, exist_ok=True)
        if data:
            tmp = folder / f"{site}.png.part"
            tmp.write_bytes(data)
            os.replace(tmp, png)
            miss.unlink(missing_ok=True)
            return data
        miss.write_text(json.dumps({"at": now}))
        return png.read_bytes() if png.is_file() else None   # an older one, if there is


def _icon_png(data: bytes) -> bytes:
    """BLOCKING. An icon (ICO / PNG / ...) -> a 64 px PNG; ValueError if it isn't a picture."""
    from PIL import Image
    try:
        with Image.open(io.BytesIO(data)) as im:
            if getattr(im, "format", "") == "ICO":   # the biggest size in the .ico
                sizes = sorted(im.info.get("sizes") or [], key=lambda s: s[0] * s[1])
                if sizes:
                    im.size = sizes[-1]
            im = im.convert("RGBA")
            im.thumbnail((64, 64))
            out = io.BytesIO()
            im.save(out, "PNG")
            return out.getvalue()
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"not a picture: {exc}") from None
