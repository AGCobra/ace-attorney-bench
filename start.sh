#!/usr/bin/env bash
# Start the Ace Attorney Bench web UI and open it in your browser.
#   ./start.sh              # http://127.0.0.1:8765
#   PORT=9000 ./start.sh    # another port
#   ./start.sh --no-open    # don't open a browser window
set -euo pipefail
cd "$(dirname "$0")"
PORT="${PORT:-8765}"

command -v python3 >/dev/null 2>&1 || { echo "python3 is not installed."; exit 1; }
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' \
  || { echo "Python 3.10 or newer is required."; exit 1; }
python3 -c 'import PIL' 2>/dev/null \
  || { echo "Pillow is required for images. Install it with:  python3 -m pip install pillow"; exit 1; }
if [ -z "${OPENROUTER_API_KEY:-}" ] && ! grep -qs '^OPENROUTER_API_KEY=' .env; then
  echo "Note: no OpenRouter key found (set OPENROUTER_API_KEY or add it to .env). You can still browse past runs."
fi
[ -f data/benchmark.jsonl ] || { echo "Building the benchmark data…"; python3 -m aabench build; }

OPEN="--open"
if [ "${1:-}" = "--no-open" ]; then OPEN=""; shift; fi
exec python3 -m aabench.webui --port "$PORT" $OPEN "$@"
