"""Choosing a performer's photos yourself (3.15.0).

By default the app picks a profile's photos (performer_photos.py: ThePornDB's, then FansDB's and
StashDB's, portrait only, no duplicates, one face). "Choose photos" on the performer page lists
every photo the sites have for them (photo_choices) and you pick up to MAX_PHOTOS, each with the
part of it to show -- made exactly 2:3, the photo frame (images.crop_portrait).

Once you did, those are the performer's site photos (performers._site_photos / _local_photos)
and the automatic choice leaves this performer alone. 3.16.0: the photos the app had chosen by
itself are deleted then (_drop_automatic_photos: only their recorded files -- ThePornDB's of the
profile, its FansDB / StashDB / Babepedia links', for a name without a profile the ones those
sites added as its photos; never your own) and forgotten as "shown", so "Back to automatic"
(clear_photo_picks) gets them again -- a job on Tasks ("Getting the photos of …").

Where things are:
- what you chose: library.db performer_picks (owner -> [{url, source, crop, file}]), in backups;
- the cropped photos: the own-photos folder (backed up like your own photos), named
  "pick-<owner>-<photo id>-<crop id>.webp" (PICK_NAME; the only files this deletes, and only
  those it recorded). A missing one (a restore without photos) is made again from its address
  and crop by the photo check (renew_picks);
- the pictures shown while choosing: fetched by the server with safe_fetch (only the addresses
  the sites list for this performer -- never one sent by the browser), checked to be a picture,
  kept only while choosing (3.16.0): in <cache>/.photo-choices/<performer>/ (Maintenance ->
  Untracked files leaves that folder alone), deleted when you save, go back to automatic or
  close the dialog; whatever is older than a day is deleted at start (on Tasks), and so is the
  3.15 folder <cache>/photo-choices.
"""
from __future__ import annotations

import asyncio
import hashlib
import io
import json
import os
import re
import time
from pathlib import Path
from typing import Optional

from loguru import logger

from ..i18n import L
from .. import activity, stashbox
from .performers import MAX_PHOTOS, PerformerError, SITE_ADDED, _safe_photo_name

PICK_NAME = re.compile(r"pick-[0-9A-Za-z]{1,40}-[0-9a-f]{16}-[0-9a-f]{8}\.webp")
CHOICE_NAME = re.compile(r"[0-9a-f]{16}\.img")
CACHE_DAYS = 1
CACHE_DIR = ".photo-choices"          # 3.16.0 (was "photo-choices", 3.15)
OLD_CACHE_DIR = "photo-choices"
MAX_CHOICES = 400     # 3.15.2: all of a site's photos (pictures load as they're scrolled to)
FETCHING = 4          # pictures fetched at once while choosing
MIME = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp", "GIF": "image/gif", "BMP": "image/bmp"}


def choice_id(url: str) -> str:
    return hashlib.sha1(url.encode()).hexdigest()[:16]


def picture_type(data: bytes) -> Optional[str]:
    """BLOCKING. The MIME type of a picture Pillow reads (only those are sent to the browser)."""
    from PIL import Image, UnidentifiedImageError
    try:
        with Image.open(io.BytesIO(data)) as im:
            return MIME.get(im.format or "")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, ValueError):
        return None


