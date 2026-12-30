#!/usr/bin/env bash
# gap.sh <host> : a project of its own with src/ and the bench gap/gap.st, then gap/gap_tests.py. It replaces the program on the PLC
# With a second argument, a folder: the sources of that folder instead of src
set -euo pipefail; cd "$(dirname "$0")"; S=../../scripts; b=${2:-src}
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT; cp "$b"/*.st "$b"/*.json gap/gap.st "$t"; sed -i.bak 's/^PROGRAM PLC_PRG$/PROGRAM DH_ALL/' "$t/20_controllers.st"; rm "$t"/*.bak
echo "$(date +%F), sources $(cat "$b"/* | shasum | cut -c1-10) (cat src/* | shasum), soft PLC Control Win V3 x64"
$S/cds.sh new dhgap; $S/cds.sh up "$t"; sleep 3; rm "$t"/*
uv run -q $S/opcua.py "$1" --bench test gap/gap_tests.py test_0_
for i in 1 2 3; do uv run -q $S/opcua.py "$1" --bench test gap/gap_tests.py "test_${i}_" > "$t/$i" 2>&1 & done; wait
for i in 4 5 6; do uv run -q $S/opcua.py "$1" --bench test gap/gap_tests.py "test_${i}_" > "$t/$i" 2>&1 & done; wait
grep -hv ' of 1 passed' "$t"/*; n=$(cat "$t"/* | grep -c '  PASS$') || true; echo "$n of 6 passed"; [ "$n" = 6 ]
