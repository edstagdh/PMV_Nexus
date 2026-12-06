"""
ThePornDB API (https://api.theporndb.net) -- performers only: search,
profile, similar performers, photos. The API key is a credential
(Server Settings -> Credentials -> ThePornDB) sent as a Bearer token.
Requests are spaced out (MIN_GAP seconds) so a library-wide match doesn't
hammer the API. 3.9.0: how long to wait for an answer and how often to try again
when none comes are settings (Server Settings -> Performers: tpdb_timeout,
tpdb_retries); every failure is logged.
"""
from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Optional

import httpx
from loguru import logger

from .i18n import L
from . import images
from .config import get_settings

BASE_URL = "https://api.theporndb.net"
SITE_URL = "https://theporndb.net/performers/"
MIN_GAP = 1.0      # at least this long between two requests, app-wide
MAX_GAP = 5.0      # ...raised step by step (to this at most) after "too many requests"
RETRIES_429 = 3    # a 429 is waited out (Retry-After, capped) and retried this many times
MAX_WAIT_429 = 120.0
_gap = MIN_GAP

_lock = asyncio.Lock()
_last = 0.0


class TPDBError(RuntimeError):
    pass


def configured() -> bool:
    return bool(get_settings().tpdb_api_key)


_clients: dict = {}   # 3.17.4: event loop -> (timeout, httpx.AsyncClient)


def _http() -> httpx.AsyncClient:
    """3.17.4: one kept-open client for ThePornDB's API and its photo server (each host keeps its
    connection between requests); before, every request and every photo opened a new HTTPS
    connection. A new one when "Wait for ThePornDB" changed, or on another event loop."""
    loop = asyncio.get_running_loop()
    timeout = float(get_settings().performers.tpdb_timeout)
    old = _clients.get(loop)
    if old and old[0] == timeout and not old[1].is_closed:
        return old[1]
    if old and not old[1].is_closed:
        loop.create_task(old[1].aclose())
    client = httpx.AsyncClient(timeout=httpx.Timeout(timeout), follow_redirects=True,
                               limits=httpx.Limits(max_connections=4, max_keepalive_connections=2, keepalive_expiry=60))
    _clients[loop] = (timeout, client)
    return client


async def close() -> None:
    """At shutdown: the kept connections."""
    old = _clients.pop(asyncio.get_running_loop(), None)
    if old and not old[1].is_closed:
        await old[1].aclose()


async def _get(path: str, params: Optional[dict] = None) -> dict:
    global _last
    key = get_settings().tpdb_api_key
    if not key:
        raise TPDBError(L('No ThePornDB API key (Server Settings → Credentials → ThePornDB)'))
    global _gap
    headers = {"Authorization": f"Bearer {key}", "Accept": "application/json",
               "User-Agent": "PMV-Nexus"}
    cfg = get_settings().performers
    timeouts = 0
    for attempt in range(RETRIES_429 + cfg.tpdb_retries + 1):
        async with _lock:
            wait = _gap - (time.monotonic() - _last)
            if wait > 0:
                await asyncio.sleep(wait)
            _last = time.monotonic()
        try:
            r = await _http().get(BASE_URL.rstrip("/") + path if path.startswith("/") else f"{BASE_URL.rstrip('/')}/{path}",
                                  params=params, headers=headers)
        except httpx.TimeoutException as exc:
            timeouts += 1
            if timeouts <= cfg.tpdb_retries:
                logger.warning("ThePornDB: no answer to {} within {}s -- trying again ({} of {})",
                               path, cfg.tpdb_timeout, timeouts, cfg.tpdb_retries)
                await asyncio.sleep(5.0 * timeouts)
                continue
            logger.warning("ThePornDB: no answer to {} within {}s, {} tries -- giving up", path, cfg.tpdb_timeout, timeouts)
            raise TPDBError(L("ThePornDB didn't answer within {s} seconds ({n} tries). Raise the time to wait in Server Settings → Performers.",
                              s=cfg.tpdb_timeout, n=timeouts)) from exc
        except httpx.HTTPError as exc:
            logger.warning("ThePornDB: {} failed: {}", path, exc or exc.__class__.__name__)
            raise TPDBError(L("ThePornDB didn't answer: {error}", error=exc or exc.__class__.__name__)) from exc
        if r.status_code != 429 or attempt >= RETRIES_429:
            break
        # Too many requests: slow down for good (until restart) and wait as long as it asks.
        _gap = min(MAX_GAP, _gap * 2)
        try:
            pause = float(r.headers.get("Retry-After", ""))
        except ValueError:
            pause = 0.0
        pause = min(MAX_WAIT_429, max(pause, 10.0 * (attempt + 1)))
        logger.warning("ThePornDB: too many requests -- waiting {:.0f}s, then 1 request per {:.0f}s", pause, _gap)
        async with _lock:  # every other ThePornDB request waits too
            await asyncio.sleep(pause)
            _last = time.monotonic()
    if r.status_code >= 400 and r.status_code != 404:
        logger.warning("ThePornDB: {} answered {}: {}", path, r.status_code, r.text[:200])
    if r.status_code in (401, 403):
        raise TPDBError(L('ThePornDB refused the API key (check it in Server Settings → Credentials)'))
    if r.status_code == 404:
        raise TPDBError(L('Not found on ThePornDB'))
    if r.status_code == 429:
        raise TPDBError(L('ThePornDB says too many requests — try again in a while'))
    if r.status_code >= 400:
        raise TPDBError(L('ThePornDB error {status}: {answer}', status=r.status_code, answer=r.text[:200]))
    return r.json()


