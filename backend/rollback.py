"""Going back to an earlier version (4.0.0). Standard library only: Tools/rollback.py uses it when
the app itself won't start.

Which versions: the ones the installer made a backup of right before updating from them
(Setup / install.sh / install.bat: Tools/pre_install_backup.py, recorded in
data/installer_backups.json) -- only those can be gone back to safely, because a newer version may
have changed the library in ways an older one can't read. The last 3 such backups are kept
whatever "keep for N days" says (backup.prune_installer_backups).

How (Tools/rollback.py, "Roll back PMV Nexus" in the Start menu, ./install.sh --rollback):
  1. the app is closed,
  2. that backup is restored (the library as it was right before the update: videos, settings
     and history added after it aren't in it -- new video FILES stay on disk and can be added
     back with Management -> Maintenance -> Untracked files -> Add to the library),
  3. that version is installed: on Windows its Setup from the GitHub release (checked against its
     .sha256), on Linux `git checkout v<version>` + ./install.sh (or its release page, without git).
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from typing import Optional

KEEP_NEWEST = 3          # installer backups always kept, whatever their age
_cache: dict = {}


def parse_version(text: str) -> tuple:
    parts = re.findall(r"\d+", str(text or ""))[:3]
    return tuple(int(p) for p in parts) + (0,) * (3 - len(parts))


def releases(api_url: str, user_agent: str, timeout: float = 15, cache_seconds: float = 3600) -> dict:
    """{version: {"url", "setup", "sha256", "name", "published_at"}} of the published releases on
    GitHub (no drafts / pre-releases). {} when GitHub can't be reached (the caller says so)."""
    hit = _cache.get(api_url)
    if hit and time.time() - hit[0] < cache_seconds:
        return hit[1]
    url = api_url.split("?")[0] + "?per_page=100"
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": user_agent,
                                               "X-GitHub-Api-Version": "2022-11-28"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        rows = json.loads(resp.read() or b"[]")
    out = {}
    for rel in rows if isinstance(rows, list) else []:
        tag = str(rel.get("tag_name") or "")
        if rel.get("draft") or rel.get("prerelease") or not re.match(r"^v?\d+\.\d+(\.\d+)?$", tag):
            continue
        version = tag.lstrip("v")
        assets = {a.get("name", ""): a.get("browser_download_url") for a in rel.get("assets") or []}
        setup = next((u for n, u in assets.items() if n.lower().endswith(".exe") and "setup" in n.lower()
                      and "personal" not in n.lower()), None)
        sha = next((u for n, u in assets.items() if setup and n.lower() == (setup.rsplit("/", 1)[-1] + ".sha256").lower()), None)
        out[version] = {"url": rel.get("html_url"), "setup": setup, "sha256": sha, "name": rel.get("name") or version,
                        "published_at": rel.get("published_at"), "tag": tag}
    _cache[api_url] = (time.time(), out)
    return out


def candidates(installer_rows: list[dict], current: str, known_releases: Optional[dict] = None) -> list[dict]:
    """The versions it can go back to, newest first: one per version (its newest backup made
    before updating from it), older than `current`, whose backup is still there."""
    seen: dict[str, dict] = {}
    for r in sorted(installer_rows, key=lambda r: r.get("created_at") or 0, reverse=True):
        version = str(r.get("from_version") or "").lstrip("v")
        if not r.get("exists") or not version or version == "?" or parse_version(version) >= parse_version(current):
            continue
        if version in seen:
            continue
        seen[version] = {"version": version, "backup": r["name"], "dir": r["dir"], "created_at": r.get("created_at"),
                         "updated_to": r.get("to_version"), "release": (known_releases or {}).get(version)}
    return sorted(seen.values(), key=lambda c: parse_version(c["version"]), reverse=True)


def keep_names(installer_rows: list[dict]) -> set[str]:
    """The newest KEEP_NEWEST installer backups that are still there: never pruned by age."""
    there = [r for r in installer_rows if r.get("exists")]
    there.sort(key=lambda r: r.get("created_at") or 0, reverse=True)
    return {r["name"] for r in there[:KEEP_NEWEST]}


def download(url: str, dest, user_agent: str, progress=None, timeout: float = 60) -> None:
    """BLOCKING. url -> dest (a .part file renamed when complete)."""
    from pathlib import Path
    dest = Path(dest)
    part = dest.with_name(dest.name + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": user_agent})
    with urllib.request.urlopen(req, timeout=timeout) as resp, open(part, "wb") as fh:
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = resp.read(1024 * 1024)
            if not chunk:
                break
            fh.write(chunk)
            done += len(chunk)
            if progress:
                progress(done, total)
    part.replace(dest)


def sha256_of(path) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def expected_sha(url: str, user_agent: str) -> Optional[str]:
    """The hash in a release's .sha256 file ("<hex>  <name>" or just "<hex>")."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": user_agent})
        with urllib.request.urlopen(req, timeout=30) as resp:
            text = resp.read(4096).decode("utf-8", errors="replace")
    except (urllib.error.URLError, OSError):
        return None
    m = re.search(r"\b([0-9a-fA-F]{64})\b", text)
    return m.group(1).lower() if m else None
