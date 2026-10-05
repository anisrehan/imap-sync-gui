#!/usr/bin/env bash
# Run IMAP Sync GUI using the project's virtual environment
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [[ -x "$SCRIPT_DIR/.venv/bin/python" ]]; then
  PYTHON="$SCRIPT_DIR/.venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
  echo "Virtual environment not found. Setting up .venv and installing requirements..."
  python3 -m venv "$SCRIPT_DIR/.venv"
  "$SCRIPT_DIR/.venv/bin/pip" install -r "$SCRIPT_DIR/requirements.txt"
  PYTHON="$SCRIPT_DIR/.venv/bin/python"
else
  echo "Python 3 is required but was not found in PATH." >&2
  exit 1
fi

exec "$PYTHON" main.py "$@"
