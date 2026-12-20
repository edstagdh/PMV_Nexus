"""File fingerprints for PMVStash (4.2.0, library_mixins/scene_contrib.py), the way Stash makes them.

- oshash: the OpenSubtitles hash -- the file's size plus its first and last 64 KB read as 64-bit
  little-endian numbers, summed (mod 2^64): 16 hex digits. Cheap: 128 KB read, whatever the size.
- md5: of the whole file. Reads all of it (minutes for a big file on a slow disk).
Both read files only: call them in a worker thread (asyncio.to_thread).
"""
from __future__ import annotations

import hashlib
import os
import struct

CHUNK = 64 * 1024


def oshash(path: str) -> str:
    size = os.path.getsize(path)
    if size == 0:
        raise ValueError("empty file")
    total = size
    with open(path, "rb") as f:
        head = f.read(min(CHUNK, size))
        f.seek(max(0, size - CHUNK))
        tail = f.read(CHUNK)
    for part in (head, tail):
        part = part + b"\0" * (-len(part) % 8)        # a file under 64 KB: the last word padded
        for (word,) in struct.iter_unpack("<Q", part):
            total = (total + word) & 0xFFFFFFFFFFFFFFFF
    return f"{total:016x}"


def md5(path: str, block: int = 4 * 1024 * 1024) -> str:
    h = hashlib.md5(usedforsecurity=False)
    with open(path, "rb") as f:
        while chunk := f.read(block):
            h.update(chunk)
    return h.hexdigest()
