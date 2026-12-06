"""Files written whole or not at all (3.17.3).

A crash, power cut or full disk while writing a file in place can leave half of it -- for a
details JSON that's the only copy of a video gone from the site, for settings_overrides.json
every setting. write_text() writes "<name>.<random>.tmp" next to the file, flushes it to disk,
then os.replace()s it over the old one (one step on Windows and Linux): readers see the old
file or the new one, never part of one. Standard library only (folders.py may not import config).
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path


def write_text(path, text: str, encoding: str = "utf-8") -> None:
    path = Path(path)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding=encoding, newline="") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def write_json(path, data, **dumps) -> None:
    write_text(path, json.dumps(data, **({"indent": 2, "ensure_ascii": False} | dumps)))
