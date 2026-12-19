"""Roll back PMV Nexus to an earlier version (4.0.0).

    python -m Tools.rollback              # asks which version (Start menu: "Roll back PMV Nexus")
    python -m Tools.rollback --list       # only lists what it can go back to
    python -m Tools.rollback --to 3.17.16 [--yes]
    ./install.sh --rollback               # Linux

Works when the app itself won't start: it uses only the backup code and the standard library.
Steps (backend/rollback.py): close the app, restore the backup the installer made right before
updating from that version, then install that version (Windows: its Setup from GitHub, checked
against its .sha256; Linux: `git checkout v<version>` and ./install.sh, or the release page).
"""
from __future__ import annotations

import argparse
import getpass
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def say(text: str = "") -> None:
    print(text, flush=True)


def ask(prompt: str, default: str = "") -> str:
    try:
        return input(prompt).strip() or default
    except EOFError:
        return default


def pause_and_exit(code: int) -> int:
    if os.name == "nt" and sys.stdin and sys.stdin.isatty():
        ask("\nPress Enter to close this window.")
    return code


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Roll back PMV Nexus to an earlier version")
    ap.add_argument("--list", action="store_true", help="only list the versions it can go back to")
    ap.add_argument("--to", default="", help="the version to go back to")
    ap.add_argument("--yes", action="store_true", help="don't ask for confirmation")
    ap.add_argument("--no-install", action="store_true", help="restore the backup only; install that version yourself")
    a = ap.parse_args(argv)
    os.chdir(ROOT)
    from backend import backup, rollback
    from backend.app_info import APP_VERSION, RELEASES_API_URL, RELEASES_URL
    from backend.config import get_settings
    settings = get_settings()
    agent = f"PMV-Nexus/{APP_VERSION} (rollback)"

    say(f"PMV Nexus {APP_VERSION} -- going back to an earlier version\n")
    try:
        known = rollback.releases(RELEASES_API_URL, agent)
    except Exception as exc:  # noqa: BLE001
        known = {}
        say(f"(GitHub couldn't be reached: {exc.__class__.__name__}. The backups are listed anyway; you'll need the installer yourself.)\n")
    options = rollback.candidates(backup.installer_backups(settings), APP_VERSION, known)
    if not options:
        say("There's no version to go back to: going back needs the backup the installer makes right before an\n"
            "update (Server Settings -> Backups -> \"Backup before installing an update\"), and there's none from\n"
            "an older version here.")
        return pause_and_exit(1)
    for n, c in enumerate(options, 1):
        when = datetime.fromtimestamp(c["created_at"]).strftime("%Y-%m-%d %H:%M") if c.get("created_at") else "?"
        rel = c["release"]
        where = rel["setup"] if rel and rel.get("setup") else (rel["url"] if rel else "no release found on GitHub")
        say(f"  {n}. {c['version']:<10} backup made {when} (before updating to {c.get('updated_to') or '?'})")
        say(f"     {where}")
    if a.list:
        return 0
    say("")
    pick = None
    if a.to:
        pick = next((c for c in options if c["version"] == a.to.lstrip("v")), None)
        if pick is None:
            say(f"Version {a.to} isn't one it can go back to.")
            return pause_and_exit(1)
    else:
        answer = ask(f"Go back to which one? (1-{len(options)}, Enter = cancel): ")
        if not answer.isdigit() or not 1 <= int(answer) <= len(options):
            say("Cancelled. Nothing was changed.")
            return pause_and_exit(0)
        pick = options[int(answer) - 1]
    path = Path(pick["dir"]) / pick["backup"]
    say(f"\nGoing back to {pick['version']}:")
    say(f"  - PMV Nexus is closed;")
    say(f"  - the library, settings and history are put back as they were right before you updated from")
    say(f"    {pick['version']} ({path.name}). What changed after that (new videos in the library, ratings,")
    say(f"    playlists...) is not in it. New video FILES stay where they are: add them back with")
    say(f"    Management -> Maintenance -> Untracked files -> Add to the library;")
    say(f"  - what's there now is kept next to it as *.pre-restore files;")
    say(f"  - then version {pick['version']} is installed." if not a.no_install else "  - you install that version yourself.")
    if not a.yes and ask("\nType YES to go ahead: ") != "YES":
        say("Cancelled. Nothing was changed.")
        return pause_and_exit(0)

    # 1. close the app (and stop the service, if it runs as one)
    say("\nClosing PMV Nexus...")
    if os.name == "nt":
        subprocess.run(["sc", "stop", "PMVNexus"], capture_output=True)
    try:
        from Tools import stop_app
        if stop_app.close(ROOT, 60, "") != 0:
            say("PMV Nexus couldn't be closed. Close it (and anything playing from it) and try again.")
            return pause_and_exit(1)
    except Exception as exc:  # noqa: BLE001
        say(f"Couldn't check whether PMV Nexus runs ({exc}); make sure it's closed.")
        time.sleep(2)

    # 2. restore the backup
    password = None
    while True:
        try:
            backup.stage_restore_file(path, password)
            break
        except backup.PasswordNeeded:
            password = getpass.getpass("The backup has a password. Password (Enter = cancel): ")
            if not password:
                say("Cancelled. Nothing was changed.")
                return pause_and_exit(1)
        except Exception as exc:  # noqa: BLE001
            say(f"The backup couldn't be read: {exc}\nNothing was changed.")
            return pause_and_exit(1)
    say("Putting the backup back...")
    if not backup.apply_pending_restore(log=lambda m: say("  " + str(m))):
        say("The backup couldn't be put back (see above). Nothing else was changed.")
        return pause_and_exit(1)
    say("The library is back as it was before the update.")

    # 3. install that version
    if a.no_install:
        say(f"\nNow install {pick['version']}: {(pick['release'] or {}).get('url') or RELEASES_URL}")
        return pause_and_exit(0)
    rel = pick["release"] or {}
    if os.name == "nt":
        if not rel.get("setup"):
            say(f"\nNo Setup for {pick['version']} was found on GitHub. Download it from {rel.get('url') or RELEASES_URL}")
            say("and run it: it installs over this one and keeps the library you just got back.")
            return pause_and_exit(1)
        exe = Path(tempfile.gettempdir()) / rel["setup"].rsplit("/", 1)[-1]
        say(f"\nDownloading {exe.name}...")
        try:
            rollback.download(rel["setup"], exe, agent, progress=lambda d, t: print(
                f"\r  {d / 2 ** 20:.1f} MB" + (f" of {t / 2 ** 20:.1f} MB" if t else ""), end="", flush=True))
            print()
        except Exception as exc:  # noqa: BLE001
            say(f"\nThe download failed ({exc}). Download it yourself: {rel['setup']}")
            return pause_and_exit(1)
        if rel.get("sha256"):
            want = rollback.expected_sha(rel["sha256"], agent)
            if want and rollback.sha256_of(exe) != want:
                exe.unlink(missing_ok=True)
                say("The downloaded Setup doesn't match its published SHA-256: it was deleted. Try again later.")
                return pause_and_exit(1)
        say("Starting Setup -- follow it to install the earlier version.")
        os.startfile(str(exe))   # noqa: S606 -- the official release, checked above
        return 0
    if (ROOT / ".git").is_dir():
        tag = rel.get("tag") or f"v{pick['version']}"
        say(f"\nChecking out {tag}...")
        for cmd in (["git", "fetch", "--tags", "--quiet"], ["git", "checkout", "--quiet", tag]):
            r = subprocess.run(cmd, cwd=ROOT)
            if r.returncode != 0:
                say(f"`{' '.join(cmd)}` failed. Check out {tag} yourself, then run ./install.sh.")
                return 1
        say("Running its install.sh...")
        return subprocess.run(["bash", "install.sh"], cwd=ROOT).returncode
    say(f"\nInstall {pick['version']} from {rel.get('url') or RELEASES_URL} (its source over this folder), then run ./install.sh.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
