"""The Wall (/wall), 3.14.0: what both of its modes share, and the tags mode.

- performers (3.9.0, PerformersMixin.performer_wall): performers and the videos they're in;
- tags (3.14.0, tag_wall): tags and the videos that have them.

Both answer {<dots>, "videos": [{..., "cast": [dot ids]}]} with the same video entries
(_wall_video), so the page works out the pairs, the focus and Random the same way for both.
"""
from __future__ import annotations

from typing import Optional

from ..spellings import fold, spellings


class WallMixin:
    def _wall_video(self, item, cast: list, plays: dict, started) -> dict:
        """One finished video on The Wall: its picture, preview, what Random sorts by (rating,
        site views / likes, when it was added, this user's plays, whether they started it) and
        `cast` = the ids of the dots it's joined to."""
        from .core import _acquired
        stats = item.site_stats or {}
        try:
            rating = float(str(item.ratings or "").replace("%", "")) if item.ratings else None
        except ValueError:
            rating = None
        return {"id": item.id, "title": item.title or "", "creator": item.creator or "",
                "length": item.tech_duration or "", "cast": cast,
                "thumb": (f"/api/library/{item.id}/thumbnail?v={item.thumbnail_updated_at or ''}"
                          if item.thumbnail_path else None),
                "preview": (f"/api/library/{item.id}/preview?v={item.preview_updated_at or ''}"
                            if item.preview_path else None),
                "rating": rating, "views": stats.get("views"), "likes": stats.get("likes"),
                "added": _acquired(item), "plays": plays.get(item.id, 0), "started": item.id in started}

    def _wall_user(self, user_id: Optional[str]) -> tuple[dict, object]:
        plays = self.db.user_play_counts(user_id) if user_id else {}
        started = self._wp_for(user_id) if user_id else {}
        return plays, started

    def tag_wall(self, user_id: Optional[str] = None) -> dict:
        """The tags mode: every tag of a finished video, as the library shows it (one writing per
        tag, rename rules applied), and the videos with them. Ids are short ("t0", "t1"...) to keep
        the answer small: a library of thousands of videos has tens of thousands of tag uses.
        "total" = finished videos with at least one tag (the page leaves out tags on most of them)."""
        plays, started = self._wall_user(user_id)
        ids: dict[str, str] = {}   # folded tag -> id
        tags: list[dict] = []
        videos = []
        for item in self._items.values():
            if item.status != "done" or not item.tags:
                continue
            cast = []
            for name in spellings.canon_list("tags", item.tags):
                name = " ".join(str(name).split())
                key = fold(name)
                if not key:
                    continue
                tid = ids.get(key)
                if tid is None:
                    tid = ids[key] = f"t{len(tags)}"
                    tags.append({"id": tid, "name": name, "videos": 0})
                if tid not in cast:
                    cast.append(tid)
            if not cast:
                continue
            for tid in cast:
                tags[int(tid[1:])]["videos"] += 1
            videos.append(self._wall_video(item, cast, plays, started))
        return {"tags": tags, "videos": videos, "total": len(videos)}
