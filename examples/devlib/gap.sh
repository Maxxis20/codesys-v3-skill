#!/usr/bin/env bash
# gap.sh <host> : a project of its own that replaces the program on the PLC, then gap/gap_tests.py: five tests at the same time, then the one of the buttons (two minutes)
set -euo pipefail; cd "$(dirname "$0")"; S=../../scripts
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT; $S/cds.sh new devgap; date '+%Y-%m-%d %H:%M'; $S/cds.sh job gap/project.py | grep -E '^library (in use: DevLib|sources: )' | tee "$t/.library"; cp gap/gap.st "$t"; $S/cds.sh up "$t"; sleep 3; $S/loaded.sh "$1" "$t"; rm "$t"/*
for i in 1 2 3 4 5; do uv run -q $S/opcua.py "$1" --bench test gap/gap_tests.py "test_${i}_" > "$t/$i" 2>&1 & done; wait
uv run -q $S/opcua.py "$1" --bench test gap/gap_tests.py test_6_ > "$t/6" 2>&1 || true
grep -hv ' of 1 passed' "$t"/*; n=$(cat "$t"/* | grep -c '  PASS$') || true; echo "$n of 6 passed"; [ "$n" = 6 ]
