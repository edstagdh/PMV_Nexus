"""Babepedia (3.15.0): the photos of a performer linked to their Babepedia page.

Babepedia has no API. For a performer linked to a page (https://www.babepedia.com/babe/<Name>: a
link ThePornDB / FansDB / StashDB lists, or one you typed in on the performer page), the app
reads that public page and the galleries it lists -- nothing else, never a search -- without
signing in:
  - the profile photos: the links in #profbox2 (a.img);
  - the photos users uploaded: the links in .useruploads2 (a.img);
  - the galleries: /gallery/<Name>/<number> links; a gallery counts only when the only model it
    features is this performer (another face would get into their faces), at most MAX_GALLERIES,
    its photos from #gallery (a.img); each one's thumbnail size tells portrait from landscape.
Every link must be a picture on www.babepedia.com (/pics/, /user-uploads/, /galleries/).

How it asks: an honest user agent, robots.txt obeyed, one request at a time with PAUSE seconds
between them, no redirects off the site, no cookies kept, no proxy-hopping, no browser
imitation. When Cloudflare asks for a browser check (a challenge page), it stops there: the
performer is tried again later (library_mixins/babepedia_links.py) and the page says so. It
never tries to get past such a check.

The pictures themselves are fetched later with backend/safe_fetch.py like any photo by link.
"""
from __future__ import annotations

import asyncio
import re
import time
from html.parser import HTMLParser
from typing import Optional
from urllib.parse import quote, unquote, urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx
from loguru import logger

from .i18n import L

HOST = "www.babepedia.com"
BASE = f"https://{HOST}"
PAUSE = 3.0              # seconds between two requests to Babepedia
TIMEOUT = 20.0
MAX_BYTES = 3 * 1024 * 1024
MAX_GALLERIES = 6
MAX_PER_GALLERY = 40
MAX_REDIRECTS = 2
ROBOTS_DAYS = 1
PAGE = re.compile(r"^(?:https?://)?(?:(?:www|m)\.)?babepedia\.com/babe/([^/?#]{1,120}?)/?(?:[?#].*)?$", re.I)
PICTURE_PATH = re.compile(r"^/(?:pics|user-uploads|galleries)/[^?#]+\.(?:jpe?g|png|webp)$", re.I)
GALLERY_PATH = re.compile(r"^/gallery/([^/?#]{1,120})/(\d{1,12})/?$")
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


class BabepediaError(Exception):
    """Shown on the performer page."""


class Challenged(BabepediaError):
    """Cloudflare asked for a browser check: not answered, tried again later."""


SLUG_SAFE = "_-.()'!,"


def user_agent() -> str:
    from .app_info import APP_VERSION, REPO_URL
    return f"PMV-Nexus/{APP_VERSION} (personal media library; performers linked by its user; +{REPO_URL})"


def slug_of(url: str) -> Optional[str]:
    """The <Name> of a performer page address (decoded, spaces as _), or None."""
    m = PAGE.match((url or "").strip())
    if not m:
        return None
    slug = re.sub(r"\s+", "_", unquote(m.group(1)).strip())   # 3.15.1: also "Name Surname" with plain spaces
    return slug if re.fullmatch(r"[^/\\<>\"\x00-\x1f]{1,120}", slug) else None


def page_url(slug: str) -> str:
    return f"{BASE}/babe/{quote(slug, safe=SLUG_SAFE)}"


def picture_url(href: str) -> Optional[str]:
    """A link on a page -> the picture's full address, only a picture on www.babepedia.com."""
    if not isinstance(href, str) or not href.strip():
        return None
    full = urljoin(BASE + "/", href.strip())
    parts = urlsplit(full)
    if parts.scheme not in ("http", "https") or (parts.hostname or "").lower() not in (HOST, "babepedia.com"):
        return None
    path = unquote(parts.path)
    if ".." in path or not PICTURE_PATH.match(path):
        return None
    return BASE + quote(path, safe="/-_.()'!,~")


