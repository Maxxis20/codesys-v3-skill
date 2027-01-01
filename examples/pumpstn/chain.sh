#!/usr/bin/env bash
# chain.sh <host> [N1|N2|N3|F1] : chain_tests.py; records in results/. User and password as for tests.sh
cd "$(dirname "$0")"; h=$1; shift; t=$(mktemp); trap 'rm -f "$t"' EXIT; rc=0
[ "$(cat src/* | shasum)" = "$(cat .loaded 2>/dev/null)" ] || { echo "the sources are not what was loaded last: ./build.sh load first" >&2; exit 2; }
../../scripts/loaded.sh "$h" . || exit
uv run -q ../../scripts/opcua.py "$h" --bench test chain_tests.py "$@" > "$t" 2>&1 || rc=$?
python3 results.py "$t"; exit $rc
