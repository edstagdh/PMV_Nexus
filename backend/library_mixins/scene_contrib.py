"""Contributing to PMVStash (4.2.0) -- always by hand, by an admin, and only when switched on
(Server Settings -> Performers -> PMVStash -> Contributing).

  - A scene draft for a video PMVStash doesn't have: scene_draft_preview() looks PMVStash up again
    (perceptual hash, PMVHaven link, title) and fills the draft from the video; the admin reviews
    every field; scene_draft_submit() sends it (submitSceneDraft) and the page opens the draft on
    PMVStash (<site>/drafts/<id>), where it's finished and submitted -- stash-box makes a person do
    that. Once the scene is approved, the daily match links the video as usual.
  - A matched video's fingerprints (perceptual hash, oshash, md5 + its length) added to its scene:
    scene_fingerprints_submit().

What a draft can hold (stash-box SceneDraftInput): title, details, url, date, studio, performers,
tags, cover image and fingerprints. Performers and the studio go by their PMVStash id when known
(a performer linked here, or one PMVStash has under exactly that name or alias), otherwise by name.
Nothing private is sent: no ratings, watch history, paths or notes.
"""
from __future__ import annotations

import asyncio
import mimetypes
import re
import time
from pathlib import Path
from typing import Optional

from loguru import logger

from ..config import get_settings
from ..i18n import L
from .. import file_hashes, stashbox
from ..spellings import fold
from .scene_matching import BOX, SceneError

