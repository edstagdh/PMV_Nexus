"""Playlists (2.2.0): per-user lists of library videos.

- "manual" playlists keep their own order (playlist_items rows, reorderable).
- "smart" playlists store a library query (the same parameters as
  GET /api/library, e.g. {"performers": ["Aurora Vale"], "sort_key": "ratings"})
  and are filled from it every time they're read, so new matching downloads
  appear by themselves.
- visibility "private": only the owner sees it; "public": every user can see
  and play it, only the owner (or the admin) can change it.

Every write notes a change "playlist:<id>" in LibraryDB, so open pages get a
live update through /api/events like any other library change.

3.17.0: a user's playlists have different names (any kind or visibility, case and spaces
ignored) -- PlaylistError(409, existing=...) names the one that has it; the list gives each
playlist its total length and a cover of 4 random videos of it.
"""
from __future__ import annotations
from ..i18n import L

import asyncio
import json
import os
import random
import time
import uuid
from typing import Optional

# GET /api/library parameters a smart playlist may store. statuses/page are
# fixed (finished videos, everything).
SMART_QUERY_KEYS = {
    "search", "tags", "performers", "codecs", "creators", "match_all", "min_duration", "max_duration",
    "min_rating", "gone", "stash", "qualities", "min_quality", "orientation", "sort_key", "sort_dir", "sort_seed", "exclude", "no_music", "no_performers",
    "p_cups", "p_hair", "p_eyes", "p_age_min", "p_age_max", "p_enhanced",
    "playlists",   # 4.2.0: in any of these playlists (their ids)
}
_LIST_KEYS = {"tags", "performers", "codecs", "creators", "qualities", "p_cups", "p_hair", "p_eyes", "playlists"}
MAX_DEPTH = 3      # 4.2.0: a smart playlist filtering by playlists that filter by playlists... stops here
MAX_NAME = 120
MAX_DESCRIPTION = 2000


class PlaylistError(ValueError):
    """User-facing problem (shown as a 400/403/404 by the router). `existing` (3.17.0): the
    playlist that already has the name -- {"id", "name", "kind"} -- for the page to offer it."""

    def __init__(self, message: str, status: int = 400, existing: Optional[dict] = None):
        super().__init__(message)
        self.status = status
        self.existing = existing


def name_key(name: str) -> str:
    """Playlist names compare without case and repeated spaces."""
    return " ".join((name or "").split()).casefold()


def clean_smart_query(raw: Optional[dict]) -> dict:
    """Keeps only known library-query keys, with the right shapes."""
    out: dict = {}
    for key, value in (raw or {}).items():
        if key not in SMART_QUERY_KEYS or value is None or value == "" or value == []:
            continue
        if key in _LIST_KEYS:
            value = [str(v) for v in (value if isinstance(value, list) else [value]) if str(v).strip()]
            if not value:
                continue
        elif key in ("match_all", "gone", "stash", "p_enhanced", "no_music", "no_performers"):
            value = value in (True, "true", "1", 1)
        elif key in ("min_duration", "max_duration", "p_age_min", "p_age_max", "sort_seed"):
            value = int(float(value))
        elif key == "min_rating":
            value = float(value)
        else:
            value = str(value)
        out[key] = value
    return out


FAVORITES = "favorites"  # system_key of each user's built-in Favorites playlist


