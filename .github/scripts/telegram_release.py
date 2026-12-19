"""Posts a release to the Telegram channel (the Release workflow, after publishing). 4.0.0.

ONE message: the title, the release's link and the notes (the same as the GitHub Release's),
cut at a line break with a link to the rest when they don't fit in Telegram's 4096 characters.
Markdown from the CHANGELOG is turned into the little HTML Telegram understands (bold, code,
links, list bullets); link previews are off.

Needs the repository secret TELEGRAM_BOT_TOKEN (from @BotFather) and the repository variable
TELEGRAM_CHANNEL_ID (the channel's numeric id, -100..., or @name); the bot must be an admin of
the channel with "Post Messages". Nothing set = skipped (exit 0). A Telegram problem is printed
and never fails the release. Telegram's rate limit (HTTP 429 with retry_after) is waited out once.

Standard library only (runs on the GitHub runner before anything is installed).
  python .github/scripts/telegram_release.py --notes notes.md --version 4.0.0 --url <release url> [--dry-run]
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from discord_release import one_message  # noqa: E402  -- the same careful cut as the Discord post

LIMIT = 4096
MARKDOWN_ROOM = 3600          # cut the Markdown here: the HTML tags added afterwards need room
API = "https://api.telegram.org"
_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
_BARE = re.compile(r"<(https?://[^>\s]+)>")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_CODE = re.compile(r"`([^`]+)`")
_HEAD = re.compile(r"^\s{0,3}#{1,6}\s+(.*)$")
_ITEM = re.compile(r"^(\s*)[-*+]\s+(.*)$")


def to_html(markdown: str) -> str:
    """Telegram's HTML (b, i, code, pre, a) from the CHANGELOG's Markdown. Everything else is
    escaped, so nothing in the notes can break the message."""
    out: list[str] = []
    fence = False
    for line in _unwrap(markdown.replace("\r\n", "\n").split("\n")):
        if line.strip().startswith("```"):
            out.append("</pre>" if fence else "<pre>")
            fence = not fence
            continue
        if fence:
            out.append(html.escape(line, quote=False))
            continue
        if line.strip() == "---":
            out.append("")
            continue
        head = _HEAD.match(line)
        item = _ITEM.match(line)
        if head:
            line = f"\x00b{head.group(1).strip()}\x00/b"
        elif item:
            line = f"{item.group(1)}• {item.group(2)}"
        out.append(_inline(line))
    if fence:
        out.append("</pre>")
    return "\n".join(out).strip()


def _unwrap(lines: list[str]) -> list[str]:
    """The CHANGELOG wraps long list items over indented lines; Telegram would show every one as a
    line break, so a continuation line joins the line before it (not inside code blocks)."""
    out: list[str] = []
    fence = False
    for line in lines:
        if line.strip().startswith("```"):
            fence = not fence
            out.append(line)
            continue
        if (not fence and out and line[:1] in (" ", "\t") and line.strip() and out[-1].strip()
                and not _ITEM.match(line) and not out[-1].strip().startswith("```")):
            out[-1] = out[-1].rstrip() + " " + line.strip()
            continue
        out.append(line)
    return out


def _inline(text: str) -> str:
    links: list[str] = []

    def keep(m: re.Match) -> str:
        label, url = (m.group(1), m.group(2)) if m.lastindex == 2 else (m.group(1), m.group(1))
        links.append(f'<a href="{html.escape(url)}">{html.escape(label, quote=False)}</a>')
        return f"\x00L{len(links) - 1}\x00"
    text = _LINK.sub(keep, text)
    text = _BARE.sub(keep, text)
    codes: list[str] = []

    def code(m: re.Match) -> str:
        codes.append(f"<code>{html.escape(m.group(1), quote=False)}</code>")
        return f"\x00C{len(codes) - 1}\x00"
    text = _CODE.sub(code, text)
    text = html.escape(text, quote=False)
    text = _BOLD.sub(r"<b>\1</b>", text)
    text = text.replace("\x00b", "<b>").replace("\x00/b", "</b>")
    text = re.sub(r"\x00C(\d+)\x00", lambda m: codes[int(m.group(1))], text)
    return re.sub(r"\x00L(\d+)\x00", lambda m: links[int(m.group(1))], text)


def message(version: str, notes: str, url: str) -> str:
    notes = re.sub(r"<!--.*?-->\s*", "", notes, flags=re.S)        # hidden notes (the summary line) left out
    head = f"🚀 **PMV Nexus v{version} is out**" + (f"\n{url}" if url else "")
    text = to_html(one_message(head, notes, url, MARKDOWN_ROOM))
    return text if len(text) <= LIMIT else text[:LIMIT - 1] + "…"


def send(token: str, chat: str, text: str) -> None:
    body = json.dumps({"chat_id": chat, "text": text, "parse_mode": "HTML",
                       "link_preview_options": {"is_disabled": True}}).encode()
    req = urllib.request.Request(f"{API}/bot{token}/sendMessage", data=body,
                                 headers={"Content-Type": "application/json"})
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                answer = json.loads(resp.read() or b"{}")
            if answer.get("ok"):
                print("Posted to Telegram.")
                return
            raise RuntimeError(answer.get("description") or answer)
        except urllib.error.HTTPError as exc:
            info = {}
            try:
                info = json.loads(exc.read() or b"{}")
            except ValueError:
                pass
            wait = (info.get("parameters") or {}).get("retry_after")
            if exc.code == 429 and wait and attempt == 1:
                time.sleep(min(int(wait), 60))
                continue
            raise RuntimeError(f"HTTP {exc.code}: {info.get('description') or exc.reason}") from None


def main(argv=None) -> int:
    # Windows runners print in cp1252, which has no emoji or ♥: print UTF-8 everywhere
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--notes", required=True)
    ap.add_argument("--version", required=True)
    ap.add_argument("--url", default="")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    with open(a.notes, encoding="utf-8-sig") as fh:
        text = message(a.version, fh.read(), a.url)
    if a.dry_run:
        print(text)
        print(f"\n({len(text)} characters)")
        return 0
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat = os.environ.get("TELEGRAM_CHANNEL_ID", "").strip()
    if not token or not chat:
        print("Telegram isn't set up (TELEGRAM_BOT_TOKEN / TELEGRAM_CHANNEL_ID); skipped.")
        return 0
    try:
        send(token, chat, text)
    except Exception as exc:  # noqa: BLE001 -- never fails the release
        print(f"Telegram post failed: {str(exc).replace(token, '***')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