def aliases(p: dict) -> list[str]:
    out = []
    for a in p.get("aliases") or []:
        name = a.get("name") if isinstance(a, dict) else a
        if name and isinstance(name, str):
            out.append(name.strip())
    return out


def slim(p: dict) -> dict:
    """The parts of a performer this app uses (search results, candidates)."""
    extras = p.get("extras") or {}
    return {
        "tpdb_id": p.get("id"), "name": p.get("name"), "disambiguation": p.get("disambiguation"),
        "image": p.get("face") or p.get("thumbnail") or p.get("image"), "aliases": aliases(p)[:12],
        "gender": extras.get("gender"), "birthplace": extras.get("birthplace"), "birthday": extras.get("birthday"),
        "url": SITE_URL + (p.get("slug") or p.get("id") or ""),
    }


async def search(name: str, limit: int = 10) -> list[dict]:
    data = await _get("/performers", {"q": name, "per_page": limit})
    return [p for p in (data.get("data") or []) if isinstance(p, dict) and p.get("id")]


async def performer(tpdb_id: str) -> dict:
    data = await _get(f"/performers/{tpdb_id}")
    p = data.get("data")
    if not isinstance(p, dict) or not p.get("id"):
        raise TPDBError(L('ThePornDB returned no profile'))
    return p


async def similar(tpdb_id: str) -> list[dict]:
    try:
        data = await _get(f"/performers/{tpdb_id}/similar")
    except TPDBError:
        return []
    raw = data.get("data")
    items = raw if isinstance(raw, list) else [raw] if isinstance(raw, dict) else []
    return [{"tpdb_id": p.get("id"), "name": p.get("name")} for p in items if isinstance(p, dict) and p.get("id")]


async def fetch_photo(url: str) -> Optional[bytes]:
    """3.17.4: a ThePornDB photo's bytes (over the kept connection), None if it fails -- so the
    caller can look at it before converting and saving it (save_photo)."""
    try:
        r = await _http().get(url, headers={"User-Agent": "PMV-Nexus"})
        r.raise_for_status()
    except httpx.HTTPError as exc:
        logger.warning("ThePornDB: photo {} not downloaded: {}", url, exc or exc.__class__.__name__)
        return None
    return r.content


def save_photo(content: bytes, dest_base: Path) -> Path:
    """BLOCKING. Saves the photo as dest_base.webp (2.15.0, see images.py; a file that can't be
    converted keeps its own format, told by its first bytes)."""
    try:
        content = images.to_webp(content)
        ext = ".webp"
    except ValueError:
        ext = ".png" if content[:8] == b"\x89PNG\r\n\x1a\n" else ".gif" if content[:4] == b"GIF8" \
            else ".webp" if content[8:12] == b"WEBP" else ".jpg"
    dest = dest_base.with_suffix(ext)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    tmp.write_bytes(content)
    tmp.replace(dest)
    for old in dest.parent.glob(dest_base.name + ".*"):
        if old != dest and not old.name.endswith(".part"):
            old.unlink(missing_ok=True)
    return dest


async def download_photo(url: str, dest_base: Path) -> Optional[Path]:
    """Fetches and saves the photo (fetch_photo + save_photo); None if it fails."""
    content = await fetch_photo(url)
    return None if content is None else await asyncio.to_thread(save_photo, content, dest_base)
