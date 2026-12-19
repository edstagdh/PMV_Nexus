"""Posts pushed commits and published releases to Discord as the bot (3.17.12), in place of GitHub's
own Discord webhooks (which post as "GitHub").

  commits   the Discord feed workflow (discord-feed.yml), on every push to a branch:
            "[PMV_Nexus:main] 2 new commits" with each commit's short id, first line and author.
            Channel: repository variable DISCORD_COMMITS_CHANNEL_ID.
  release   the Release workflow, after the release is published (a release made by a workflow
            doesn't start other workflows, so it can't be its own workflow):
            "[PMV_Nexus] New release published: PMV Nexus 3.17.13".
            Channel: repository variable DISCORD_RELEASES_CHANNEL_ID.

Both need the repository secret DISCORD_BOT_TOKEN; the bot needs View Channel, Send Messages and
Embed Links in the channel. Not set = skipped (exit 0). Mentions never ping anyone. In an
Announcement channel the post is also published to the servers following it (3.17.16,
discord_release.publish).

Standard library only.
  python .github/scripts/discord_feed.py commits [--dry-run]          (reads $GITHUB_EVENT_PATH)
  python .github/scripts/discord_feed.py release --version 3.17.13 --url <release page> [--dry-run]
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from discord_release import API, _post, is_announcement, publish  # noqa: E402

MAX_COMMITS = 10
COLOR_COMMITS = 0x7289DA
COLOR_RELEASE = 0x2EA043


def _short(text: str, n: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1] + "…"


def commits_embed(event: dict) -> dict | None:
    """The embed for a push event, or None when there's nothing to show (a deleted branch, a tag, no commits)."""
    ref = event.get("ref", "")
    commits = event.get("commits") or []
    if event.get("deleted") or not ref.startswith("refs/heads/") or not commits:
        return None
    repo = (event.get("repository") or {}).get("name", "")
    branch = ref[len("refs/heads/"):]
    lines = []
    for c in commits[-MAX_COMMITS:]:
        first = (c.get("message") or "").split("\n", 1)[0]
        who = (c.get("author") or {}).get("username") or (c.get("author") or {}).get("name") or ""
        lines.append(f"[`{c.get('id', '')[:7]}`]({c.get('url', '')}) {_short(first, 70)}" + (f" - {who}" if who else ""))
    if len(commits) > MAX_COMMITS:
        lines.insert(0, f"…and {len(commits) - MAX_COMMITS} earlier")
    n = len(commits)
    sender = event.get("sender") or {}
    title = f"[{repo}:{branch}] {n} new commit{'s' if n != 1 else ''}" + (" (force-pushed)" if event.get("forced") else "")
    return {"title": title, "url": event.get("compare") or "", "description": "\n".join(lines)[:4000],
            "color": COLOR_COMMITS,
            "author": {"name": sender.get("login", ""), "url": sender.get("html_url", ""), "icon_url": sender.get("avatar_url", "")}}


def release_embed(repo: str, version: str, url: str, actor: str = "") -> dict:
    e = {"title": f"[{repo}] New release published: PMV Nexus {version}", "url": url, "color": COLOR_RELEASE}
    if actor:
        e["author"] = {"name": actor, "url": f"https://github.com/{actor}", "icon_url": f"https://github.com/{actor}.png"}
    return e


def main(argv=None) -> int:
    # Windows runners print in cp1252, which has no emoji or ♥: print UTF-8 everywhere
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("kind", choices=["commits", "release"])
    ap.add_argument("--version", default="")
    ap.add_argument("--url", default="")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--api", default=API, help=argparse.SUPPRESS)   # tests
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    full_repo = os.environ.get("GITHUB_REPOSITORY", "edstagdh/PMV_Nexus")
    if a.kind == "commits":
        with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as f:
            embed = commits_embed(json.load(f))
        if embed is None:
            print("No commits to post (a deleted branch, a tag or an empty push); skipped.")
            return 0
        channel = os.environ.get("DISCORD_COMMITS_CHANNEL_ID", "").strip()
    else:
        if not a.version:
            raise SystemExit("--version is needed for a release")
        embed = release_embed(full_repo.split("/")[-1], a.version, a.url, os.environ.get("GITHUB_ACTOR", ""))
        channel = os.environ.get("DISCORD_RELEASES_CHANNEL_ID", "").strip()
    if a.dry_run:
        print(json.dumps(embed, indent=2, ensure_ascii=False))
        return 0
    token = os.environ.get("DISCORD_BOT_TOKEN", "").strip()
    if not token or not channel:
        var = "DISCORD_COMMITS_CHANNEL_ID" if a.kind == "commits" else "DISCORD_RELEASES_CHANNEL_ID"
        print(f"Discord {a.kind} feed isn't set up (DISCORD_BOT_TOKEN + {var}); skipped.")
        return 0
    if not channel.isdigit():
        raise SystemExit("The channel id must be the channel's number")
    headers = {"User-Agent": f"DiscordBot (https://github.com/{full_repo}, {a.version or '1'})",
               "Authorization": f"Bot {token}"}
    sent = _post(f"{a.api}/channels/{channel}/messages", {"embeds": [embed], "allowed_mentions": {"parse": []}}, headers)
    print(f"Posted to the Discord {a.kind} channel")
    if is_announcement(a.api, channel, headers):   # 3.17.16: an Announcement channel -> published to its followers
        publish(a.api, channel, sent, headers)
    return 0


if __name__ == "__main__":
    sys.exit(main())
