"""4.6.0: the Android app (APK) kept with the server, so phones can get it and its updates from the
server itself -- also phones without internet that can reach the server.

Where it comes from:
  - Setup.exe ships the APK of its version in <app>/runtime/android (the Release workflow builds both);
  - install.sh (Linux / macOS) and the daily update check download the APK of the server's version from
    that version's GitHub release (checked against its .apk.sha256) when it isn't there -- e.g. after a
    `git pull` to a new version. `python -m Tools.get_android_app` does the same by hand.
Only one APK is kept: the server's version (an older one is replaced).
"""
from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path
from typing import Optional

import httpx
from loguru import logger

from .app_info import APP_VERSION, REPO_NAME, REPO_OWNER, ROOT_DIR, parse_version

APP_DIR = ROOT_DIR / "runtime" / "android"
_NAME = re.compile(r"^PMV-Nexus-Android-(\d+\.\d+\.\d+)\.apk$")
_RELEASE_API = f"https://api.github.com/repos/{REPO_OWNER}/{REPO_NAME}/releases/tags/v{{version}}"
_MAX_BYTES = 200 * 1024 * 1024


def apk_name(version: str = APP_VERSION) -> str:
    return f"PMV-Nexus-Android-{version}.apk"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def bundled() -> Optional[dict]:
    """BLOCKING. The APK kept with the server (the newest if there are several), or None:
    {version, name, size, sha256, path}. Its SHA-256 comes from its .sha256 file (made when missing)."""
    try:
        found = [(parse_version(m.group(1)), m.group(1), p) for p in APP_DIR.iterdir()
                 if p.is_file() and (m := _NAME.match(p.name))]
    except OSError:
        return None
    if not found:
        return None
    _, version, path = max(found)
    side = path.with_name(path.name + ".sha256")
    sha = ""
    try:
        sha = side.read_text(encoding="ascii").split()[0].lower() if side.exists() else ""
    except (OSError, IndexError, UnicodeDecodeError):
        sha = ""
    if not re.fullmatch(r"[0-9a-f]{64}", sha):
        sha = _sha256(path)
        try:
            side.write_text(f"{sha}  {path.name}\n", encoding="ascii")
        except OSError:
            pass
    return {"version": version, "name": path.name, "size": path.stat().st_size, "sha256": sha, "path": path}


def public(info: Optional[dict]) -> Optional[dict]:
    """What the pages and the app may see of bundled() (not the folder)."""
    return {k: v for k, v in info.items() if k != "path"} if info else None


async def fetch_from_github(version: str = APP_VERSION, timeout: float = 120.0) -> dict:
    """Downloads that version's APK from its GitHub release into APP_DIR, checked against the release's
    .apk.sha256 (a release without one isn't used); the other APKs there go. Raises RuntimeError
    with a readable reason. Returns bundled()."""
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
               "User-Agent": f"PMV-Nexus/{APP_VERSION}"}
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        r = await client.get(_RELEASE_API.format(version=version), headers=headers)
        if r.status_code == 404:
            raise RuntimeError(f"There's no published release {version} on GitHub")
        if r.status_code != 200:
            raise RuntimeError(f"GitHub returned HTTP {r.status_code}")
        assets = {a.get("name"): a for a in (r.json().get("assets") or []) if isinstance(a, dict)}
        name = apk_name(version)
        apk, side = assets.get(name), assets.get(name + ".sha256")
        if not apk:
            raise RuntimeError(f"Release {version} has no Android app")
        if not side:
            raise RuntimeError(f"Release {version} has no SHA-256 for its Android app")
        if int(apk.get("size") or 0) > _MAX_BYTES:
            raise RuntimeError("The Android app on GitHub is unexpectedly large")
        s = await client.get(side["browser_download_url"], headers={"User-Agent": headers["User-Agent"]})
        want = (s.text.split() or [""])[0].lower() if s.status_code == 200 else ""
        if not re.fullmatch(r"[0-9a-f]{64}", want):
            raise RuntimeError("The release's SHA-256 file couldn't be read")
        APP_DIR.mkdir(parents=True, exist_ok=True)
        part = APP_DIR / (name + ".part")
        h, size = hashlib.sha256(), 0
        try:
            async with client.stream("GET", apk["browser_download_url"], headers={"User-Agent": headers["User-Agent"]}) as d:
                if d.status_code != 200:
                    raise RuntimeError(f"The download failed (HTTP {d.status_code})")
                with part.open("wb") as f:
                    async for chunk in d.aiter_bytes(1024 * 256):
                        size += len(chunk)
                        if size > _MAX_BYTES:
                            raise RuntimeError("The Android app on GitHub is unexpectedly large")
                        h.update(chunk)
                        f.write(chunk)
            if h.hexdigest() != want:
                raise RuntimeError("The download doesn't match the release's SHA-256")
            os.replace(part, APP_DIR / name)
        finally:
            part.unlink(missing_ok=True)
    (APP_DIR / (name + ".sha256")).write_text(f"{want}  {name}\n", encoding="ascii")
    for p in APP_DIR.iterdir():   # one APK: this version's
        if p.is_file() and p.name not in (name, name + ".sha256") and p.name.startswith("PMV-Nexus-Android-"):
            p.unlink(missing_ok=True)
    logger.info("Android app {} downloaded from GitHub ({} bytes)", version, size)
    return bundled()


async def ensure_current() -> Optional[str]:
    """With the daily update check: gets the server's version of the app from GitHub when the APK kept
    here is missing or of another version. Never raises; returns why it couldn't, else None."""
    import asyncio
    have = await asyncio.to_thread(bundled)
    if have and have["version"] == APP_VERSION:
        return None
    try:
        await fetch_from_github(APP_VERSION)
        return None
    except (RuntimeError, httpx.HTTPError, OSError) as exc:
        logger.info("Android app: couldn't get {} from GitHub: {}", APP_VERSION, exc)
        return str(exc)