class _Parser(HTMLParser):
    """Collects the a.img links by the section they're in, gallery links and the featured models."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, set]] = []     # (tag, sections it opens)
        self.found: dict[str, list] = {"profile": [], "uploads": [], "gallery": [], "galleries": [], "featuring": []}
        self.name: Optional[str] = None
        self._in_name = False
        self._img_of: Optional[dict] = None

    def _sections(self) -> set:
        out: set = set()
        for _t, s in self.stack:
            out |= s
        return out

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        classes = set(a.get("class", "").split())
        opens = set()
        if a.get("id") == "profbox2":
            opens.add("profile")
        if "useruploads2" in classes:
            opens.add("uploads")
        if a.get("id") == "gallery":
            opens.add("gallery")
        if tag == "h2" and "featuring" in classes:
            opens.add("featuring")
        if tag == "h1" and a.get("id") == "babename":
            self._in_name = True
        here = self._sections() | opens
        if tag == "a":
            href = a.get("href", "")
            if "featuring" in here:
                m = re.match(r"^/babe/([^/?#]+)/?$", href)
                if m:
                    self.found["featuring"].append(unquote(m.group(1)))
            g = GALLERY_PATH.match(href)
            if g:
                self.found["galleries"].append(href)
            if "img" in classes:
                for sec in ("profile", "uploads", "gallery"):
                    if sec in here:
                        entry = {"href": href, "w": None, "h": None}
                        self.found[sec].append(entry)
                        self._img_of = entry
                        break
        elif tag == "img" and self._img_of is not None:
            try:
                self._img_of["w"], self._img_of["h"] = int(a.get("width") or 0) or None, int(a.get("height") or 0) or None
            except ValueError:
                pass
            self._img_of = None
        if tag not in VOID:
            self.stack.append((tag, opens))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID and self.stack and self.stack[-1][0] == tag:
            self.stack.pop()

    def handle_endtag(self, tag):
        if tag == "h1":
            self._in_name = False
        if tag == "a":
            self._img_of = None
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if self._in_name and data.strip():
            self.name = (self.name or "") + data.strip()


def _parse(html: str) -> _Parser:
    p = _Parser()
    try:
        p.feed(html)
        p.close()
    except Exception as exc:  # noqa: BLE001 -- broken markup: what was read so far
        logger.debug("Babepedia page partly read: {}", exc)
    return p


def _uniq(urls) -> list[str]:
    return list(dict.fromkeys(u for u in urls if u))


def parse_profile(html: str, slug: str) -> dict:
    """-> {"name", "profile": [urls], "uploads": [urls], "galleries": [gallery page urls of this performer]}."""
    p = _parse(html)
    galleries = []
    for href in p.found["galleries"]:
        m = GALLERY_PATH.match(href)
        if m and unquote(m.group(1)).lower() == slug.lower():
            galleries.append(f"{BASE}/gallery/{quote(unquote(m.group(1)), safe=SLUG_SAFE)}/{m.group(2)}")
    return {"name": p.name, "profile": _uniq(picture_url(e["href"]) for e in p.found["profile"]),
            "uploads": _uniq(picture_url(e["href"]) for e in p.found["uploads"]),
            "galleries": _uniq(galleries)[:MAX_GALLERIES]}


def parse_gallery(html: str) -> dict:
    """-> {"featuring": [model names], "images": [{"url", "portrait": True | False | None}]}."""
    p = _parse(html)
    images, seen = [], set()
    for e in p.found["gallery"]:
        u = picture_url(e["href"])
        if u and u not in seen and "/galleries/" in u:
            seen.add(u)
            w, h = e["w"], e["h"]
            images.append({"url": u, "portrait": (h >= w * 1.1) if w and h else None})
    return {"featuring": _uniq(p.found["featuring"]), "images": images[:MAX_PER_GALLERY]}


def is_challenge(status: int, headers, body: str) -> bool:
    """Cloudflare's browser check (a "Just a moment..." page, or its header)."""
    if (headers.get("cf-mitigated") or "").lower() == "challenge":
        return True
    if status in (403, 429, 503):
        low = body[:20000].lower()
        return any(s in low for s in ("challenge-platform", "cf-chl", "just a moment", "cf_chl_opt", "attention required"))
    return False


# ---------------------------------------------------------------- asking politely
_lock = asyncio.Lock()
_last = 0.0
_robots: dict = {"at": 0.0, "parser": None, "challenged": False}


