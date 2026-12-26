#!/bin/sh
# Starts the appliance demo from the beginning. The mock Workday forgets changes when it stops, so the core starts fresh too.
#   ./demo.sh             with the ServiceNow developer instance in .env
#   ./demo.sh --standin   with a simulated ServiceNow
#   ./demo.sh --chat      adds typed questions, answered with a local AI model (can go with --standin)
#   ./demo.sh --gpu       the same, using an NVIDIA graphics card
#   ./demo.sh --stop      stops it and deletes its data, but keeps the downloaded model
set -eu
cd "$(dirname "$0")"

standin='' chat='' gpu='' stop=''
for arg in "$@"; do
  case "$arg" in
    --standin) standin=1 ;;
    --chat) chat=1 ;;
    --gpu) chat=1 gpu=1 ;;
    --stop) stop=1 ;;
    *) echo "Usage: ./demo.sh [--standin] [--chat | --gpu] | --stop" >&2; exit 2 ;;
  esac
done

if [ ! -f .env ]; then
  (umask 077; sed "s/^GATEWAY_TOKEN=.*/GATEWAY_TOKEN=$(od -An -N32 -tx1 /dev/urandom | tr -d ' \n')/" .env.example > .env)
  echo "Created .env."
fi
setting() { sed -n "s/^$1=//p" .env | tail -1; }

clear_demo() { docker compose -f compose.yaml -f compose.standin.yaml down --volumes --remove-orphans; }
if [ -n "$stop" ]; then
  clear_demo
  exit
fi

set -- -f compose.yaml
if [ -n "$standin" ]; then
  set -- "$@" -f compose.standin.yaml
elif [ -z "$(setting SERVICENOW_PASSWORD)" ] || [ "$(setting SERVICENOW_URL)" = https://dev000000.service-now.com ]; then
  echo "Add your ServiceNow instance to appliance/.env first, or use --standin." >&2
  exit 1
fi
if [ -n "$chat" ]; then
  set -- "$@" -f compose.chat.yaml
  [ -z "$gpu" ] || set -- "$@" -f compose.gpu.yaml
  # Small enough for a computer without a graphics card, or larger with one. Set CHAT_MODEL in .env to use another.
  if [ -z "${CHAT_MODEL:-$(setting CHAT_MODEL)}" ]; then
    . ./models.env
    if [ -n "$gpu" ]; then CHAT_MODEL=$GPU_MODEL CHAT_MODEL_DIGEST=$GPU_DIGEST; else CHAT_MODEL=$SMALL_MODEL CHAT_MODEL_DIGEST=$SMALL_DIGEST; fi
    export CHAT_MODEL CHAT_MODEL_DIGEST
  fi
  docker volume create appliance-models > /dev/null
  docker compose "$@" run --rm --no-deps model-download
fi

clear_demo
docker compose "$@" up --build --wait --wait-timeout 300 --remove-orphans
echo "Appliance     http://localhost:8080"
echo "Mock Workday  http://localhost:8081"
[ -z "$standin" ] || echo "ServiceNow    http://localhost:8082 (simulated)"
