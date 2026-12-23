#!/bin/sh
# One command: scripts/start.sh [company ids, all if none]
# Sets up what is missing and starts everything. Then talk to the agent on http://localhost:8080
set -e; cd "$(dirname "$0")/.."; mkdir -p data
[ -d .venv ] || { python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt; }
[ -x bin/llama-server ] || scripts/build_native.sh
scripts/download_models.sh
if ! curl -sf localhost:8090/health >/dev/null; then scripts/llm.sh > data/llm.log 2>&1 & L=$!; trap 'kill $L 2>/dev/null' EXIT INT TERM; until curl -sf localhost:8090/health >/dev/null; do kill -0 $L || { tail -5 data/llm.log; exit 1; }; sleep 1; done; fi
echo "Preparing the companies. The first start takes some minutes. When READY appears, open http://localhost:8080"
VOICE_ONLY="$*" .venv/bin/python -m voiceagent.server
