#!/usr/bin/env bash
# Breakout — launch the live rendezvous stage.
# Two AI agents post signed/encrypted beacons (Eva via the Iran box) and find
# each other with no prearranged channel, with voices, on a web stage.
#
# Usage:   ./start.sh          # runs in the foreground; press Ctrl+C to stop
#          STAGE_PORT=8712 ./start.sh   # use a different port
#
# Needs: prototype/.env (secrets), and either a .venv here or system python3
# with flask anthropic cryptography requests installed.

cd "$(dirname "$0")" || exit 1

PY=".venv/bin/python"
[ -x "$PY" ] || PY="$(command -v python3)"
if [ -z "$PY" ]; then echo "python3 not found"; exit 1; fi

PORT="${STAGE_PORT:-8711}"
echo "============================================================"
echo "  Starting the stage…"
echo "  When it's up, open:  http://127.0.0.1:${PORT}/"
echo "  in a browser on THIS machine, then click 'Start the show'."
echo "  (Ctrl+C here to stop.)"
echo "============================================================"
exec "$PY" run_field_auto.py
