#!/usr/bin/env bash
# Kullanım: ./buildzipper.sh upload --version 1.2.0 --windows ~/Builds/Windows --mac ~/Builds/Oyun.app
DIR="$(cd "$(dirname "$0")" && pwd)"
if [ ! -x "$DIR/.venv/bin/python" ]; then
    echo "Önce kurulumu çalıştırın: bash setup.sh" >&2
    exit 1
fi
PYTHONPATH="$DIR${PYTHONPATH:+:$PYTHONPATH}" exec "$DIR/.venv/bin/python" -m buildzipper "$@"
