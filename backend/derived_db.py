"""data/derived.db (3.12.0): the second database, for data the app can make again from the
videos -- shared-scene fingerprints (library_mixins/scenes.py) and faces found in videos and
performer photos (library_mixins/faces.py).

Why its own file: SQLite lets one connection write at a time, so a long job writing a lot here
no longer makes the main database (library.db: ratings, watch positions, settings) wait, and the
main database and its backups stay small. Nothing here is a decision of yours: your approved or
rejected face matches are in library.db. Losing this file loses nothing that can't be made again
(Maintenance -> Shared scenes -> Find now, Faces -> Scan).

The upgrade step "derived_db" (backend/upgrades/steps.py) moves the 3.9.0 shared-scene tables here
from library.db once.
"""
from __future__ import annotations

import json
import time
import sqlite3
from pathlib import Path
from typing import Iterable, Optional

from .db import _LockedConnection

SCHEMA = """
CREATE TABLE IF NOT EXISTS scene_hashes (
    video_id   TEXT PRIMARY KEY,
    version    INTEGER NOT NULL,
    sb_made_at REAL,                   -- the seekbar previews they were made from
    data       BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS scene_links (
    a        TEXT NOT NULL,
    b        TEXT NOT NULL,
    frames_a INTEGER NOT NULL,
    frames_b INTEGER NOT NULL,
    scenes   TEXT NOT NULL,            -- JSON [[a_from, a_to, b_from, b_to], ...] seconds
    PRIMARY KEY (a, b)
);
CREATE INDEX IF NOT EXISTS idx_scene_links_b ON scene_links(b);
-- faces in the photos of performers (the references a face in a video is compared with)
CREATE TABLE IF NOT EXISTS face_refs (
    performer_id TEXT NOT NULL,
    photo        TEXT NOT NULL,        -- the photo's file name
    photo_mtime  REAL,                 -- read again when the photo changes
    version      INTEGER NOT NULL,     -- faces.MODEL_VERSION
    embedding    BLOB,                 -- 128 float32, NULL: no usable face in that photo
    quality      REAL,
    PRIMARY KEY (performer_id, photo)
);
-- 3.15.0: more faces of a performer, from the sites' photos that aren't shown (library_mixins/face_refs.py):
-- one row per photo address, its face's numbers (the photo itself isn't kept)
CREATE TABLE IF NOT EXISTS face_site_refs (
    performer_id TEXT NOT NULL,
    url_id       TEXT NOT NULL,        -- sha1(url)[:16]
    source       TEXT NOT NULL,        -- tpdb | fansdb | stashdb | babepedia
    url          TEXT NOT NULL,
    version      INTEGER NOT NULL,     -- faces.MODEL_VERSION
    verdict      TEXT NOT NULL,        -- ok | none | many | blurry | failed:<time>
    embedding    BLOB,                 -- 128 float32 when ok
    quality      REAL,
    sharp        REAL,                 -- how sharp the face is (variance of the Laplacian)
    checked_at   REAL NOT NULL,
    PRIMARY KEY (performer_id, url_id)
);
-- faces found in a video's pictures (seekbar previews, thumbnail, frames)
CREATE TABLE IF NOT EXISTS face_detections (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id   TEXT NOT NULL,
    source     TEXT NOT NULL,          -- storyboard | thumbnail | frame
    at_seconds REAL,                   -- where in the video, when known
    box        TEXT NOT NULL,          -- JSON [x, y, w, h] in the source picture
    quality    REAL NOT NULL,          -- the detector's score, 0..1
    embedding  BLOB NOT NULL,          -- 128 float32
    crop       BLOB                    -- small JPEG of the face, for reviewing matches
);
CREATE INDEX IF NOT EXISTS idx_face_det_video ON face_detections(video_id);
CREATE TABLE IF NOT EXISTS face_scans (
    video_id   TEXT PRIMARY KEY,
    version    INTEGER NOT NULL,       -- faces.MODEL_VERSION
    signature  TEXT NOT NULL,          -- what was read (sources and their dates): read again when it changes
    scanned_at REAL NOT NULL,
    faces      INTEGER NOT NULL
);
-- 3.17.16: what the performer-photo check learnt (library_mixins/performer_photos.py), so a profile's
-- kept photos aren't read and compared again every time it's checked
CREATE TABLE IF NOT EXISTS photo_looks (
    path     TEXT PRIMARY KEY,
    size     INTEGER NOT NULL,         -- the file's size and time: read again when either changes
    mtime_ns INTEGER NOT NULL,
    width    INTEGER NOT NULL,
    height   INTEGER NOT NULL,
    hash     TEXT NOT NULL             -- 64-bit difference hash, 16 hex digits
);
-- 4.0.0: Radar (library_mixins/radar.py): new PMVHaven videos with favourite performers, as found
-- (the site's details, slimmed); forgotten after settings.radar.keep_days
CREATE TABLE IF NOT EXISTS radar_videos (
    video_id  TEXT PRIMARY KEY,
    data      TEXT NOT NULL,             -- JSON: title, thumbnail, streams, stars, tags...
    people    TEXT NOT NULL,             -- JSON list: performer keys (spellings.key) it was found for
    uploaded  REAL NOT NULL,             -- when it went up on the site
    found_at  REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS photo_pairs (
    a       TEXT NOT NULL,             -- "<hash>-<w>x<h>" of one photo (the smaller key first)
    b       TEXT NOT NULL,
    version INTEGER NOT NULL,          -- performer_photos.PAIR_VERSION: compared by these rules
    same    INTEGER NOT NULL,          -- 1: the same picture (a crop / zoom of the other)
    PRIMARY KEY (a, b)
);
"""


