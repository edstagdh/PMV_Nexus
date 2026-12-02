"""Posts a release's notes to a Discord channel (the Release workflow, after publishing).

The notes are the same as the GitHub Release's (every CHANGELOG section since the previous
release tag), cut into messages of at most LIMIT characters -- Discord's limit is 2000 -- at line
breaks: a heading starts a new message when the current one is more than half full, a code block
cut in two is closed and opened again, and a line longer than a message is cut at a space.

Where it posts (first one set wins; nothing set = skipped, exit 0):
  - secret DISCORD_RELEASE_WEBHOOK: a channel webhook's URL (Channel settings -> Integrations ->
    Webhooks -> New Webhook -> Copy Webhook URL). Treat it like a password.
  - secret DISCORD_BOT_TOKEN + repository variable DISCORD_RELEASE_CHANNEL_ID: the bot that already
    renames the version channel; it needs "View Channel" and "Send Messages" in that channel.
Mentions in the notes never ping anyone (allowed_mentions none) and links don't unfold into
previews. Discord's rate limit (HTTP 429) is waited out.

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


def _cut_long_line(line: str, room: int) -> list[str]:
    """A line longer than a message: cut at the last space before the limit (else hard)."""
    out = []
    while len(line) > room:
        at = line.rfind(" ", 0, room)
        at = at if at > room // 2 else room
        out.append(line[:at].rstrip())
        line = line[at:].lstrip()
    out.append(line)
    return out


def split_messages(text: str, limit: int = LIMIT) -> list[str]:
    """Cuts markdown into messages of at most `limit` characters each (see the module doc)."""
    room = limit - 8                       # space for closing / reopening a code block
    lines: list[str] = []
    for line in text.replace("\r\n", "\n").split("\n"):
        lines += _cut_long_line(line, room) if len(line) > room else [line]
    messages: list[str] = []
    cur: list[str] = []
    size = 0
    fence = None                           # the opening line of the code block we're in, if any

    def flush() -> None:
        nonlocal cur, size
        body = "\n".join(cur).strip("\n")
        if fence is not None:
            body += "\n```"
        if body.strip():
            messages.append(body)
        cur = [fence] if fence is not None else []
        size = len(fence) + 1 if fence is not None else 0

    for line in lines:
        heading = line.startswith("#") and fence is None
        if cur and (size + len(line) + 1 > room or (heading and size > room // 2)):
            flush()
        cur.append(line)
        size += len(line) + 1
        m = FENCE.match(line)
        if m:
            fence = None if fence is not None else line.strip()
    flush()
    return messages


def _post(url: str, payload: dict, headers: dict, tries: int = 6) -> None:
    data = json.dumps(payload).encode("utf-8")
    for attempt in range(tries):
        req = urllib.request.Request(url, data=data, method="POST",
                                     headers={**headers, "Content-Type": "application/json; charset=utf-8"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                r.read()
                return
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


def main(argv=None) -> int:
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
        notes = f.read().strip()
    head = f"# 📦 PMV Nexus {a.version}\n" + (f"**Download and full notes:** <{a.url}>\n" if a.url else "")
    messages = split_messages(head + "\n" + notes)
    if a.dry_run:
        for n, m in enumerate(messages, 1):
            print(f"----- message {n}/{len(messages)} ({len(m)} characters)\n{m}")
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
    for n, m in enumerate(messages, 1):
        _post(url, {"content": m, "allowed_mentions": {"parse": []}, "flags": SUPPRESS_EMBEDS}, headers)
        print(f"Posted message {n}/{len(messages)} ({len(m)} characters)")
        if n < len(messages):
            time.sleep(1.2)                # in order, and well under Discord's 5 per 5 s
    return 0


if __name__ == "__main__":
    sys.exit(main())
