from __future__ import annotations

import os
import re
from pathlib import Path
from functools import lru_cache
import json
import shutil
import threading
import time
from typing import Literal, Optional

import yaml
from loguru import logger
from dotenv import load_dotenv

from . import atomic, secrets_store
from pydantic import BaseModel, Field, field_validator, model_validator

ROOT_DIR = Path(__file__).resolve().parent.parent
# Legacy: .env is loaded only so secrets_store can import old values once on
# upgrade. Credentials are managed in Admin -> Credentials (secrets_store.py).
load_dotenv(ROOT_DIR / ".env")
OVERRIDES_FILE = ROOT_DIR / "data" / "settings_overrides.json"


_overrides_lock = threading.Lock()
UNREACHABLE_FOLDERS: dict[str, str] = {}   # 3.17.3: {what: set folder} that couldn't be used (see _own_folder)
DAMAGED_SETTINGS: list[str] = []   # 3.17.3: copies of a settings file that couldn't be read (shown to admins)


def _load_overrides() -> dict:
    if OVERRIDES_FILE.exists():
        try:
            data = json.loads(OVERRIDES_FILE.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("not a JSON object")
            return data
        except Exception as exc:  # noqa: BLE001
            # 3.17.3: was silently {} -- the next saved setting then rewrote the file with only itself
            # and every other setting was gone. Now the damaged file is moved aside (kept), said loudly,
            # and the app runs on config.yaml's values until the settings are set again.
            aside = OVERRIDES_FILE.with_name(f"settings_overrides.damaged-{time.strftime('%Y%m%d-%H%M%S')}.json")
            try:
                os.replace(OVERRIDES_FILE, aside)
                DAMAGED_SETTINGS.append(str(aside))
                logger.error("Settings: {} couldn't be read ({}) -- moved to {}; config.yaml's values are used until "
                             "the settings are saved again", OVERRIDES_FILE, exc, aside)
            except OSError as move_exc:
                logger.error("Settings: {} couldn't be read ({}) nor moved aside ({})", OVERRIDES_FILE, exc, move_exc)
            return {}
    return {}


def save_overrides(**sections: dict) -> None:
    """Persists user-editable settings as an overlay on top of config.yaml.
    Call as save_overrides(download={"output_dir": "/new/path"}). Merges
    shallowly per section and clears the settings cache so the next
    get_settings() call picks up the change."""
    OVERRIDES_FILE.parent.mkdir(parents=True, exist_ok=True)
    with _overrides_lock:   # 3.17.3: two settings saved at once both stay (read-change-write as one)
        current = _load_overrides()
        for section, values in sections.items():
            current.setdefault(section, {}).update(values)
        # 3.12.0: written whole or not at all (a crash mid-write can't leave half a settings file)
        atomic.write_text(OVERRIDES_FILE, json.dumps(current, indent=2))
    get_settings.cache_clear()


class SiteConfig(BaseModel):
    """One PMVHaven-platform site -- PMVHaven itself, or a sister site like
    porntubeai.com. See backend/sites.py for how a video URL is matched to one
    of these by base_url's domain. (cdn_base / login_path from older configs
    are ignored.)"""
    base_url: str
    label: str = ""  # display name ("PMVHaven"); defaults to the key


# Sites on the PMVHaven platform the app knows out of the box. config.yaml's
# `sites:` block can override any of these or add more (same keys merge).
DEFAULT_SITES: dict[str, dict] = {
    "pmvhaven": {"base_url": "https://pmvhaven.com", "label": "PMVHaven"},
    "porntubeai": {"base_url": "https://porntubeai.com", "label": "PornTubeAI"},
    "hmvhaven": {"base_url": "https://hmvhaven.com", "label": "HMVHaven"},
}


class DownloadConfig(BaseModel):
    output_dir: str = "./downloads"
    cache_dir: str = "./data/cache"
    session_dir: str = "./data/pmv_session"
    library_file: str = "./data/library.json"
    library_db_file: str = "./data/library.db"
    max_concurrent_downloads: int = 1
    max_concurrent_metadata_fetches: int = 3
    generated_preview_num_clips: int = 5
    generated_preview_clip_duration_seconds: float = 2.0
    generated_preview_max_height: int = 480
    generated_preview_fps: int = 24
    max_retries: int = 3
    chunk_size_kb: int = 512
    download_funscripts: bool = True
    save_metadata_json: bool = True
    thumbnails_webp: bool = True   # 4.3.0: video thumbnails saved as WebP (smaller); Maintenance converts older ones
    # 4.3.0: how video files are named (library_mixins/naming.py); " [<id>]" is always added. An
    # unusable pattern counts as the default, which is the name every earlier version gave.
    naming_pattern: str = "{creator} - {date} - {title}"
    min_free_percent: int = 10  # disk-space guard: downloads stop below this much free space (0 = off)
    # 3.12.0: folders of their own (Server Settings -> Download -> Folders); "" = where they were before
    performer_photos_dir: str = ""   # photos from ThePornDB / stash-box ("": <data>/performers)
    own_photos_dir: str = ""         # photos you added ("": <data>/performer_photos) -- can't be downloaded again
    generated_dir: str = ""          # seekbar previews, video frames, conversions for watching ("": the cache folder)
    # PMVHaven & sister sites are used through their API only (details + the
    # /api/videos/<id>/download endpoint); 2.32.0 removed reading their web pages.


class AuthConfig(BaseModel):
    session_ttl_hours: int = 720


LOG_LEVELS = ("TRACE", "DEBUG", "INFO", "SUCCESS", "WARNING", "ERROR", "CRITICAL")
# loguru's rotation ("<n> <time unit>" or "<n> KB/MB/GB") and retention ("<n> <time unit>" or "forever").
LOG_ROTATION_PATTERN = r"^(\d{1,4} (second|minute|hour|day|week|month|year)s?|\d{1,6} (KB|MB|GB))$"
LOG_RETENTION_PATTERN = r"^(forever|\d{1,4} (second|minute|hour|day|week|month|year)s?)$"


class LoggingConfig(BaseModel):
    """Admin -> Server Settings -> Logging (applied at once, no restart).
    `enabled` False records nothing anywhere; otherwise each output can be
    switched on its own: the console, the rotated text file (backend.log)
    and the searchable copy behind Admin -> Logs."""
    log_dir: str = "./data/logs"  # config.yaml only
    enabled: bool = True
    console: bool = True
    file: bool = True
    app_log: bool = True
    rotation: str = Field("1 month", pattern=LOG_ROTATION_PATTERN)
    retention: str = Field("12 months", pattern=LOG_RETENTION_PATTERN)
    level: str = "INFO"
    # Admin -> Logs (searchable copy in data/logs/app_logs.db).
    app_log_retention_days: int = 90
    app_log_max_rows: int = 500_000
    # How client IP addresses are recorded in Admin -> Logs:
    # hashed (default) | masked | full | off -- see backend/ip_privacy.py.
    ip_mode: str = "hashed"

    @model_validator(mode="before")
    @classmethod
    def _clean(cls, data):
        if isinstance(data, dict):
            data = dict(data)
            level = str(data.get("level", "INFO")).upper()
            data["level"] = level if level in LOG_LEVELS else "INFO"
            for key, default, pattern in (("rotation", "1 month", LOG_ROTATION_PATTERN),
                                          ("retention", "12 months", LOG_RETENTION_PATTERN)):
                value = data.get(key)
                if value is not None and not re.match(pattern, str(value).strip()):
                    data[key] = default  # a hand-edited config.yaml value this app doesn't offer
        return data


HEVC_PRESETS = ("ultrafast", "superfast", "veryfast", "faster", "fast", "medium", "slow", "slower", "veryslow")


class PlaybackConfig(BaseModel):
    """Converting while watching (backend/transcode.py; Server Settings -> Re-encode):
    a video is streamed as HLS made on the fly, at most `max_height` lines, when
    the viewer picks 720p in the player or the browser can't play the file."""
    live_convert: bool = True
    max_height: int = Field(720, ge=240, le=720)    # 720 or 480 in the interface
    cpu_percent: int = Field(50, ge=10, le=100)     # of the cores, per conversion
    max_sessions: int = Field(2, ge=1, le=8)        # conversions at the same time


EMBED_FIELDS = ("title", "performers", "creators", "date", "tags", "music", "description", "link")


class EmbedConfig(BaseModel):
    """Details written into the video files themselves (4.0.0, library_mixins/embed_meta.py):
    title, performers, creators, date, tags, music, description and the video's link, readable by
    other players and file managers. Nothing is re-encoded (one copy of the file is written).
    Server Settings -> Download."""
    new_videos: bool = True                     # new downloads and uploads get them right away
    fields: list[str] = list(EMBED_FIELDS)

    @field_validator("fields")
    @classmethod
    def _known_fields(cls, v):
        return [f for f in EMBED_FIELDS if f in (v or [])]


RADAR_IN_LIBRARY = ("mark", "hide")
RADAR_ORDER = ("newest", "views", "likes", "rating")


class RadarConfig(BaseModel):
    """Radar (4.0.0, library_mixins/radar.py): new PMVHaven videos with the users' favourite
    performers, found by a daily Scheduler job through PMVHaven's public API. 4.0.1: it reads the
    site's newest uploads (100 a page) and matches their performers here; the daily look reads only
    what's new since the last one. Server Settings -> Radar. (4.0.0's pages_per_performer /
    max_performers are ignored if still saved.)"""
    enabled: bool = True
    days: int = Field(7, ge=1, le=30)               # how far back a video counts as new
    keep_days: int = Field(30, ge=1, le=90)         # found videos are forgotten after this
    max_pages: int = Field(100, ge=1, le=500)       # pages of 100 uploads read per look at most
    other_names: bool = True                         # also a favourite's other names (their profile's aliases)
    min_minutes: int = Field(0, ge=0, le=120)        # shorter videos are left out
    in_library: str = Field("mark", pattern="^(mark|hide)$")
    notify: bool = True                              # a notification to each user with new finds
    start_quality: str = Field("auto", pattern="^(auto|highest|lowest)$")
    # thumbnails and hover previews kept here (generated files, .radar) so the page doesn't load
    # them from PMVHaven every time; deleted when the video is downloaded or forgotten
    save_media: bool = True
    # 4.0.2: how a video plays: "direct" from PMVHaven's storage, "app" relayed by this server, or
    # "auto" (PMVHaven first, then the app when the browser isn't let in; remembered per browser)
    play_via: str = Field("auto", pattern="^(auto|direct|app)$")


class FeaturesConfig(BaseModel):
    """Whole features that can be switched off (2.22.0). Off = gone from every menu,
    button and page, and the server refuses new requests (what's already queued
    still finishes). Server Settings -> Re-encode / Credentials."""
    reencode: bool = True


class SongsConfig(BaseModel):
    """Song recognition (backend/song_recognition.py, library_mixins/songs.py;
    Management -> Songs)."""
    interval: int = Field(30, ge=15, le=300)          # a sample every N seconds of the video
    max_samples: int = Field(12, ge=1, le=40)         # per video
    shazam_retry: bool = True                         # a sample Shazam missed is tried again 7 s later (2.18.0)
    # How songs are found (2.34.0; Gemini = optional AI, key in Credentials). Used by the
    # Scheduler job and "Find songs now", and as the preselected choice when finding songs by hand:
    #   shazam         Shazam only
    #   shazam_gemini  Shazam; Gemini for the spots Shazam didn't recognise
    #   both           Shazam on every spot, and Gemini too (a second opinion: catches Shazam's wrong finds)
    #   gemini         Gemini only
    method: Literal["shazam", "shazam_gemini", "both", "gemini"] = "shazam"
    gemini_max_samples: int = Field(3, ge=1, le=20)   # Gemini requests per video (the free tier counts them)
    per_run: int = Field(20, ge=1, le=500)            # videos per Scheduler run
    rescan_days: int = Field(30, ge=0, le=3650)       # look at a video without music again after this (0 = never)

    @model_validator(mode="before")
    @classmethod
    def _gemini_switch(cls, data):
        """2.33.0's `gemini: true` (Gemini on Shazam's misses) -> method shazam_gemini."""
        if isinstance(data, dict) and "method" not in data and "gemini" in data:
            data = {**data, "method": "shazam_gemini" if data.get("gemini") else "shazam"}
        return data


class ReencodeConfig(BaseModel):
    """Re-encode settings (Admin -> Server Settings -> Re-encode). Each codec
    keeps its own quality/preset: HEVC uses x265 (CRF 0-51, named presets),
    AV1 uses SVT-AV1 (CRF 1-63, presets 0 = slowest/best ... 13 = fastest),
    AVC (3.3.1) uses x264 (CRF 0-51, named presets) -- from an already compressed
    HEVC/AV1 file, so a low CRF: it's for compatibility, not to save space."""
    codec: str = Field("hevc", pattern="^(hevc|av1|h264)$")
    target_crf: int = Field(24, ge=0, le=51)  # HEVC
    preset: str = "medium"  # HEVC
    av1_crf: int = Field(32, ge=1, le=63)
    av1_preset: int = Field(8, ge=0, le=13)
    h264_crf: int = Field(20, ge=0, le=51)
    h264_preset: str = "medium"
    warn_crf: bool = True
    copy_audio: bool = True
    downscale: bool = True
    # CPU use while encoding: off, a number of cores, or a share of them.
    cpu_limit_mode: str = Field("percent", pattern="^(off|cores|percent)$")
    cpu_limit_cores: int = Field(4, ge=1, le=1024)
    cpu_limit_percent: int = Field(70, ge=5, le=100)
    remove_chapters: bool = False
    keep_original_file: bool = False
    # Re-encode… opens a window to pick the codec and change the settings (2.22.0).
    # Off (2.22.1): it queues straight away with the codec and settings above.
    ask_each_time: bool = True
    check_first: bool = True  # 3.9.0: check the file isn't damaged before re-encoding it (media_tools.check_video_integrity)

    @model_validator(mode="before")
    @classmethod
    def _migrate(cls, data):
        # Before 2.1.0: limit_cpu_usage (bool) meant "about 70% of the cores".
        if isinstance(data, dict) and "cpu_limit_mode" not in data and "limit_cpu_usage" in data:
            data = {**data, "cpu_limit_mode": "percent" if data["limit_cpu_usage"] else "off", "cpu_limit_percent": 70}
        if isinstance(data, dict) and data.get("preset") not in (None, *HEVC_PRESETS):
            data = {**data, "preset": "medium"}
        if isinstance(data, dict) and data.get("h264_preset") not in (None, *HEVC_PRESETS):
            data = {**data, "h264_preset": "medium"}
        return data

    def cpu_cores(self) -> int | None:
        """How many cores an encode may use, or None for no limit."""
        total = os.cpu_count() or 4
        if self.cpu_limit_mode == "cores":
            return max(1, min(total, self.cpu_limit_cores))
        if self.cpu_limit_mode == "percent":
            return max(1, min(total, round(total * self.cpu_limit_percent / 100)))
        return None

    def codec_params(self, codec: str | None = None) -> tuple[str, int, str]:
        """(codec, crf, preset) for `codec` (default: the configured one)."""
        codec = codec or self.codec
        if codec == "av1":
            return "av1", self.av1_crf, str(self.av1_preset)
        if codec == "h264":
            return "h264", self.h264_crf, self.h264_preset
        return "hevc", self.target_crf, self.preset


class UploadConfig(BaseModel):
    """Upload page (Admin -> Server Settings -> Uploads): what happens to a
    file browsers can't play. Videos already in MP4 with a browser codec are
    kept as they are; others are first re-packed into MP4 without touching
    the picture (fast, lossless). Only when that's not possible is the video
    re-encoded -- to `convert_codec`, after asking, or straight away with
    `auto_convert`. HEVC/AV1 use the Re-encode tab's quality and preset;
    AVC (x264) has its own here."""
    convert_codec: str = Field("h264", pattern="^(h264|hevc|av1)$")
    h264_crf: int = Field(20, ge=0, le=51)
    h264_preset: str = "medium"
    auto_convert: bool = False
    # Antivirus check of each uploaded file (backend/upload_safety.py): "auto" =
    # when Microsoft Defender or ClamAV is on the server, "required" = refuse
    # uploads without one, "off".
    virus_scan: str = Field("auto", pattern="^(auto|required|off)$")
    # 2.12.0: look the file's SHA-256 up on VirusTotal (needs its API key in Credentials):
    # "off", "on" (known-bad files are refused; unknown ones pass), "required" (refuse when it can't be checked).
    hash_check: str = Field("off", pattern="^(off|on|required)$")
    max_size_gb: int = Field(50, ge=1, le=1000)  # largest file accepted
    max_waiting: int = Field(10, ge=1, le=100)  # unfinished uploads one person may have

    @model_validator(mode="before")
    @classmethod
    def _check_preset(cls, data):
        if isinstance(data, dict) and data.get("h264_preset") not in (None, *HEVC_PRESETS):
            data = {**data, "h264_preset": "medium"}
        return data

    def params(self, reencode: "ReencodeConfig", codec: str | None = None) -> tuple[str, int, str]:
        """(codec, crf, preset) defaults for converting an upload."""
        codec = codec or self.convert_codec
        if codec == "h264":
            return "h264", self.h264_crf, self.h264_preset
        return reencode.codec_params(codec)


class DuplicateScanConfig(BaseModel):
    """Score-based duplicate-detection background scan (see
    backend/library_mixins/duplicate_worker.py). auto_enabled gates BOTH
    the once-daily scheduled sweep AND the automatic trigger fired after
    every download/re-encode -- while False (the default), the whole
    pipeline only ever runs when explicitly requested via the Admin
    Portal Issues page's "Run scan now" button, never on its own.

    Since 2.1.0 the recurring scan is a Scheduler "system" job and the
    event triggers are separate flags (scan_after_*); the old auto_enabled
    is migrated to them.

    The remaining fields tune the VideoDuplicateFinder-style matcher (see
    backend/dupfinder.py). Changing any of them makes the next scan clear
    old matches and re-compare everything (changing `samples` or `use_audio`
    also re-samples the files)."""
    # Scan for duplicates shortly after these events (coalesced: several
    # events in a row start one scan, about a minute after the last one).
    scan_after_download: bool = True
    scan_after_reencode: bool = True
    scan_after_repair: bool = False
    # "grayscale" (VDF default) | "phash" | "combined" (either matches)
    algorithm: str = Field("grayscale", pattern="^(grayscale|phash|combined)$")
    # Required similarity, in percent (VDF default 96).
    percent: float = Field(96.0, ge=80.0, le=100.0)
    # Frames sampled per video, at relative positions i/(N+1).
    samples: int = Field(10, ge=4, le=30)
    # phash mode: fraction of positions that must individually pass.
    phash_quorum: float = Field(0.6, ge=0.1, le=1.0)
    # Max duration difference for two files to be compared at all.
    duration_tolerance_percent: float = Field(5.0, ge=0.0, le=50.0)
    # Veto visual matches whose (audible) audio does not match.
    use_audio: bool = True
    audio_min_similarity: float = Field(70.0, ge=55.0, le=100.0)
    # Files sampled in parallel (each runs a few short ffmpeg processes).
    workers: int = Field(2, ge=1, le=16)
    # 3.12.0: Duplicates -> Merged -> switching a pair: "ask" each time, "swap" (get the removed one
    # back, then merge the kept one into it) or "undo" (get it back and keep both)
    switch_mode: str = Field("ask", pattern="^(ask|swap|undo)$")

    @model_validator(mode="before")
    @classmethod
    def _migrate(cls, data):
        # Before 2.1.0 one auto_enabled flag covered every automatic scan.
        triggers = ("scan_after_download", "scan_after_reencode", "scan_after_repair")
        if isinstance(data, dict) and "auto_enabled" in data and not any(t in data for t in triggers):
            data = {**data, **{t: bool(data["auto_enabled"]) for t in triggers}}
        return data


class LanguageConfig(BaseModel):
    """The interface language for the sign-in page and for accounts that didn't pick one (3.7.0).
    Each person can choose their own in My Settings -> Language (from the installed ones)."""
    default: str = Field(default="en", pattern=r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8})?$")


