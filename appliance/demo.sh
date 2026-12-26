#!/bin/sh
# Starts the appliance demo.
#   ./demo.sh            with the ServiceNow developer instance in .env
#   ./demo.sh --standin  with a simulated ServiceNow
#   ./demo.sh --stop     stops it and deletes its data
set -eu
cd "$(dirname "$0")"

if [ ! -f .env ]; then
  (umask 077; sed "s/^GATEWAY_TOKEN=.*/GATEWAY_TOKEN=$(od -An -N32 -tx1 /dev/urandom | tr -d ' \n')/" .env.example > .env)
  echo "Created .env."
fi

files="-f compose.yaml"
case "${1:-}" in
  --stop) exec docker compose -f compose.yaml -f compose.standin.yaml down --volumes ;;
  --standin) files="$files -f compose.standin.yaml" ;;
  "")
    if grep -q '^SERVICENOW_PASSWORD=$' .env || grep -q '^SERVICENOW_URL=https://dev000000\.' .env; then
      echo "Add your ServiceNow instance to appliance/.env first, or use --standin." >&2
      exit 1
    fi ;;
  *) echo "Usage: ./demo.sh [--standin | --stop]" >&2; exit 2 ;;
esac

docker compose $files up --build --wait --wait-timeout 180
echo "Appliance     http://localhost:8080"
echo "Mock Workday  http://localhost:8081"
[ "${1:-}" != --standin ] || echo "ServiceNow    http://localhost:8082 (simulated)"
