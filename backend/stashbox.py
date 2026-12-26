"""FansDB (fansdb.cc), StashDB (stashdb.org) and PMVStash (pmvstash.org): performer search by hand (3.9.0).

Both run stash-box, so they share one GraphQL API; each has its own endpoint address and its own
API key (Server Settings -> Credentials -> FansDB / StashDB; the key goes in the "ApiKey" header, never in
the address or the log). 3.17.0: matched by name like ThePornDB, in the daily job, and the same
actions on a performer's page (library_mixins/site_matching.py).

Requests are spaced out (MIN_GAP seconds per site) and wait at most the ThePornDB time
(Server Settings -> Performers -> Wait for ThePornDB). 3.17.3: one connection per site is kept
open and reused (_client) -- before, every request opened a new HTTPS connection (its handshake
cost as much as a small search). Older stash-box servers lack a few newer
fields (birth_date, cup_size...): the query falls back to the older field names once.

3.17.7: PMVStash, a stash-box for PMVs, is a performer site like the other two and also the place
videos are matched with (scenes: library_mixins/scene_matching.py). Scene queries checked against
stash-box master (2026-12-10): queryScenes(input: {url}) ("like" search), findScenesBySceneFingerprints
(at most 40 videos per request; the server decides how far a PHASH may differ, 0 by default),
findScenes(ids), searchScenes (older servers: searchScene).
"""
from __future__ import annotations

import asyncio
import json
import re
import time
from typing import Optional

import httpx
from loguru import logger

from .config import get_settings
from .i18n import L

BOXES = {
    "fansdb": {"label": "FansDB", "url": "fansdb_url", "key": "fansdb_api_key", "default": "https://fansdb.cc/graphql"},
    "stashdb": {"label": "StashDB", "url": "stashdb_url", "key": "stashdb_api_key", "default": "https://stashdb.org/graphql"},
    "pmvstash": {"label": "PMVStash", "url": "pmvstash_url", "key": "pmvstash_api_key", "default": "https://pmvstash.org/graphql"},
}
SCENE_BOXES = ("pmvstash",)   # 3.17.7: the sites videos are matched with
MIN_GAP = 1.0
_locks: dict[str, asyncio.Lock] = {}
_last: dict[str, float] = {}
_clients: dict[str, tuple] = {}   # box -> (event loop, timeout, httpx.AsyncClient)


def _client(box: str, timeout: float) -> httpx.AsyncClient:
    """3.17.3: the site's open connection (kept alive between requests). A new one when the
    "Wait for" time changed or on another event loop (a client belongs to the loop it was made on)."""
    loop = asyncio.get_running_loop()
    old = _clients.get(box)
    if old and old[0] is loop and old[1] == timeout and not old[2].is_closed:
        return old[2]
    if old and old[0] is loop and not old[2].is_closed:
        loop.create_task(old[2].aclose())
    client = httpx.AsyncClient(timeout=httpx.Timeout(timeout), follow_redirects=False,
                               limits=httpx.Limits(max_connections=2, max_keepalive_connections=1, keepalive_expiry=60))
    _clients[box] = (loop, timeout, client)
    return client


async def close() -> None:
    """At shutdown: the kept connections."""
    for loop, _t, client in list(_clients.values()):
        if loop is asyncio.get_running_loop() and not client.is_closed:
            await client.aclose()
    _clients.clear()

_COMMON = "id name disambiguation aliases gender country ethnicity eye_color hair_color height breast_type " \
          "career_start_year career_end_year deleted images { url width height } "
FIELDS_NEW = _COMMON + "birth_date death_date cup_size band_size waist_size hip_size scene_count " \
                       "tattoos { location description } piercings { location description } urls { url site { name } }"
FIELDS_OLD = _COMMON + "birthdate { date } measurements { cup_size band_size waist hip } " \
                       "tattoos { location description } piercings { location description } urls { url type }"


class StashBoxError(RuntimeError):
    pass


def _creds() -> dict:
    from . import secrets_store
    return secrets_store.values()