class TrayConfig(BaseModel):
    """Opening the app in a browser (the tray icon, the Windows shortcuts; 2.29.0).
      browser      -- the program "Open PMV Nexus" uses, with arguments -- e.g.
                      "C:/Program Files/Mozilla Firefox/firefox.exe" -P Videos --new-window {url} --
                      empty = the default browser. {url} is the app's address (added at the end
                      when missing).
      open_browser -- when a shortcut (or Setup's "Open PMV Nexus now") STARTS the app, also open it
                      in the browser (2.31.0). Off: it just starts (tray icon). Clicking a shortcut
                      while the app already runs always opens it.
    Set in Setup, config.yaml or Server Settings -> Opening the app (the browser only from the
    computer the app runs on)."""
    browser: str = Field("", max_length=2000)
    open_browser: bool = True


class BackupConfig(BaseModel):
    """Backups of the database + settings (see backend/backup.py). `dir` is
    relative to the project root unless absolute; `keep` is how many backup
    zips to retain (oldest are pruned after each new backup)."""
    dir: str = "./data/backups"
    keep: int = Field(10, ge=1, le=500)
    include_cache: bool = False
    # (3.7.0) Split backups bigger than this into parts of at most this many GB (GiB):
    # 0 = one file; else 1.9 .. 50 (backend/backup.py SPLIT_MIN_GB / SPLIT_MAX_GB).
    split_gb: float = 0
    # (3.13.0) Setup / install.sh / install.bat make a backup (database, settings, own photos,
    # covers) before installing an update (Tools/pre_install_backup.py); the app deletes those
    # after installer_keep_days.
    installer_backup: bool = True
    installer_keep_days: int = Field(90, ge=1, le=3650)

    @field_validator("split_gb")
    @classmethod
    def _split_range(cls, v: float) -> float:
        if v and not 1.9 <= v <= 50:
            raise ValueError("split_gb is 0 (no split) or 1.9 to 50")
        return round(float(v), 1)

    def split_bytes(self) -> Optional[int]:
        return int(self.split_gb * 1024 ** 3) if self.split_gb else None


