#!/usr/bin/env bash
# cds.sh - CODESYS V3 without its window: one CODESYS stays in the desktop session (the "host") and gets its jobs as files.
#   cds.sh start | stop | status      the host
#   cds.sh plc start|stop|status      the soft PLC of that machine (a Windows service); start also restarts it
#   cds.sh put-password               once: the password of the PLC user on stdin goes into a file that only that machine can decrypt
#   cds.sh first-user                 once per PLC: makes its first user, CDS_PLC_USER (default: agent) with that password
#   cds.sh certs                      the certificates of the PLC with their fingerprints, read on that machine: for opcua.py --pin, webvisu.py --pin
#   cds.sh trend-template             once: page Tmpl with one trend, made by hand in the open project, becomes the template of p.trend()
#   cds.sh new <name> | open <name>   project <work>\projects\<name>\<name>.project; new replaces an old one of that name
#   cds.sh sources <folder>           *.st and *.json (SFC, FBD, ladder) into the project; the form: head of st2cds.py
#   cds.sh symbols                    symbol configuration for OPC UA
#   cds.sh build                      code and message list; exit code 1 with errors
#   cds.sh load                       build, FULL download into the soft PLC of that machine, start, boot application
#   cds.sh up <folder> [page.py]      sources, symbols, the operator page (win/visu.py) with login page, load, in one job
#   cds.sh change <folder> | <page.py>   ONLINE CHANGE with sources, or with one page: the PLC goes on, what stays keeps its value
#   cds.sh job <file.py> [name=file ...]   a script of your own, with the functions of win/cdslib.py; the extra files
#                                     lie in the folder FILES there
# CDS_WAIT: seconds a job may take (300). After that the host is ended: a question waits on a screen that nobody sees.
set -euo pipefail
S=$(cd "$(dirname "$0")" && pwd); . "$S/config.sh"; V="$S/vm.sh"; H="$CDS_WORK\\host"; WAIT=${CDS_WAIT:-300}
EXE=${CDS_EXE:-'C:\Program Files\CODESYS 3.5.22.10\CODESYS\Common\CODESYS.exe'}
PROFILE=${CDS_PROFILE:-CODESYS V3.5 SP22 Patch 1}; SERVICE=${CDS_SERVICE:-CODESYS Control Win V3 - x64}
HOSTS="\$p = @(Get-CimInstance Win32_Process -Filter \"Name='CODESYS.exe'\" | ? CommandLine -like '*host.py*')"
usage() { sed -n 2,18p "$0"; exit 2; }
name() { [[ "${1:-}" =~ ^[A-Za-z0-9_-]+$ ]] || { echo "cds.sh: a name of letters, digits, _ and -" >&2; exit 2; }; }
libs() { local f; for f in "$@"; do [ ! -f "$S/win/$f.py" ] || "$V" put "$S/win/$f.py" "$H\\$f.py" >/dev/null; done; }
templates() { local f; for f in "$S"/../templates/*.export "$CDS_HOME"/templates/*.export; do [ ! -f "$f" ] || "$V" put "$f" "$H\\templates\\$(basename "$f")" >/dev/null; done; }
drop() { # drop <local file> <windows path>: PowerShell text that writes the file there (small files, one call for all)
  local d; d=$(psname "$2"); echo "New-Item -ItemType Directory -Force (Split-Path '$d') | Out-Null; [IO.File]::WriteAllBytes('$d', [Convert]::FromBase64String('$(base64 < "$1" | tr -d '\r\n')'))"; }

job() { # job <python text> [name=file ...]: everything travels in one call
  local text=$1 id a t f; shift; id=$(date +%H%M%S)$RANDOM
  t=$(mktemp -d); printf '%s\n' "FILES = r'$H\\files-$id'" "$text" > "$t/job.py"
  { echo "$HOSTS
if(-not \$p){ 'the host is not running: cds.sh start'; exit 3 }"
    for f in cdslib visu; do [ ! -f "$S/win/$f.py" ] || drop "$S/win/$f.py" "$H\\$f.py"; done
    for a in "$@"; do drop "${a#*=}" "$H\\files-$id\\${a%%=*}"; done
    drop "$t/job.py" "$H\\new-$id.py"
    echo "Move-Item '$H\\new-$id.py' '$H\\job-$id.py'; \$t = Get-Date; \$rc = 0
while(-not (Test-Path '$H\\done-$id.txt')){ Start-Sleep -Milliseconds 200
  if(-not (Get-Process -Id \$p[0].ProcessId -ErrorAction SilentlyContinue)){ \$rc = 4; break }
  if(((Get-Date) - \$t).TotalSeconds -gt $WAIT){ Stop-Process -Id \$p[0].ProcessId -Force; \$rc = 5; break } }
Get-Content -Encoding UTF8 '$H\\out-$id.txt' -ErrorAction SilentlyContinue
if(\$rc -eq 4){ 'the host ended during the job' }
if(\$rc -eq 5){ 'HELD: no end after $WAIT s, the host was ended' }
if(\$rc -eq 0 -and (Get-Content '$H\\done-$id.txt') -ne 'ok'){ \$rc = 1 }
Get-ChildItem '$H' -Filter '*-$id*' | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
exit \$rc"; } > "$t/all.ps1"
  local rc=0; "$V" ps - $((WAIT + 30)) < "$t/all.ps1" || rc=$?; rm -rf "$t"; return $rc
}

case "${1:-}" in
  start)
    if "$V" ps "$HOSTS
if(\$p){ exit 9 }
$(closed)
foreach(\$d in '$H', '$CDS_WORK\\projects'){ New-Item -ItemType Directory -Force \$d | Out-Null }
Get-ChildItem '$H' | Remove-Item -Recurse -Force; exit 0"; then rc=0; else rc=$?; fi
    [ $rc != 9 ] || { echo "the host is already running"; exit 0; }
    [ $rc = 0 ] || exit $rc
    libs host cdslib visu; templates
    "$V" ui "\$env:CDS_WORK = '$(psname "$CDS_WORK")'; \$env:CDS_PLC_BIN = '$(psname "$CDS_PLC_BIN")'; \$env:CDS_PLC_USER = '$(psname "${CDS_PLC_USER:-agent}")'
Start-Process '$EXE' -ArgumentList '--profile=\"$PROFILE\"', '--noUI', '--runscript=\"$H\\host.py\"'
for(\$i = 0; \$i -lt 90; \$i++){ if(Test-Path '$H\\ready.txt'){ \"host ready after \$i s\"; exit 0 }; Start-Sleep 1 }
'the host did not come up: vm.sh shot'; exit 1" 100 ;;
  templates) templates ;;                            # again after a change of ../templates
  stop)    job 'close(); STOP_HOST = True; print("host ends")' ;;
  status)  "$V" ps "$HOSTS
if(\$p){ 'host running' } else { 'no host' }; Get-Service '$SERVICE' | % { \"soft PLC \$(\$_.Status)\" }" ;;
  plc)     case "${2:-}" in start) c=Restart-Service ;; stop) c=Stop-Service ;; status) c=Get-Service ;; *) usage ;; esac
           [ "$2" != start ] || c="Restart-Service '$SERVICE' -ErrorAction SilentlyContinue; if((Get-Service '$SERVICE').Status -ne 'Running'){ 'not running after the restart: starting it once more'; Start-Service"   # seen after hours of running; the second start took 3 to 20 s
           "$V" ps "$c '$SERVICE' | Out-Null$([ "$2" != start ] || echo ' }'); Get-Service '$SERVICE' | % { \"soft PLC \$(\$_.Status)\"; if('$2' -eq 'start' -and \$_.Status -ne 'Running'){ exit 1 } }" 90 ;;
  put-password) "$V" pipe 30 "Add-Type -A System.Security
\$b = [Text.Encoding]::UTF8.GetBytes([Console]::In.ReadToEnd().Trim()); \$f = '$(psname "$CDS_PLC_BIN")'
[IO.File]::WriteAllBytes(\$f, [Security.Cryptography.ProtectedData]::Protect(\$b, \$null, 'LocalMachine'))
icacls \$f /inheritance:r /grant:r '*S-1-5-18:F' '$(psname "${CDSVM_USER:-${USERNAME:-}}"):R' | Out-Null; 'stored'" ;;
  first-user) job 'first_user()' ;;
  certs)   "$V" ps "\$d = @(Get-ChildItem 'C:\Windows\System32\config\systemprofile\AppData\Roaming\CODESYS', 'C:\ProgramData\CODESYS' -Directory -Recurse -Filter own -ErrorAction SilentlyContinue | ? FullName -like '*.pki*')
if(-not \$d){ 'no certificate folder .pki\\own found; run it as administrator'; exit 1 }
\$d | Get-ChildItem -Recurse -File | % { \$f = \$_; try { \$c = New-Object Security.Cryptography.X509Certificates.X509Certificate2 \$f.FullName
  '{0}  {1}  valid to {2:yyyy-MM-dd}' -f (Get-FileHash -LiteralPath \$f.FullName -Algorithm SHA256).Hash.ToLower(), \$c.Subject, \$c.NotAfter } catch {} }" 60 ;;
  trend-template) job 'trend_template()'
           mkdir -p "$CDS_HOME/templates"; t="$CDS_HOME/templates/trend-page.export"
           "$V" get "$H\\templates\\trend-page.export" "$t.new"; mv "$t.new" "$t"; echo "$t" ;;
  new)     name "${2:-}"; job "new('$2')" ;;
  open)    name "${2:-}"; job "open_('$2')" ;;
  sources|up|change)
           if [ "$1" = change ] && [ -f "${2:-}" ]; then job "KEEP = True"$'\n'"$(cat "$2")"$'\n''change()'; exit; fi
           [ -d "${2:-}" ] || usage
           t=$(mktemp -d); trap 'rm -rf "$t"' EXIT; "$PY" "$S/st2cds.py" "$2" "$t"
           a=(); for f in "$t"/*; do a+=("$(basename "$f")=$f"); done
           if [ "$1" = up ]; then
             x='sources(FILES); symbols()'
             if [ -n "${3:-}" ]; then x="$x"$'\n''KEEP = False'$'\n'"$(cat "$3")"$'\n'"login_page()"; fi
             job "$x"$'\n''load()' "${a[@]}"
           elif [ "$1" = change ]; then job 'sources(FILES); change()' "${a[@]}"
           else job 'sources(FILES)' "${a[@]}"; fi ;;
  symbols) job 'symbols()' ;;
  build)   job 'if build(): raise SystemExit("errors")' ;;
  load)    job 'load()' ;;
  job)     [ -f "${2:-}" ] || usage; f=$2; shift 2; job "$(cat "$f")" "$@" ;;
  *) usage ;;
esac
