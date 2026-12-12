"""Faces: the work done in the worker process (3.17.13, backend/workers.py).

Everything here takes and returns plain values (paths, bytes, numbers): the faces' 128 numbers
travel as bytes (faces.to_blob). The app (library_mixins/faces.py, face_refs.py,
performer_photos.py) reads and writes the database and calls these through workers.call /
call_sync, so OpenCV, numpy and the face models only ever live in the worker process.

The performers' faces for comparing (a few MB) are sent once per Finding faces and kept in the
worker (refs_load); a worker started again meanwhile doesn't have them -> refs_ready() False ->
sent again.
"""
from __future__ import annotations

from typing import Optional

from . import faces, workers
from .lazy_import import lazy

np = lazy("numpy")
cv2 = lazy("cv2")

SAME_FACE = 0.85  # two faces of one video this alike are one face shown again: only the better one is kept


# ------------------------------------------------------------ pictures
def _tile(sheet, info: dict, t: int):
    w, h, cols, rows = int(info["width"]), int(info["height"]), int(info["cols"]), int(info["rows"])
    r, c = divmod(t % (cols * rows), cols)
    tile = sheet[r * h:(r + 1) * h, c * w:(c + 1) * w]
    return tile if tile.size else None


def _pictures(spec: dict):
    """(source, seconds or None, picture, upscale below) for each picture of a video to read.
    spec: {"thumbnail": path, "frames": [(path, seconds)], "storyboard": {folder + its info},
    "every": read every n-th storyboard picture}."""
    if spec.get("thumbnail"):
        yield "thumbnail", None, faces.read_image(spec["thumbnail"]), 0
    for path, seconds in spec.get("frames") or ():
        yield "frame", seconds, faces.read_image(path), 400
    info = spec.get("storyboard")
    if info:
        from pathlib import Path
        per = int(info["cols"]) * int(info["rows"])
        total = int(info.get("frames") or info["sheets"] * per)
        sheet_no, sheet = -1, None
        for t in range(0, total, max(1, int(spec.get("every") or 1))):
            s = t // per
            if s != sheet_no:
                sheet_no, sheet = s, faces.read_image(str(Path(info["folder"]) / f"{s}.webp"))
            if sheet is None:
                continue
            tile = _tile(sheet, info, t)
            if tile is not None:
                yield "storyboard", t * float(info["interval"]), tile, 400


def video_faces(spec: dict, min_px: int, min_quality: float, upscale: bool, most: int) -> list[dict]:
    """WORKER. The clearest different faces in a video's pictures (at most `most`):
    [{box, quality, embedding (bytes), crop, source, at}]."""
    found = []
    for source, at, pic, upscale_below in _pictures(spec):
        for f in faces.find_faces(pic, min_size=min_px, min_quality=min_quality,
                                  upscale_below=upscale_below if upscale else 0, max_faces=12):
            f.update(source=source, at=at)
            found.append(f)
    found.sort(key=lambda f: -(f["quality"] * min(f["box"][2], f["box"][3])))
    kept: list = []
    for f in found:
        if len(kept) >= most:
            break
        if any(float(f["embedding"] @ k["embedding"]) >= SAME_FACE for k in kept):
            continue
        kept.append(f)
    return [{**f, "embedding": faces.to_blob(f["embedding"])} for f in kept]


def photo_face(path: str, min_px: int, min_quality: float) -> tuple[Optional[bytes], Optional[float]]:
    """WORKER. The biggest face of a performer photo -> (embedding bytes, quality), (None, None) without one."""
    found = faces.find_faces(faces.read_image(path), min_size=min_px, min_quality=min_quality, max_faces=3)
    if not found:
        return None, None
    return faces.to_blob(found[0]["embedding"]), found[0]["quality"]