class PerformersConfig(BaseModel):
    """Admin -> Server Settings -> Performers (ThePornDB; API key in Credentials).
      merge_aliases -- names ThePornDB lists as aliases of the same performer
                       show as one (their main name) everywhere; a wrong merge
                       can be split on the profile page.
      (Matching new names and refreshing profiles is the Scheduler system job
      "Match & refresh performers".)
      refresh_days  -- re-read each matched profile this often.
      tpdb_timeout  -- (3.9.0) seconds to wait for ThePornDB's answer (its search can be slow)
      tpdb_retries  -- (3.9.0) how many more tries after it didn't answer in time"""
    merge_aliases: bool = True
    refresh_days: int = Field(30, ge=7, le=365)
    tpdb_timeout: int = Field(60, ge=10, le=600)
    tpdb_retries: int = Field(2, ge=0, le=5)
    # 3.17.0: ThePornDB, FansDB and StashDB are matched the same way; this order decides whose
    # details win a tie and whose photos come first (library_mixins/site_matching.py)
    site_order: list[str] = Field(default_factory=lambda: ["tpdb", "fansdb", "stashdb", "pmvstash"])   # 3.17.7: + PMVStash

    @field_validator("site_order", mode="before")
    @classmethod
    def _order(cls, v):
        sites = ["tpdb", "fansdb", "stashdb", "pmvstash"]
        got = [s for s in (v if isinstance(v, list) else []) if s in sites]
        got = list(dict.fromkeys(got))
        return got + [s for s in sites if s not in got]

    # 3.17.4: tags of animated videos (no real people in them): Faces doesn't look for faces there
    # (library_mixins/faces.py, LibraryManager.is_animated)
    animated_tags: list[str] = Field(default_factory=lambda: ["HMV"])

    @field_validator("animated_tags", mode="before")
    @classmethod
    def _animated(cls, v):
        if v is None:
            return ["HMV"]
        out = []
        for t in v if isinstance(v, list) else str(v).split(","):
            t = " ".join(str(t).split())[:60]
            if t and t.casefold() not in {o.casefold() for o in out}:
                out.append(t)
        return out[:20]


