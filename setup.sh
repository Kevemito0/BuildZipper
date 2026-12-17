#!/usr/bin/env bash
# buildZipper setup for macOS / Linux:  bash setup.sh
set -euo pipefail
cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"
if ! command -v "$PYTHON" >/dev/null 2>&1; then
    echo "ERROR: python3 not found. Install Python 3.10 or newer from https://www.python.org/downloads/" >&2
    exit 1
fi
if ! "$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
    echo "ERROR: Python 3.10 or newer is needed (found $("$PYTHON" --version 2>&1))." >&2
    exit 1
fi

echo "[1/3] Creating the Python virtual environment (.venv)..."
"$PYTHON" -m venv .venv

echo "[2/3] Installing the required packages..."
.venv/bin/python -m pip install --upgrade pip >/dev/null
.venv/bin/python -m pip install -r requirements.txt

echo "[3/3] Preparing folders..."
mkdir -p secrets
chmod 700 secrets
chmod +x buildzipper.sh

echo
echo "Setup complete!"
if [ ! -f config.json ] && [ -t 0 ]; then
    read -r -p "Run the setup wizard now (GitHub repo, token, Google Drive)? [Y/n] " answer
    case "${answer:-y}" in
        [Yy]*) ./buildzipper.sh init ;;
        *) echo "You can run it later with: ./buildzipper.sh init" ;;
    esac
else
    echo "Next: ./buildzipper.sh init   (or ./buildzipper.sh check if you already have a config.json)"
fi