DRAFT_STATE = "pmvstash_draft:"      # app_state key + video id: the last draft sent for it
MAX_PERFORMERS = 40
MAX_TAGS = 200
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class SceneContribMixin:

    def _contrib(self):
        return get_settings().pmvstash.contribute

    def _check_contrib(self) -> None:
        if not self._contrib().enabled:
            raise SceneError(L("Contributing to PMVStash is switched off (Server Settings → Performers → PMVStash)"), 409)
        self._check_scene_box()

    def scene_draft_sent(self, video_id: str) -> Optional[dict]:
        return self.db.get_app_state(DRAFT_STATE + video_id)

    def _scene_scene_id(self, video_id: str) -> Optional[str]:
        row = self._scene_rows().get(video_id) or {}
        if row.get("status") != "linked":
            return None
        return row.get("scene_id") or (row.get("data") or {}).get("id")

    # ------------------------------------------------------------ the draft, for review
    async def _draft_performer(self, name: str) -> dict:
        """How a performer would go in the draft: by PMVStash id (linked here / found by exact name
        or alias on PMVStash), or by name -- with their ThePornDB profile when there is one."""
        key = self._lib_key(name)
        st = self.site_state(key, BOX)
        out = {"name": name, "id": None, "state": "unknown", "url": None, "site_name": None, "tpdb_url": None}
        if st["status"] == "linked" and st.get("profile"):
            p = st["profile"]
            return {**out, "id": p["id"], "state": "linked", "url": p.get("url"), "site_name": p.get("name")}
        try:
            found = await stashbox.search(BOX, name, 8)
        except stashbox.StashBoxError:
            found = []
        want = fold(name)
        exact = [p for p in found if fold(p.get("name") or "") == want or want in {fold(a) for a in p.get("aliases") or []}]
        if len(exact) == 1:
            p = exact[0]
            return {**out, "id": p["id"], "state": "found", "url": p.get("url"), "site_name": p.get("name")}
        tp = self.site_state(key, "tpdb")
        if tp["status"] == "linked" and tp.get("profile"):
            out.update(state="tpdb", tpdb_url=tp["profile"].get("url"))
        if len(exact) > 1:
            out["state"] = "several"
        return out

    async def scene_draft_preview(self, video_id: str) -> dict:
        """Everything the review shows: scenes that may already be this video, and the draft."""
        self._check_contrib()
        item = self._item_or_raise(video_id)
        if self._scene_scene_id(video_id):
            raise SceneError(L("This video is already matched with a PMVStash scene"), 409)
        cfg = self._contrib()
        hashes = await asyncio.to_thread(self._video_phashes, item)
        # 1. maybe PMVStash has it after all
        similar: dict[str, dict] = {}
        try:
            if hashes:
                for s in (await stashbox.scenes_by_fingerprints(BOX, [hashes]))[0]:
                    similar.setdefault(str(s["id"]).lower(), {"scene": s, "why": set()})["why"].add("hash")
            pid = self._video_pmv_id(item)
            if pid:
                for s in await stashbox.scenes_by_url(BOX, pid):
                    similar.setdefault(str(s["id"]).lower(), {"scene": s, "why": set()})["why"].add("link")
            if (item.title or "").strip():
                for s in await stashbox.search_scenes(BOX, item.title, 6):
                    similar.setdefault(str(s["id"]).lower(), {"scene": s, "why": set()})["why"].add("title")
        except stashbox.StashBoxError as exc:
            raise SceneError(str(exc), 502) from None
        maybe = []
        for v in similar.values():
            slim = stashbox.scene_slim(BOX, v["scene"])
            maybe.append({**slim, **self._scene_judge(item, slim, hashes), "why": sorted(v["why"])})
        maybe.sort(key=lambda r: (not ({"hash", "link"} & set(r["why"])), r["duration_diff"] is None, r["duration_diff"] or 0))
        # 2. the draft
        self._perf_load()
        self._load_site_status()
        self._index_people()
        performers = [await self._draft_performer(n) for n in list(dict.fromkeys(item.performers))[:MAX_PERFORMERS]]
        creator = (item.creators_or_uploader() or [None])[0]
        studio = {"name": creator, "id": None, "url": None}
        if creator:
            found = await stashbox.studio_by_name(BOX, creator)
            if found:
                studio.update(id=found["id"], url=found["url"], name=found["name"])
        video_path = item.video_path if item.video_path and Path(item.video_path).is_file() else None
        return {
            "video": {"id": item.id, "title": item.title, "duration": self._video_seconds(item), "has_file": bool(video_path),
                      "has_cover": bool(item.thumbnail_path and Path(item.thumbnail_path).is_file())},
            "maybe": maybe[:10],
            "draft": {
                "title": (item.title or "").strip(),
                "date": item.upload_date if _DATE.match(item.upload_date or "") else "",
                "description": (item.description or "").strip(),
                "music": list(item.music or []),
                "url": item.url if re.match(r"^https?://", item.url or "", re.I) else "",
                "studio": studio if creator else None,
                "performers": performers,
                "tags": list(dict.fromkeys(item.tags))[:MAX_TAGS],
                "phashes": hashes,
            },
            "defaults": cfg.model_dump(),
            "sent": self.scene_draft_sent(video_id),
        }

    # ------------------------------------------------------------ sending
    async def _file_fingerprints(self, item, want: dict, duration: int) -> list[dict]:
        out = []
        if want.get("phash"):
            for h in await asyncio.to_thread(self._video_phashes, item):
                out.append({"hash": h, "algorithm": "PHASH", "duration": duration})
        path = item.video_path if item.video_path and Path(item.video_path).is_file() else None
        if path and want.get("oshash"):
            out.append({"hash": await asyncio.to_thread(file_hashes.oshash, path), "algorithm": "OSHASH", "duration": duration})
        if path and want.get("md5"):
            out.append({"hash": await asyncio.to_thread(file_hashes.md5, path), "algorithm": "MD5", "duration": duration})
        return out

    async def scene_draft_submit(self, video_id: str, body: dict, user: str) -> dict:
        """Sends the reviewed draft. body: title, date, details, url, studio {name, id?} | None,
        performers [{name, id?}], tags [names], cover, phash, oshash, md5."""
        self._check_contrib()
        item = self._item_or_raise(video_id)
        if self._scene_scene_id(video_id):
            raise SceneError(L("This video is already matched with a PMVStash scene"), 409)
        title = " ".join((body.get("title") or "").split())
        if not title:
            raise SceneError(L("A draft needs a title"))
        date = (body.get("date") or "").strip()
        if date and not _DATE.match(date):
            raise SceneError(L("Invalid date '{value}' -- expected YYYY-MM-DD", value=date))
        duration = int(self._video_seconds(item) or 0)
        fps = await self._file_fingerprints(item, body, duration) if duration else []
        if not fps and (body.get("phash") or body.get("oshash") or body.get("md5")):
            raise SceneError(L("This video has no fingerprint to send (no hash or no length)"))

        def entity(e: dict) -> dict:
            d = {"name": " ".join(str(e.get("name") or "").split())[:200]}
            if e.get("id"):
                d["id"] = str(e["id"])
            return d
        draft = {"title": title[:500], "performers": [entity(p) for p in body.get("performers") or [] if p.get("name")][:MAX_PERFORMERS],
                 "fingerprints": fps}
        if (body.get("details") or "").strip():
            draft["details"] = body["details"].strip()[:20000]
        if date:
            draft["date"] = date
        if re.match(r"^https?://", body.get("url") or "", re.I):
            draft["url"] = body["url"].strip()[:1000]
        if (body.get("studio") or {}).get("name"):
            draft["studio"] = entity(body["studio"])
        tags = [" ".join(str(t).split())[:120] for t in body.get("tags") or [] if str(t).strip()][:MAX_TAGS]
        if tags:
            draft["tags"] = [{"name": t} for t in dict.fromkeys(tags)]
        image = None
        if body.get("cover") and item.thumbnail_path and Path(item.thumbnail_path).is_file():
            p = Path(item.thumbnail_path)
            image = (p.name, await asyncio.to_thread(p.read_bytes), mimetypes.guess_type(p.name)[0] or "image/jpeg")
        try:
            draft_id = await stashbox.submit_scene_draft(BOX, draft, image)
        except stashbox.StashBoxError as exc:
            logger.warning("PMVStash: the draft for '{}' wasn't taken: {}", item.title, exc)
            raise SceneError(str(exc), 502) from None
        url = stashbox.site_url(BOX, draft_id, "drafts")
        state = {"draft_id": draft_id, "url": url, "at": time.time(), "by": user,
                 "fingerprints": [f["algorithm"] for f in fps], "cover": bool(image)}
        self.db.set_app_state(DRAFT_STATE + item.id, state)
        self.db._note_change([item.id, "scenes"])
        logger.info("PMVStash: draft {} sent for '{}' by {} ({} performers, {} tags, fingerprints: {}{})", draft_id, item.title, user,
                    len(draft["performers"]), len(draft.get("tags") or []), ", ".join(state["fingerprints"]) or "none",
                    ", with cover" if image else "")
        return state

    async def scene_fingerprints_submit(self, video_id: str, want: dict, user: str) -> dict:
        """A matched video's fingerprints added to its scene (by hand)."""
        self._check_contrib()
        item = self._item_or_raise(video_id)
        scene_id = self._scene_scene_id(video_id)
        if not scene_id:
            raise SceneError(L("This video isn't matched with a PMVStash scene"), 409)
        duration = int(self._video_seconds(item) or 0)
        if not duration:
            raise SceneError(L("This video has no fingerprint to send (no hash or no length)"))
        fps = await self._file_fingerprints(item, want, duration)
        if not fps:
            raise SceneError(L("This video has no fingerprint to send (no hash or no length)"))
        sent = []
        try:
            for f in fps:
                if await stashbox.submit_fingerprint(BOX, scene_id, f["hash"], f["algorithm"], f["duration"]):
                    sent.append(f["algorithm"])
        except stashbox.StashBoxError as exc:
            raise SceneError(str(exc), 502) from None
        logger.info("PMVStash: {} fingerprint(s) of '{}' sent to scene {} by {} ({})", len(sent), item.title, scene_id, user, ", ".join(sent))
        return {"sent": sent, "scene_id": scene_id}
