"""Upload page with a PMVHaven link (3.17.0): bring in a video you downloaded before
this app existed, as the site's video.

Three ways to upload (the "mode" of POST /api/library/local):
  - "manual": the details typed on the page (as before: a "local" video, never synced);
  - "link": a PMVHaven link -- the details are the site's, nothing typed is used;
  - "link_details": a link plus the details typed on the page. Lists (performers, tags,
    music, content flags) are added together. A single value (title, creator, upload date,
    description) typed differently than the site's is a conflict: the page shows them and
    the uploader picks, per field, theirs or the site's (`resolutions`); the upload doesn't
    start while one is undecided (HTTP 409).
The video then becomes the site's video: the site's id, link and details, named like a
download ("<creator> - <date> - <title> [id].mp4"), synced and repaired like one. What the
uploader chose over the site's is kept as a hand edit (LibraryItem.user_edits, also
description / upload date: models.SCALAR_EDIT_FIELDS), so a sync or repair doesn't undo it.

Only links of the built-in sites (config.yaml `sites:`) work. A video the library already
has (anything but a failed download) can't be uploaded again; the site is asked once per
link and the answer kept 10 minutes (looking it up, then uploading, asks once).

3.17.9: a PMVStash scene too, instead of the PMVHaven link or with it (for PMVs that aren't on
PMVHaven). Only the scene: when it links a PMVHaven video that's still there, that's looked up
too (as if both were given); otherwise the video is a local one whose title, creator (the
scene's studio), date and description are the scene's (or yours, as above). Both: they must be
the same video. Either way the video ends up matched with the scene by hand
(scene_matching.py: its tags and performers added on top, performers linked); a scene a
library video is matched with already can't be used again. Only a PMVHaven link: the video is
looked up on PMVStash right after (when it has a key).
"""
from __future__ import annotations

import re
import time
from types import SimpleNamespace
from typing import Optional
from urllib.parse import urlparse

from loguru import logger

from ..i18n import L
from .. import sources
from ._helpers import extract_tags_performers_music_from_meta_dict

MODES = ("manual", "link", "link_details")
SCALARS = ("title", "creator", "upload_date", "description")
LISTS = ("performers", "tags", "music", "flags")
KEPT_SCALARS = ("description", "upload_date")    # protected as hand edits (models.SCALAR_EDIT_FIELDS)
LIMITS = {"title": 300, "creator": 200, "description": 10000}
CACHE_SECONDS = 600
CACHE_MAX = 50
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class LinkError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _norm(value) -> str:
    """Compared without differences in spaces and line breaks."""
    return " ".join(str(value or "").split())


def _union(first: list[str], more: list[str]) -> list[str]:
    out: list[str] = []
    seen: set = set()
    for v in [*(first or []), *(more or [])]:
        v = str(v).strip()[:200]
        if v and v.casefold() not in seen:
            seen.add(v.casefold())
            out.append(v)
    return out[:300]


def clean_mine(details: dict) -> dict:
    """The details typed on the page, cleaned like a manual upload's (nothing filled in)."""
    out = {}
    for f in SCALARS:
        value = (details.get(f) or "")
        value = value.strip() if isinstance(value, str) else ""
        out[f] = value[:LIMITS[f]] if f in LIMITS else (value or None)
    if out["upload_date"] and not DATE.match(out["upload_date"]):
        raise LinkError(L('Upload date must look like 2024-05-31'))
    for f in LISTS:
        out[f] = _union([], details.get(f) or [])
    return out


def site_details(meta, raw: Optional[dict]) -> dict:
    """What the site has, in the Upload form's fields (+ creators and rating, kept as they are)."""
    tags, performers, music = extract_tags_performers_music_from_meta_dict(raw or meta.to_dict())
    flags = [f.get("label") for f in (getattr(meta, "content_flags", None) or []) if isinstance(f, dict) and f.get("label")]
    date = meta.upload_date if meta.upload_date and DATE.match(str(meta.upload_date)) else None
    return {"title": (meta.title or "").strip()[:300], "creator": (meta.creator_name or "").strip()[:200],
            "upload_date": date, "description": (meta.description or "").strip()[:10000],
            "tags": _union([], tags), "performers": _union([], performers), "music": _union([], music),
            "flags": _union([], flags), "creators": list(meta.creators or []), "rating": meta.rating_percent}