def endpoint(box: str) -> str:
    url = (_creds().get(BOXES[box]["url"]) or BOXES[box]["default"]).strip()
    if not re.match(r"^https?://[^\s/]+(/[^\s]*)?$", url, re.I):
        raise StashBoxError(L("The {site} address isn't a web address (Server Settings → Credentials)", site=BOXES[box]["label"]))
    return url


def configured(box: str) -> bool:
    return bool(_creds().get(BOXES[box]["key"]))


def boxes() -> list[dict]:
    """What the performer page offers: every site, and whether it has a key."""
    creds = _creds()
    return [{"box": b, "label": d["label"], "configured": bool(creds.get(d["key"]))} for b, d in BOXES.items()]


def site_url(box: str, sb_id: str, kind: str = "performers") -> str:
    base = re.sub(r"/graphql/?$", "", endpoint(box).rstrip("/"))
    return f"{base}/{kind}/{sb_id}"


async def _query(box: str, query: str, variables: dict, upload: Optional[tuple] = None) -> dict:
    """upload (4.2.0): (variable path, file name, bytes, type) -- sent as a GraphQL multipart request
    (the scene draft's cover)."""
    if box not in BOXES:
        raise StashBoxError(L("Unknown site"))
    label = BOXES[box]["label"]
    key = _creds().get(BOXES[box]["key"])
    if not key:
        raise StashBoxError(L("No {site} API key (Server Settings → Credentials → {site})", site=label))
    url = endpoint(box)
    timeout = float(get_settings().performers.tpdb_timeout)
    lock = _locks.setdefault(box, asyncio.Lock())
    async with lock:
        wait = MIN_GAP - (time.monotonic() - _last.get(box, 0.0))
        if wait > 0:
            await asyncio.sleep(wait)
        _last[box] = time.monotonic()
    try:
        headers = {"ApiKey": key, "Accept": "application/json", "User-Agent": "PMV-Nexus"}
        if upload:
            path, name, data, mime = upload
            r = await _client(box, timeout).post(url, headers=headers, files={"0": (name, data, mime)}, data={
                "operations": json.dumps({"query": query, "variables": variables}), "map": json.dumps({"0": [path]})})
        else:
            r = await _client(box, timeout).post(url, json={"query": query, "variables": variables}, headers=headers)
    except httpx.TimeoutException:
        logger.warning("{}: no answer within {}s", label, timeout)
        raise StashBoxError(L("{site} didn't answer within {s} seconds", site=label, s=int(timeout))) from None
    except httpx.HTTPError as exc:
        logger.warning("{}: request failed: {}", label, type(exc).__name__)
        raise StashBoxError(L("{site} couldn't be reached ({error})", site=label, error=type(exc).__name__)) from None
    if r.status_code in (401, 403) or (r.status_code == 422 and "api" in r.text.lower()):
        logger.warning("{}: the API key was refused ({})", label, r.status_code)
        raise StashBoxError(L("{site} refused the API key (check it in Server Settings → Credentials)", site=label))
    try:
        body = r.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        logger.warning("{}: answered {} without JSON: {}", label, r.status_code, r.text[:200])
        raise StashBoxError(L("{site} error {status}", site=label, status=r.status_code))
    errors = body.get("errors") or []
    if errors:
        message = "; ".join(str(e.get("message", e))[:200] for e in errors if isinstance(e, dict)) or str(errors)[:200]
        if re.search(r"not authori[sz]ed|unauthori[sz]ed|forbidden|api ?key", message, re.I):
            logger.warning("{}: the API key was refused: {}", label, message)
            raise StashBoxError(L("{site} refused the API key (check it in Server Settings → Credentials)", site=label))
        raise StashBoxError(message)
    return body.get("data") or {}


async def _with_fields(box: str, template: str, variables: dict) -> dict:
    """Newer field names first; an older server that doesn't know them gets the older ones."""
    try:
        return await _query(box, template.replace("FIELDS", FIELDS_NEW), variables)
    except StashBoxError as exc:
        if not re.search(r"cannot query field|unknown field|field .* (is not|does not) (defined|exist)", str(exc), re.I):
            raise
        logger.info("{}: older server, using the older field names", BOXES[box]["label"])
        return await _query(box, template.replace("FIELDS", FIELDS_OLD), variables)


