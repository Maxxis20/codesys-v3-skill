#!/usr/bin/env bash
# build.sh lib | new | load : the library; the demo project from nothing with that library; demo sources and pages into the PLC
set -euo pipefail; cd "$(dirname "$0")"; S=../../scripts
case "${1:-}" in
  lib)  python3 check_defaults.py; t=$(mktemp -d); trap 'rm -rf "$t"' EXIT; python3 $S/st2cds.py lib "$t"; cat lib/*.st | shasum -a 256 | cut -c1-16 > "$t/sources.txt"; $S/cds.sh job faceplates.py "objects.json=$t/objects.json" "sources.txt=$t/sources.txt" ;;
  new)  $S/cds.sh new devlib; $S/cds.sh job project.py ;;
  load) rm -f .loaded; python3 gen.py; $S/cds.sh job project.py | grep -E '^library (in use: DevLib|sources: )' > .library; cat .library; $S/cds.sh up demo page.gen.py; cat demo/* | shasum > .loaded ;;
  *) sed -n 2p "$0"; exit 2 ;;
esac
