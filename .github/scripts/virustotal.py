"""Sends the release's files (Setup.exe, the Android APK) to VirusTotal and writes the results
for the release notes (the Release workflow, before publishing). 4.3.0.

For each file: if VirusTotal already knows it (by SHA-256) its last results are used; otherwise
the file is uploaded (files over 32 MB through the large-file upload address) and the analysis
is waited for, up to --wait seconds for all files together. The notes get one line per file:
how many engines flagged it and a link to its VirusTotal page (the page fills in later when the
analysis takes longer than the wait).

Needs the repository secret VIRUSTOTAL_API_KEY (a free VirusTotal account's API key: 4 requests
a minute, which this keeps to). Not set = skipped (exit 0). A VirusTotal problem is printed and
never fails the release: this always exits 0.

Uploaded files are shared with VirusTotal's partners, so the workflow only sends tagged releases
(or a test build when asked).

Standard library only.
  python .github/scripts/virustotal.py --out vt.md [--wait 600] FILE [FILE ...]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid

API = os.environ.get("VIRUSTOTAL_API_URL", "https://www.virustotal.com/api/v3").rstrip("/")
GUI = "https://www.virustotal.com/gui/file/"
DIRECT_MAX = 32 * 1024 * 1024        # bigger files need an upload address of their own
UPLOAD_MAX = 650 * 1024 * 1024       # VirusTotal's limit
GAP = float(os.environ.get("VIRUSTOTAL_GAP", "15.5"))   # seconds between requests: 4 a minute


class Client:
    def __init__(self, key: str) -> None:
        self.key = key
        self.last = 0.0

    def _pace(self) -> None:
        wait = self.last + GAP - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self.last = time.monotonic()

    def request(self, method: str, url: str, body: bytes | None = None, ctype: str | None = None,
                timeout: float = 60) -> tuple[int, dict]:
        """(status, JSON). 429 (the minute's requests used up) is waited out up to twice."""
        for attempt in range(3):
            self._pace()
            req = urllib.request.Request(url if url.startswith("http") else API + url, data=body, method=method)
            req.add_header("x-apikey", self.key)
            req.add_header("accept", "application/json")
            if ctype:
                req.add_header("content-type", ctype)
            try:
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    return r.status, json.loads(r.read() or b"{}")
            except urllib.error.HTTPError as e:
                text = e.read()
                if e.code == 429 and attempt < 2:
                    print("VirusTotal: too many requests; waiting a minute")
                    time.sleep(60)
                    continue
                try:
                    return e.code, json.loads(text or b"{}")
                except ValueError:
                    return e.code, {}
        return 429, {}


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def multipart(path: str) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    with open(path, "rb") as f:
        data = f.read()
    name = os.path.basename(path).replace('"', "")
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{name}\"\r\n"
            f"Content-Type: application/octet-stream\r\n\r\n").encode() + data + f"\r\n--{boundary}--\r\n".encode()
    return body, f"multipart/form-data; boundary={boundary}"


def flagged(stats: dict) -> tuple[int, int]:
    """(engines that flagged it, engines that gave a verdict)."""
    bad = int(stats.get("malicious", 0)) + int(stats.get("suspicious", 0))
    total = bad + int(stats.get("undetected", 0)) + int(stats.get("harmless", 0))
    return bad, total


def line(name: str, digest: str, stats: dict | None, note: str = "") -> str:
    link = GUI + digest
    if stats is None:
        return f"- `{name}`: {note or 'not checked'} — [VirusTotal]({link})"
    bad, total = flagged(stats)
    verdict = "no engine flagged it" if bad == 0 else f"**{bad} of {total} engines flagged it**"
    return f"- `{name}`: {verdict} ({bad}/{total}) — [VirusTotal]({link})"


def check(files: list[str], key: str, wait: float) -> list[str]:
    vt = Client(key)
    results: dict[str, str] = {}
    pending: dict[str, tuple[str, str]] = {}      # path -> (sha256, analysis id)
    digests: dict[str, str] = {}
    for path in files:
        name = os.path.basename(path)
        digest = digests[path] = sha256(path)
        size = os.path.getsize(path)
        status, data = vt.request("GET", f"/files/{digest}")
        stats = (data.get("data") or {}).get("attributes", {}).get("last_analysis_stats") if status == 200 else None
        if stats and flagged(stats)[1] > 0:
            print(f"VirusTotal already knows {name}: {flagged(stats)}")
            results[path] = line(name, digest, stats)
            continue
        if status not in (200, 404):
            print(f"VirusTotal: looking up {name} failed ({status}: {data.get('error')})")
        if size > UPLOAD_MAX:
            results[path] = line(name, digest, None, f"too big for VirusTotal ({size // (1024 * 1024)} MB)")
            continue
        url = "/files"
        if size > DIRECT_MAX:
            status, data = vt.request("GET", "/files/upload_url")
            url = data.get("data") if status == 200 else None
            if not url:
                print(f"VirusTotal: no upload address for {name} ({status}: {data.get('error')})")
                results[path] = line(name, digest, None, "couldn't be sent")
                continue
        body, ctype = multipart(path)
        print(f"VirusTotal: sending {name} ({size // 1024} KB)")
        status, data = vt.request("POST", url, body, ctype, timeout=900)
        analysis = (data.get("data") or {}).get("id") if status == 200 else None
        if not analysis:
            print(f"VirusTotal: sending {name} failed ({status}: {data.get('error')})")
            results[path] = line(name, digest, None, "couldn't be sent")
            continue
        pending[path] = (digest, analysis)

    deadline = time.monotonic() + wait
    while pending and time.monotonic() < deadline:
        for path, (digest, analysis) in list(pending.items()):
            status, data = vt.request("GET", f"/analyses/{analysis}")
            attrs = (data.get("data") or {}).get("attributes", {}) if status == 200 else {}
            if attrs.get("status") == "completed":
                print(f"VirusTotal finished {os.path.basename(path)}: {flagged(attrs.get('stats') or {})}")
                results[path] = line(os.path.basename(path), digest, attrs.get("stats") or {})
                del pending[path]
            if time.monotonic() >= deadline:
                break
    for path, (digest, _analysis) in pending.items():
        results[path] = line(os.path.basename(path), digest, None, "still being scanned")
    return [results[p] for p in files if p in results]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True, help="Markdown for the release notes")
    ap.add_argument("--wait", type=float, default=600, help="seconds to wait for the analyses, in all")
    ap.add_argument("files", nargs="+")
    args = ap.parse_args()
    key = os.environ.get("VIRUSTOTAL_API_KEY", "").strip()
    if not key:
        print("VirusTotal isn't set up (VIRUSTOTAL_API_KEY); skipped.")
        return 0
    files = [f for f in args.files if os.path.isfile(f)]
    if not files:
        print("VirusTotal: no files to send; skipped.")
        return 0
    try:
        lines = check(files, key, args.wait)
    except Exception as e:  # never fails the release
        print(f"VirusTotal: {type(e).__name__}: {e}")
        return 0
    if lines:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write("**VirusTotal:**\n" + "\n".join(lines) + "\n")
        print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