def find_conflicts(mine: dict, site: dict) -> list[dict]:
    """Single values typed differently than the site's: [{"field", "mine", "site"}]."""
    out = []
    for f in SCALARS:
        m, s = mine.get(f), site.get(f)
        if _norm(m) and _norm(s) and _norm(m) != _norm(s):
            out.append({"field": f, "mine": m, "site": s})
    return out


def stash_details(slim: dict) -> dict:
    """A PMVStash scene (stashbox.scene_slim) in the Upload form's fields (3.17.9)."""
    return {"title": (slim.get("title") or "").strip()[:300], "creator": (slim.get("studio") or "").strip()[:200],
            "upload_date": slim.get("date") if DATE.match(str(slim.get("date") or "")) else None,
            "description": (slim.get("details") or "").strip()[:10000],
            "tags": _union([], slim.get("tags") or []), "performers": _union([], [p["name"] for p in slim.get("performers") or []]),
            "music": [], "flags": [], "creators": [], "rating": None}


def with_preferred(site: dict, scene: dict, prefer: list[str]) -> dict:
    """3.17.10: PMVHaven's details with PMVStash's used for the preferred fields (where it has one)."""
    return {**site, **{f: scene[f] for f in prefer if f in SCALARS and _norm(scene.get(f))}}


def mine_used(mine: dict, site: dict, fields: dict) -> set:
    """3.17.10: the single values where the typed one was used over a different site's."""
    return {f for f in SCALARS if _norm(mine.get(f)) and _norm(fields.get(f)) == _norm(mine.get(f))
            and _norm(site.get(f)) != _norm(mine.get(f))}


def merge_details(mode: str, mine: dict, site: dict, resolutions: Optional[dict], label: str = "PMVHaven") -> dict:
    """The video's details from the site's and the typed ones (see the module doc):
    {"fields": {...}, "edits": user_edits, "site_values": the site's values of those}.
    LinkError(409) while a conflict is undecided."""
    if mode == "link":
        mine = {f: (None if f == "upload_date" else "") for f in SCALARS} | {f: [] for f in LISTS}
    resolutions = resolutions or {}
    open_ = [c["field"] for c in find_conflicts(mine, site) if resolutions.get(c["field"]) not in ("mine", "site")]
    if open_:
        raise LinkError(L("Choose between your details and {site}'s first: {fields}", site=label, fields=", ".join(open_)), 409)
    fields, edits, site_values = {}, {}, {}
    for f in SCALARS:
        m, s = mine.get(f), site.get(f)
        if _norm(m) and _norm(s) and _norm(m) != _norm(s):
            use_mine = resolutions.get(f) == "mine"
        else:
            use_mine = bool(_norm(m)) and not _norm(s)      # only the typed one has a value
        fields[f] = m if use_mine else s
        if use_mine and f in KEPT_SCALARS:
            edits[f] = [m]
            site_values[f] = [s] if s else []
    for f in LISTS:
        fields[f] = _union(site.get(f) or [], mine.get(f) or [])
        if [v.casefold() for v in fields[f]] != [v.casefold() for v in site.get(f) or []]:
            edits[f] = list(fields[f])
            if f != "flags":                                  # the site's flags stay in its metadata file
                site_values[f] = list(site.get(f) or [])
    if not _norm(fields["title"]):
        raise LinkError(L("{site} has no title for this video -- add one with your details", site=label))
    fields["creator"] = fields["creator"] or "Unknown"
    fields["creators"] = list(site.get("creators") or [])
    return {"fields": fields, "edits": edits, "site_values": site_values}


