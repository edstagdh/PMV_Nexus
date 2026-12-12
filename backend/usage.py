"""Is anyone using the app? (3.17.13, library_mixins/idle.py)

Every request from a browser or an extension counts (main.py's middleware calls touch()), except
the live-update stream every open page keeps (/api/events): a page left open in a tab nobody looks
at doesn't keep the app "in use" -- what that page asks for when someone looks at it does.
"""
from __future__ import annotations

import time

_last = time.monotonic()
QUIET_PATHS = ("/api/events",)


def touch(path: str = "") -> None:
    global _last
    if path.startswith(QUIET_PATHS):
        return
    _last = time.monotonic()


def seconds_since_use() -> float:
    return time.monotonic() - _last


class UsageMark:
    """ASGI middleware: each request (but the live-update stream) marks the app as in use."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            touch(scope.get("path", ""))
        await self.app(scope, receive, send)
