#!/usr/bin/env bash
# build.sh lib | new | load : the library; the demo project from nothing with that library; demo sources and pages into the PLC
set -euo pipefail; cd "$(dirname "$0")"; S=../../scripts
case "${1:-}" in
  lib)  python3 check_defaults.py; t=$(mktemp -d); trap 'rm -rf "$t"' EXIT; python3 $S/st2cds.py lib "$t"; $S/cds.sh job faceplates.py "objects.json=$t/objects.json" ;;
  new)  $S/cds.sh new devlib; $S/cds.sh job project.py ;;
  load) python3 gen.py; $S/cds.sh up demo page.gen.py ;;
  *) sed -n 2p "$0"; exit 2 ;;
esac