class DerivedDB:
    """Like LibraryDB: synchronous, one connection used under one lock."""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        conn = sqlite3.connect(str(path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        self._conn = _LockedConnection(conn)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._conn.execute("PRAGMA busy_timeout=5000")
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def size(self) -> int:
        total = 0
        for suffix in ("", "-wal"):
            p = Path(str(self.path) + suffix)
            if p.is_file():
                total += p.stat().st_size
        return total

    # ------------------------------------------------------------ performer photos (3.17.16)
    MAX_PAIRS = 200_000

    def photo_look(self, path: str) -> Optional[tuple]:
        r = self._conn.execute("SELECT size, mtime_ns, width, height, hash FROM photo_looks WHERE path = ?", (path,)).fetchone()
        return tuple(r) if r else None

    def set_photo_look(self, path: str, size: int, mtime_ns: int, width: int, height: int, h: str) -> None:
        self._conn.execute("INSERT OR REPLACE INTO photo_looks (path, size, mtime_ns, width, height, hash) VALUES (?, ?, ?, ?, ?, ?)",
                           (path, size, mtime_ns, width, height, h))
        self._conn.commit()

    def photo_look_paths(self) -> list[str]:
        return [r["path"] for r in self._conn.execute("SELECT path FROM photo_looks")]

    def delete_photo_looks(self, paths: Iterable[str]) -> None:
        self._conn.executemany("DELETE FROM photo_looks WHERE path = ?", [(p,) for p in paths])
        self._conn.commit()

    def photo_pairs(self, key: str, others: list[str], version: int) -> dict[str, bool]:
        """{other key: same?} for the pairs of `key` already compared by these rules."""
        out: dict[str, bool] = {}
        for i in range(0, len(others), 400):
            part = others[i:i + 400]
            marks = ",".join("?" * len(part))
            for r in self._conn.execute(
                    f"SELECT a, b, same FROM photo_pairs WHERE version = ? AND "
                    f"((a = ? AND b IN ({marks})) OR (b = ? AND a IN ({marks})))", (version, key, *part, key, *part)):
                out[r["b"] if r["a"] == key else r["a"]] = bool(r["same"])
        return out

    def set_photo_pairs(self, rows: list[tuple[str, str, bool]], version: int) -> None:
        if not rows:
            return
        self._conn.executemany("INSERT OR REPLACE INTO photo_pairs (a, b, version, same) VALUES (?, ?, ?, ?)",
                               [(min(a, b), max(a, b), version, int(same)) for a, b, same in rows])
        n = self._conn.execute("SELECT COUNT(*) FROM photo_pairs").fetchone()[0]
        if n > self.MAX_PAIRS:   # the oldest go: only a little time is lost when one is compared again
            self._conn.execute("DELETE FROM photo_pairs WHERE rowid IN (SELECT rowid FROM photo_pairs ORDER BY rowid LIMIT ?)",
                               (n - self.MAX_PAIRS,))
        self._conn.commit()

    # ------------------------------------------------------------ Radar (4.0.0)
    def radar_rows(self, since: float = 0) -> list[dict]:
        rows = self._conn.execute("SELECT video_id, data, people, uploaded, found_at FROM radar_videos WHERE uploaded >= ? "
                                  "ORDER BY uploaded DESC", (since,)).fetchall()
        out = []
        for r in rows:
            try:
                out.append({"id": r["video_id"], "data": json.loads(r["data"]), "people": json.loads(r["people"]),
                            "uploaded": r["uploaded"], "found_at": r["found_at"]})
            except ValueError:
                continue
        return out

    def radar_ids(self) -> set[str]:
        return {r["video_id"] for r in self._conn.execute("SELECT video_id FROM radar_videos")}

    def put_radar(self, rows: list[tuple]) -> None:
        """rows: (video_id, data dict, people list, uploaded); found_at kept for ones already there."""
        now = time.time()
        self._conn.executemany(
            "INSERT INTO radar_videos (video_id, data, people, uploaded, found_at) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(video_id) DO UPDATE SET data = excluded.data, people = excluded.people, uploaded = excluded.uploaded",
            [(v, json.dumps(d, ensure_ascii=False), json.dumps(sorted(set(p))), u, now) for v, d, p, u in rows])
        self._conn.commit()

    def prune_radar(self, before: float) -> int:
        n = self._conn.execute("DELETE FROM radar_videos WHERE uploaded < ?", (before,)).rowcount
        self._conn.commit()
        return n

    # ------------------------------------------------------------ shared scenes (3.9.0)
    def scene_hash_marks(self) -> dict[str, tuple[int, Optional[float]]]:
        return {r["video_id"]: (r["version"], r["sb_made_at"])
                for r in self._conn.execute("SELECT video_id, version, sb_made_at FROM scene_hashes")}

    def scene_hash_blobs(self) -> dict[str, bytes]:
        return {r["video_id"]: bytes(r["data"]) for r in self._conn.execute("SELECT video_id, data FROM scene_hashes")}

    def set_scene_hash(self, video_id: str, version: int, sb_made_at: Optional[float], data: bytes) -> None:
        self._conn.execute("INSERT OR REPLACE INTO scene_hashes (video_id, version, sb_made_at, data) VALUES (?, ?, ?, ?)",
                           (video_id, version, sb_made_at, data))
        self._conn.commit()

    def delete_scene_hashes(self, video_ids: Iterable[str]) -> None:
        self._conn.executemany("DELETE FROM scene_hashes WHERE video_id = ?", [(v,) for v in video_ids])
        self._conn.commit()

    def replace_scene_links(self, rows: list[tuple]) -> None:
        """rows: (a, b, frames_a, frames_b, scenes list) -- the whole set, found again."""
        with self._conn.lock:
            try:
                self._conn.execute("DELETE FROM scene_links")
                self._conn.executemany("INSERT OR REPLACE INTO scene_links (a, b, frames_a, frames_b, scenes) VALUES (?, ?, ?, ?, ?)",
                                       [(a, b, fa, fb, json.dumps(sc)) for a, b, fa, fb, sc in rows])
                self._conn.commit()
            except BaseException:
                self._conn.rollback()
                raise

    def scene_link_rows(self) -> list[dict]:
        out = []
        for r in self._conn.execute("SELECT * FROM scene_links"):
            d = dict(r)
            d["scenes"] = json.loads(d["scenes"] or "[]")
            out.append(d)
        return out

    def scene_data_size(self) -> int:
        row = self._conn.execute("SELECT COALESCE(SUM(LENGTH(data)), 0) FROM scene_hashes").fetchone()
        return int(row[0] or 0)

    # ------------------------------------------------------------ faces (3.12.0)
    def face_ref_rows(self) -> list[dict]:
        return [dict(r) for r in self._conn.execute(
            "SELECT performer_id, photo, photo_mtime, version, embedding, quality FROM face_refs")]

    def set_face_ref(self, performer_id: str, photo: str, mtime: Optional[float], version: int,
                     embedding: Optional[bytes], quality: Optional[float]) -> None:
        self._conn.execute("INSERT OR REPLACE INTO face_refs (performer_id, photo, photo_mtime, version, embedding, quality) "
                           "VALUES (?, ?, ?, ?, ?, ?)", (performer_id, photo, mtime, version, embedding, quality))
        self._conn.commit()

    def delete_face_refs(self, keys: Iterable[tuple[str, str]]) -> None:
        self._conn.executemany("DELETE FROM face_refs WHERE performer_id = ? AND photo = ?", list(keys))
        self._conn.commit()

    # ------------------------------------------------------------ faces from more site photos (3.15.0)
    def face_site_ref_rows(self, performer_id: Optional[str] = None) -> list[dict]:
        sql = "SELECT performer_id, url_id, source, url, version, verdict, embedding, quality, sharp, checked_at FROM face_site_refs"
        args: tuple = ()
        if performer_id is not None:
            sql += " WHERE performer_id = ?"
            args = (performer_id,)
        return [dict(r) for r in self._conn.execute(sql, args)]

    def set_face_site_ref(self, performer_id: str, url_id: str, source: str, url: str, version: int, verdict: str,
                          embedding: Optional[bytes], quality: Optional[float], sharp: Optional[float], at: float) -> None:
        self._conn.execute("INSERT OR REPLACE INTO face_site_refs (performer_id, url_id, source, url, version, verdict, embedding, "
                           "quality, sharp, checked_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                           (performer_id, url_id, source, url, version, verdict, embedding, quality, sharp, at))
        self._conn.commit()

    def delete_face_site_refs(self, performer_id: str, url_ids: Optional[Iterable[str]] = None) -> None:
        if url_ids is None:
            self._conn.execute("DELETE FROM face_site_refs WHERE performer_id = ?", (performer_id,))
        else:
            self._conn.executemany("DELETE FROM face_site_refs WHERE performer_id = ? AND url_id = ?",
                                   [(performer_id, u) for u in url_ids])
        self._conn.commit()

    def face_site_refs_mark(self) -> str:
        """Changes whenever a usable face is added or removed (Finding faces then compares again)."""
        r = self._conn.execute("SELECT COUNT(*), COALESCE(MAX(checked_at), 0) FROM face_site_refs WHERE verdict = 'ok'").fetchone()
        return f"{r[0]}:{r[1]}"

    def face_scan_of(self, video_id: str) -> Optional[dict]:
        """3.14.1: when a video was read and how many faces were kept, or None (not read)."""
        r = self._conn.execute("SELECT scanned_at, faces FROM face_scans WHERE video_id = ?", (video_id,)).fetchone()
        return {"at": r[0], "faces": r[1]} if r else None

    def face_scan_marks(self) -> dict[str, tuple[int, str]]:
        return {r["video_id"]: (r["version"], r["signature"])
                for r in self._conn.execute("SELECT video_id, version, signature FROM face_scans")}

    def replace_face_detections(self, video_id: str, version: int, signature: str, faces: list[dict]) -> None:
        """One video's faces, read again: the old ones are replaced in one go."""
        with self._conn.lock:
            try:
                self._conn.execute("DELETE FROM face_detections WHERE video_id = ?", (video_id,))
                for f in faces:
                    self._conn.execute(
                        "INSERT INTO face_detections (video_id, source, at_seconds, box, quality, embedding, crop) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (video_id, f["source"], f.get("at"), json.dumps(f["box"]), f["quality"], f["embedding"], f.get("crop")))
                self._conn.execute("INSERT OR REPLACE INTO face_scans (video_id, version, signature, scanned_at, faces) "
                                   "VALUES (?, ?, ?, strftime('%s','now'), ?)", (video_id, version, signature, len(faces)))
                self._conn.commit()
            except BaseException:
                self._conn.rollback()
                raise

    def face_detections_of(self, video_id: str) -> list[tuple[int, bytes]]:
        return [(r["id"], bytes(r["embedding"])) for r in self._conn.execute(
            "SELECT id, embedding FROM face_detections WHERE video_id = ?", (video_id,))]

    def face_detection(self, detection_id: int) -> Optional[dict]:
        row = self._conn.execute("SELECT id, video_id, source, at_seconds, crop FROM face_detections WHERE id = ?",
                                 (detection_id,)).fetchone()
        return dict(row) if row else None

    def face_detections_info(self, ids: list[int]) -> dict[int, dict]:
        """3.13.0: where each face was found -- {id: {video_id, source, at_seconds, box}} (no pictures)."""
        out: dict[int, dict] = {}
        for i in range(0, len(ids), 500):
            chunk = ids[i:i + 500]
            for r in self._conn.execute(f"SELECT id, video_id, source, at_seconds, box FROM face_detections WHERE id IN "
                                        f"({','.join('?' * len(chunk))})", chunk):
                d = dict(r)
                try:
                    d["box"] = json.loads(d["box"]) if d["box"] else None
                except ValueError:
                    d["box"] = None
                out[d["id"]] = d
        return out

    def delete_face_videos(self, video_ids: Iterable[str]) -> None:
        ids = [(v,) for v in video_ids]
        self._conn.executemany("DELETE FROM face_detections WHERE video_id = ?", ids)
        self._conn.executemany("DELETE FROM face_scans WHERE video_id = ?", ids)
        self._conn.commit()

    def face_counts(self) -> dict:
        scans = self._conn.execute("SELECT COUNT(*), COALESCE(SUM(faces), 0) FROM face_scans").fetchone()
        refs = self._conn.execute("SELECT COUNT(DISTINCT performer_id) FROM face_refs WHERE embedding IS NOT NULL").fetchone()
        site = self._conn.execute("SELECT COUNT(*) FROM face_site_refs WHERE verdict = 'ok'").fetchone()   # 3.15.0
        size = self._conn.execute("SELECT COALESCE(SUM(LENGTH(embedding) + COALESCE(LENGTH(crop), 0)), 0) FROM face_detections").fetchone()
        return {"videos": scans[0], "faces": scans[1], "performers": refs[0], "size": int(size[0] or 0), "site_faces": site[0]}