def parse_link(link: str):
    """(source, video id, page link) of a built-in site's video link. LinkError otherwise."""
    from ..sources.pmv_platform import PMVPlatformSource
    text = (link or "").strip()
    if not text or len(text) > 500 or any(c.isspace() for c in text):
        raise LinkError(L("Paste the video's PMVHaven link"))
    if "://" not in text:
        text = "https://" + text
    parsed = urlparse(text)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise LinkError(L("That isn't a PMVHaven video link"))
    candidates = [text]
    host = parsed.netloc.lower()
    if host.startswith(("www.", "m.")):
        candidates.append(parsed._replace(netloc=host.split(".", 1)[1]).geturl())
    for url in candidates:
        try:
            source = sources.for_url(url)
        except ValueError:
            continue
        if not isinstance(source, PMVPlatformSource):
            break
        try:
            vid = source.item_id(url).lower()
        except ValueError:
            raise LinkError(L("There's no video id in that link -- copy it from the video's page")) from None
        return source, vid, f"{source._site.base_url.rstrip('/')}/video/{vid}"
    raise LinkError(L("That isn't a PMVHaven video link"))


class UploadLinkMixin:
    _link_cache: dict = {}

    def link_taken(self, vid: str, user_id: Optional[str] = None) -> Optional[str]:
        """Why this video can't be uploaded now, or None. A failed download of it can be replaced."""
        item = self._items.get(vid)
        if item is not None and item.status != "failed":
            if item.status == "merged":
                return L("This video was merged into another video of the library")
            if item.status == "done":
                return L("This video is already in the library: “{title}”", title=item.title or vid)
            return L("This video is already on its way into the library (queued to download) -- remove it there first to upload your file instead")
        for upload_id, up in list(self._uploads.items()):
            if up.get("link_vid") != vid or up.get("state") in ("done", "failed"):
                continue
            if up.get("state") == "waiting_file" and up.get("user_id") == user_id:
                self._drop_upload(upload_id)                 # your own upload of it that never sent its file
                continue
            return L("This video is being uploaded already")
        return None

    async def lookup_upload_link(self, link: str, user_id: Optional[str] = None) -> dict:
        """The site's details for the Upload page: {"video_id", "url", "site", "site_label", "details"}.
        LinkError when it's no such link, the library has the video, or the site doesn't answer."""
        source, vid, page = parse_link(link)
        why = self.link_taken(vid, user_id)
        if why:
            raise LinkError(why, 409)
        now = time.time()
        hit = self._link_cache.get(vid)
        if hit and now - hit[0] < CACHE_SECONDS and hit[1]["site"] == source.key:
            return hit[1]
        try:
            meta, raw = await source.details(SimpleNamespace(id=vid, url=page), need_file=False)
        except RuntimeError as exc:
            raise LinkError(str(exc) or L("PMVHaven couldn't be reached -- try again later"), 502) from None
        found = {"video_id": vid, "url": meta.page_url or page, "site": source.key, "site_label": source.label,
                 "details": site_details(meta, raw), "raw": raw or meta.to_dict(),
                 "timeline_thumbnails": list(meta.timeline_thumbnails or [])}
        for key in [k for k, v in self._link_cache.items() if now - v[0] >= CACHE_SECONDS]:
            self._link_cache.pop(key, None)
        while len(self._link_cache) >= CACHE_MAX:
            self._link_cache.pop(next(iter(self._link_cache)))
        self._link_cache[vid] = (now, found)
        logger.info("Upload with a link: looked up [{}] on {} ('{}')", vid, source.label, found["details"]["title"])
        return found

    @staticmethod
    def public_lookup(found: dict) -> dict:
        """What the page gets (not the site's whole JSON)."""
        return {k: found[k] for k in ("video_id", "url", "site", "site_label", "details")}

    # ------------------------------------------------------------ 3.17.9: a PMVStash scene
    def scene_taken(self, scene_id: str, own: Optional[dict] = None) -> Optional[str]:
        """Why this scene can't be used for an upload: a library video is matched with it already,
        or another upload (not `own`) is using it."""
        for row in self.db.video_scene_rows("pmvstash"):
            if row.get("status") == "linked" and row.get("scene_id") == scene_id:
                item = self._items.get(row["item_id"])
                if item is not None and item.status != "merged":
                    return L("A video of the library is matched with this PMVStash scene already: “{title}”", title=item.title or item.id)
        for up in self._uploads.values():
            if up is own:
                continue
            if (up.get("stash_scene") or {}).get("id") == scene_id and up.get("state") not in ("done", "failed"):
                return L("This video is being uploaded already")
        return None

    async def lookup_upload_links(self, link: str, stash_link: str, user_id: Optional[str] = None) -> dict:
        """A PMVHaven link and / or a PMVStash scene for an upload: {"base": "pmvhaven" | "pmvstash",
        "linked": lookup_upload_link()'s answer or None, "stash": {"scene": slim, "details", "note"} or None}."""
        from .. import stashbox
        link, stash_link = (link or "").strip(), (stash_link or "").strip()
        if not link and not stash_link:
            raise LinkError(L("Paste the video's PMVHaven link or its PMVStash scene"))
        stash = None
        if stash_link:
            sid = stashbox.scene_id_of(stash_link)
            if not sid:
                raise LinkError(L("That isn't a PMVStash scene link -- copy it from the scene's page"))
            if not stashbox.configured("pmvstash"):
                raise LinkError(L("No {site} API key (Server Settings → Credentials → {site})", site="PMVStash"))
            why = self.scene_taken(sid)
            if why:
                raise LinkError(why, 409)
            now = time.time()
            hit = self._link_cache.get(f"pmvstash:{sid}")
            if hit and now - hit[0] < CACHE_SECONDS:
                slim = hit[1]
            else:
                try:
                    slim = stashbox.scene_slim("pmvstash", await stashbox.scene("pmvstash", sid))
                except stashbox.StashBoxError as exc:
                    raise LinkError(str(exc), 404 if "Not found" in str(exc) else 502) from None
                self._link_cache[f"pmvstash:{sid}"] = (now, slim)
            stash = {"scene": slim, "details": stash_details(slim), "note": None}
        from .scene_matching import pmv_ids_in
        scene_pmv = sorted(pmv_ids_in(stash["scene"]["urls"])) if stash else []
        linked = None
        if link:
            linked = await self.lookup_upload_link(link, user_id)
            if scene_pmv and linked["video_id"] not in scene_pmv:
                raise LinkError(L("That PMVStash scene is another PMVHaven video ({id}) -- check the two links", id=scene_pmv[0]))
        elif scene_pmv:   # the scene says which PMVHaven video it is
            page = next(u for u in stash["scene"]["urls"] if scene_pmv[0] in pmv_ids_in([u]))
            try:
                linked = await self.lookup_upload_link(page, user_id)
            except LinkError as exc:
                if exc.status == 409:          # the library has it / it's being uploaded
                    raise
                stash["note"] = L("The scene's PMVHaven video couldn't be read ({why}) -- the video is added with PMVStash's details", why=str(exc))
                logger.info("Upload with a PMVStash scene: its PMVHaven video [{}] couldn't be read: {}", scene_pmv[0], exc)
        return {"base": "pmvhaven" if linked else "pmvstash", "linked": linked, "stash": stash}

    def upload_prefer(self, prefer: Optional[list]) -> list[str]:
        """3.17.10: the upload's own choice of PMVStash-preferred fields, or the setting's."""
        return [f for f in SCALARS if f in set(prefer)] if prefer is not None else list(self.settings.pmvstash.prefer)

    def public_lookups(self, found: dict, prefer: Optional[list] = None) -> dict:
        """The page's answer: the PMVHaven video's fields at the top (as before), and "stash".
        3.17.10: with both, "details" already has PMVStash's for the preferred fields ("prefer")."""
        out = UploadLinkMixin.public_lookup(found["linked"]) if found["linked"] else {
            "video_id": None, "url": found["stash"]["scene"]["url"], "site": "pmvstash", "site_label": "PMVStash",
            "details": found["stash"]["details"]}
        stash = found["stash"]
        out["base"] = found["base"]
        out["stash"] = {"scene_id": stash["scene"]["id"], "url": stash["scene"]["url"], "title": stash["scene"]["title"],
                        "details": stash["details"], "note": stash["note"], "image": stash["scene"].get("image"),
                        "duration": stash["scene"].get("duration")} if stash else None
        out["prefer_default"] = list(self.settings.pmvstash.prefer)
        out["prefer"] = self.upload_prefer(prefer)
        if found["linked"] and stash:
            out["details"] = with_preferred(out["details"], stash["details"], out["prefer"])
            out["from_stash"] = [f for f in out["prefer"] if _norm(stash["details"].get(f))
                                 and _norm(stash["details"].get(f)) != _norm(found["linked"]["details"].get(f))]
        return out