async def search(box: str, term: str, limit: int = 10) -> list[dict]:
    data = await _with_fields(box, "query($term: String!, $limit: Int) { searchPerformer(term: $term, limit: $limit) { FIELDS } }",
                              {"term": term.strip()[:100], "limit": max(1, min(limit, 25))})
    return [slim(box, p) for p in data.get("searchPerformer") or [] if isinstance(p, dict) and p.get("id") and not p.get("deleted")]


async def performer(box: str, sb_id: str) -> dict:
    if not re.fullmatch(r"[0-9a-fA-F-]{8,64}", sb_id or ""):
        raise StashBoxError(L("Not found on {site}", site=BOXES.get(box, {}).get("label", "")))
    data = await _with_fields(box, "query($id: ID!) { findPerformer(id: $id) { FIELDS } }", {"id": sb_id})
    p = data.get("findPerformer")
    if not isinstance(p, dict) or not p.get("id"):
        raise StashBoxError(L("Not found on {site}", site=BOXES[box]["label"]))
    return p


BATCH = 25   # 3.17.3: profiles read per request when refreshing (findPerformers)


async def performers(box: str, ids: list[str]) -> dict[str, dict]:
    """3.17.3: many profiles by id, BATCH per request (findPerformers) -- for refreshing linked
    profiles: the same answers as one findPerformer each, in a 25th of the requests (no more work
    for the site). -> {id (lower case): profile}; ids the site doesn't have are left out. A server
    without findPerformers gets one request per id, as before."""
    ids = [i for i in dict.fromkeys(str(x).lower() for x in ids) if re.fullmatch(r"[0-9a-f-]{8,64}", i)]
    out: dict[str, dict] = {}
    for n in range(0, len(ids), BATCH):
        chunk = ids[n:n + BATCH]
        try:
            data = await _with_fields(box, "query($ids: [ID!]!) { findPerformers(ids: $ids) { FIELDS } }", {"ids": chunk})
            found = data.get("findPerformers") or []
        except StashBoxError as exc:
            if not re.search(r"cannot query field|unknown field", str(exc), re.I):
                raise
            logger.info("{}: no findPerformers on this server -- one request per profile", BOXES[box]["label"])
            found = []
            for sb_id in chunk:
                try:
                    found.append(await performer(box, sb_id))
                except StashBoxError as one:
                    if "Not found" not in str(one):
                        raise
        for p in found:
            if isinstance(p, dict) and p.get("id"):
                out[str(p["id"]).lower()] = p
    return out


# ------------------------------------------------------------------ turning an answer into the app's shape
_GENDER = {"FEMALE": "female", "MALE": "male", "TRANSGENDER_FEMALE": "trans", "TRANSGENDER_MALE": "trans"}


def _word(v) -> Optional[str]:
    """MIDDLE_EASTERN -> Middle eastern."""
    return str(v).replace("_", " ").capitalize() if v else None


def _mods(items) -> Optional[str]:
    out = []
    for m in items or []:
        if isinstance(m, dict) and m.get("location"):
            out.append(m["location"] + (f" ({m['description']})" if m.get("description") else ""))
    return "; ".join(out)[:100] or None


def gender(p: dict) -> Optional[str]:
    return _GENDER.get(str(p.get("gender") or ""))


def images(p: dict) -> list[str]:
    imgs = [i for i in p.get("images") or [] if isinstance(i, dict) and str(i.get("url", "")).startswith("https://")]
    return [i["url"] for i in imgs]


def links(p: dict) -> list[dict]:
    out = []
    for u in p.get("urls") or []:
        if not isinstance(u, dict) or not re.match(r"^https?://", str(u.get("url") or ""), re.I):
            continue
        label = ((u.get("site") or {}).get("name") if isinstance(u.get("site"), dict) else None) or u.get("type") or ""
        out.append({"label": str(label)[:40], "url": str(u["url"])[:500]})
    return out


