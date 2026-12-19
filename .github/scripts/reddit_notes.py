"""Writes a release post ready to paste into Reddit (4.0.0). Nothing is posted: Reddit is done by hand.

The output (Markdown, Reddit's flavour) has a suggested title on its first line, then the post:
a short intro, the release notes (the same as the GitHub Release's), download links, and where
to find the project. The Release workflow saves it as the artifact "reddit-post" and shows it in
the run's summary; "Reddit post" (Actions -> Run workflow) makes it again for any released version.

The notes come from --notes (a file the Release workflow already made), or from CHANGELOG.md:
every section newer than --since (the previous release tag) up to --version.

Links: TELEGRAM_CHANNEL_URL and SUBREDDIT (the workflows pass https://t.me/PMV_Nexus and r/PMV_Nexus
unless the repository variables of those names say otherwise).
Standard library only.
  python .github/scripts/reddit_notes.py --version 4.0.0 [--notes notes.md | --changelog CHANGELOG.md --since 3.17.16]
        [--repo owner/name] [--out reddit.md]
"""
from __future__ import annotations

import argparse
import os
import re
import sys

LIMIT = 40000          # Reddit's limit for a text post
_SECTION = re.compile(r"^## \[(\d+\.\d+\.\d+)\][^\n]*\n(.*?)(?=^## \[|\Z)", re.M | re.S)
_SUMMARY = re.compile(r"^\s*<!--\s*summary:\s*(.*?)\s*-->\s*$", re.M)


def _key(v: str) -> tuple:
    return tuple(int(x) for x in v.split("."))


def notes_from_changelog(text: str, version: str, since: str = "") -> str:
    parts = [(v, body.strip()) for v, body in _SECTION.findall(text)
             if _key(v) <= _key(version) and (not since or _key(v) > _key(since))]
    if not parts:
        return ""
    if len(parts) == 1:
        return parts[0][1]
    return f"Everything since {since}:\n\n" + "\n\n".join(f"## {v}\n\n{body}" for v, body in parts)


def reddit_markdown(notes: str) -> str:
    """Reddit renders most CHANGELOG Markdown; headings are kept small (### and below read better
    in a post) and <https://...> links become plain links."""
    out = []
    for line in notes.replace("\r\n", "\n").split("\n"):
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            line = "#" * max(3, len(m.group(1)) + 1) + " " + m.group(2)
        line = re.sub(r"<(https?://[^>\s]+)>", r"\1", line)
        out.append(line)
    return "\n".join(out).strip()


def post(version: str, notes: str, repo: str, telegram: str = "", subreddit: str = "") -> str:
    summary = _SUMMARY.search(notes)
    notes = _SUMMARY.sub("", notes).strip()
    base = f"https://github.com/{repo}"
    release = f"{base}/releases/tag/v{version}"
    title = f"PMV Nexus v{version} released" + (f" — {summary.group(1)}" if summary else "")
    links = [f"* **Windows:** download `PMV-Nexus-Setup-{version}.exe` from the [release page]({release}) and run it",
             f"* **Linux:** clone or update the repository and run `./install.sh` ([instructions]({base}#install))",
             f"* **Full notes:** [GitHub release]({release})"]
    where = [f"[GitHub]({base})"]
    if telegram:
        where.append(f"[Telegram]({telegram})")
    if subreddit:   # "r/Name", or the subreddit's link (shown as r/Name)
        m = re.search(r"reddit\.com/(r/[A-Za-z0-9_]+)", subreddit)
        where.append(f"[{m.group(1)}]({subreddit})" if m else subreddit)
    body = "\n\n".join([
        "**PMV Nexus** is a free, self-hosted app that keeps your PMV collection organised: "
        "downloads, details, performers, songs, playlists and a player — all on your own computer.",
        f"## What's new in v{version}",
        reddit_markdown(notes) or "See the release page.",
        "## Get it",
        "\n".join(links),
        "---",
        "Questions and bug reports: " + " · ".join(where) + f" · [Issues]({base}/issues)",
    ])
    text = f"{title}\n\n{body}\n"
    if len(text) > LIMIT:
        cut = text[:LIMIT - 200].rsplit("\n", 1)[0]
        text = cut + f"\n\n…the rest of the notes: {release}\n"
    return text


def main(argv=None) -> int:
    # Windows runners print in cp1252, which has no emoji or ♥: print UTF-8 everywhere
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", required=True)
    ap.add_argument("--notes", default="")
    ap.add_argument("--changelog", default="CHANGELOG.md")
    ap.add_argument("--since", default="")
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", "edstagdh/PMV_Nexus"))
    ap.add_argument("--out", default="reddit.md")
    a = ap.parse_args(argv)
    if a.notes:
        with open(a.notes, encoding="utf-8-sig") as fh:
            notes = fh.read()
        notes = notes.split("\n---\n**Windows:**")[0]      # the Release notes' own download footer
    else:
        with open(a.changelog, encoding="utf-8") as fh:
            notes = notes_from_changelog(fh.read(), a.version, a.since.lstrip("v"))
    text = post(a.version, notes, a.repo, os.environ.get("TELEGRAM_CHANNEL_URL", "").strip(),
                os.environ.get("SUBREDDIT", "").strip())
    with open(a.out, "w", encoding="utf-8") as fh:
        fh.write(text)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write("## Reddit post (copy and paste)\n\nFirst line = the title, the rest = the post body.\n\n"
                     "````markdown\n" + text + "````\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