async def _get(client: httpx.AsyncClient, url: str) -> tuple[int, dict, str]:
    """One GET, PAUSE after the previous one, redirects only within the site."""
    global _last
    for _hop in range(MAX_REDIRECTS + 1):
        wait = PAUSE - (time.monotonic() - _last)
        if wait > 0:
            await asyncio.sleep(wait)
        try:
            async with client.stream("GET", url) as r:
                _last = time.monotonic()
                if r.status_code in (301, 302, 303, 307, 308):
                    nxt = urljoin(url, r.headers.get("location") or "")
                    if (urlsplit(nxt).hostname or "").lower() not in (HOST, "babepedia.com") or urlsplit(nxt).scheme != "https":
                        raise BabepediaError(L("Babepedia sent the page somewhere else"))
                    url = nxt
                    continue
                body = bytearray()
                async for chunk in r.aiter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        raise BabepediaError(L("Babepedia's page was too big"))
                return r.status_code, dict(r.headers), body.decode(r.encoding or "utf-8", errors="replace")
        except httpx.HTTPError as exc:
            _last = time.monotonic()
            raise BabepediaError(L("Babepedia didn't answer ({problem})", problem=exc.__class__.__name__)) from None
    raise BabepediaError(L("Babepedia sent the page somewhere else"))


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=httpx.Timeout(TIMEOUT), follow_redirects=False, trust_env=True,
                             headers={"User-Agent": user_agent(), "Accept": "text/html,application/xhtml+xml",
                                      "Accept-Language": "en"})


async def _allowed(client: httpx.AsyncClient, url: str) -> bool:
    """robots.txt (read once a day). Not there: allowed. A browser check on it: not allowed now."""
    if _robots["parser"] is None or _robots["challenged"] or time.time() - _robots["at"] > ROBOTS_DAYS * 86400:
        rp = RobotFileParser()
        status, headers, body = await _get(client, BASE + "/robots.txt")
        _robots["challenged"] = is_challenge(status, headers, body)
        if status == 200 and not _robots["challenged"]:
            rp.parse(body.splitlines())
        else:
            rp.parse([] if status in (404, 410) else ["User-agent: *", "Disallow: /"])
        _robots.update(at=time.time(), parser=rp)
    if _robots["challenged"]:
        raise Challenged(L("Babepedia didn't answer (it asked for a browser check)"))
    return _robots["parser"].can_fetch(user_agent(), url)


async def _page(client: httpx.AsyncClient, url: str) -> str:
    if not await _allowed(client, url):
        raise BabepediaError(L("Babepedia's robots.txt asks apps not to read that page"))
    status, headers, body = await _get(client, url)
    if is_challenge(status, headers, body):
        raise Challenged(L("Babepedia didn't answer (it asked for a browser check)"))
    if status == 404:
        raise BabepediaError(L("Babepedia has no such page"))
    if status != 200:
        raise BabepediaError(L("Babepedia answered {status}", status=status))
    return body


async def read_performer(url: str) -> dict:
    """The performer page and its galleries. -> {"slug", "url", "name", "profile", "uploads",
    "galleries": [{"url", "images": [{"url", "portrait"}]}], "read_at"}. Raises BabepediaError /
    Challenged (then nothing of this read is used)."""
    slug = slug_of(url)
    if not slug:
        raise BabepediaError(L("Not a Babepedia performer page (https://www.babepedia.com/babe/…)"))
    page = page_url(slug)
    async with _lock, _client() as client:
        info = parse_profile(await _page(client, page), slug)
        galleries = []
        for g in info["galleries"]:
            try:
                got = parse_gallery(await _page(client, g))
            except Challenged:
                raise
            except BabepediaError as exc:
                logger.info("Babepedia gallery {} not read: {}", g, exc)
                continue
            if [f.lower() for f in got["featuring"]] == [slug.lower()]:   # only this performer in it
                galleries.append({"url": g, "images": got["images"]})
    return {"slug": slug, "url": page, "name": info["name"], "profile": info["profile"], "uploads": info["uploads"],
            "galleries": galleries, "read_at": time.time()}
