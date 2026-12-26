"""Contributing to PMVStash (4.2.0) -- by hand, by an admin, and only when switched on
(Server Settings -> PMVStash -> Sending).

  - A scene draft for a video PMVStash doesn't have: scene_draft_preview() looks PMVStash up again
    (perceptual hash, PMVHaven link, title) and fills the draft from the video; the admin reviews
    every field; scene_draft_submit() sends it (submitSceneDraft) and the page opens the draft on
    PMVStash (<site>/drafts/<id>), where it's finished and submitted -- stash-box makes a person do
    that. Once the scene is approved, the daily match links the video as usual.
  - A matched video's fingerprints (perceptual hash, oshash, md5 + its length) added to its scene:
    scene_fingerprints_submit().
  - 4.3.0: an edit suggestion for a matched scene: scene_edit_preview() lists what the video has
    that the scene doesn't (performers, tags, its PMVHaven address, studio, date, description,
    title, length) with PMVStash's ids; the admin ticks what to suggest and scene_edit_submit()
    sends one MODIFY edit (sceneEdit), which other users vote on (<site>/edits/<id>).
  - 4.3.0: automatic fingerprints (the only automatic sending): after each matching run, each
    trusted match's perceptual hash and oshash go to its scene once (send_auto_fingerprints).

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
EDIT_STATE = "pmvstash_edit:"        # 4.3.0: + video id: the last edit suggested for its scene
FP_STATE = "pmvstash_fingerprints"   # 4.3.0: {video id: {"scene", "algorithms", "at", "by"}} -- sent already
AUTO_FP_MAX = 300                    # videos per run (the rest next time)
MAX_COMMENT = 1000
_UUID_ID = re.compile(r"^[0-9a-fA-F-]{8,64}$")
MAX_PERFORMERS = 40
MAX_TAGS = 200
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class SceneContribMixin:

    def _contrib(self):
        return get_settings().pmvstash.contribute

    def _check_contrib(self) -> None:
        if not self._contrib().enabled:
            raise SceneError(L("Sending to PMVStash is switched off (Server Settings → PMVStash)"), 409)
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
        if sent:
            self._note_fingerprints(item.id, scene_id, sent, user)
        return {"sent": sent, "scene_id": scene_id}

    # ------------------------------------------------------------ fingerprints by themselves (4.3.0)
    def _note_fingerprints(self, video_id: str, scene_id: str, algorithms: list[str], by: str) -> None:
        state = self.db.get_app_state(FP_STATE) or {}
        old = state.get(video_id) or {}
        algs = sorted(set(algorithms) | (set(old.get("algorithms") or []) if old.get("scene") == scene_id else set()))
        state[video_id] = {"scene": scene_id, "algorithms": algs, "at": time.time(), "by": by}
        self.db.set_app_state(FP_STATE, state)

    def fingerprints_sent(self, video_id: str) -> Optional[dict]:
        return (self.db.get_app_state(FP_STATE) or {}).get(video_id)

    async def send_auto_fingerprints(self) -> dict:
        """After a matching run (Server Settings -> PMVStash -> Send fingerprints by themselves):
        each trusted match (picked by hand, exact, or looked at) whose fingerprints didn't go to
        that scene yet gets its perceptual hash and oshash sent -- never md5 (it reads the whole
        file). At most AUTO_FP_MAX videos a run; a failure is tried again next run."""
        if not self._contrib().auto_fingerprints or not stashbox.configured(BOX):
            return {"sent": 0}
        state = self.db.get_app_state(FP_STATE) or {}
        todo = []
        for vid, row in self._scene_rows().items():
            scene_id = row.get("scene_id") or (row.get("data") or {}).get("id")
            item = self._items.get(vid)
            if not scene_id or not item or item.status != "done" or not self._trusted(row):
                continue
            if {"PHASH", "OSHASH"} <= set((state.get(vid) or {}).get("algorithms") or []) and (state.get(vid) or {}).get("scene") == scene_id:
                continue
            todo.append((item, scene_id))
        todo = todo[:AUTO_FP_MAX]
        sent_videos = failed = 0
        for n, (item, scene_id) in enumerate(todo, 1):
            self._scene_step = {"stage": L("Sending fingerprints to PMVStash"), "done": n - 1, "total": len(todo)}
            duration = int(self._video_seconds(item) or 0)
            if not duration:
                continue
            done = set((state.get(item.id) or {}).get("algorithms") or []) if (state.get(item.id) or {}).get("scene") == scene_id else set()
            try:
                fps = [f for f in await self._file_fingerprints(item, {"phash": True, "oshash": True}, duration) if f["algorithm"] not in done]
            except OSError as exc:
                logger.debug("PMVStash: no fingerprints for '{}': {}", item.title, exc)
                continue
            sent = []
            try:
                for f in fps:
                    if await stashbox.submit_fingerprint(BOX, scene_id, f["hash"], f["algorithm"], f["duration"]):
                        sent.append(f["algorithm"])
            except stashbox.StashBoxError as exc:
                failed += 1
                logger.warning("PMVStash: sending the fingerprints of '{}' failed: {}", item.title, exc)
                if failed >= 5:
                    logger.warning("PMVStash: stopped sending fingerprints after 5 failures -- tried again next run")
                    break
                continue
            if sent:
                sent_videos += 1
                self._note_fingerprints(item.id, scene_id, sent, "automatic")
                state = self.db.get_app_state(FP_STATE) or {}
            await asyncio.sleep(0)
        if sent_videos or failed:
            logger.info("PMVStash: fingerprints of {} video(s) sent by themselves{}", sent_videos,
                        f", {failed} failed" if failed else "")
        return {"sent": sent_videos, "failed": failed, "left": max(0, len(todo) - sent_videos - failed)}

    # ------------------------------------------------------------ edit suggestions (4.3.0)
    def scene_edit_sent(self, video_id: str) -> Optional[dict]:
        return self.db.get_app_state(EDIT_STATE + video_id)

    async def scene_edit_preview(self, video_id: str) -> dict:
        """What the video has that its scene doesn't, with PMVStash's ids -- for the review."""
        self._check_contrib()
        item = self._item_or_raise(video_id)
        scene_id = self._scene_scene_id(video_id)
        if not scene_id:
            raise SceneError(L("This video isn't matched with a PMVStash scene"), 409)
        try:
            scene = await stashbox.scene_for_edit(BOX, scene_id)
            sites = await stashbox.scene_sites(BOX)
        except stashbox.StashBoxError as exc:
            raise SceneError(str(exc), 502) from None
        have_perf = {str(a["performer"]["id"]).lower() for a in scene.get("performers") or []
                     if isinstance(a, dict) and isinstance(a.get("performer"), dict) and a["performer"].get("id")}
        have_tags = {str(t["id"]).lower() for t in scene.get("tags") or [] if isinstance(t, dict) and t.get("id")}
        have_tag_names = {fold(t.get("name") or "") for t in scene.get("tags") or [] if isinstance(t, dict)}
        have_urls = {str(u.get("url") or "").rstrip("/").lower() for u in scene.get("urls") or [] if isinstance(u, dict)}
        # performers: by PMVStash id (linked here, or exactly one with that name / alias there)
        self._perf_load()
        self._load_site_status()
        self._index_people()
        performers, no_id = [], []
        for name in list(dict.fromkeys(item.performers))[:MAX_PERFORMERS]:
            p = await self._draft_performer(name)
            if p["id"] and str(p["id"]).lower() in have_perf:
                continue
            (performers if p["id"] else no_id).append(p)
        # tags: by PMVStash id (exact name or alias)
        wanted = [t for t in dict.fromkeys(item.tags) if fold(t) not in have_tag_names][:MAX_TAGS]
        try:
            found = await stashbox.tags_by_name(BOX, wanted) if wanted else {}
        except stashbox.StashBoxError as exc:
            raise SceneError(str(exc), 502) from None
        tags, unknown_tags = [], []
        for t in wanted:
            hit = found.get(" ".join(t.split())[:120])
            if hit and hit["id"].lower() in have_tags:
                continue
            (tags if hit else unknown_tags).append({"name": t, "id": hit["id"] if hit else None, "site_name": hit["name"] if hit else None})
        # its PMVHaven address
        urls = []
        if re.match(r"^https?://", item.url or "", re.I) and item.url.rstrip("/").lower() not in have_urls:
            site = stashbox.site_for_url(sites, item.url)
            urls.append({"url": item.url, "site_id": site["id"] if site else None, "site": site["name"] if site else None})
        # single values: suggested when the scene has none (ticked) or a different one (not ticked)
        values = {}

        def offer(key, scene_value, video_value):
            if video_value in (None, "") or scene_value == video_value:
                return
            values[key] = {"scene": scene_value, "video": video_value, "tick": scene_value in (None, "")}
        offer("title", (scene.get("title") or "").strip() or None, (item.title or "").strip() or None)
        offer("date", scene.get("release_date"), item.upload_date if _DATE.match(item.upload_date or "") else None)
        offer("details", (scene.get("details") or "").strip() or None, (item.description or "").strip()[:20000] or None)
        seconds = int(self._video_seconds(item) or 0) or None
        if seconds and not scene.get("duration"):
            values["duration"] = {"scene": None, "video": seconds, "tick": True}
        creator = (item.creators_or_uploader() or [None])[0]
        scene_studio = scene.get("studio") if isinstance(scene.get("studio"), dict) else None
        studio = None
        if creator and (not scene_studio or fold(scene_studio.get("name") or "") != fold(creator)):
            hit = await stashbox.studio_by_name(BOX, creator)
            if hit and (not scene_studio or str(scene_studio.get("id")) != hit["id"]):
                studio = {"scene": scene_studio.get("name") if scene_studio else None, "video": hit["name"],
                          "id": hit["id"], "url": hit["url"], "tick": not scene_studio}
        slim = stashbox.scene_slim(BOX, {**scene, "fingerprints": []})
        return {"scene": {"id": slim["id"], "title": slim["title"], "url": slim["url"], "date": slim["date"],
                          "studio": scene_studio.get("name") if scene_studio else None,
                          "performers": [p["name"] for p in slim["performers"]], "tags": slim["tags"],
                          "urls": [u.get("url") for u in scene.get("urls") or [] if isinstance(u, dict)]},
                "video": {"id": item.id, "title": item.title},
                "performers": performers, "performers_not_on_site": no_id,
                "tags": tags, "tags_not_on_site": unknown_tags, "urls": urls,
                "values": values, "studio": studio,
                "sent": self.scene_edit_sent(video_id),
                "open": self._contrib().open_draft}

    async def scene_edit_submit(self, video_id: str, body: dict, user: str) -> dict:
        """Sends one MODIFY edit. body: title / date / details / duration / studio_id (only the ones
        to change), performers [{id, as?}], tag_ids [..], urls [{url, site_id}] (to add), comment.
        The scene is read again first: its lists go along whole, plus the additions."""
        self._check_contrib()
        item = self._item_or_raise(video_id)
        scene_id = self._scene_scene_id(video_id)
        if not scene_id:
            raise SceneError(L("This video isn't matched with a PMVStash scene"), 409)

        def ok_id(v) -> bool:
            return isinstance(v, str) and bool(_UUID_ID.match(v))
        details: dict = {}
        changes: list[str] = []
        for key in ("title", "details"):
            if isinstance(body.get(key), str) and body[key].strip():
                details[key] = body[key].strip()[:500 if key == "title" else 20000]
                changes.append(key)
        if body.get("date"):
            if not _DATE.match(str(body["date"])):
                raise SceneError(L("Invalid date '{value}' -- expected YYYY-MM-DD", value=body["date"]))
            details["date"] = str(body["date"])
            changes.append("date")
        if body.get("duration"):
            try:
                details["duration"] = max(1, int(body["duration"]))
            except (TypeError, ValueError):
                raise SceneError(L("Invalid length")) from None
            changes.append("duration")
        if body.get("studio_id"):
            if not ok_id(body["studio_id"]):
                raise SceneError(L("Invalid studio"))
            details["studio_id"] = body["studio_id"]
            changes.append("studio")
        add_perf = [p for p in body.get("performers") or [] if isinstance(p, dict) and ok_id(p.get("id"))][:MAX_PERFORMERS]
        add_tags = [t for t in body.get("tag_ids") or [] if ok_id(t)][:MAX_TAGS]
        add_urls = [u for u in body.get("urls") or [] if isinstance(u, dict) and ok_id(u.get("site_id"))
                    and re.match(r"^https?://", str(u.get("url") or ""), re.I)][:5]
        if add_perf or add_tags or add_urls:
            try:
                scene = await stashbox.scene_for_edit(BOX, scene_id)
            except stashbox.StashBoxError as exc:
                raise SceneError(str(exc), 502) from None
            if add_perf:
                current = [{"performer_id": str(a["performer"]["id"]), "as": a.get("as") or None}
                           for a in scene.get("performers") or [] if isinstance(a, dict) and isinstance(a.get("performer"), dict) and a["performer"].get("id")]
                have = {c["performer_id"].lower() for c in current}
                new = [{"performer_id": p["id"], "as": (" ".join(str(p.get("as") or "").split())[:200] or None)}
                       for p in add_perf if p["id"].lower() not in have]
                if new:
                    details["performers"] = current + new
                    changes.append(f"performers +{len(new)}")
            if add_tags:
                current = [str(t["id"]) for t in scene.get("tags") or [] if isinstance(t, dict) and t.get("id")]
                new = [t for t in dict.fromkeys(add_tags) if t.lower() not in {c.lower() for c in current}]
                if new:
                    details["tag_ids"] = current + new
                    changes.append(f"tags +{len(new)}")
            if add_urls:
                current = []
                for u in scene.get("urls") or []:
                    site = (u.get("site") or {}) if isinstance(u, dict) else {}
                    if not site.get("id"):     # an address without its site would be dropped: don't touch the list
                        raise SceneError(L("This scene's addresses can't be edited from here"))
                    current.append({"url": u["url"], "site_id": str(site["id"])})
                have = {c["url"].rstrip("/").lower() for c in current}
                new = [{"url": u["url"].strip()[:1000], "site_id": u["site_id"]} for u in add_urls if u["url"].rstrip("/").lower() not in have]
                if new:
                    details["urls"] = current + new
                    changes.append(f"links +{len(new)}")
        if not details:
            raise SceneError(L("Nothing to suggest -- tick at least one change"))
        comment = " ".join(str(body.get("comment") or "").split())[:MAX_COMMENT]
        try:
            edit_id = await stashbox.submit_scene_edit(BOX, scene_id, details, comment)
        except stashbox.StashBoxError as exc:
            logger.warning("PMVStash: the edit for '{}' wasn't taken: {}", item.title, exc)
            raise SceneError(str(exc), 502) from None
        state = {"edit_id": edit_id, "url": stashbox.site_url(BOX, edit_id, "edits"), "at": time.time(), "by": user,
                 "scene_id": scene_id, "changes": changes}
        self.db.set_app_state(EDIT_STATE + item.id, state)
        self.db._note_change([item.id, "scenes"])
        logger.info("PMVStash: edit {} suggested for scene {} ('{}') by {}: {}", edit_id, scene_id, item.title, user, ", ".join(changes))
        return state
