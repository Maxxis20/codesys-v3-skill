#!/usr/bin/env bash
# restart.sh <host> : T12 and G8, stops and starts the soft PLC in a test. User and password as for tests.sh
set -euo pipefail; cd "$(dirname "$0")"; S=../../scripts; t=$(mktemp); trap 'rm -f "${t:?}"' EXIT
[ "$(cat src/* | shasum)" = "$(cat .loaded 2>/dev/null)" ] || { echo "the sources are not what was loaded last: ./build.sh load first" >&2; exit 2; }
../../scripts/loaded.sh "$1" .
uv run -q $S/opcua.py "$1" --bench test restart_tests.py before
$S/cds.sh plc start
for i in $(seq 20); do sleep 2; uv run -q $S/opcua.py "$1" read G.nCycle >/dev/null 2>&1 && break; done
rc=0; uv run -q $S/opcua.py "$1" --bench test restart_tests.py after > "$t" 2>&1 || rc=$?
python3 results.py "$t"; exit $rc
