#!/usr/bin/env bash
# pages.sh <host> : dark.steps and light.steps in two browsers at the same time. User and password in CDS_PLC_USER and CDS_PLC_PASSWORD
cd "$(dirname "$0")"; t=$(mktemp -d); trap 'rm -rf "${t:?}"' EXIT; rc=0
for s in dark light; do (uv run -q ../../scripts/webvisu.py "$1" 1600x900 $s.steps --bench --login > "$t/$s" 2>&1; echo $? > "$t/$s.rc") & sleep 0.5; done; wait
for s in dark light; do echo "--- $s"; cat "$t/$s"; r=$(cat "$t/$s.rc"); [ "$r" -le $rc ] || rc=$r; done; exit $rc