class PhotoPicksMixin:
    _choice_sem: Optional[asyncio.Semaphore] = None
    _pick_tasks: set = set()

    # ---------------------------------------------------------------- state (performers._perf_load)
    def _load_picks(self) -> dict:
        out: dict = {}
        folder = self.settings.own_photos_dir
        for r in self.db.performer_pick_rows():
            try:
                picks = json.loads(r["picks"] or "[]")
            except ValueError:
                picks = []
            good = []
            for pk in picks if isinstance(picks, list) else []:
                if isinstance(pk, dict) and isinstance(pk.get("url"), str) and PICK_NAME.fullmatch(str(pk.get("file") or "")):
                    good.append({**pk, "path": str(folder / pk["file"])})
            if good:
                out[r["owner"]] = good
        return out

    def _picked_paths(self, owner: str) -> list[str]:
        return [pk["path"] for pk in self._perf_picks.get(owner, []) if Path(pk["path"]).is_file()][:MAX_PHOTOS]

    def _picked_sources(self, owner: str) -> list[str]:
        return [pk.get("source") or "own" for pk in self._perf_picks.get(owner, []) if Path(pk["path"]).is_file()][:MAX_PHOTOS]

    def _pick_files(self) -> list[Path]:
        """Every chosen photo's file (Maintenance -> Untracked files keeps them)."""
        return [Path(pk["path"]) for picks in self._perf_picks.values() for pk in picks]

    def _picks_missing(self, owner: str) -> bool:
        """A chosen photo's file is gone and it may be made again now (3.17.2: one that couldn't be
        fetched waits a week, like the sites' photos -- it made the photo check run at every start)."""
        from .performer_photos import skip
        return any(not Path(pk["path"]).is_file() and not skip(pk.get("failed")) for pk in self._perf_picks.get(owner, []))

    def _move_picks(self, from_owner: str, to_owner: str) -> None:
        """A name that got its ThePornDB profile: what you chose for it goes with it (after the
        profile's own choice, if it has one)."""
        moved = self._perf_picks.get(from_owner)
        if not moved:
            return
        have = self._perf_picks.get(to_owner, [])
        urls = {pk["url"] for pk in have}
        merged = have + [pk for pk in moved if pk["url"] not in urls]
        self.db.set_performer_picks(to_owner, [{k: v for k, v in pk.items() if k != "path"} for pk in merged], "moved")
        self.db.delete_performer_picks(from_owner)
        self._perf_picks[to_owner] = merged
        self._perf_picks.pop(from_owner, None)

    # ---------------------------------------------------------------- what can be chosen
    def _pick_owner(self, owner: str) -> tuple[str, str]:
        """-> ("p", profile id) | ("l", name key). Raises PerformerError."""
        self._perf_load()
        if owner in self._perf_by_id:
            return "p", owner
        named = self._local_name(owner)
        if named:
            return "l", named[0]
        raise PerformerError(L('Performer not found'), 404)

    def _photo_choices(self, owner: str) -> list[dict]:
        """[{id, source, url, path (a saved copy or None), verdict}] -- ThePornDB's first, then
        FansDB's, StashDB's, Babepedia's; the photos you chose are always among them."""
        kind, ident = self._pick_owner(owner)
        folder = self.performer_photos_dir()
        out: list[dict] = []

        def add(source: str, url, verdict=None, path=None) -> None:
            if isinstance(url, str) and re.match(r"^https?://", url, re.I):
                out.append({"id": choice_id(url), "source": source, "url": url, "verdict": verdict,
                            "path": path if path and Path(path).is_file() else None})

        if kind == "p":
            p = self._perf_by_id[ident]
            info = p.get("photo_info") or {}
            tried, src = info.get("tried") or {}, info.get("src") or {}
            files = {src[Path(f).name]: f for f in self._photos_of(p) if Path(f).name in src}
            for n, u in src.items():     # a saved one not shown (another rule since)
                if isinstance(n, str) and re.fullmatch(r"[\w.-]{1,120}", n) and u not in files:
                    files[u] = str(folder / n)
            for u in self._tpdb_candidates(p.get("data") or {}, limit=None):   # 3.15.2: all, not the automatic choice's 30
                add("tpdb", u, tried.get(u), files.get(u))
            links = self._profile_links(ident)
        else:
            links = [(ident, b) for b in stashbox.BOXES if (ident, b) in self._perf_sb]
        for key, box in links:
            d = (self._perf_sb.get((key, box)) or {}).get("data") or {}
            tried, src = d.get("tried") or {}, d.get("src") or {}
            files = {u: str(folder / n) for n, u in src.items() if isinstance(n, str) and re.fullmatch(r"sb-[\w-]+\.webp", n)}
            for u in d.get("images") or []:
                add(box, u, tried.get(u), files.get(u))
        for source, u in self._extra_choice_urls(owner):   # Babepedia's (babepedia_links.py)
            add(source, u)
        for pk in self._perf_picks.get(owner, []):
            add(pk.get("source") or "own", pk["url"])
        seen: set = set()
        uniq = []
        for c in out:
            if c["id"] not in seen:
                seen.add(c["id"])
                v = c["verdict"]
                c["verdict"] = "failed" if isinstance(v, str) and v.startswith("failed") else v
                uniq.append(c)
        return uniq[:MAX_CHOICES]

    def photo_choices(self, owner: str) -> dict:
        """For the "Choose photos" dialog. Addresses aren't sent: the pictures come through
        photo_choice_image, by id."""
        choices = self._photo_choices(owner)
        picks = self._perf_picks.get(owner, [])
        return {"chosen": owner in self._perf_picks, "max": MAX_PHOTOS,
                "choices": [{"id": c["id"], "source": c["source"], "verdict": c["verdict"]} for c in choices],
                "picks": [{"id": choice_id(pk["url"]), "crop": pk.get("crop")} for pk in picks]}

    def _choice_cache(self, owner: str) -> Path:
        return self.settings.cache_dir / CACHE_DIR / (re.sub(r"[^0-9A-Za-z]", "", owner)[:40] or "x")

    @staticmethod
    def _clear_choice_folder(folder: Path, older_than: Optional[float] = None) -> int:
        """BLOCKING. Deletes the cached pictures (CHOICE_NAME files only) of one folder, then the
        folder when it's empty. -> how many."""
        n = 0
        if not folder.is_dir():
            return 0
        for f in folder.iterdir():
            try:
                if (CHOICE_NAME.fullmatch(f.name) or CHOICE_NAME.fullmatch(f.name.removesuffix(".part"))) and f.is_file() \
                        and (older_than is None or f.stat().st_mtime < older_than):
                    f.unlink()
                    n += 1
            except OSError:
                pass
        try:
            folder.rmdir()                 # only when empty
        except OSError:
            pass
        return n

    async def clear_choice_cache(self, owner: str) -> int:
        """The dialog was closed (or saved): its pictures go."""
        return await asyncio.to_thread(self._clear_choice_folder, self._choice_cache(owner))

    def _choice_cache_leftovers(self) -> list[Path]:
        """Folders holding pictures left from choosing: every one under .photo-choices, and 3.15's."""
        cache = self.settings.cache_dir
        out = [cache / OLD_CACHE_DIR] if (cache / OLD_CACHE_DIR).is_dir() else []
        root = cache / CACHE_DIR
        if root.is_dir():
            out += [d for d in root.iterdir() if d.is_dir()]
        return out

    async def prune_choice_caches(self) -> int:
        """At start: pictures from choosing older than CACHE_DAYS (all of 3.15's folder), on Tasks
        when there are any. -> how many deleted."""
        folders = await asyncio.to_thread(self._choice_cache_leftovers)
        if not folders:
            return 0
        line = time.time() - CACHE_DAYS * 86400

        def run() -> int:
            n = 0
            for f in folders:
                n += self._clear_choice_folder(f, None if f.name == OLD_CACHE_DIR and f.parent == self.settings.cache_dir else line)
            try:
                (self.settings.cache_dir / CACHE_DIR).rmdir()
            except OSError:
                pass
            return n

        async with activity.track("photo_choices_cleanup", L("Removing pictures left from choosing performer photos"),
                                  source="auto") as act:
            n = await asyncio.to_thread(run)
            if act.kind == "photo_choices_cleanup":
                act.summary = L("{n} removed", n=n)
        if n:
            logger.info("Removed {} pictures left from choosing performer photos", n)
        return n

    async def _choice_bytes(self, c: dict, owner: str) -> bytes:
        """A choice's picture: the saved copy, else the cached one, else fetched (safe_fetch)."""
        from .. import safe_fetch
        if c["path"]:
            try:
                return await asyncio.to_thread(Path(c["path"]).read_bytes)
            except OSError:
                pass
        cached = self._choice_cache(owner) / f"{c['id']}.img"
        if cached.is_file():
            try:
                return await asyncio.to_thread(cached.read_bytes)
            except OSError:
                pass
        if self._choice_sem is None:
            PhotoPicksMixin._choice_sem = asyncio.Semaphore(FETCHING)
        async with self._choice_sem:
            if cached.is_file():
                return await asyncio.to_thread(cached.read_bytes)
            try:
                data = await safe_fetch.fetch_image(c["url"])
            except safe_fetch.FetchRefused as exc:
                raise PerformerError(L("{site} didn't send that picture: {problem}",
                                       site=stashbox.BOXES.get(c["source"], {}).get("label") or SITE_NAMES.get(c["source"], c["source"]),
                                       problem=str(exc)), 502) from None
            if not await asyncio.to_thread(picture_type, data):
                raise PerformerError(L("That isn't a picture the app can read"), 502)
            try:
                cached.parent.mkdir(parents=True, exist_ok=True)
                tmp = cached.with_name(cached.name + ".part")
                await asyncio.to_thread(tmp.write_bytes, data)
                os.replace(tmp, cached)
            except OSError as exc:
                logger.debug("Photo choice not cached: {}", exc)
            return data

    async def photo_choice_image(self, owner: str, cid: str) -> tuple[bytes, str]:
        c = next((c for c in self._photo_choices(owner) if c["id"] == cid), None)
        if not c:
            raise PerformerError(L('Photo not found'), 404)
        data = await self._choice_bytes(c, owner)
        kind = await asyncio.to_thread(picture_type, data)
        if not kind:
            raise PerformerError(L("That isn't a picture the app can read"), 502)
        return data, kind

    # ---------------------------------------------------------------- choosing
    async def set_photo_picks(self, owner: str, picks: list[dict], user: str) -> dict:
        """picks: [{"id", "crop": [x, y, w, h] | None}] in the order shown. Every photo is made
        first; only then is the choice saved and the photos of an earlier choice deleted -- a
        picture that can't be fetched changes nothing."""
        from .. import images
        if not picks:
            raise PerformerError(L("Choose at least one photo, or go back to the automatic choice"))
        if len(picks) > MAX_PHOTOS:
            raise PerformerError(L("{n} photos at most", n=MAX_PHOTOS))
        ids = [str(pk.get("id") or "") for pk in picks]
        if len(set(ids)) != len(ids):
            raise PerformerError(L("A photo is chosen twice"))
        async with self._photo_lock():
            by_id = {c["id"]: c for c in self._photo_choices(owner)}
            folder = self.settings.own_photos_dir
            made: list[dict] = []
            written: list[Path] = []
            try:
                for n, pk in enumerate(picks):
                    c = by_id.get(ids[n])
                    if not c:
                        raise PerformerError(L("Photo {n} isn't one of this performer's any more -- open the list again", n=n + 1))
                    crop = pk.get("crop")
                    try:
                        webp = await asyncio.to_thread(images.crop_portrait, await self._choice_bytes(c, owner), crop)
                    except ValueError as exc:
                        raise PerformerError(L("Photo {n}: {problem}", n=n + 1, problem=str(exc))) from None
                    crop_id = hashlib.sha1(json.dumps(crop).encode()).hexdigest()[:8]
                    name = f"pick-{re.sub(r'[^0-9A-Za-z]', '', owner)[:40]}-{c['id']}-{crop_id}.webp"
                    dest = folder / name
                    if not dest.is_file():
                        folder.mkdir(parents=True, exist_ok=True)
                        tmp = dest.with_name(name + ".part")
                        await asyncio.to_thread(tmp.write_bytes, webp)
                        os.replace(tmp, dest)
                        written.append(dest)
                    made.append({"url": c["url"], "source": c["source"], "crop": crop, "file": name})
            except BaseException:
                for f in written:          # nothing saved: the new files go again
                    f.unlink(missing_ok=True)
                raise
            old = {pk["file"] for pk in self._perf_picks.get(owner, [])}
            self.db.set_performer_picks(owner, made, user)
            self._remove_pick_files(old - {m["file"] for m in made})
            await self._perf_reload()
            dropped = self._drop_automatic_photos(owner, reload=False)   # 3.16.0
            await self._perf_reload()
        await self.clear_choice_cache(owner)
        logger.info("Performer {}: {} photos chosen by {} ({} photos the app had chosen removed)",
                    self._photo_owner_name(owner) or owner, len(made), user, dropped)
        return {"ok": True, "chosen": len(made), "removed": dropped}

    async def clear_photo_picks(self, owner: str, user: str) -> dict:
        """Back to the photos the app chooses: they're fetched again in the background (3.16.0,
        on Tasks: "Getting the photos of …")."""
        kind, ident = self._pick_owner(owner)
        async with self._photo_lock():
            old = {pk["file"] for pk in self._perf_picks.get(owner, [])}
            self.db.delete_performer_picks(owner)
            self._remove_pick_files(old)
            await self._perf_reload()
        await self.clear_choice_cache(owner)
        name = self._photo_owner_name(owner) or owner
        logger.info("Performer {}: back to the automatic photos ({})", name, user)

        async def refill() -> None:
            async with activity.track("performer_photos_get", L("Getting the photos of {name}", name=name), source="manual",
                                      stage=L("Fetching and checking the sites' photos")) as act:
                await (self.fill_profile_photos(ident) if kind == "p" else self.fill_local_photos(ident))
                if act.kind == "performer_photos_get":
                    p = self._perf_by_id.get(ident)
                    act.summary = L("{n} photos", n=len(self._site_photos(p)) if kind == "p" and p else len(self._local_photos(owner)))

        task = asyncio.get_running_loop().create_task(refill())
        self._pick_tasks.add(task)
        task.add_done_callback(self._pick_tasks.discard)
        return {"ok": True}

    def _drop_automatic_photos(self, owner: str, reload: bool = True) -> int:
        """3.16.0, after you chose a performer's photos: the ones the app had chosen by itself are
        deleted -- only their recorded files (ThePornDB's listed for the profile and named after
        it, the links' recorded names, for a name without a profile the photos FansDB / StashDB /
        Babepedia added) -- and no longer marked "shown", so Back to automatic gets them again.
        Your own photos are never touched. -> files deleted."""
        kind, ident = self._pick_owner(owner)
        unshown = lambda tried: {u: v for u, v in (tried or {}).items() if v != "kept"}   # noqa: E731
        n = 0
        if kind == "p":
            p = self._perf_by_id[ident]
            files = [Path(f) for f in self._photos_of(p)]
            for f in files:
                if self._ours(ident, f):
                    try:
                        f.unlink(missing_ok=True)
                        n += 1
                    except OSError as exc:
                        logger.warning("Couldn't delete the photo {}: {}", f, exc)
            info = dict(p.get("photo_info") or {})
            if files or info:
                info.update(tried=unshown(info.get("tried")), src={})
                self.db.set_performer_photos(ident, [], info)
            keys = [k for k, _b in self._profile_links(ident)]
            bp = self._bp_of(ident)
        else:
            keys = [ident]
            bp = self._bp_of(owner)
            for c in [c for c in self._perf_custom.get(owner, []) if (c.get("created_by") or "") in SITE_ADDED]:
                try:
                    self.remove_custom_photo(owner, c["id"], reload=False)
                    n += 1
                except PerformerError:
                    pass
        for key in dict.fromkeys(keys):
            for box in stashbox.BOXES:
                row = self._perf_sb.get((key, box))
                if not row:
                    continue
                d = dict(row.get("data") or {})
                names = [x for x in d.get("photos") or [] if _safe_photo_name(x)]
                if names or any(v == "kept" for v in (d.get("tried") or {}).values()):
                    self._remove_sb_photo_files(names)
                    n += len(names)
                    d.update(photos=[], src={}, tried=unshown(d.get("tried")))
                    self.db.set_performer_stashbox(key, box, row["sb_id"], row["name"], d, row.get("linked_by"))
        if bp:
            key, row = bp
            d = dict(row.get("data") or {})
            names = [x for x in d.get("photos") or [] if _safe_photo_name(x)]
            if names or any(v == "kept" for v in (d.get("tried") or {}).values()):
                self._remove_sb_photo_files(names)
                n += len(names)
                d.update(photos=[], src={}, tried=unshown(d.get("tried")))
                self.db.set_performer_babepedia({**row, "data": d})
        if reload:
            self._perf_load(force=True)
        return n

    def _remove_pick_files(self, names) -> None:
        """Only chosen photos' files (PICK_NAME), only in the own-photos folder."""
        folder = self.settings.own_photos_dir
        for n in names:
            if isinstance(n, str) and PICK_NAME.fullmatch(n):
                try:
                    (folder / n).unlink(missing_ok=True)
                except OSError as exc:
                    logger.warning("Couldn't delete the photo {}: {}", folder / n, exc)

    async def renew_picks(self, owner: str) -> int:
        """The photo check (holding _photo_lock): a chosen photo whose file is gone is made again
        from its address and crop. -> how many. One that can't be fetched now is tried next time."""
        from .. import images, safe_fetch
        from .performer_photos import failed, skip
        n = 0
        picks = self._perf_picks.get(owner, [])
        before = [pk.get("failed") for pk in picks]
        for pk in picks:
            dest = Path(pk["path"])
            if dest.is_file() or self._shutting_down or skip(pk.get("failed")):
                continue
            try:
                webp = await asyncio.to_thread(images.crop_portrait, await safe_fetch.fetch_image(pk["url"]), pk.get("crop"))
                dest.parent.mkdir(parents=True, exist_ok=True)
                tmp = dest.with_name(dest.name + ".part")
                await asyncio.to_thread(tmp.write_bytes, webp)
                os.replace(tmp, dest)
                pk.pop("failed", None)
                n += 1
            except (safe_fetch.FetchRefused, ValueError, OSError) as exc:
                pk["failed"] = failed()   # 3.17.2: tried again in a week (was: at every photo check)
                logger.info("A chosen photo of {} couldn't be made again (tried again in a week): {}",
                            self._photo_owner_name(owner) or owner, exc)
        if [pk.get("failed") for pk in picks] != before:
            self.db.set_performer_picks_list(owner, [{k: v for k, v in pk.items() if k != "path"} for pk in picks])
        return n


SITE_NAMES = {"tpdb": "ThePornDB", "fansdb": "FansDB", "stashdb": "StashDB", "pmvstash": "PMVStash", "babepedia": "Babepedia"}
