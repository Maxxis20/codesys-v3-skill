#!/usr/bin/env bash
# tests.sh <host> [lane or test ...] : tune_tests.py, all lanes at the same time (each has its own copy of a loop); records in results/
# A name must not run beside its own lane: they would share a copy. User and password in CDS_PLC_USER and CDS_PLC_PASSWORD.
# A lane that lost its connection runs once more. Exit code 3: lost again, that lane is not judged.
cd "$(dirname "$0")"; h=$1; shift; t=$(mktemp -d); trap 'rm -rf "${t:?}"' EXIT
[ "$(cat src/* | shasum)" = "$(cat .loaded 2>/dev/null)" ] || { echo "the sources are not what was loaded last: ./build.sh load first" >&2; exit 2; }
../../scripts/loaded.sh "$h" . || exit
[ $# -gt 0 ] || set -- 1 2 3 4 5 6 7 8 9
python3 ../../scripts/stamp.py . || exit 2
lane() { uv run -q ../../scripts/opcua.py "$h" --bench test tune_tests.py "_$1" > "$t/$1" 2>&1; echo $? > "$t/$1.rc"; }
for l in "$@"; do lane "$l" & sleep 0.5; done; wait
for l in "$@"; do [ "$(cat "$t/$l.rc")" != 3 ] || { echo "lane $l lost its connection: repeated once"; grep -E "  (FAIL|ERROR) " "$t/$l" | grep -v "not judged" >> "$t/$l.before"; lane "$l" & }; done; wait
rc=0; for l in "$@"; do echo "--- $l"; python3 results.py "$t/$l"; r=$(cat "$t/$l.rc"); [ "$r" -le $rc ] || rc=$r; if [ -s "$t/$l.before" ]; then echo "failed before the loss:"; cut -c1-400 "$t/$l.before"; [ $rc != 0 ] || rc=1; fi; done
nj=; for l in "$@"; do [ "$(cat "$t/$l.rc")" != 3 ] || nj="$nj$l "; done
echo "$(cat "$t"/* | grep -c '  PASS$') tests passed, $(cat "$t"/*.before 2>/dev/null | grep -c .) failed before a lost connection, $# lanes, NOT JUDGED (connection lost): ${nj:-none}, exit code $rc"; exit $rc