PREFER_FIELDS = ("title", "description", "upload_date", "creator")   # models.PREFER_FIELDS


class PmvStashContributeConfig(BaseModel):
    """4.2.0: Server Settings -> PMVStash (4.3.0: its own tab) -> Sending (library_mixins/scene_contrib.py).
    By hand, by an admin: a scene draft (finished and submitted on PMVStash), an edit suggestion for
    a matched scene (4.3.0) or a matched video's fingerprints. The rest: what the draft's review
    starts with ticked."""
    enabled: bool = False
    description: bool = True     # the video's description in the draft's details
    music: bool = True           # its music list added to the details (PMVStash has no music field)
    cover: bool = True           # its thumbnail as the cover
    link: bool = True            # its PMVHaven page address
    tags: bool = True            # its tags (PMVStash matches them by name)
    unmatched_performers: bool = True   # performers PMVStash doesn't know, by name
    phash: bool = True
    oshash: bool = True          # reads 128 KB of the file
    md5: bool = False            # reads the whole file
    open_draft: str = "tab"      # after sending: "tab" opens the draft (4.3.0: or the edit), "link" only shows its link
    # 4.3.0: after each matching run, a trusted match's perceptual hash and oshash (never md5) go to
    # its scene by themselves, once per video and scene. Works without "enabled" (that's for by hand).
    auto_fingerprints: bool = False

    @field_validator("open_draft")
    @classmethod
    def _open(cls, v: str) -> str:
        return v if v in ("tab", "link") else "tab"


