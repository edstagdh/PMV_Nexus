"""Gets this server's version of the Android app (4.6.0) into runtime/android, from that version's
GitHub release, checked against its .apk.sha256 -- so phones can install and update the app from the
server (also phones without internet).

    python -m Tools.get_android_app          # downloads it when it's missing or of another version
    python -m Tools.get_android_app --check  # only says whether it's there (exit 0) or not (exit 2)

Setup.exe has it already; install.sh runs this; the server's daily update check does it too.
Exit code: 0 ok, 1 the download failed (e.g. no release of this version has the app), 2 missing (--check).
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from backend import android_app  # noqa: E402
from backend.app_info import APP_VERSION  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="only check whether it's there")
    args = ap.parse_args()
    have = android_app.bundled()
    if have and have["version"] == APP_VERSION:
        print(f"Android app {have['version']}: {have['name']} ({have['size']} bytes)")
        return 0
    if args.check:
        print(f"The Android app {APP_VERSION} isn't in {android_app.APP_DIR}")
        return 2
    try:
        have = asyncio.run(android_app.fetch_from_github(APP_VERSION))
    except Exception as exc:  # noqa: BLE001 -- reported, never a traceback for the install script
        print(f"Couldn't get the Android app {APP_VERSION}: {exc}")
        return 1
    print(f"Android app {have['version']}: {have['name']} ({have['size']} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
