#!/usr/bin/env bash
# loaded.sh <host> <folder> : is the program in the PLC the one that was built last, with the library in <folder>/.library? Reads LibInfo.sDevLib (library_info of win/cdslib.py) and stops with 2 when it names another library or other sources of it, 3 when the PLC does not answer
S=$(cd "$(dirname "$0")" && pwd)
for k in 1 2 3; do x=$(uv run -q "$S/opcua.py" "$1" read LibInfo.sDevLib 2>&1) && { python3 "$S/stamp.py" loaded "$2" "$x" || exit 2; echo "${x#* = }: loaded"; exit 0; }; sleep 2; done
echo "loaded.sh: ${x: -300}" >&2; case "$x" in *Bad*) exit 2 ;; esac; exit 3