class PmvStashConfig(BaseModel):
    """3.17.10: Server Settings -> PMVStash. prefer: the single values a matched scene's are used
    for instead of PMVHaven's (library_mixins/scene_matching.py); an upload may choose otherwise."""
    prefer: list[str] = Field(default_factory=list)
    contribute: PmvStashContributeConfig = PmvStashContributeConfig()   # 4.2.0

    @field_validator("prefer")
    @classmethod
    def _known(cls, v: list[str]) -> list[str]:
        return [f for f in PREFER_FIELDS if f in set(v or [])]


class ProxyConfig(BaseModel):
    """Admin -> Server Settings -> Proxy. The proxy's address and login are
    credentials (encrypted store: proxy_url / proxy_username / proxy_password);
    this is where it's used.
      site_mode  off   -- the sites are reached directly;
                 split -- downloads run on two kinds of connection at once:
                          the direct one plus `proxy_downloads` through the
                          proxy (more downloads at the same time);
                 all   -- every request to the sites (pages, metadata,
                          downloads, sign-in) goes through the proxy.
      uploads  -- extensions' uploads go through the proxy (2.30.0; was a
                 switch per destination: any of them on = on).
      check_before_use -- test the proxy (cached for a few minutes) before
                 it's used; while it fails, nothing is sent through it."""
    site_mode: str = Field("off", pattern="^(off|split|all)$")
    proxy_downloads: int = Field(1, ge=1, le=3)
    uploads: bool = False
    check_before_use: bool = True

    @model_validator(mode="before")
    @classmethod
    def _legacy_upload_switches(cls, data):
        """Before 2.30.0 there was a switch per upload destination; any of them on = uploads on."""
        if isinstance(data, dict) and "uploads" not in data:
            legacy = [data.get(k) for k in list(data) if k not in cls.model_fields]
            if any(v is True for v in legacy):
                data = {**data, "uploads": True}
        return data
    # From the encrypted credential store, not config.yaml / overrides.
    url: str | None = None
    username: str | None = None
    password: str | None = None

    def address(self) -> str | None:
        """The proxy as a URL with its login, e.g. socks5://user:pass@host:1080 (None if not set)."""
        from urllib.parse import quote, urlsplit, urlunsplit
        if not self.url:
            return None
        raw = self.url.strip()
        if "://" not in raw:
            raw = "http://" + raw
        parts = urlsplit(raw)
        if not parts.hostname:
            return None
        if self.username and not parts.username:
            login = quote(self.username, safe="") + (":" + quote(self.password or "", safe="") if self.password else "")
            netloc = f"{login}@{parts.hostname}" + (f":{parts.port}" if parts.port else "")
            parts = parts._replace(netloc=netloc)
        return urlunsplit(parts)