def details(p: dict) -> dict:
    """The profile in the shape of the details typed in by hand (performers.clean_local_details)."""
    m = p.get("measurements") if isinstance(p.get("measurements"), dict) else {}
    cup = p.get("cup_size") or m.get("cup_size")
    band, waist, hip = p.get("band_size") or m.get("band_size"), p.get("waist_size") or m.get("waist"), p.get("hip_size") or m.get("hip")
    measurements = "-".join(str(x) for x in (f"{band or ''}{cup or ''}", waist, hip) if x) if (band or waist or hip) else None
    birthday = p.get("birth_date") or ((p.get("birthdate") or {}).get("date") if isinstance(p.get("birthdate"), dict) else None)
    out = {
        "disambiguation": p.get("disambiguation"), "aliases": [a for a in p.get("aliases") or [] if isinstance(a, str)],
        "birthday": birthday if birthday and re.fullmatch(r"\d{4}-\d{2}-\d{2}", birthday) else None,
        "deathday": p.get("death_date") if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(p.get("death_date") or "")) else None,
        "nationality": p.get("country"), "ethnicity": _word(p.get("ethnicity")), "hair_colour": _word(p.get("hair_color")),
        "eye_colour": _word(p.get("eye_color")),
        "height": p.get("height") if isinstance(p.get("height"), int) and 100 <= p["height"] <= 230 else None,
        "measurements": measurements, "cupsize": cup,
        "fake_boobs": {"FAKE": True, "NATURAL": False}.get(str(p.get("breast_type") or "")),
        "tattoos": _mods(p.get("tattoos")), "piercings": _mods(p.get("piercings")),
        "career_start_year": p.get("career_start_year") if isinstance(p.get("career_start_year"), int) and 1950 <= p["career_start_year"] <= 2100 else None,
        "career_end_year": p.get("career_end_year") if isinstance(p.get("career_end_year"), int) and 1950 <= p["career_end_year"] <= 2100 else None,
        "links": links(p),
    }
    return {k: v for k, v in out.items() if v not in (None, "", [])}


def slim(box: str, p: dict) -> dict:
    """A search result."""
    d = details(p)
    imgs = images(p)
    return {"box": box, "id": p["id"], "name": p.get("name"), "disambiguation": p.get("disambiguation"),
            "aliases": d.get("aliases", [])[:12], "gender": gender(p), "birthday": d.get("birthday"),
            "country": p.get("country"), "scenes": p.get("scene_count"), "image": imgs[0] if imgs else None,
            "url": site_url(box, p["id"])}


# ------------------------------------------------------------------ scenes (3.17.7, PMVStash)
_SCENE_COMMON = "id title details duration code deleted studio { id name } tags { name } " \
                "performers { as performer { id name disambiguation gender deleted } } images { url width height } " \
                "fingerprints { hash algorithm duration } "
SCENE_NEW = _SCENE_COMMON + "release_date urls { url site { name } }"
SCENE_OLD = _SCENE_COMMON + "date urls { url type }"
FP_BATCH = 40      # findScenesBySceneFingerprints takes at most 40 videos
SCENE_BATCH = 25   # findScenes ids per request
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
_OLD_FIELD = re.compile(r"cannot query field|unknown field|field .* (is not|does not) (defined|exist)", re.I)


async def _scene_query(box: str, template: str, variables: dict) -> dict:
    try:
        return await _query(box, template.replace("SCENE", SCENE_NEW), variables)
    except StashBoxError as exc:
        if not _OLD_FIELD.search(str(exc)):
            raise
        logger.info("{}: older server, using the older scene fields", BOXES[box]["label"])
        return await _query(box, template.replace("SCENE", SCENE_OLD), variables)


def scene_id_of(text: str) -> Optional[str]:
    """A scene id from an id or a scene page address (…/scenes/<uuid>)."""
    m = _UUID.search(text or "")
    return m.group(0).lower() if m else None


def _live(scenes) -> list[dict]:
    return [s for s in scenes or [] if isinstance(s, dict) and s.get("id") and not s.get("deleted")]


