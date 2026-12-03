#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Determine PyInstaller executable
PYINSTALLER=""
if [[ -x "$SCRIPT_DIR/.venv/bin/pyinstaller" ]]; then
  PYINSTALLER="$SCRIPT_DIR/.venv/bin/pyinstaller"
elif command -v pyinstaller >/dev/null 2>&1; then
  PYINSTALLER="$(command -v pyinstaller)"
else
  echo "PyInstaller not found. Setting up virtual environment and requirements..."
  if [[ ! -d "$SCRIPT_DIR/.venv" ]]; then
    python3 -m venv "$SCRIPT_DIR/.venv"
  fi
  "$SCRIPT_DIR/.venv/bin/pip" install -r "$SCRIPT_DIR/requirements.txt"
  PYINSTALLER="$SCRIPT_DIR/.venv/bin/pyinstaller"
fi

exec "$PYINSTALLER" \
  --noconfirm \
  --clean \
  "$SCRIPT_DIR/imap-sync-gui.spec"