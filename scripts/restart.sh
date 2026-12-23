#!/bin/sh
# Restart the voice server only (development helper)
cd "$(dirname "$0")/.."; [ -f data/server.pid ] && kill "$(cat data/server.pid)" 2>/dev/null; sleep 1; mkdir -p data
setsid .venv/bin/python -m voiceagent.server ${1:-config/server.yaml} > data/server.log 2>&1 & echo $! > data/server.pid
for i in $(seq 280); do grep -qaE "READY|Traceback" data/server.log && break; sleep 1; done; grep -aE "READY|Error" data/server.log
