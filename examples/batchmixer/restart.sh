#!/usr/bin/env bash
# restart.sh <host> [A|B|C|D|E|F ...] : stops and starts the soft PLC once for each round of four lanes. User and password as for tests.sh
set -euo pipefail; cd "$(dirname "$0")"; h=$1; shift; S=../../scripts; t=$(mktemp -d); trap 'rm -rf "${t:?}"' EXIT
[ "$(cat src/* | shasum)" = "$(cat .loaded 2>/dev/null)" ] || { echo "the sources are not what was loaded last: ./build.sh load first" >&2; exit 2; }
../../scripts/loaded.sh "$h" .
[ $# -gt 0 ] || set -- A B C D E F
half() { for l in 1 2 3 4; do (uv run -q $S/opcua.py "$h" --bench test restart_tests.py "$1_$2_L$l" > "$t/$1$2$l" 2>&1 && c=0 || c=$?; echo $c > "$t/$1$2$l.rc") & sleep 0.5; done; wait; }
for r in "$@"; do
  half "$r" before; for l in 1 2 3 4; do [ "$(cat "$t/${r}before$l.rc")" = 0 ] || { cat "$t/${r}before$l"; exit 1; }; done
  $S/cds.sh plc start > /dev/null
  for i in $(seq 20); do sleep 3; uv run -q $S/opcua.py "$h" read G.nCycle > /dev/null 2>&1 && break; done
  half "$r" after
done
rc=0; for r in "$@"; do for l in 1 2 3 4; do python3 results.py "$t/${r}after$l"; c=$(cat "$t/${r}after$l.rc"); [ "$c" -le $rc ] || rc=$c; done; done
echo "exit code $rc"; exit $rc
