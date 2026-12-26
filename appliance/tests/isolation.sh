#!/bin/sh
# Tests the running demo from the outside: the core must have no way out, and the gateway must hold the logins.
# Start it first with ./demo.sh --standin
set -eu
cd "$(dirname "$0")/.."
inside() { docker compose exec -T "$@"; }
connect='import socket,sys; socket.create_connection((sys.argv[1], int(sys.argv[2])), 3)'
failed=0
expect() { # yes|no, description, command...
  want=$1; what=$2; shift 2
  if "$@" >/dev/null 2>&1; then got=yes; else got=no; fi
  if [ "$got" = "$want" ]; then echo "ok    $what"; else echo "FAIL  $what"; failed=1; fi
}
# The two "can" lines show that the test itself works, so a "can't" means something.
expect yes "the core can reach the gateway"            inside core python -c "$connect" gateway 8070
expect yes "the gateway can reach Workday"             inside gateway python -c "$connect" mock-workday 8081
expect no  "the core can't reach Workday"              inside core python -c "$connect" mock-workday 8081
expect no  "the core can't reach Workday by address"   inside core python -c "$connect" "$(inside gateway python -c 'import socket; print(socket.gethostbyname("mock-workday"))')" 8081
expect no  "the core can't reach the internet"         inside core python -c "$connect" 1.1.1.1 443
expect no  "the core can't look up internet names"     inside core python -c "import socket; socket.gethostbyname('example.com')"
expect no  "the core holds no Workday or ServiceNow login" inside core sh -c 'env | grep -E "WORKDAY|SERVICENOW"'
expect no  "the core publishes no port"                sh -c 'docker compose port core 8080 | grep -E ":[1-9]"'
expect no  "the core can't change its own program"     inside core touch /app/appliance/src/x
expect no  "the stored data can't be read without the key" inside core python -c "import sqlite3; sqlite3.connect('/app/appliance/data/appliance.db').execute('select count(*) from sqlite_master')"
if docker compose ps --services 2>/dev/null | grep -qx model; then  # only with --chat
  try='bash -c'
  expect yes "the model can reach the core" inside model $try 'exec 3<>/dev/tcp/core/8080'
  expect no  "the model can't reach the internet"       inside model timeout 5 $try 'exec 3<>/dev/tcp/1.1.1.1/443'
  expect no  "the model can't reach Workday"            inside model timeout 5 $try 'exec 3<>/dev/tcp/mock-workday/8081'
  expect no  "the model can't change its own files"     inside model touch /models/x
fi
exit $failed