MIN_MEMORY_LIMIT_MB = 400   # 3.17.13: the app with its library loaded needs ~250-300 MB
MIN_RESTART_MB = 200


class TasksConfig(BaseModel):
    """Server Settings -> Background work (3.12.0, backend/resources.py): heavy steps take turns
    for the CPU and the disk; background ffmpeg uses at most this share of the CPU."""
    cpu_percent: int = Field(50, ge=5, le=100)
    cpu_slots: int = Field(1, ge=1, le=8)      # heavy CPU steps at once
    disk_slots: int = Field(1, ge=1, le=8)     # heavy disk steps at once (reading counts too)
    # 3.17.13 (backend/memory.py): memory. memory_limit_mb -- the app with its worker process and
    # FFmpeg together; near it new heavy steps wait, over it the worker process is stopped (0 = no
    # limit). unload_idle_minutes -- nobody using the app and nothing running this long: the library
    # and performer data leave memory until needed (0 = never). restart_idle_above_mb -- idle and
    # the app above this for 10 minutes: it restarts itself (0 = never; 4.0.0: 400 by default).
    memory_limit_mb: int = Field(2048, ge=0, le=1_048_576)
    unload_idle_minutes: int = Field(10, ge=0, le=1440)
    restart_idle_above_mb: int = Field(400, ge=0, le=1_048_576)   # 4.0.0: was 0 (never)

    @field_validator("memory_limit_mb")
    @classmethod
    def _limit_sane(cls, v: int) -> int:
        if v and v < MIN_MEMORY_LIMIT_MB:
            raise ValueError(f"The memory limit must be at least {MIN_MEMORY_LIMIT_MB} MB (or 0 for none)")
        return v

    @field_validator("restart_idle_above_mb")
    @classmethod
    def _restart_sane(cls, v: int) -> int:
        if v and v < MIN_RESTART_MB:
            raise ValueError(f"Restart above must be at least {MIN_RESTART_MB} MB (or 0 for never)")
        return v


FACE_GENDERS = ("female", "male", "trans", "unknown")   # 3.17.5: FacesConfig.genders


class FacesConfig(BaseModel):
    """Management -> Faces (3.12.0, backend/faces.py, library_mixins/faces.py): faces in videos
    compared with the photos of performers, completely offline.
      enabled            -- off until switched on (nothing is read before that)
      scan_new           -- videos are read by themselves once their seekbar previews / frames are made
      use_storyboards / use_thumbnail / use_frames -- which pictures of a video are read
      storyboard_every   -- every n-th seekbar tile (1 = all 100)
      min_face_px        -- smaller faces are ignored (too few details to tell people apart)
      min_quality        -- the detector's certainty, 0..1, for a face to count
      max_faces_per_video
      suggest_score      -- matches at or above this (0-100) are suggested for you to check;
                            waiting ones below it are removed at the next compare
      auto_approve_score -- at or above this they're approved by themselves (100 = never)
      min_support        -- faces in the video that must look like the performer
      (3.13.0)
      margin             -- a face counts for the performer it looks most like only when that's this
                            many points more than the next one (0 = always the closest)
      max_per_video      -- at most this many suggestions per video (the best ones)
      upscale_small      -- small pictures (seekbar previews, frames) are enlarged 2x before reading
      photo_min_face_px  -- smaller faces in performer photos are left out
      max_photos_per_performer -- photos read per performer (0 = all of them)
      (3.15.0, library_mixins/face_refs.py)
      site_refs          -- also learn each performer's face from the sites' photos that aren't shown
                            (only photos with one sharp face; the photos aren't kept, only the face's numbers)
      max_refs           -- at most this many faces per performer are compared with (their photos first)
      ref_min_sharpness  -- a face less sharp than this (variance of the Laplacian) isn't learnt"""
    enabled: bool = False
    scan_new: bool = True
    use_storyboards: bool = True
    use_thumbnail: bool = True
    use_frames: bool = True
    storyboard_every: int = Field(3, ge=1, le=20)
    min_face_px: int = Field(32, ge=16, le=256)
    min_quality: float = Field(0.85, ge=0.5, le=0.99)
    max_faces_per_video: int = Field(40, ge=5, le=200)
    suggest_score: int = Field(45, ge=20, le=100)
    auto_approve_score: int = Field(100, ge=20, le=100)
    min_support: int = Field(1, ge=1, le=20)
    margin: int = Field(5, ge=0, le=30)
    max_per_video: int = Field(3, ge=1, le=50)
    upscale_small: bool = True
    photo_min_face_px: int = Field(48, ge=16, le=512)
    max_photos_per_performer: int = Field(0, ge=0, le=50)
    site_refs: bool = True
    max_refs: int = Field(50, ge=5, le=200)
    ref_min_sharpness: int = Field(50, ge=0, le=1000)
    # 3.17.5: whose faces are looked for, by the performer's gender (female / male / trans, "unknown" =
    # not given). The others' photos aren't read, no more of their photos are fetched from the sites,
    # and what was kept for them goes (library_mixins/faces.py, _face_people / _forget_left_out_faces)
    genders: list[str] = Field(default_factory=lambda: list(FACE_GENDERS))

    @field_validator("genders", mode="before")
    @classmethod
    def _genders(cls, v):
        if v is None:
            return list(FACE_GENDERS)
        got = [g for g in (v if isinstance(v, list) else []) if g in FACE_GENDERS]
        return [g for g in FACE_GENDERS if g in got]


