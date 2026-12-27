#!/usr/bin/env bash
# tests.sh <host> [lane ...] : devlib_tests.py, all lanes at the same time (different devices, one connection each); records in results/
# User and password in CDS_PLC_USER and CDS_PLC_PASSWORD. A lane that lost its connection runs once more. Exit code 3: it was lost again, that lane is not judged.
cd "$(dirname "$0")"; h=$1; shift; t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
[ $# -gt 0 ] || set -- TM1 TM2 TM3 TV1 TA1 TP1 TP2 PLANT
python3 ../../scripts/stamp.py . || exit 2
lane() { uv run -q ../../scripts/opcua.py "$h" --bench test devlib_tests.py "test_$1_" > "$t/$1" 2>&1; echo $? > "$t/$1.rc"; }
for l in "$@"; do lane "$l" & done; wait
for l in "$@"; do [ "$(cat "$t/$l.rc")" != 3 ] || { echo "lane $l lost its connection: repeated once"; lane "$l" & }; done; wait
rc=0; for l in "$@"; do echo "--- $l"; python3 results.py "$t/$l" | tee -a "$t/seen"; r=$(cat "$t/$l.rc"); [ "$r" -le $rc ] || rc=$r; done
echo "$(grep -c '  PASS$' "$t/seen") tests passed, $(grep -c '  KNOWN FAULT ' "$t/seen") known faults, $# lanes, exit code $rc"; exit $rc
