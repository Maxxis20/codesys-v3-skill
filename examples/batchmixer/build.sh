#!/usr/bin/env bash
# build.sh new | check | load : the project from nothing (the library DevLib must be installed: ../devlib/build.sh lib installs the version of this
# repository, a new project takes the newest one installed; the records here are of DevLib 2.2.0); sources and build only; full download of the sources and, if they changed, of the pages (rm .pages: pages in any case)
set -euo pipefail; cd "$(dirname "$0")"; S=../../scripts
case "${1:-}" in
  new)   $S/cds.sh new batchmixer; $S/cds.sh job project.py; rm -f .pages ;;
  check) python3 gen.py; python3 check.py; $S/cds.sh sources src; $S/cds.sh build ;;
  load)  rm -f .loaded; python3 gen.py; python3 check.py; $S/cds.sh job project.py | grep -E '^library (in use: DevLib|sources: )' | tee .library; p=(); n=none
         if [ -f page.gen.py ]; then n=$(grep -v "^ONLY" page.gen.py | cat - ../../scripts/win/visu.py | shasum | cut -c1-40); [ "$n" = "$(cat .pages 2>/dev/null)" ] && [ -z "${PAGES:-}" ] || p=(page.gen.py); fi
         rm -f .pages; $S/cds.sh up src ${p[@]+"${p[@]}"}; echo "$n" > .pages; cat src/* | shasum > .loaded ;;
  *) sed -n 2,3p "$0"; exit 2 ;;
esac
