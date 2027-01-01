#!/usr/bin/env bash
# tests.sh <host> <tests.py> [lane or test ...] : all lanes at the same time (each has its own copy of the unit and its plant); records in results/
# A test must not run beside its own lane: they would share a copy. User and password in CDS_PLC_USER and CDS_PLC_PASSWORD.
# A lane that lost its connection runs again, up to four times; what it had shown before the loss is printed. Exit code 3: lost each time, not judged.
cd "$(dirname "$0")"; h=$1; f=$2; shift 2; t=$(mktemp -d); trap 'rm -rf "${t:?}"' EXIT
[ "$(cat src/* | shasum)" = "$(cat .loaded 2>/dev/null)" ] || { echo "the sources are not what was loaded last: ./build.sh load first" >&2; exit 2; }
../../scripts/loaded.sh "$h" . || exit
[ $# -gt 0 ] || set -- L1 L2 L3 L4
lane() { n=_$1; case "$1" in L?) n=_$1_ ;; esac; uv run -q ../../scripts/opcua.py "$h" --bench test "$f" "$n" > "$t/$1" 2>&1; echo $? > "$t/$1.rc"; }
for l in "$@"; do lane "$l" & sleep 0.5; done; wait
lost() { [ "$(cat "$t/$1.rc")" = 3 ] || grep -q 'No route to host' "$t/$1"; }
for k in 1 2 3 4; do for l in "$@"; do ! lost "$l" || { echo "lane $l lost its connection, repeat $k. Before the loss: $(grep -c '  PASS$' "$t/$l") passed, failed: $(grep -E '^test_.* (FAIL|ERROR) ' "$t/$l" | cut -c1-300 | tee -a "$t/before" | grep . || echo none)"; lane "$l" & }; done; wait; done
rc=0; for l in "$@"; do echo "--- $l"; python3 results.py "$t/$l"; r=$(cat "$t/$l.rc"); [ "$r" -le $rc ] || rc=$r; done
n=0; [ ! -s "$t/before" ] || { n=$(grep -c . "$t/before"); echo "failed before a lost connection:"; cat "$t/before"; [ $rc != 0 ] || rc=1; }
nj=; for l in "$@"; do [ "$(cat "$t/$l.rc")" != 3 ] || nj="$nj$l "; done
echo "$(cat "$t"/* | grep -c '  PASS$') tests passed, $n failed before a lost connection, $# lanes, NOT JUDGED (connection lost): ${nj:-none}, exit code $rc"; exit $rc