class Settings(BaseModel):
    # Every configured site (PMVHaven, porntubeai.com, ...), keyed by a
    # short id (e.g. "pmvhaven", "porntubeai") -- see backend/sites.py for
    # how a video URL is resolved to one of these keys. Was a single
    # `site: SiteConfig` field before multi-site support was added; if you
    # have an old config.yaml with a `site:` (singular) block, rename it to
    # `sites: {pmvhaven: {...}}` -- see config.yaml's own comments.
    sites: dict[str, SiteConfig]
    download: DownloadConfig
    auth: AuthConfig
    logging: LoggingConfig
    reencode: ReencodeConfig
    upload: UploadConfig
    playback: PlaybackConfig = PlaybackConfig()
    songs: SongsConfig = SongsConfig()
    features: FeaturesConfig = FeaturesConfig()
    proxy: ProxyConfig
    performers: PerformersConfig
    duplicate_scan: DuplicateScanConfig
    backup: BackupConfig
    tray: TrayConfig = TrayConfig()
    language: LanguageConfig = LanguageConfig()
    tasks: TasksConfig = TasksConfig()
    faces: FacesConfig = FacesConfig()
    pmvstash: PmvStashConfig = PmvStashConfig()   # 3.17.10
    embed: EmbedConfig = EmbedConfig()             # 4.0.0
    radar: RadarConfig = RadarConfig()             # 4.0.0

    # --- credentials, from the encrypted store (secrets_store.py) ---
    #
    # NOTE: this app used to gate its own login on a single hardcoded
    # APP_USERNAME/APP_PASSWORD pair read straight from .env. That's been
    # replaced by a proper multi-user, DB-backed accounts system (see
    # backend/db.py's users/roles tables and backend/security.py) --
    # APP_USERNAME/APP_PASSWORD no longer exist as settings at all. If
    # you're upgrading from an older version, you can remove those two
    # lines from your .env; they're simply never read anymore.
    app_secret_key: str
    app_api_key: str | None
    # PMVHaven REST API key (Bearer pmvh_...), see pmvhaven.com/api-keys.
    pmvhaven_api_key: str | None = None
    tpdb_api_key: str | None = None  # ThePornDB (performer profiles)
    gemini_api_key: str | None = None  # optional AI song recognition (backend/gemini.py)
    virustotal_api_key: str | None = None  # upload fingerprint lookups (upload_safety.hash_lookup)

    # One-time bootstrap credentials for the FIRST admin account -- read
    # only by security.py's ensure_bootstrap_admin(), and only while the
    # `users` table is still completely empty (a fresh install). Once that
    # first admin exists, these are never consulted again and can be
    # deleted from .env. Deliberately optional here (not validated at
    # config-load time) -- whether they're actually REQUIRED depends on
    # whether any user already exists in the database, which config.py has
    # no way to know; that conditional check lives in
    # ensure_bootstrap_admin() instead, called once at server startup.
    initial_admin_username: str | None
    initial_admin_password: str | None

    @property
    def output_dir(self) -> Path:
        p = (ROOT_DIR / self.download.output_dir).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def cache_dir(self) -> Path:
        p = (ROOT_DIR / self.download.cache_dir).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    def _own_folder(self, raw: str, default: Path, what: str) -> Path:
        """3.12.0: a folder setting of its own; one that can't be made here (a drive this computer
        doesn't have, e.g. after a restore) falls back to the default, so the app still starts.
        3.17.3: such a folder is noted in UNREACHABLE_FOLDERS (said once, admins notified at start);
        work that would fill the default instead -- downloading every performer photo again into
        it -- waits until the folder is back (folder_unreachable)."""
        if raw:
            p = (ROOT_DIR / raw).resolve()
            try:
                p.mkdir(parents=True, exist_ok=True)
                UNREACHABLE_FOLDERS.pop(what, None)
                return p
            except OSError as exc:
                if UNREACHABLE_FOLDERS.get(what) != str(p):
                    logger.warning("The folder for {} ({}) can't be used here: {} -- using {} instead until it's back",
                                   what, p, exc, default)
                UNREACHABLE_FOLDERS[what] = str(p)
        default.mkdir(parents=True, exist_ok=True)
        return default

    def folder_unreachable(self, what: str) -> Optional[str]:
        """3.17.3: the set folder for `what` ("performer photos", "your own performer photos",
        "generated files") when it can't be reached right now, else None."""
        {"performer photos": lambda: self.performer_photos_dir, "your own performer photos": lambda: self.own_photos_dir,
         "generated files": lambda: self.generated_dir}.get(what, lambda: None)()
        return UNREACHABLE_FOLDERS.get(what)

    @property
    def performer_photos_dir(self) -> Path:
        """3.12.0: ThePornDB / stash-box photos (can be downloaded again)."""
        return self._own_folder(self.download.performer_photos_dir, self.library_db_file.parent / "performers",
                                "performer photos")

    @property
    def own_photos_dir(self) -> Path:
        """3.12.0: performer photos you added (in every backup: they can't be downloaded again)."""
        return self._own_folder(self.download.own_photos_dir, self.library_db_file.parent / "performer_photos",
                                "your own performer photos")

    @property
    def generated_dir(self) -> Path:
        """3.12.0: where .storyboards, .frames and .transcode are (the cache folder unless set)."""
        return self._own_folder(self.download.generated_dir, self.cache_dir, "generated files")

    @property
    def session_dir(self) -> Path:
        """Root folder for saved login sessions. Each site gets its own
        subfolder under this (e.g. data/pmv_session/pmvhaven/,
        data/pmv_session/porntubeai/) -- see PMVClient.storage_state_file
        in pmv_client.py, since different domains need independent cookie
        jars even when they share login credentials."""
        p = (ROOT_DIR / self.download.session_dir).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def library_file(self) -> Path:
        p = (ROOT_DIR / self.download.library_file).resolve()
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def library_db_file(self) -> Path:
        """Resolves to the new library.db path -- but if this is the first
        run after the queue->library rename and an old data/queue.db exists
        with no data/library.db yet, transparently rename it in place first
        so existing downloaded items aren't orphaned by the rename."""
        p = (ROOT_DIR / self.download.library_db_file).resolve()
        p.parent.mkdir(parents=True, exist_ok=True)
        legacy_p = ROOT_DIR / "data" / "queue.db"
        if not p.exists() and legacy_p.exists():
            legacy_p.rename(p)
            # WAL/SHM sidecar files, if present, belong with the main file
            for suffix in ("-wal", "-shm"):
                legacy_side = legacy_p.with_name(legacy_p.name + suffix)
                if legacy_side.exists():
                    legacy_side.rename(p.with_name(p.name + suffix))
        return p

    @property
    def backup_dir(self) -> Path:
        p = (ROOT_DIR / self.backup.dir).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def log_dir(self) -> Path:
        p = (ROOT_DIR / self.logging.log_dir).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p


