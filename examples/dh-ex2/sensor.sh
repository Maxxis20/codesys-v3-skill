#!/usr/bin/env bash
# sensor.sh <host> [folder with other sources] : a project of its own with src/ and the bench sensor/sensor.st, then sensor/sensor_tests.py. It replaces the program on the PLC
set -euo pipefail; cd "$(dirname "$0")"; S=../../scripts; b=${2:-src}
t=$(mktemp -d); trap 'rm -rf "${t:?}"' EXIT; mkdir "$t/src" "$t/out"; cp "$b"/*.st "$b"/*.json sensor/sensor.st "$t/src"
python3 sensor/put.py "$t/src"
$S/cds.sh new dhsens; $S/cds.sh up "$t/src"; sleep 3
for i in 1 2 3; do uv run -q $S/opcua.py "$1" --bench test sensor/sensor_tests.py "test_${i}_" > "$t/out/$i" 2>&1 & done; wait
grep -hv ' of 1 passed' "$t"/out/*; n=$(cat "$t"/out/* | grep -c '  PASS$') || true; echo "$n of 3 passed"; [ "$n" = 3 ]
