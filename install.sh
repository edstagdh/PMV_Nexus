#!/usr/bin/env bash
# PMV Nexus -- install on Linux / macOS (2.26.0). Basic, in the console:
# Python packages in .venv, a check for ffmpeg,
# then a new library (folders + port) or one from a backup zip, and optionally a
# systemd user service so it runs in the background and starts with the computer.
# Safe to run again (updates the packages). Windows: use the Setup.exe from Releases.
set -euo pipefail
cd "$(dirname "$0")"
APP_DIR="$(pwd)"

say() { printf '\n%s\n' "$*"; }
ask() { local a; read -r -p "$1" a || true; printf '%s' "$a"; }

# 4.0.0: ./install.sh --rollback -- back to an earlier version (Tools/rollback.py)
if [ "${1:-}" = "--rollback" ]; then
  if [ ! -x .venv/bin/python ]; then say "PMV Nexus isn't installed here (no .venv)."; exit 1; fi
  shift
  exec .venv/bin/python -m Tools.rollback "$@"
fi

say "PMV Nexus - install"

# ---- 1. Python 3.12 to 3.14 (the newest first) -------------------------------
PY=""
for c in python3.14 python3.13 python3.12 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(not (3, 12) <= sys.version_info[:2] <= (3, 14))' 2>/dev/null; then
    PY="$c"; break
  fi
done
if [ -z "$PY" ]; then
  say "Python 3.12 to 3.14 wasn't found. Install it, then run ./install.sh again:"
  echo "  Debian/Ubuntu:  sudo apt install python3 python3-venv python3-pip"
  echo "  Fedora:         sudo dnf install python3"
  echo "  macOS:          brew install python@3.12"
  exit 1
fi
echo "[1/4] Python: $("$PY" --version)"

# ---- 2. .venv + packages ------------------------------------------------------
if [ ! -x .venv/bin/python ]; then
  echo "[2/4] Creating the Python environment (.venv) ..."
  "$PY" -m venv .venv || { say "Creating .venv failed. On Debian/Ubuntu: sudo apt install python3-venv"; exit 1; }
else
  echo "[2/4] Using the existing .venv"
fi
VPY="$APP_DIR/.venv/bin/python"
"$VPY" -m pip install --disable-pip-version-check --quiet --upgrade pip
echo "      Installing the Python packages - a few minutes the first time ..."
"$VPY" -m pip install --disable-pip-version-check --quiet -r requirements.txt

# ---- 2a. Face models (3.12.0, Management -> Faces): downloaded once, checked by SHA-256 -------
set +e
"$VPY" -m Tools.get_face_models >/dev/null 2>&1 || say "      The face models couldn't be downloaded now (Faces won't work until they are): run  .venv/bin/python -m Tools.get_face_models  later."
set -e

# ---- 2a+. The Android app (4.6.0): kept with the server so phones get it (and its updates) from here -----
set +e
"$VPY" -m Tools.get_android_app >/dev/null 2>&1 || say "      The Android app couldn't be downloaded now (the server's daily update check tries again; or run  .venv/bin/python -m Tools.get_android_app)."
set -e

# ---- 2b. An update: what it changes in the library (3.12.0) ---------------------------
if [ -f config.yaml ]; then
  set +e
  "$VPY" -m Tools.upgrade_plan
  PLAN=$?
  set -e
  if [ "$PLAN" = "4" ]; then
    say "Stopped: nothing was changed."; exit 1
  fi
  if [ "$PLAN" = "3" ]; then
    GO="$(ask '      The library is changed when the app starts. Continue? [Y/n]: ')"
    if [[ "$GO" =~ ^[Nn] ]]; then say "Stopped. The library wasn't changed; the app won't upgrade it until it starts."; exit 0; fi
  fi
  # 3.13.0: a backup of the library first (database, settings, own photos, covers; Server Settings -> Backups)
  set +e
  "$VPY" -m Tools.pre_install_backup --to "$(tr -d '[:space:]' < VERSION)"
  BK=$?
  set -e
  if [ "$BK" = "1" ]; then
    GO="$(ask '      No backup could be made (see above). Go on without it? [y/N]: ')"
    if [[ ! "$GO" =~ ^[Yy] ]]; then say "Stopped. The library wasn't changed."; exit 1; fi
  fi
fi

# ---- 3. ffmpeg -------------------------------------------------------------------
if command -v ffmpeg >/dev/null 2>&1; then
  echo "[3/4] ffmpeg found"
else
  echo "[3/4] ffmpeg was NOT found. Re-encoding, previews and some downloads need it:"
  echo "      sudo apt install ffmpeg   (or dnf / pacman / brew install ffmpeg). The app starts without it."
fi

# ---- 4. New library or from a backup ---------------------------------------------
say "[4/4] Set up from a backup? A .zip from the Backups page of an earlier install brings back the"
echo "      library, users, playlists and settings. Videos aren't in backups: copy the video folder yourself."
BACKUP="$(ask '      Backup zip (path, or just Enter for a new library): ')"
BACKUP="${BACKUP%\"}"; BACKUP="${BACKUP#\"}"; BACKUP="${BACKUP%\'}"; BACKUP="${BACKUP#\'}"
if [ -n "$BACKUP" ]; then
  "$VPY" -m Tools.first_install --check-backup "$BACKUP"
  # Restores it now: asks for its password if it has one, then for the folders.
  "$VPY" run.py --restore "$BACKUP" --no-start
else
  "$VPY" -m Tools.first_install --folders
  PORT="$(ask '      Port for the app (Enter = 8676): ')"
  "$VPY" -m Tools.first_install --port "${PORT:-8676}"
fi

# ---- How it runs -------------------------------------------------------------------
SERVICE=""
if command -v systemctl >/dev/null 2>&1 && [ "$(uname)" = "Linux" ]; then
  say "Run it in the background as a systemd user service (starts with the computer)?"
  SERVICE="$(ask '      [y/N]: ')"
fi
if [[ "$SERVICE" =~ ^[Yy] ]]; then
  UNIT_DIR="$HOME/.config/systemd/user"
  mkdir -p "$UNIT_DIR"
  cat > "$UNIT_DIR/pmv-nexus.service" <<EOF
[Unit]
Description=PMV Nexus
After=network-online.target

[Service]
WorkingDirectory=$APP_DIR
ExecStart=$VPY -u $APP_DIR/run.py
Restart=on-failure
RestartSec=10

[Install]
WantedBy=default.target
EOF
  systemctl --user daemon-reload
  systemctl --user enable --now pmv-nexus.service
  # Without this, user services stop when you log out (and don't start at boot).
  loginctl enable-linger "$USER" 2>/dev/null || echo "      (to keep it running while logged out: sudo loginctl enable-linger $USER)"
  say "Installed and running as a service: systemctl --user status pmv-nexus"
  echo "Log: journalctl --user -u pmv-nexus -f"
  exit 0
fi

say "Installed. Start it any time with:  .venv/bin/python run.py"
START="$(ask 'Start it now? [Y/n]: ')"
if [[ ! "$START" =~ ^[Nn] ]]; then
  exec "$VPY" run.py --open-browser
fi
