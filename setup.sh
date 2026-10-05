#!/usr/bin/env bash
# Initialize virtual environment and install/update all requirements
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [[ ! -d "$SCRIPT_DIR/.venv" ]]; then
  echo "Creating virtual environment in $SCRIPT_DIR/.venv..."
  python3 -m venv "$SCRIPT_DIR/.venv"
fi

echo "Installing dependencies from requirements.txt..."
"$SCRIPT_DIR/.venv/bin/pip" install -r "$SCRIPT_DIR/requirements.txt"

echo "Setup completed successfully."
