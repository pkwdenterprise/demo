#!/bin/sh
# Runs once in the model-download container, which is the only one that fetches model files.
set -eu
ollama serve > /tmp/ollama.log 2>&1 &
until ollama list > /dev/null 2>&1; do sleep 1; done
if ! ollama show "$CHAT_MODEL" > /dev/null 2>&1; then
  echo "Downloading $CHAT_MODEL. This happens once and can take several minutes."
  ollama pull "$CHAT_MODEL" > /tmp/pull.log 2>&1 || { tail -3 /tmp/pull.log >&2; exit 1; }
fi
# Ollama checks each file against its own checksum. This checks that it is the model that was tested.
found=$(ollama list | awk -v m="$CHAT_MODEL" '$1 == m { print $2 }')
echo "$CHAT_MODEL is ready, version $found."
if [ -n "${CHAT_MODEL_DIGEST:-}" ] && [ "$found" != "$CHAT_MODEL_DIGEST" ]; then
  echo "Expected version $CHAT_MODEL_DIGEST, so the model won't be used." >&2
  exit 1
fi