async def scenes_by_url(box: str, term: str) -> list[dict]:
    """Scenes whose addresses contain `term` (a PMVHaven video id: any form of its page address)."""
    data = await _scene_query(box, "query($input: SceneQueryInput!) { queryScenes(input: $input) { count scenes { SCENE } } }",
                              {"input": {"url": term, "page": 1, "per_page": 10}})
    return _live((data.get("queryScenes") or {}).get("scenes"))


async def scenes_by_fingerprints(box: str, videos: list[list[str]]) -> list[list[dict]]:
    """videos = per video its PHASH values -> per video the scenes found (same order)."""
    out: list[list[dict]] = []
    for n in range(0, len(videos), FP_BATCH):
        chunk = videos[n:n + FP_BATCH]
        query = [[{"hash": h, "algorithm": "PHASH"} for h in hashes] for hashes in chunk]
        data = await _scene_query(box, "query($fp: [[FingerprintQueryInput!]!]!) { findScenesBySceneFingerprints(fingerprints: $fp) { SCENE } }",
                                  {"fp": query})
        found = data.get("findScenesBySceneFingerprints") or []
        for i in range(len(chunk)):
            out.append(_live(found[i] if i < len(found) else []))
    return out


async def scenes(box: str, ids: list[str]) -> dict[str, dict]:
    """Scenes by id -> {id (lower case): scene}; ids the site doesn't have (or deleted) are left out."""
    ids = [i for i in dict.fromkeys(str(x).lower() for x in ids) if _UUID.fullmatch(i)]
    out: dict[str, dict] = {}
    for n in range(0, len(ids), SCENE_BATCH):
        data = await _scene_query(box, "query($ids: [ID!]!) { findScenes(ids: $ids) { SCENE } }", {"ids": ids[n:n + SCENE_BATCH]})
        for s in _live(data.get("findScenes")):
            out[str(s["id"]).lower()] = s
    return out


async def scene(box: str, scene_id: str) -> dict:
    sid = scene_id_of(scene_id)
    if not sid:
        raise StashBoxError(L("Not found on {site}", site=BOXES.get(box, {}).get("label", "")))
    data = await _scene_query(box, "query($id: ID!) { findScene(id: $id) { SCENE } }", {"id": sid})
    s = data.get("findScene")
    if not isinstance(s, dict) or not s.get("id") or s.get("deleted"):
        raise StashBoxError(L("Not found on {site}", site=BOXES[box]["label"]))
    return s


async def search_scenes(box: str, term: str, limit: int = 15) -> list[dict]:
    term, limit = term.strip()[:100], max(1, min(limit, 25))
    try:
        data = await _scene_query(box, "query($term: String!, $n: Int) { searchScenes(term: $term, per_page: $n) { scenes { SCENE } } }",
                                  {"term": term, "n": limit})
        return _live((data.get("searchScenes") or {}).get("scenes"))
    except StashBoxError as exc:
        if not _OLD_FIELD.search(str(exc)):
            raise
    data = await _scene_query(box, "query($term: String!, $n: Int) { searchScene(term: $term, limit: $n) { SCENE } }",
                              {"term": term, "n": limit})
    return _live(data.get("searchScene"))


def scene_phashes(s: dict) -> list[str]:
    return [str(f["hash"]).lower() for f in s.get("fingerprints") or []
            if isinstance(f, dict) and f.get("algorithm") == "PHASH" and re.fullmatch(r"[0-9a-fA-F]{1,16}", str(f.get("hash") or ""))]


