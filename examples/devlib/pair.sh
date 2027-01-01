#!/usr/bin/env bash
# pair.sh <host> : 1.0.13 beside the library in use and the plain law of a PID in one task: a project of its own that replaces the program on the PLC, then pair/pair_tests.py, the replay in four lanes; about three minutes
# User and password in CDS_PLC_USER and CDS_PLC_PASSWORD. A part whose connection was lost runs again, up to three times
set -euo pipefail; cd "$(dirname "$0")"; S=../../scripts; h=$1
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT; $S/cds.sh new devpair; date '+%Y-%m-%d %H:%M'; $S/cds.sh job pair/project.py | grep -E '^library (in use: DevLib|sources: )' | tee "$t/.library"; echo 'POld: 1.0.13, sources pair/1*.st to 5*.st. PNew: the library in use, named above. PPl: the plain law. The port (pair/port.py) models 1.0.13, 2.0.0, 2.1.0, 2.2.0 and 2.3.0'; mkdir "$t/st"; cp pair/*.st "$t/st"; $S/cds.sh up "$t/st"; sleep 3; $S/loaded.sh "$h" "$t"
one() { local k r=0; for k in 1 2 3; do r=0; uv run -q $S/opcua.py "$h" --bench test pair/pair_tests.py "$1" > "$t/$1" 2>&1 || r=$?; [ $r = 3 ] || break; echo "$1: connection lost, try $k" >> "$t/lost"; sleep 2; done; echo $r > "$t/$1.rc"; }
one test_rows
for l in 0 1 2 3; do (for k in 0 1 2 3 4 5 6 7; do one test_play_$l$k; done) & done; wait
cat "$t/test_rows"; cat "$t"/test_play_?? | grep -E '^play lane|CONVERSION|^MISS|^left out|^AssertionError' || true; [ ! -f "$t/lost" ] || cat "$t/lost"
n=$(cat "$t"/*.rc | grep -c '^0$') || true; echo "$n of 33 parts passed"; [ "$n" = 33 ]