def face_picture(source: dict, box: list, kind: str, size: int) -> Optional[bytes]:
    """BLOCKING, in the app (3.17.15: with Pillow, not OpenCV -- a page showing faces never waits
    behind a long job in the worker process). The picture a face was found in with the face marked
    (kind "frame"), or the face with some room around it, `size` px (kind "face"), as JPEG.
    source: {"path"} or, for a seekbar picture, {"path" (the sheet), "tile": t, "info"}."""
    import io
    from PIL import Image, ImageDraw, ImageOps
    try:
        with Image.open(source["path"]) as im:
            pic = ImageOps.exif_transpose(im).convert("RGB")   # as OpenCV read it for the scan
    except Exception:  # noqa: BLE001 -- missing / unreadable
        return None
    info = source.get("info")
    if info is not None:
        w, h, cols, rows = int(info["width"]), int(info["height"]), int(info["cols"]), int(info["rows"])
        r, c = divmod(int(source["tile"]) % (cols * rows), cols)
        pic = pic.crop((c * w, r * h, min(pic.width, (c + 1) * w), min(pic.height, (r + 1) * h)))
        if pic.width <= 0 or pic.height <= 0:
            return None
    x, y, w, h = (int(v) for v in box)
    W, H = pic.size
    if kind == "face":
        side = int(max(w, h) * 1.8)
        cx, cy = x + w // 2, y + h // 2
        x0, y0 = max(0, cx - side // 2), max(0, cy - side // 2)
        x1, y1 = min(W, x0 + side), min(H, y0 + side)
        if x1 <= x0 or y1 <= y0:
            return None
        part = pic.crop((x0, y0, x1, y1))
        scale = size / max(part.size)
        part = part.resize((max(1, round(part.width * scale)), max(1, round(part.height * scale))),
                           Image.BICUBIC if scale > 1 else Image.LANCZOS)
    else:
        scale = max(1.0, min(4.0, size / max(W, H)))
        part = pic.resize((round(W * scale), round(H * scale)), Image.BICUBIC) if scale > 1 else pic.copy()
        t = max(2, int(round(2 * scale)))
        ImageDraw.Draw(part).rectangle((int(x * scale), int(y * scale), int((x + w) * scale), int((y + h) * scale)),
                                       outline=(255, 200, 0), width=t)
    out = io.BytesIO()
    part.save(out, "JPEG", quality=88)
    return out.getvalue()


# ------------------------------------------------------------ comparing with the performers
def refs_ready(token: str) -> bool:
    return workers.cached("faces:" + token)


def refs_load(token: str, refs: dict, most: int) -> dict:
    """WORKER. refs: {performer_id: [(name, embedding bytes)]} (their photos first, then site faces,
    sharpest first) -> the ones that look like the rest are kept for comparing under `token`
    (face_refs.consistent_refs, at most `most`). -> {performer_id: [names kept]}."""
    from .library_mixins.face_refs import consistent_refs
    workers.cache.pop(next((k for k in workers.cache if k.startswith("faces:")), ""), None)   # one set at a time
    use = {}
    for pid, rows in refs.items():
        embs = [(n, faces.from_blob(b)) for n, b in rows]
        use[pid] = consistent_refs([(n, e) for n, e in embs if e is not None], most)
    workers.cache["faces:" + token] = faces.RefIndex({pid: [e for _n, e in rows] for pid, rows in use.items()})
    return {pid: [n for n, _e in rows] for pid, rows in use.items()}


def _dets(detections: list) -> list:
    return [(d, e) for d, e in ((d, faces.from_blob(b)) for d, b in detections) if e is not None]


def refs_assign(token: str, detections: list, skip: frozenset, line: float, margin: float) -> dict:
    """WORKER. faces.RefIndex.assign for one video's faces [(detection id, embedding bytes)].
    Raises KeyError when the performers' faces aren't loaded under `token`."""
    return workers.cache["faces:" + token].assign(_dets(detections), skip, line=line, margin=margin)


def refs_best(token: str, detections: list) -> dict:
    """WORKER. faces.RefIndex.best_matches for one video's faces."""
    return workers.cache["faces:" + token].best_matches(_dets(detections))