def scene_duration(s: dict) -> Optional[int]:
    if isinstance(s.get("duration"), int) and s["duration"] > 0:
        return s["duration"]
    ds = sorted(f["duration"] for f in s.get("fingerprints") or [] if isinstance(f, dict) and isinstance(f.get("duration"), int) and f["duration"] > 0)
    return ds[len(ds) // 2] if ds else None


def scene_urls(s: dict) -> list[str]:
    return [str(u["url"]) for u in s.get("urls") or [] if isinstance(u, dict) and re.match(r"^https?://", str(u.get("url") or ""), re.I)]


def scene_slim(box: str, s: dict) -> dict:
    """What is kept and shown of a scene."""
    date = s.get("release_date") or s.get("date")
    imgs = images(s)
    try:
        url = site_url(box, s["id"], "scenes")
    except StashBoxError:
        url = None
    return {"box": box, "id": str(s["id"]).lower(), "title": (s.get("title") or "").strip()[:300],
            "details": (s.get("details") or "").strip()[:5000],
            "date": date if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(date or "")) else None,
            "duration": scene_duration(s), "studio": ((s.get("studio") or {}).get("name") or None) if isinstance(s.get("studio"), dict) else None,
            "tags": [t["name"].strip()[:120] for t in s.get("tags") or [] if isinstance(t, dict) and str(t.get("name") or "").strip()][:200],
            "performers": [{"id": str(a["performer"]["id"]).lower(), "name": str(a["performer"].get("name") or "").strip()[:120],
                            "as": (a.get("as") or None), "gender": gender(a["performer"])}
                           for a in s.get("performers") or []
                           if isinstance(a, dict) and isinstance(a.get("performer"), dict) and a["performer"].get("id")
                           and a["performer"].get("name") and not a["performer"].get("deleted")][:100],
            "phashes": scene_phashes(s)[:20], "urls": scene_urls(s)[:20], "image": imgs[0] if imgs else None, "url": url}


# ------------------------------------------------------------------ contributing (4.2.0, PMVStash)
# By hand only (library_mixins/scene_contrib.py): a scene draft, which the user finishes and submits
# on the site (it opens at <site>/drafts/<id>), and a matched video's fingerprints.
async def submit_scene_draft(box: str, draft: dict, image: Optional[tuple] = None) -> str:
    """The draft's id. draft: SceneDraftInput (title, details, url, date, studio {name, id?},
    performers [{name, id?}], tags [{name, id?}], fingerprints [{hash, algorithm, duration}]);
    image: (file name, bytes, type) of the cover."""
    query = "mutation($input: SceneDraftInput!) { submitSceneDraft(input: $input) { id } }"

    async def send(d: dict) -> dict:
        variables = {"input": {**d, "image": None} if image else d}
        return await _query(box, query, variables, upload=("variables.input.image", *image) if image else None)
    try:
        data = await send(draft)
    except StashBoxError as exc:
        # newer stash-box servers take a list of addresses ("urls") instead of one ("url")
        if "url" not in draft or not re.search(r"\burls?\b", str(exc), re.I):
            raise
        logger.info("{}: the draft's address sent as a list (urls)", BOXES[box]["label"])
        data = await send({**{k: v for k, v in draft.items() if k != "url"}, "urls": [draft["url"]]})
    draft_id = (data.get("submitSceneDraft") or {}).get("id")
    if not draft_id:
        raise StashBoxError(L("{site} didn't take the draft", site=BOXES[box]["label"]))
    return str(draft_id)


async def submit_fingerprint(box: str, scene_id: str, hash_: str, algorithm: str, duration: int) -> bool:
    data = await _query(box, "mutation($input: FingerprintSubmission!) { submitFingerprint(input: $input) }",
                        {"input": {"scene_id": scene_id, "fingerprint": {"hash": hash_, "algorithm": algorithm, "duration": int(duration)}}})
    return bool(data.get("submitFingerprint"))


# ------------------------------------------------------------------ edit suggestions (4.3.0, PMVStash)
# By hand only (library_mixins/scene_contrib.py). In a MODIFY edit (stash-box
# internal/service/edit/scene.go) a list that is sent is the scene's complete new list -- it's
# compared with what the scene has -- a list left out stays as it is, and a list sent as null is
# emptied; single values the same. So an edit sends the scene's own entries plus the additions,
# and leaves out what it doesn't change.
_SCENE_FOR_EDIT = ("id title details duration deleted release_date studio { id name } tags { id name } "
                   "performers { as performer { id name deleted } } urls { url site { id name } }")


