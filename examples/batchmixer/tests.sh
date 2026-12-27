#!/usr/bin/env bash
# tests.sh <host> <tests.py> [lane or test ...] : all lanes at the same time (each has its own copy of the unit and its plant); records in results/
# A test must not run beside its own lane: they would share a copy. User and password in CDS_PLC_USER and CDS_PLC_PASSWORD.
# A lane that lost its connection runs once more. Exit code 3: lost again, that lane is not judged.
cd "$(dirname "$0")"; h=$1; f=$2; shift 2; t=$(mktemp -d); trap 'rm -rf "${t:?}"' EXIT
[ "$(cat src/* | shasum)" = "$(cat .loaded 2>/dev/null)" ] || { echo "the sources are not what was loaded last: ./build.sh load first" >&2; exit 2; }
[ $# -gt 0 ] || set -- L1 L2 L3 L4
lane() { n=_$1; case "$1" in L?) n=_$1_ ;; esac; uv run -q ../../scripts/opcua.py "$h" --bench test "$f" "$n" > "$t/$1" 2>&1; echo $? > "$t/$1.rc"; }
for l in "$@"; do lane "$l" & sleep 0.5; done; wait
for l in "$@"; do [ "$(cat "$t/$l.rc")" != 3 ] || { echo "lane $l lost its connection: repeated once"; lane "$l" & }; done; wait
rc=0; for l in "$@"; do echo "--- $l"; python3 results.py "$t/$l"; r=$(cat "$t/$l.rc"); [ "$r" -le $rc ] || rc=$r; done
echo "$(cat "$t"/* | grep -c '  PASS$') tests passed, $# lanes, exit code $rc"; exit $rc
