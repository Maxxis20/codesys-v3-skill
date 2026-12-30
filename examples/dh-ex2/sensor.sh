#!/usr/bin/env bash
# sensor.sh <host> [folder with other sources] : a project of its own with src/ and the bench of sensor/make.py, then sensor/sensor_tests.py, about 2 minutes. It replaces the program on the PLC
set -euo pipefail; cd "$(dirname "$0")"; S=../../scripts; b=${2:-src}
t=$(mktemp -d); trap 'rm -rf "${t:?}"' EXIT; cp "$b"/*.st "$b"/*.json "$t"
echo "$(date +%F), sources $(cat "$b"/* | shasum | cut -c1-10) (cat src/* | shasum), soft PLC Control Win V3 x64"
python3 sensor/put.py "$t"; python3 sensor/make.py "$t/sensor.st"
$S/cds.sh new dhsens; $S/cds.sh up "$t"; sleep 3
uv run -q $S/opcua.py "$1" --bench test sensor/sensor_tests.py
