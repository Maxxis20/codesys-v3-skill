#!/usr/bin/env bash
# slow.sh <host> : a project of its own with src/10_blocks.st and the bench slow/slow.st, then slow_tests.py. It replaces the program on the PLC
# With a second argument, a folder: the blocks of that folder instead of src
set -euo pipefail; cd "$(dirname "$0")"; S=../../scripts; b=${2:-src}
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT; cp "$b/10_blocks.st" slow/slow.st "$t"
echo "$(date +%F), sources $(cat "$b"/* | shasum | cut -c1-10) (cat src/* | shasum), soft PLC Control Win V3 x64"
$S/cds.sh new dhslow; $S/cds.sh up "$t"; sleep 3
uv run -q $S/opcua.py "$1" --bench test slow_tests.py
