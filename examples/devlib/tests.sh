#!/usr/bin/env bash
# tests.sh <host> [lane ...] : devlib_tests.py, all lanes at the same time (different devices, one connection each); records in results/
# User and password in CDS_PLC_USER and CDS_PLC_PASSWORD. A lane that lost its connection runs again, up to four times; what it had shown before the loss is printed. Exit code 3: lost each time, that lane is not judged.
cd "$(dirname "$0")"; h=$1; shift; t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
[ $# -gt 0 ] || set -- TM1 TM2 TM3 TV1 TA1 TP1 TS1 TS2 TS3 TS4 TS5 TS6 TS7 TW1 TW2 TP2 PLANT
python3 ../../scripts/stamp.py . || exit 2
../../scripts/loaded.sh "$h" . || exit
lane() { uv run -q ../../scripts/opcua.py "$h" --bench test devlib_tests.py "test_$1_" > "$t/$1" 2>&1; echo $? > "$t/$1.rc"; }
for l in "$@"; do lane "$l" & done; wait
lost() { [ "$(cat "$t/$1.rc")" = 3 ] || grep -q 'No route to host' "$t/$1"; }
for k in 1 2 3 4; do for l in "$@"; do ! lost "$l" || { echo "lane $l lost its connection, repeat $k. Before the loss: $(grep -c '  PASS$' "$t/$l") passed, failed: $(grep -E '^test_.* (FAIL|ERROR) ' "$t/$l" | cut -c1-300 | grep . || echo none)"; grep -E '^test_.* (FAIL|ERROR) ' "$t/$l" | grep -v 'No route to host' >> "$t/$l.before"; lane "$l" & }; done; wait; done
rc=0; for l in "$@"; do echo "--- $l"; python3 results.py "$t/$l" | tee -a "$t/seen"; r=$(cat "$t/$l.rc"); [ "$r" -le $rc ] || rc=$r; done
for l in "$@"; do [ ! -s "$t/$l.before" ] || { echo "FAILED BEFORE A LOST CONNECTION, whatever the repeat says:"; cat "$t/$l.before"; [ $rc != 0 ] || rc=1; }; done
nj=; for l in "$@"; do [ "$(cat "$t/$l.rc")" != 3 ] || nj="$nj$l "; done
echo "$(grep -c '  PASS$' "$t/seen") tests passed, $(cat "$t"/*.before 2>/dev/null | grep -c .) failed before a lost connection, $(grep -c '  KNOWN FAULT ' "$t/seen") known faults, $# lanes, NOT JUDGED (connection lost): ${nj:-none}, exit code $rc"; exit $rc
