"""
File names from a pattern (4.3.0): Server Settings -> Download -> "File names".

A video's files are named "<pattern filled in> [<video id>]" -- the id always stays at the end
(it's how a file is matched to its video again: adopt.py, Untracked files). The pattern is made of
these parts: {creator} (the uploader), {creators} (who made it), {date} (upload date), {year},
{title}, {performers} (the first three, " - " between them) and {site}. The default,
"{creator} - {date} - {title}", is the name every version before 4.3.0 gave. Folders don't change
(one per uploader).

New downloads and uploads, and Rename, use the pattern. The videos already in the library:
Maintenance -> File names -> "Rename to the pattern" (on Tasks, stoppable, not alongside other
jobs that change files) renames each video's file and its companions (thumbnail and its kept
original, preview, details JSON, funscript) -- nothing is re-encoded or moved to another folder. A
name that's taken, or a file that's in use, is left as it is and listed in the log.
"""
from __future__ import annotations

import asyncio
import re
import time
from pathlib import Path
from typing import Optional

from loguru import logger

from ..i18n import L
from .. import activity, open_files
from ._helpers import safe_name, video_base_name
from .core import JobBlockedError

DEFAULT_PATTERN = "{creator} - {date} - {title}"
TOKENS = ("creator", "creators", "date", "year", "title", "performers", "site")
MAX_PATTERN = 200
JOB = "rename_files"
_TOKEN = re.compile(r"\{([^{}]*)\}")
_ACTIVE_REENCODE = ("queued", "encoding")


def pattern_problem(pattern: str) -> Optional[str]:
    """Why a pattern can't be used (None: it can)."""
    pattern = (pattern or "").strip()
    if not pattern:
        return L("The pattern is empty")
    if len(pattern) > MAX_PATTERN:
        return L("The pattern is too long (at most {n} characters)", n=MAX_PATTERN)
    used = _TOKEN.findall(pattern)
    unknown = [t for t in used if t not in TOKENS]
    if unknown:
        return L("Unknown part: {part}", part="{" + unknown[0] + "}")
    if "title" not in used:
        return L("The pattern needs {title}", title="{title}")
    if "{" in _TOKEN.sub("", pattern) or "}" in _TOKEN.sub("", pattern):
        return L("A brace without its part")
    return None


def clean_pattern(pattern: Optional[str]) -> str:
    """The pattern to use: the given one when it's usable, otherwise the default."""
    pattern = " ".join((pattern or "").split())
    return pattern if pattern and pattern_problem(pattern) is None else DEFAULT_PATTERN


def name_fields(creator: str = "", creators=None, date: str = "", title: str = "", performers=None, site: str = "") -> dict:
    performers = [p for p in dict.fromkeys(str(x).strip() for x in performers or []) if p]
    creators = [c for c in dict.fromkeys(str(x).strip() for x in creators or []) if c]
    date = (date or "").strip()
    return {"creator": (creator or "").strip() or "unknown", "creators": " - ".join(creators) or (creator or "").strip() or "unknown",
            "date": date or "unknown-date", "year": date[:4] if re.match(r"^\d{4}", date) else "unknown-year",
            "title": (title or "").strip() or "untitled", "performers": " - ".join(performers[:3]) or "unknown",
            "site": (site or "").strip() or "upload"}


def render_head(pattern: str, fields: dict) -> str:
    """Every part has a value (an unknown one says so), so the default pattern gives exactly the
    names earlier versions gave."""
    return _TOKEN.sub(lambda m: str(fields.get(m.group(1), "")), clean_pattern(pattern))


def base_name(pattern: str, fields: dict, video_id: str) -> str:
    return video_base_name(render_head(pattern, fields), video_id)


def item_fields(item, title: Optional[str] = None) -> dict:
    site = "" if item.site == "local" else item.site
    try:
        from ..sites import get_site
        site = get_site(item.site).label or site if item.site != "local" else ""
    except Exception:  # noqa: BLE001 -- an unknown site: its key
        pass
    return name_fields(creator=item.creator, creators=item.creators, date=item.upload_date,
                       title=item.title if title is None else title, performers=item.performers, site=site)


