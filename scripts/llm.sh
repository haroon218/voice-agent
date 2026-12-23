#!/bin/sh
# Start the language model: scripts/llm.sh [model] [calls at once] [threads] [port]
# One slot more than calls: it is used for the short look at the closest facts of a large company
cd "$(dirname "$0")/.."; n=$((${2:-2}+1)); mkdir -p data/slots
c=$(nproc); t=$((c>2?c-1:c))  # leave one core free: with every core in use, any other busy program slows the model six times
exec bin/llama-server -m models/${1:-e4}.gguf -np $n -c $((16384*n)) -t ${3:-$t} --port ${4:-8090} --host 127.0.0.1 --jinja --no-webui --cache-ram 0 --slot-save-path data/slots/ --load-mode none --swa-full
