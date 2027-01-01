#!/usr/bin/env bash
# restart.sh <host> : what survives a restart of the soft PLC (its Windows service). Results on the screen
cd "$(dirname "$0")"; S=../../scripts; set -e; python3 $S/stamp.py .; $S/loaded.sh "$1" .
uv run -q $S/opcua.py "$1" --bench test restart_1.py; $S/cds.sh plc start
for i in 1 2 3 4 5 6 7 8; do sleep 2; perl -e 'alarm 15; exec @ARGV' uv run -q $S/opcua.py "$1" read G.nCycle 2>/dev/null && break; done
uv run -q $S/opcua.py "$1" --bench test restart_2.py
