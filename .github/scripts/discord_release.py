"""Posts a release's notes to a Discord channel (the Release workflow, after publishing).

ONE message: the title with the release's link, then the notes -- the same as the GitHub
Release's (every CHANGELOG section since the previous release tag). When they don't fit in
Discord's 2000 characters, they're cut at a line break (between list items, never right after a
heading; a code block cut off is closed) and the message ends with "…" and a link to the full notes on the releases page.

Where it posts (first one set wins; nothing set = skipped, exit 0):
  - secret DISCORD_RELEASE_WEBHOOK: a channel webhook's URL (Channel settings -> Integrations ->
    Webhooks -> New Webhook -> Copy Webhook URL). Treat it like a password.
  - secret DISCORD_BOT_TOKEN + repository variable DISCORD_RELEASE_CHANNEL_ID: the bot that already
    renames the version channel; it needs "View Channel" and "Send Messages" in that channel.
Mentions in the notes never ping anyone (allowed_mentions none) and links don't unfold into
previews. Discord's rate limit (HTTP 429) is waited out.

An Announcement channel (3.17.16): a message the bot posts there reaches the servers that follow
the channel only once it's published ("crossposted" -- what Discord's Publish button does), so the
bot publishes it right after posting. Its own message needs no more than "Send Messages". A
message posted through a webhook can't be published this way (publish it by hand). Publishing that
fails (not an Announcement channel, Discord's limit of 10 published messages an hour per channel)
is noted in the log and never fails the release.

Standard library only (runs on the GitHub runner before anything is installed).
  python .github/scripts/discord_release.py --notes notes.md --version 3.16.0 --url <release url> [--dry-run]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

LIMIT = 2000
API = "https://discord.com/api/v10"
SUPPRESS_EMBEDS = 4
FENCE = re.compile(r"^\s*```(.*)$")
ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s")    # a list item's first line


def one_message(head: str, notes: str, url: str = "", limit: int = LIMIT) -> str:
    """The message: head + notes, cut to `limit` characters (see the module doc)."""
    text = (head.rstrip("\n") + "\n\n" + notes.replace("\r\n", "\n").strip()).strip()
    if len(text) <= limit:
        return text
    more = f"\n\n… **The rest of this release's notes:** <{url}>" if url else "\n\n…"
    room = limit - len(more) - len("\n```")
    kept: list[str] = []
    size = 0
    fence = False
    lines = text.split("\n")
    for n, line in enumerate(lines):
        if size + len(line) + 1 > room:
            if not kept:                                      # one huge first line: cut it at a space
                cut = line[:room].rsplit(" ", 1)[0] or line[:room]
                kept.append(cut)
            elif line.startswith((" ", "\t")) and line.strip() and not fence:
                # the next line goes on with a list item: leave that whole item out, not half of it
                start = len(kept)
                while start > 0 and kept[start - 1].startswith((" ", "\t")) and kept[start - 1].strip():
                    start -= 1
                if start > 0 and ITEM.match(kept[start - 1]) and start - 1 > 2:
                    del kept[start - 1:]
            break
        kept.append(line)
        size += len(line) + 1
        if FENCE.match(line):
            fence = not fence
    while kept and (not kept[-1].strip() or (kept[-1].startswith("#") and not fence) or kept[-1].strip() == "---"):
        if FENCE.match(kept[-1]):
            fence = not fence
        kept.pop()                                            # no heading / blank line / rule left hanging at the end
    body = "\n".join(kept)
    if fence:
        body += "\n```"
    return body + more


def _post(url: str, payload: dict, headers: dict, tries: int = 6) -> dict:
    """POST, Discord's 429 waited out. -> Discord's answer (the message), {} without one."""
    data = json.dumps(payload).encode("utf-8")
    for attempt in range(tries):
        req = urllib.request.Request(url, data=data, method="POST",
                                     headers={**headers, "Content-Type": "application/json; charset=utf-8"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                body = r.read()
                try:
                    answer = json.loads(body or b"{}")
                except ValueError:
                    answer = {}
                return answer if isinstance(answer, dict) else {}
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")
            if exc.code == 429 and attempt < tries - 1:
                try:
                    wait = float(json.loads(body).get("retry_after", 2))
                except ValueError:
                    wait = 2.0
                print(f"Discord asked to wait {wait:.1f} s")
                time.sleep(min(wait, 60) + 0.25)
                continue
            raise SystemExit(f"Discord refused the message (HTTP {exc.code}): {body[:300]}") from None
        except urllib.error.URLError as exc:
            if attempt < tries - 1:
                time.sleep(2 * (attempt + 1))
                continue
            raise SystemExit(f"Couldn't reach Discord: {exc.reason}") from None


def publish(api: str, channel: str, message: dict, headers: dict) -> bool:
    """3.17.16: publishes (crossposts) a message the bot just posted in an Announcement channel, so
    the servers following the channel get it. Channel type 5 = Announcement; other channels: nothing
    to do. Never fails the caller. -> published."""
    if not message.get("id") or message.get("flags", 0) & 1:   # 1 = CROSSPOSTED already
        return False
    try:
        _post(f"{api}/channels/{channel}/messages/{message['id']}/crosspost", {}, headers)
    except SystemExit as exc:
        print(f"Posted, but not published to the servers following the channel: {exc}")
        return False
    print("Published to the servers following the channel")
    return True


def is_announcement(api: str, channel: str, headers: dict) -> bool:
    """Is it an Announcement channel (type 5)? Unknown -> True (publishing is tried; it fails harmlessly)."""
    req = urllib.request.Request(f"{api}/channels/{channel}", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read()).get("type") == 5
    except Exception:  # noqa: BLE001
        return True


def main(argv=None) -> int:
    # Windows runners print in cp1252, which has no emoji or ♥: print UTF-8 everywhere
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--notes", required=True, help="the release notes (markdown)")
    ap.add_argument("--version", required=True)
    ap.add_argument("--url", default="", help="the GitHub Release's page")
    ap.add_argument("--dry-run", action="store_true", help="print the messages instead of posting them")
    ap.add_argument("--api", default=API, help=argparse.SUPPRESS)          # tests
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # the Windows runner's log isn't UTF-8 otherwise
    except (AttributeError, ValueError):
        pass
    with open(a.notes, encoding="utf-8-sig") as f:
        notes = re.sub(r"<!--.*?-->\s*", "", f.read(), flags=re.S).strip()   # 4.0.0: hidden notes (summary) left out
    head = f"# 📦 PMV Nexus {a.version}\n" + (f"**Download and full notes:** <{a.url}>" if a.url else "")
    message = one_message(head, notes, a.url)
    if a.dry_run:
        print(f"----- the Discord message ({len(message)} of {LIMIT} characters)\n{message}")
        return 0
    hook = os.environ.get("DISCORD_RELEASE_WEBHOOK", "").strip()
    token = os.environ.get("DISCORD_BOT_TOKEN", "").strip()
    channel = os.environ.get("DISCORD_RELEASE_CHANNEL_ID", "").strip()
    repo = os.environ.get("GITHUB_REPOSITORY", "edstagdh/PMV_Nexus")
    agent = {"User-Agent": f"DiscordBot (https://github.com/{repo}, {a.version})"}   # Discord wants this form
    if hook:
        if not re.match(r"^https://(?:\w+\.)?discord(?:app)?\.com/api/webhooks/\d+/[\w-]+$", hook):
            raise SystemExit("DISCORD_RELEASE_WEBHOOK doesn't look like a Discord webhook URL")
        url, headers = hook + "?wait=true", agent
    elif token and channel:
        if not channel.isdigit():
            raise SystemExit("DISCORD_RELEASE_CHANNEL_ID must be the channel's number")
        url, headers = f"{a.api}/channels/{channel}/messages", {**agent, "Authorization": f"Bot {token}"}
    else:
        print("Discord release notes aren't set up (DISCORD_RELEASE_WEBHOOK, or DISCORD_BOT_TOKEN + "
              "DISCORD_RELEASE_CHANNEL_ID); skipped.")
        return 0
    sent = _post(url, {"content": message, "allowed_mentions": {"parse": []}, "flags": SUPPRESS_EMBEDS}, headers)
    print(f"Posted the release notes ({len(message)} characters{', cut' if len(head) + len(notes) + 2 > LIMIT else ''})")
    if not hook and is_announcement(a.api, channel, headers):   # 3.17.16: to the servers following it
        publish(a.api, channel, sent, headers)
    return 0


if __name__ == "__main__":
    sys.exit(main())
