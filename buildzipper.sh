#!/usr/bin/env bash
# Usage: ./buildzipper.sh upload --version 1.2.0 --windows ~/Builds/Windows --mac ~/Builds/MyGame.app
#        ./buildzipper.sh godot --project ~/Projects/MyGame
#        ./buildzipper.sh init | auth | check
DIR="$(cd "$(dirname "$0")" && pwd)"
if [ ! -x "$DIR/.venv/bin/python" ]; then
    echo "Run the setup first: bash setup.sh" >&2
    exit 1
fi
PYTHONPATH="$DIR${PYTHONPATH:+:$PYTHONPATH}" exec "$DIR/.venv/bin/python" -m buildzipper "$@"
