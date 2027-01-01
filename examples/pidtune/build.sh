#!/usr/bin/env bash
# build.sh new | check | load : the project from nothing (the library DevLib must be installed: ../devlib/build.sh lib); sources and build only;
# sources and, if they changed, pages into the soft PLC (rm .pages: pages in any case)
set -euo pipefail; cd "$(dirname "$0")"; S=../../scripts
case "${1:-}" in
  new)   rm -f .loaded .pages; $S/cds.sh new pidtune; $S/cds.sh job project.py ;;
  check) python3 gen.py; $S/cds.sh sources src; $S/cds.sh build ;;
  load)  rm -f .loaded; python3 gen.py; $S/cds.sh job project.py | grep -E '^library (in use: DevLib|sources: )' | tee .library; n=$(grep -v '^ONLY' page.gen.py | cat - ../../scripts/win/visu.py | shasum | cut -c1-40)          # the pages take minutes: only when they changed
         if [ "$n" = "$(cat .pages 2>/dev/null)" ]; then $S/cds.sh up src; else rm -f .pages; $S/cds.sh up src page.gen.py; echo "$n" > .pages; fi; cat src/* | shasum > .loaded ;;
  *) sed -n 2,3p "$0"; exit 2 ;;
esac
