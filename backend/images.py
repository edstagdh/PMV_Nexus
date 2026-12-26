"""
Images stored as WebP (2.15.0): performer photos are saved as WebP when they're
downloaded, and Maintenance -> Performers -> "Convert photos to WebP" converts
those saved before. WebP at quality 80 is usually 25-35% smaller than the same
JPEG and much smaller than PNG; photos larger than MAX_SIDE on their long side
are also scaled down (the app never shows them bigger).

Pillow does the work (requirements.txt). Rotation from EXIF is applied,
transparency is kept, animated images keep their first frame.
"""
from __future__ import annotations
from .i18n import L

import io
import os
from pathlib import Path

MAX_SIDE = 1600   # pixels, long side
QUALITY = 80      # WebP quality (0-100)
METHOD = 4        # WebP effort (0-6): 6 is ~2x slower for a few % smaller


def to_webp(data: bytes, max_side: int = MAX_SIDE, quality: int = QUALITY) -> bytes:
    """Any image Pillow reads -> WebP bytes, at most `max_side` on its long side.
    Raises ValueError if it isn't an image."""
    from PIL import Image, ImageOps, UnidentifiedImageError
    try:
        with Image.open(io.BytesIO(data)) as im:
            im.seek(0)
            im = ImageOps.exif_transpose(im)
            if im.mode in ("P", "LA", "PA") or (im.mode == "RGBA"):
                im = im.convert("RGBA")
            elif im.mode != "RGB":
                im = im.convert("RGB")
            if max(im.size) > max_side:
                im.thumbnail((max_side, max_side), Image.LANCZOS)
            out = io.BytesIO()
            im.save(out, "WEBP", quality=quality, method=METHOD)
            return out.getvalue()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError(L('Not a usable image ({name})', name=exc.__class__.__name__)) from exc



# 4.3.0: video thumbnails
THUMB_SIDE = 1920      # long side at most (never made bigger)
THUMB_QUALITY = 85


def is_webp(data: bytes) -> bool:
    return data[:4] == b"RIFF" and data[8:12] == b"WEBP"


def thumbnail_to_webp(path) -> tuple[Path, int, int]:
    """BLOCKING. A video thumbnail file -> (the WebP file, bytes before, bytes after). Made as
    "<same name>.webp" next to it (written whole, then the old file removed); already WebP: only
    renamed when its name says otherwise. Raises ValueError when it isn't a usable image (the file
    is left as it is) and OSError when it can't be read or written."""
    path = Path(path)
    data = path.read_bytes()
    target = path.with_suffix(".webp")
    if is_webp(data):
        if path.suffix.lower() == ".webp":
            return path, len(data), len(data)
        out = data
    else:
        out = to_webp(data, max_side=THUMB_SIDE, quality=THUMB_QUALITY)
    tmp = target.with_name(target.name + ".part")
    tmp.write_bytes(out)
    os.replace(tmp, target)
    if path != target:
        try:
            path.unlink()
        except OSError:   # in use (being shown right now on Windows): Untracked files lists it
            pass
    return target, len(data), len(out)


PORTRAIT_SIDE = 1200   # 3.15.0: a chosen photo's height at most (the frame is 2:3)


def crop_portrait(data: bytes, crop=None, max_height: int = PORTRAIT_SIDE) -> bytes:
    """3.15.0 (photos chosen for a performer): the part `crop` = [x, y, w, h] (parts of the
    picture as it's shown, rotation from EXIF applied, 0..1) made exactly 2:3 around its middle
    and kept inside the picture; None: the biggest 2:3 part in the middle. -> WebP bytes.
    Raises ValueError (not a picture, a crop out of range, too small)."""
    from PIL import Image, ImageOps, UnidentifiedImageError
    if crop is not None:
        if (not isinstance(crop, (list, tuple)) or len(crop) != 4
                or not all(isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 1 for v in crop)):
            raise ValueError(L("Not a usable crop"))
        x, y, w, h = (float(v) for v in crop)
        if w < 0.02 or h < 0.02 or x + w > 1.001 or y + h > 1.001:
            raise ValueError(L("Not a usable crop"))
    try:
        with Image.open(io.BytesIO(data)) as im:
            im.seek(0)
            im = ImageOps.exif_transpose(im)
            im = im.convert("RGB")
            W, H = im.size
            if crop is None:
                x, y, w, h = 0.0, 0.0, 1.0, 1.0
            cx, cy = (x + w / 2) * W, (y + h / 2) * H
            pw, ph = w * W, h * H
            if pw / ph > 2 / 3:
                pw = ph * 2 / 3
            else:
                ph = pw * 3 / 2
            pw, ph = min(pw, W, H * 2 / 3), min(ph, H, W * 3 / 2)   # inside the picture, still 2:3
            left = min(max(cx - pw / 2, 0), W - pw)
            top = min(max(cy - ph / 2, 0), H - ph)
            box = (round(left), round(top), round(left + pw), round(top + ph))
            if box[2] - box[0] < 40:
                raise ValueError(L("That part of the picture is too small"))
            part = im.crop(box)
            if part.height > max_height:
                part = part.resize((round(max_height * 2 / 3), max_height), Image.LANCZOS)
            out = io.BytesIO()
            part.save(out, "WEBP", quality=QUALITY + 5, method=METHOD)
            return out.getvalue()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError(L('Not a usable image ({name})', name=exc.__class__.__name__)) from exc

def convert_file(path: str) -> tuple[str, int, int]:
    """Converts an image file to <same name>.webp and removes the original.
    Returns (new path, bytes before, bytes after). BLOCKING.
    If the original can't be removed (Windows: open elsewhere), the WebP is
    still used and the original is left for Maintenance -> Untracked files."""
    src = Path(path)
    data = src.read_bytes()
    webp = to_webp(data)
    dest = src.with_suffix(".webp")
    tmp = dest.with_name(dest.name + ".part")
    tmp.write_bytes(webp)
    os.replace(tmp, dest)
    if src != dest:
        try:
            src.unlink()
        except OSError:
            pass
    return str(dest), len(data), len(webp)