def _load_yaml(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _ensure_config_file() -> Path:
    """config.yaml is the user's own copy and is not in git; the first start
    creates it from the committed template, config.example.yaml."""
    path = ROOT_DIR / "config.yaml"
    template = ROOT_DIR / "config.example.yaml"
    if not path.exists() and template.exists():
        shutil.copyfile(template, path)
    return path


def _section(cls, raw: dict, overrides: dict, key: str):
    """A settings section from config.yaml + the overrides; a bad value never stops the app (its defaults)."""
    try:
        return cls(**{**(raw.get(key) or {}), **overrides.get(key, {})})
    except Exception:  # noqa: BLE001
        logger.warning("Settings: the {} section has a value that can't be used -- its defaults are used", key)
        return cls()


def _language(raw: dict, overrides: dict) -> "LanguageConfig":
    try:
        return LanguageConfig(**{**(raw.get("language") or {}), **overrides.get("language", {})})
    except Exception:  # noqa: BLE001 -- a bad value must never stop the app starting
        return LanguageConfig()


@lru_cache
def get_settings() -> Settings:
    raw = _load_yaml(_ensure_config_file())
    overrides = _load_overrides()
    download_raw = {**raw.get("download", {}), **overrides.get("download", {})}

    # Credentials come from the encrypted store (Admin -> Credentials), not
    # the environment -- see backend/secrets_store.py.
    secrets_store.ensure_initialized()
    creds = secrets_store.values()

    # `sites` (plural, a mapping of site-key -> {base_url, label})
    # replaces the old singular `site:` block. Back-compat:
    # if an old config.yaml still has `site:` and no `sites:` at all,
    # treat that single block as "pmvhaven" so existing installs don't
    # break on upgrade without editing config.yaml by hand.
    sites_raw = raw.get("sites")
    if sites_raw is None:
        legacy_site = raw.get("site")
        # Neither block: the built-in DEFAULT_SITES are used as they are.
        sites_raw = {"pmvhaven": legacy_site} if legacy_site else {}
    merged_sites = {key: dict(value) for key, value in DEFAULT_SITES.items()}
    for key, value in (sites_raw or {}).items():
        merged_sites[key] = {**merged_sites.get(key, {}), **(value or {})}
    sites = {key: SiteConfig(**value) for key, value in merged_sites.items()}

    duplicate_scan_raw = {**raw.get("duplicate_scan", {}), **overrides.get("duplicate_scan", {})}

    return Settings(
        sites=sites,
        download=DownloadConfig(**download_raw),
        auth=AuthConfig(**raw.get("auth", {})),
        logging=LoggingConfig(**{**raw.get("logging", {}), **overrides.get("logging", {})}),
        reencode=ReencodeConfig(**{**raw.get("reencode", {}), **overrides.get("reencode", {})}),
        upload=UploadConfig(**{**raw.get("upload", {}), **overrides.get("upload", {})}),
        playback=PlaybackConfig(**{**raw.get("playback", {}), **overrides.get("playback", {})}),
        songs=SongsConfig(**{**raw.get("songs", {}), **overrides.get("songs", {})}),
        features=FeaturesConfig(**{**raw.get("features", {}), **overrides.get("features", {})}),
        performers=PerformersConfig(**{**raw.get("performers", {}), **overrides.get("performers", {})}),
        proxy=ProxyConfig(**{**raw.get("proxy", {}), **overrides.get("proxy", {}),
                             "url": creds.get("proxy_url"), "username": creds.get("proxy_username"),
                             "password": creds.get("proxy_password")}),
        duplicate_scan=DuplicateScanConfig(**duplicate_scan_raw),
        backup=BackupConfig(**{**raw.get("backup", {}), **overrides.get("backup", {})}),
        tray=TrayConfig(**{**(raw.get("tray") or {}), **overrides.get("tray", {})}),
        language=_language(raw, overrides),
        tasks=_section(TasksConfig, raw, overrides, "tasks"),
        faces=_section(FacesConfig, raw, overrides, "faces"),
        pmvstash=_section(PmvStashConfig, raw, overrides, "pmvstash"),   # 3.17.10
        embed=_section(EmbedConfig, raw, overrides, "embed"),            # 4.0.0
        radar=_section(RadarConfig, raw, overrides, "radar"),            # 4.0.0
        app_secret_key=creds["app_secret_key"],
        app_api_key=creds["app_api_key"],
        pmvhaven_api_key=creds["pmvhaven_api_key"],
        tpdb_api_key=creds.get("tpdb_api_key"),
        virustotal_api_key=creds.get("virustotal_api_key"),
        gemini_api_key=creds.get("gemini_api_key"),
        initial_admin_username=os.getenv("INITIAL_ADMIN_USERNAME"),
        initial_admin_password=os.getenv("INITIAL_ADMIN_PASSWORD"),
    )