async def scene_for_edit(box: str, scene_id: str) -> dict:
    """A scene with the ids an edit needs (tags, performers, the sites of its addresses)."""
    sid = scene_id_of(scene_id)
    if not sid:
        raise StashBoxError(L("Not found on {site}", site=BOXES.get(box, {}).get("label", "")))
    data = await _query(box, "query($id: ID!) { findScene(id: $id) { " + _SCENE_FOR_EDIT + " } }", {"id": sid})
    s = data.get("findScene")
    if not isinstance(s, dict) or not s.get("id") or s.get("deleted"):
        raise StashBoxError(L("Not found on {site}", site=BOXES[box]["label"]))
    return s


async def tags_by_name(box: str, names: list[str]) -> dict[str, Optional[dict]]:
    """name -> {"id", "name"} of the tag with exactly that name or alias (any case), or None.
    One request per 50 names (GraphQL aliases)."""
    out: dict[str, Optional[dict]] = {}
    names = [n for n in dict.fromkeys(" ".join(str(x).split())[:120] for x in names) if n]
    for k in range(0, len(names), 50):
        chunk = names[k:k + 50]
        fields = " ".join(f"t{i}: findTagOrAlias(name: $n{i}) {{ id name deleted }}" for i in range(len(chunk)))
        query = "query(" + ", ".join(f"$n{i}: String!" for i in range(len(chunk))) + ") { " + fields + " }"
        data = await _query(box, query, {f"n{i}": n for i, n in enumerate(chunk)})
        for i, n in enumerate(chunk):
            t = data.get(f"t{i}")
            out[n] = {"id": str(t["id"]), "name": t.get("name") or n} if isinstance(t, dict) and t.get("id") and not t.get("deleted") else None
    return out


_sites_cache: dict[str, tuple[float, list[dict]]] = {}


async def scene_sites(box: str) -> list[dict]:
    """The sites a scene's addresses can belong to: [{"id", "name", "regex"}] (kept an hour)."""
    hit = _sites_cache.get(box)
    if hit and time.monotonic() - hit[0] < 3600:
        return hit[1]
    data = await _query(box, "query { querySites { sites { id name url regex valid_types } } }", {})
    sites = [{"id": str(x["id"]), "name": x.get("name") or "", "regex": x.get("regex") or "", "url": x.get("url") or ""}
             for x in (data.get("querySites") or {}).get("sites") or []
             if isinstance(x, dict) and x.get("id") and "SCENE" in (x.get("valid_types") or [])]
    _sites_cache[box] = (time.monotonic(), sites)
    return sites


def site_for_url(sites: list[dict], url: str) -> Optional[dict]:
    """The site whose pattern matches the address (its own regex, else its address as a prefix)."""
    for x in sites:
        try:
            if x["regex"] and re.search(x["regex"], url):
                return x
        except re.error:
            continue
    low = url.lower()
    for x in sites:
        base = x.get("url", "").lower().rstrip("/")
        if base and (low == base or low.startswith(base + "/")):
            return x
    return None


async def submit_scene_edit(box: str, scene_id: str, details: dict, comment: str) -> str:
    """The edit's id (opens at <site>/edits/<id>); other users vote on it."""
    data = await _query(box, "mutation($input: SceneEditInput!) { sceneEdit(input: $input) { id } }",
                        {"input": {"edit": {"id": scene_id, "operation": "MODIFY", "comment": comment},
                                   "details": details}})
    edit_id = (data.get("sceneEdit") or {}).get("id")
    if not edit_id:
        raise StashBoxError(L("{site} didn't take the edit", site=BOXES[box]["label"]))
    return str(edit_id)


async def studio_by_name(box: str, name: str) -> Optional[dict]:
    """A studio with exactly this name (None: none, or the site doesn't say)."""
    try:
        data = await _query(box, "query($name: String!) { findStudio(name: $name) { id name deleted } }", {"name": name.strip()[:200]})
    except StashBoxError:
        return None
    s = data.get("findStudio")
    if isinstance(s, dict) and s.get("id") and not s.get("deleted"):
        return {"id": str(s["id"]), "name": s.get("name") or name, "url": site_url(box, str(s["id"]), "studios")}
    return None