class PlaylistsMixin:

    # ---------------------------------------------------------------- reading
    def _playlist_or_404(self, playlist_id: str) -> dict:
        row = self.db.get_playlist(playlist_id)
        if not row:
            raise PlaylistError(L('Playlist not found'), 404)
        return row

    # Someone's Favorites belong to them alone: always private, and not shown to
    # or changeable by anyone else -- the admin included (2.10.1).
    @staticmethod
    def _can_see(row: dict, user) -> bool:
        if row.get("system_key") == FAVORITES:
            return row["owner_id"] == user.id
        return row["visibility"] == "public" or row["owner_id"] == user.id or user.has_permission("*")

    @staticmethod
    def _can_edit(row: dict, user) -> bool:
        if row.get("system_key") == FAVORITES:
            return row["owner_id"] == user.id
        return row["owner_id"] == user.id or user.has_permission("*")

    def _done(self, item_id: str):
        it = self._items.get(item_id)
        return it if it is not None and it.status == "done" else None

    def query_all_item_ids(self, query: dict, owner_id: Optional[str] = None, viewer=None, _depth: int = 0) -> list[str]:
        """Every finished video matching a library query, in its sort order. `owner_id`: whose
        favourite performers sort "Favourite performers" (3.5.0), and (4.2.0) whose playlists
        "playlists" may name -- `viewer` (the signed-in user) instead when there is one."""
        ids: list[str] = []
        page = 1
        q = clean_smart_query(query)
        favs = set(self.db.favorite_performers(owner_id)) if owner_id and q.get("sort_key") == "fav_performers" else None
        in_ids = None
        if q.get("playlists"):
            in_ids = self.playlist_member_ids(q.pop("playlists"), viewer=viewer, owner_id=owner_id, _depth=_depth + 1)
        elif "playlists" in q:
            q.pop("playlists")
        while True:
            res = self.query_items(page=page, page_size=200, statuses=["done"], favorite_performers=favs, in_ids=in_ids, **q)
            ids.extend(i["id"] for i in res["items"])
            if page >= res["total_pages"]:
                return ids
            page += 1

    def _playlist_ids(self, row: dict, _depth: int = 0) -> list[str]:
        if row["kind"] == "smart":
            if _depth > MAX_DEPTH:
                return []
            return self.query_all_item_ids(json.loads(row["smart_query"] or "{}"), row["owner_id"], _depth=_depth)
        return [i for i in self.db.playlist_item_ids(row["id"]) if self._done(i)]

    def playlist_member_ids(self, playlist_ids: list[str], viewer=None, owner_id: Optional[str] = None,
                            _depth: int = 1) -> set[str]:
        """4.2.0, the library's "In playlist" filter: the videos in any of these playlists -- those
        the viewer (the signed-in user; for a smart playlist's own filter, its owner) can see.
        Unknown or hidden playlists add nothing."""
        out: set[str] = set()
        if _depth > MAX_DEPTH:
            return out
        for pid in dict.fromkeys(str(p) for p in playlist_ids or []):
            row = self.db.get_playlist(pid)
            if not row:
                continue
            if viewer is not None:
                if not self._can_see(row, viewer):
                    continue
            elif not (row["owner_id"] == owner_id or (row["visibility"] == "public" and row.get("system_key") != FAVORITES)):
                continue
            out.update(self._playlist_ids(row, _depth=_depth))
        return out

    def playlist_names(self, user) -> list[dict]:
        """4.2.0: the playlists this user can see, just their names (the library's filter)."""
        owners = self._owner_names()
        out = [{"id": r["id"], "name": r["name"], "kind": r["kind"], "mine": r["owner_id"] == user.id,
                "owner": owners.get(r["owner_id"], ""), "favorites": r.get("system_key") == FAVORITES}
               for r in self.db.list_playlists() if self._can_see(r, user)]
        out.sort(key=lambda p: (not p["favorites"] or not p["mine"], not p["mine"], p["name"].casefold()))
        return out

    def _total_seconds(self, ids: list[str]) -> int:
        from ._helpers import parse_duration_seconds
        return sum(parse_duration_seconds(self._items[i].tech_duration) or 0 for i in ids if i in self._items)

    def _playlist_public(self, row: dict, user, owners: dict[str, str], covers: Optional[list[str]] = None,
                         count: Optional[int] = None, seconds: Optional[int] = None) -> dict:
        return {
            "id": row["id"], "name": row["name"], "description": row["description"],
            "visibility": row["visibility"], "kind": row["kind"],
            "smart_query": json.loads(row["smart_query"]) if row["smart_query"] else None,
            "owner_id": row["owner_id"], "owner": owners.get(row["owner_id"], "(deleted user)"),
            "mine": row["owner_id"] == user.id, "can_edit": self._can_edit(row, user),
            "created_at": row["created_at"], "updated_at": row["updated_at"],
            "item_count": count if count is not None else row.get("item_count", 0),
            "total_seconds": seconds,   # 3.17.0: every video's length added up (None = not worked out)
            "cover_ids": covers or [],
            # 2.18.0: the cover chosen -- the page shows cover_ids as a collage unless this says otherwise
            "cover": self._cover_info(row),
            "system": row.get("system_key"),  # "favorites": built in, can't be deleted or renamed
        }

    # ---------------------------------------------------------------- covers (2.18.0)
    def _cover_file(self, playlist_id: str):
        """Your own cover picture: data/playlist_covers/<id>.webp (found by id, so it
        still works after a backup is restored into another folder)."""
        return self.settings.library_db_file.parent / "playlist_covers" / f"{playlist_id}.webp"

    def _remove_cover_file(self, playlist_id: str) -> None:
        try:
            os.remove(self._cover_file(playlist_id))
        except OSError:
            pass

    def _cover_info(self, row: dict) -> dict:
        mode = row.get("cover_mode") or "collage"
        if mode == "video" and row.get("cover_item") and self._done(row["cover_item"]):
            return {"mode": "video", "item_id": row["cover_item"]}
        path = self._cover_file(row["id"])
        if mode == "image" and path.is_file():
            return {"mode": "image", "url": f"/api/playlists/{row['id']}/cover/image?v={int(path.stat().st_mtime)}"}
        return {"mode": "collage"}

    def set_playlist_cover(self, playlist_id: str, user, mode: str, item_id: Optional[str] = None) -> dict:
        row = self._editable(playlist_id, user)
        if mode == "video":
            if not item_id or item_id not in self._playlist_ids(row):
                raise PlaylistError(L("Pick one of the playlist's videos"))
            self.db.update_playlist(playlist_id, {"cover_mode": "video", "cover_item": item_id})
        elif mode == "collage":
            self.db.update_playlist(playlist_id, {"cover_mode": "collage"})
        else:
            raise PlaylistError(L('Unknown cover type'))
        if row.get("cover_path"):  # your picture isn't the cover any more: don't keep (and back up) it
            self._remove_cover_file(row["id"])
            self.db.update_playlist(playlist_id, {"cover_path": None})
        return self._cover_info(self._playlist_or_404(playlist_id))

    async def set_playlist_cover_image(self, playlist_id: str, user, data: bytes) -> dict:
        """Your own picture as the cover, converted to WebP (backend/images.py); kept in
        data/playlist_covers (in every backup)."""
        from .. import images
        row = self._editable(playlist_id, user)
        try:
            webp = await asyncio.to_thread(images.to_webp, data)
        except ValueError:
            raise PlaylistError(L("That file isn't a picture the app can read (JPEG, PNG, WebP…)")) from None
        dest = self._cover_file(row["id"])
        dest.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(dest.write_bytes, webp)
        self.db.update_playlist(playlist_id, {"cover_mode": "image", "cover_path": str(dest)})
        return self._cover_info(self._playlist_or_404(playlist_id))

    def playlist_cover_file(self, playlist_id: str, user) -> Optional[str]:
        row = self._playlist_or_404(playlist_id)
        if not self._can_see(row, user):
            raise PlaylistError(L('Playlist not found'), 404)
        path = self._cover_file(row["id"])
        return str(path) if path.is_file() else None

    def _owner_names(self) -> dict[str, str]:
        return {u.id: u.username for u in self.db.list_users()}

    def favorites_playlist(self, user) -> dict:
        """The user's built-in Favorites playlist (made on first use)."""
        for row in self.db.list_playlists():
            if row["owner_id"] == user.id and row.get("system_key") == FAVORITES:
                return row
        now = time.time()
        row = {"id": uuid.uuid4().hex, "owner_id": user.id, "name": "Favorites", "description": "",
               "visibility": "private", "kind": "manual", "smart_query": None, "created_at": now, "updated_at": now,
               "system_key": FAVORITES}
        self.db.create_playlist(row)
        return {**row, "item_count": 0}

    def set_favorite(self, item_id: str, user, on: bool) -> bool:
        """Adds the video to / removes it from the user's Favorites. Returns the new state."""
        if not self._done(item_id):
            raise PlaylistError(L('Only downloaded videos can be favorites'))
        fav = self.favorites_playlist(user)
        if on:
            self.db.add_playlist_items(fav["id"], [item_id])
        else:
            self.db.remove_playlist_items(fav["id"], [item_id])
        return on

    def list_playlists(self, user) -> list[dict]:
        self.favorites_playlist(user)
        owners = self._owner_names()
        members = self.db.playlist_all_items()
        out = []
        for row in self.db.list_playlists():
            if not self._can_see(row, user):
                continue
            if row["kind"] == "smart":
                ids = self._playlist_ids(row)
            else:
                ids = [i for i in members.get(row["id"], []) if self._done(i)]
            # 3.17.0: 4 random videos of it for the collage (the page keeps the ones it shows
            # until the playlist changes), its length
            covers = random.sample(ids, min(4, len(ids)))
            out.append(self._playlist_public(row, user, owners, covers, len(ids), self._total_seconds(ids)))
        # Your Favorites first, then the rest by name (as the database sorts them).
        out.sort(key=lambda p: 0 if p["system"] == FAVORITES and p["mine"] else 1)
        return out

    def get_playlist(self, playlist_id: str, user) -> dict:
        row = self._playlist_or_404(playlist_id)
        if not self._can_see(row, user):
            raise PlaylistError(L('Playlist not found'), 404)
        ids = [i for i in self._playlist_ids(row) if self._done(i)]
        items = [self._items[i].model_dump() for i in ids]
        return {**self._playlist_public(row, user, self._owner_names(), random.sample(ids, min(4, len(ids))), len(items),
                                        self._total_seconds(ids)), "items": items}

    def _name_taken(self, owner_id: str, name: str, but: Optional[str] = None) -> Optional[dict]:
        """The owner's playlist (other than `but`) with this name, any kind or visibility."""
        key = name_key(name)
        for row in self.db.list_playlists():
            if row["owner_id"] == owner_id and row["id"] != but and name_key(row["name"]) == key:
                return row
        return None

    def _check_name(self, owner_id: str, name: str, but: Optional[str] = None) -> None:
        row = self._name_taken(owner_id, name, but)
        if row:
            raise PlaylistError(L("You already have a playlist called “{name}”", name=row["name"]), 409,
                                existing={"id": row["id"], "name": row["name"], "kind": row["kind"]})

    def playlists_for_item(self, item_id: str, user) -> list[str]:
        """Ids of the user's own manual playlists that contain item_id."""
        self.favorites_playlist(user)
        mine = {r["id"] for r in self.db.list_playlists() if r["owner_id"] == user.id and r["kind"] == "manual"}
        return sorted(self.db.playlists_containing(item_id) & mine)

    # ---------------------------------------------------------------- writing
    def _editable(self, playlist_id: str, user, manual: bool = False) -> dict:
        row = self._playlist_or_404(playlist_id)
        if not self._can_see(row, user):
            raise PlaylistError(L('Playlist not found'), 404)
        if not self._can_edit(row, user):
            raise PlaylistError(L('Only the owner can change this playlist'), 403)
        if manual and row["kind"] != "manual":
            raise PlaylistError(L('A smart playlist is filled by its filter; edit the filter instead'))
        return row

    @staticmethod
    def _clean_fields(name=None, description=None, visibility=None) -> dict:
        out = {}
        if name is not None:
            name = name.strip()
            if not name:
                raise PlaylistError(L('Give the playlist a name'))
            out["name"] = name[:MAX_NAME]
        if description is not None:
            out["description"] = description.strip()[:MAX_DESCRIPTION]
        if visibility is not None:
            if visibility not in ("private", "public"):
                raise PlaylistError(L('Visibility must be private or public'))
            out["visibility"] = visibility
        return out

    def create_playlist(self, user, name: str, description: str = "", visibility: str = "private",
                        kind: str = "manual", smart_query: Optional[dict] = None,
                        item_ids: Optional[list[str]] = None) -> dict:
        if kind not in ("manual", "smart"):
            raise PlaylistError(L('Unknown playlist type'))
        fields = self._clean_fields(name, description, visibility)
        self.favorites_playlist(user)          # "Favorites" counts as a name too
        self._check_name(user.id, fields["name"])
        query = clean_smart_query(smart_query) if kind == "smart" else None
        now = time.time()
        row = {
            "id": uuid.uuid4().hex, "owner_id": user.id, "name": fields["name"],
            "description": fields.get("description", ""), "visibility": fields.get("visibility", "private"),
            "kind": kind, "smart_query": json.dumps(query) if query is not None else None,
            "created_at": now, "updated_at": now,
        }
        self.db.create_playlist(row)
        if kind == "manual" and item_ids:
            self.db.add_playlist_items(row["id"], [i for i in item_ids if self._done(i)])
        return self.get_playlist(row["id"], user)

    def update_playlist(self, playlist_id: str, user, name=None, description=None, visibility=None,
                        smart_query: Optional[dict] = None) -> dict:
        row = self._editable(playlist_id, user)
        if row.get("system_key") and name is not None and name.strip() != row["name"]:
            raise PlaylistError(L("“{name}” is built in and can't be renamed", name=row['name']))
        fields = self._clean_fields(name, description, visibility)
        if "name" in fields:
            self._check_name(row["owner_id"], fields["name"], but=row["id"])
        if row.get("system_key") == FAVORITES and fields.get("visibility", "private") != "private":
            raise PlaylistError(L('Favorites are always private'))
        if smart_query is not None:
            if row["kind"] != "smart":
                raise PlaylistError(L('Only a smart playlist has a filter'))
            fields["smart_query"] = json.dumps(clean_smart_query(smart_query))
        fields["updated_at"] = time.time()
        self.db.update_playlist(playlist_id, fields)
        return self.get_playlist(playlist_id, user)

    def delete_playlist(self, playlist_id: str, user) -> None:
        row = self._editable(playlist_id, user)
        if row.get("system_key"):
            raise PlaylistError(L("“{name}” is built in and can't be deleted", name=row['name']))
        self.db.delete_playlist(playlist_id)
        self._remove_cover_file(row["id"])

    def add_to_playlist(self, playlist_id: str, user, item_ids: Optional[list[str]] = None,
                        query: Optional[dict] = None) -> dict:
        """Appends videos (by id, or everything matching a library query --
        every page, not just the visible one). Already-present videos are
        skipped. Returns {"added", "skipped"}."""
        self._editable(playlist_id, user, manual=True)
        ids = self.query_all_item_ids(query, user.id, viewer=user) if query is not None else [i for i in (item_ids or []) if self._done(i)]
        added = self.db.add_playlist_items(playlist_id, ids)
        return {"added": added, "skipped": len(ids) - added}

    def remove_from_playlist(self, playlist_id: str, user, item_ids: list[str]) -> int:
        self._editable(playlist_id, user, manual=True)
        return self.db.remove_playlist_items(playlist_id, item_ids)

    def reorder_playlist(self, playlist_id: str, user, item_ids: list[str]) -> None:
        self._editable(playlist_id, user, manual=True)
        self.db.set_playlist_order(playlist_id, item_ids)
