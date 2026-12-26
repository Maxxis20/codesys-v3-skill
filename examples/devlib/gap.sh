#!/usr/bin/env bash
# gap.sh <host> : a project of its own that replaces the program on the PLC, then gap/gap_tests.py, its five tests at the same time (a minute)
set -euo pipefail; cd "$(dirname "$0")"; S=../../scripts
$S/cds.sh new devgap; $S/cds.sh job gap/project.py; t=$(mktemp -d); trap 'rm -rf "$t"' EXIT; cp gap/gap.st "$t"; $S/cds.sh up "$t"; sleep 3; rm "$t"/*
for i in 1 2 3 4 5; do uv run -q $S/opcua.py "$1" --bench test gap/gap_tests.py "test_${i}_" > "$t/$i" 2>&1 & done; wait
grep -hv ' of 1 passed' "$t"/*; n=$(cat "$t"/* | grep -c '  PASS$') || true; echo "$n of 5 passed"; [ "$n" = 5 ]