class NamingMixin:

    def naming_pattern(self) -> str:
        return clean_pattern(self.settings.download.naming_pattern)

    def file_base_from_meta(self, item, meta) -> str:
        """A new download's name, from the site's details (download and the early metadata step)."""
        try:
            from ..sites import get_site
            site = get_site(item.site).label or item.site
        except Exception:  # noqa: BLE001
            site = item.site
        fields = name_fields(creator=meta.creator_name, creators=getattr(meta, "creators", None), date=meta.upload_date,
                             title=meta.title, performers=[m.get("name") for m in getattr(meta, "models", None) or [] if isinstance(m, dict)],
                             site=site)
        return base_name(self.naming_pattern(), fields, item.id)

    def file_base_for(self, item, pattern: Optional[str] = None, title: Optional[str] = None) -> str:
        """The name (without extension) the pattern gives this video's files."""
        return base_name(pattern or self.naming_pattern(), item_fields(item, title), item.id)

    def _rename_item_files(self, item, new_base: str) -> list[str]:
        """BLOCKING, under self._lock. Renames the video's file and its companions to `new_base`.
        -> what was renamed. Raises FileExistsError when the video's new name is taken by another
        file, OSError when the video itself can't be renamed (each companion that can't is kept)."""
        old_video = Path(item.video_path)
        new_video = old_video.with_name(f"{new_base}{old_video.suffix}")
        if new_video.exists() and not new_video.samefile(old_video):   # same file: e.g. only the case changed
            raise FileExistsError(str(new_video))
        for p in (item.video_path, item.preview_path):       # our own open streams block a rename on Windows
            if p:
                open_files.release(p)
        old_video.rename(new_video)
        item.video_path = str(new_video)
        done = ["video"]

        def move(attr: str, new_name: str) -> Optional[Path]:
            old = getattr(item, attr)
            if not old or not Path(old).exists():
                return None
            target = Path(old).with_name(new_name)
            if target == Path(old):
                return None
            try:
                if target.exists() and not target.samefile(Path(old)):
                    logger.warning("Rename: {} is taken -- {} kept its name", target.name, Path(old).name)
                    return None
                Path(old).rename(target)
            except OSError as exc:
                logger.warning("Rename: {} kept its name: {}", Path(old).name, exc)
                return None
            setattr(item, attr, str(target))
            done.append(attr.replace("_path", ""))
            return target
        if item.funscript_path:
            move("funscript_path", f"{new_base}{Path(item.funscript_path).suffix}")
        if item.metadata_path:
            move("metadata_path", f"{new_base}.json")
        if item.thumbnail_path:
            old_thumb = Path(item.thumbnail_path)
            if move("thumbnail_path", f"{new_base}{old_thumb.suffix}"):
                item.thumbnail_updated_at = time.time()
                # the kept original (Set thumbnail -> Revert finds it by "<name>_original")
                folder = old_thumb.parent
                try:
                    for c in folder.iterdir():
                        if c.is_file() and c.stem == f"{old_thumb.stem}_original":
                            target = c.with_name(f"{new_base}_original{c.suffix}")
                            if not target.exists():
                                c.rename(target)
                            break
                except OSError as exc:
                    logger.warning("Rename: the kept original thumbnail of '{}' kept its name: {}", item.title, exc)
        if item.preview_path:
            if move("preview_path", f"{new_base}_preview{Path(item.preview_path).suffix}"):
                item.preview_updated_at = time.time()   # new address, so browsers don't show the old clip
        return done

    def _rename_due(self, item, pattern: str) -> Optional[str]:
        """The new name (without extension) when this video's file isn't named by the pattern."""
        if item.status != "done" or not item.video_path or item.reencode_status in _ACTIVE_REENCODE \
                or item.repair_status in ("queued", "running"):
            return None
        want = self.file_base_for(item, pattern)
        return want if Path(item.video_path).stem != want else None

    def naming_overview(self, pattern: Optional[str] = None) -> dict:
        """How many videos the pattern renames, with a few examples (also for a pattern not saved yet)."""
        problem = pattern_problem(pattern) if pattern is not None else None
        use = clean_pattern(pattern) if pattern is not None and problem is None else self.naming_pattern()
        due, examples = 0, []
        for item in list(self._items.values()):
            want = self._rename_due(item, use)
            if want is None:
                continue
            due += 1
            if len(examples) < 5:
                examples.append({"title": item.title, "from": Path(item.video_path).name, "to": want + Path(item.video_path).suffix})
        sample = next((i for i in self._items.values() if i.status == "done" and i.video_path), None)
        return {"pattern": use, "saved": self.naming_pattern(), "default": DEFAULT_PATTERN, "tokens": list(TOKENS),
                "problem": problem, "to_rename": due, "examples": examples,
                "sample": (self.file_base_for(sample, use) + Path(sample.video_path).suffix) if sample else None,
                "running": self._invasive_lock_holder == JOB}

    async def run_rename_files(self) -> dict:
        """Maintenance: every video whose files aren't named by the pattern. Not alongside other
        jobs that change files (the invasive lock); stoppable between videos."""
        if not self._try_acquire_invasive_lock(JOB):
            raise JobBlockedError(L("Blocked: '{job}' is already running", job=self._invasive_lock_holder))
        pattern = self.naming_pattern()
        state = {"done": 0, "renamed": 0, "taken": 0, "failed": 0, "total": 0}
        stop = {"now": False}
        try:
            todo = [i for i in self._items.values() if self._rename_due(i, pattern)]
            state["total"] = len(todo)

            def progress() -> dict:
                return {"stage": L("Renaming files"), "done": state["done"], "total": state["total"],
                        "detail": L("{n} renamed", n=state["renamed"])}

            def stop_now() -> None:
                stop["now"] = True
            changed = []
            async with activity.track(JOB, L("Renaming files to the naming pattern"), progress=progress, stop=stop_now) as act:
                for item in todo:
                    if stop["now"] or self._shutting_down:
                        break
                    state["done"] += 1
                    async with self._lock:
                        want = self._rename_due(item, pattern) if item.id in self._items else None
                        if not want or not Path(item.video_path).is_file():
                            continue
                        old = Path(item.video_path).name
                        try:
                            await asyncio.to_thread(self._rename_item_files, item, want)
                        except FileExistsError:
                            state["taken"] += 1
                            logger.warning("Rename: '{}' kept its name -- another file is already called {}", old, want)
                            continue
                        except OSError as exc:
                            state["failed"] += 1
                            logger.warning("Rename: '{}' kept its name: {}", old, exc)
                            continue
                        item.touch()
                        changed.append(item)
                        state["renamed"] += 1
                        logger.debug("Renamed {} -> {}", old, Path(item.video_path).name)
                    if len(changed) >= 200:
                        await asyncio.to_thread(self.db.save_items, changed)
                        changed = []
                if changed:
                    await asyncio.to_thread(self.db.save_items, changed)
                if act.kind == JOB:
                    act.summary = L("{n} videos renamed", n=state["renamed"]) + (
                        " · " + L("{n} kept their names (see the log)", n=state["taken"] + state["failed"]) if state["taken"] + state["failed"] else "")
            result = {"renamed": state["renamed"], "taken": state["taken"], "failed": state["failed"]}
            if stop["now"]:
                result["stopped"] = True
            logger.info("Rename files to the pattern '{}': {}", pattern, result)
            return result
        finally:
            self._release_invasive_lock(JOB)

    def start_rename_files(self) -> None:
        if self._invasive_lock_holder:
            raise JobBlockedError(L("Blocked: '{job}' is already running", job=self._invasive_lock_holder))
        activity.spawn(self.run_rename_files(), JOB)


__all__ = ["DEFAULT_PATTERN", "TOKENS", "NamingMixin", "base_name", "clean_pattern", "name_fields", "pattern_problem",
           "render_head", "safe_name"]
