#!/usr/bin/env bash
# vm.sh - reach the machine that runs CODESYS. Three transports (scripts/config.sh):
#   local    the scripts run on that Windows machine itself, in Git Bash: PowerShell is started directly
#   ssh      the machine is reached with OpenSSH (key login, PowerShell as the remote shell, an administrator); scp must be allowed there as well as ssh
#   proxmox  the machine is a Windows VM on a Proxmox host, reached through the qemu guest agent (no password, no RDP)
#
#   vm.sh ps  '<powershell>' | -      run PowerShell, no desktop needed (proxmox: as SYSTEM). '-' = script on stdin
#   vm.sh ui  '<powershell>' | - [s]  run in the logged-on user's desktop session, wait up to s seconds (120)
#   vm.sh pipe <s> '<powershell>'     run PowerShell with this command's stdin as its stdin (passwords travel this way)
#   vm.sh put <local> <win path>      copy a file to the CODESYS machine
#   vm.sh get <win path> <local>      copy a file from it
#   vm.sh shot [png]                  screenshot of the whole screen; prints the path, Read it
#   vm.sh gui 'click x y' 'keys {F5}' ...   mouse/keyboard on the desktop (see win/gui.ps1), then a screenshot path
#   vm.sh check                       is the desktop free for UI work, and has the screen the wanted size (CDS_SCREEN, "1600 1200")
#   vm.sh stopui                      end a ui script that hangs (after BUSY), in the middle of its work
#   vm.sh session                     console | rdp | disconnected | none, session id, open | locked
#   vm.sh console                     bring a disconnected session back to the screen and set its size
#   vm.sh key <qemu key> ...          proxmox only: console keys, e.g. ret, esc, ctrl-alt-delete
#
# 'ui' needs a user logged on at the screen. One ui command at a time. It refuses (exit code 123) while somebody is
# connected by remote desktop, and when the session has no screen.
# Exit codes. The command MAY HAVE RUN, look at the machine before you send it again: 121 no answer, an answer that cannot be read or that belongs to another
# command (changed 2026-12-31: also an answer without any output; before, that was 125 "NOT STARTED", though the command may have run); 124 timeout, it still runs; 126 it was started once already, its output is lost. Nothing was started: 123 refused, 125 not started or busy.
# With ssh only 121, 123 and 124 come from here. A script of your own can end with the same numbers: go by the message.
#
# The work folder (CDS_WORK) is closed at the first call to all but SYSTEM, the administrators and the Windows user at the screen: scripts are run from it.
set -euo pipefail
S=$(cd "$(dirname "$0")" && pwd); . "$S/config.sh"
WORK=$CDS_WORK
# the last line of every script of 'ps': a cmdlet that fails sets no exit code, so the call would look like a success. As with powershell -Command, the last statement counts
LAST='if(-not $?){ if($LASTEXITCODE){ exit $LASTEXITCODE }; exit 1 }'

if [ "$CDS_TRANSPORT" = local ]; then            # ---- on the CODESYS machine itself ---------------------------------
  w() { cygpath -w "$1" 2>/dev/null || printf '%s\n' "$1"; }
  u() { cygpath -u "$1" 2>/dev/null || printf '%s\n' "$1"; }
  script() { local s=${1:-}; [ "$s" = - ] && s=$(cat); printf '%s' "$s"; }
  runps() { local t; t=$(mktemp); mv "$t" "$t.ps1"; printf '\xef\xbb\xbftry { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}\n%s\n%s\n' "$1" "$2" > "$t.ps1"   # with BOM: read as UTF-8
            powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$(w "$t.ps1")" </dev/null | tr -d '\r'; local rc=${PIPESTATUS[0]}; rm -f "$t.ps1"; return $rc; }
  case "${1:-}" in
    ps|ui) runps "$(script "${2:-}")" "$LAST" ;;
    pipe)  powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -EncodedCommand "$(printf '%s' "$3" | iconv -f utf-8 -t utf-16le | base64 | tr -d '\n')" | tr -d '\r' ;;
    put)   mkdir -p "$(dirname "$(u "$3")")"; cp "$2" "$(u "$3")" ;;
    get)   cp "$(u "$2")" "$3" ;;
    shot)  out=${2:-${TMPDIR:-/tmp}/cds-$(date +%H%M%S).png}
           powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$(w "$S/win/shot.ps1")" "$(w "$out")" </dev/null >/dev/null; echo "$out" ;;
    gui)   shift; powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$(w "$S/win/gui.ps1")" "$@" </dev/null | tr -d '\r'; sleep 1
           "$0" shot "${CDSVM_SHOT:-${TMPDIR:-/tmp}/cds-gui.png}" ;;
    key)   echo "vm.sh key: only with the proxmox transport" >&2; exit 2 ;;
    *) sed -n 2,16p "$0"; exit 2 ;;
  esac
  exit
fi

# ---- another machine: over ssh, or a Windows VM on a Proxmox host through the guest agent -----------------------------
case "${1:-}" in ps|ui) secs=${3:-120} ;; pipe) secs=${2:-} ;; *) secs=1 ;; esac                       # they go into a command line there
[[ "$secs" =~ ^[0-9]+$ ]] || { echo "vm.sh $1: seconds must be a whole number: $secs" >&2; exit 2; }
WUSER=${CDSVM_USER:?CDSVM_USER: Windows user at the screen}
if [ "$CDS_TRANSPORT" = ssh ]; then
  : "${CDS_SSH:?CDS_SSH: the ssh command that reaches the machine, e.g. \"ssh -i ~/.ssh/key admin@host\" (in $CDS_HOME/config)}"
  VMID=ssh
  upload() { # upload <local> <name>: scp into the home folder there, with the options of CDS_SSH (its -p is scp's -P)
    local a=() w n; for w in $CDS_SSH; do [ "$w" = -p ] && w=-P; a+=("$w"); done
    n=${#a[@]}; perl -e 'alarm shift; exec @ARGV' 180 "${a[0]%ssh}scp" -q "${a[@]:1:n-2}" "$1" "${a[n-1]}:$2" </dev/null
  }
  # run a command line there with this call's stdin, print its stdout, return its exit code
  gx() { # gx <timeout> <command...>
    local t=$1 err rc in far cmd first=${CDS_SSH%% *}; shift; err=$(mktemp); in=$(mktemp); cat > "$in"; cmd="$*; exit \$LASTEXITCODE"
    # OpenSSH on Windows now and then loses the end of a longer standard input, and the command there waits for ever (4 kB 8 of 8 good, 16 kB 5 of 8, 140 kB 2 of 8).
    # So more than 3000 bytes go over as a file in the home folder there. The command deletes it as soon as it has read it (pse); one that stays, because the connection broke
    # before that, goes at the first call an hour later. Shorter input is never written to a disk there. So a SECRET must not travel in more than 3000 bytes of input, nor in the
    # text of a script of that size: send it alone, as the stdin of a short "pipe". When CDS_SSH is a program of your own and not ssh, it gets all of it on stdin
    if [ "${first##*/}" = ssh ] && [ "$(wc -c < "$in")" -gt 3000 ]; then
      far="cds-in-$(date +%s)-$$-$RANDOM.txt"
      upload "$in" "$far" 2>"$err" || { echo "vm.sh: the input could not be copied to the CODESYS machine, nothing was started: $(tail -1 "$err")" >&2; rm -f "$err" "$in"; return 1; }
      cmd="\$env:CDS_IN=(Join-Path \$HOME '$far'); $*; exit \$LASTEXITCODE"; : > "$in"
    fi
    # PowerShell as the remote shell makes every exit code but 0 of a program to 1: hand it on
    perl -e 'alarm shift; exec @ARGV' $((t + 20)) $CDS_SSH "$cmd" < "$in" 2>"$err" | LC_ALL=C tr -d '\r'; rc=${PIPESTATUS[0]}; rm -f "$in"
    grep -v -e '^#< CLIXML' -e '^<Objs' "$err" >&2 || true; rm -f "$err"
    [ "$rc" = 142 ] && { echo "vm.sh: no answer from the CODESYS machine within $((t + 20)) s; the command MAY STILL RUN there" >&2; return 124; }
    [ "$rc" = 255 ] && { echo "vm.sh: ssh failed or the connection broke: the command MAY HAVE STARTED, look at the state of the machine before you send it again" >&2; return 121; }
    return "$rc"
  }
else
  : "${CDSVM_NODE_IP:?set CDSVM_NODE_IP (and CDSVM_NODE, CDSVM_ID, CDSVM_USER) in $CDS_HOME/config, see scripts/config.sh}"
  NODE=${CDSVM_NODE:?CDSVM_NODE: name of the Proxmox node}; VMID=${CDSVM_ID:?CDSVM_ID: number of the VM}; IP=$CDSVM_NODE_IP
  [[ "$VMID" =~ ^[0-9]+$ && "$NODE" =~ ^[A-Za-z0-9][A-Za-z0-9.-]*$ && "$IP" =~ ^[A-Za-z0-9][A-Za-z0-9.:-]*$ ]] || { echo "vm.sh: CDSVM_ID must be a number, CDSVM_NODE and CDSVM_NODE_IP a host name or address; nothing was sent" >&2; exit 2; }     # both go into the shell of the host
  SSH=(ssh -o BatchMode=yes -o ControlMaster=auto -o "ControlPath=/tmp/cdsvm-%r@%h" -o ControlPersist=120 "root@$IP")   # one connection, reused

  # guest exec with stdin, prints stdout, stderr to stderr, returns the guest exit code
  gx() { # gx <timeout> <command...>   (stdin is passed to the command)
    local t=$1 in out err try quiet=0; shift; in=$(cat); err=$(mktemp)
    local t0=$SECONDS tries=$((t / 12 > 6 ? t / 12 : 6))      # at least a minute, and about as long as the command may take
    for ((try = 1; try <= tries; try++)); do   # "not running" can also come after the start: the token (guard) makes asking again safe
      out=$(printf '%s' "$in" | "${SSH[@]}" "qm guest exec $VMID --pass-stdin 1 --timeout $t -- $*" 2>"$err") && break
      grep -q "guest agent is not running" "$err" || break
      quiet=1                             # from here on an earlier try may have started the command
      [ -z "${CDSVM_LOG:-}" ] || echo "$(date '+%F %T') the guest agent does not answer, try $try" >> "$CDSVM_LOG"
      [ $try = $tries ] || sleep 10
    done
    if [ -z "$out" ] && grep -q "guest agent is not running" "$err"; then rm -f "$err"
      echo "vm.sh: NO ANSWER for $((SECONDS - t0)) s: the guest agent is quiet (VM starting, hung or under load). The command MAY HAVE STARTED with the first try, or not at all: look at the state of the machine before you send it again" >&2; return 121; fi
    if [ -z "$out" ] && [ -s "$err" ] && ! grep -q "guest agent is not running" "$err"; then
      # refused before the guest was asked. Not in this list: "VM n is not running" and "PID n does not exist": qm says both also when the
      # machine or its agent went away while it waited for the end of the command
      if [ $quiet = 0 ] && grep -qE "Configuration file .* does not exist|No QEMU guest agent configured|is limited to 1 MiB|^ssh: (connect to host|Could not resolve)" "$err"; then echo "vm.sh: nothing was started: $(head -1 "$err")" >&2; rm -f "$err"; return 1; fi
      echo "vm.sh: NO ANSWER from the Proxmox host ($(head -1 "$err")). The command MAY HAVE STARTED: look at the state of the machine before you send it again" >&2; rm -f "$err"; return 121; fi
    grep -v "guest agent is not running" "$err" >&2 || true; rm -f "$err"
    printf '%s' "$out" | python3 -c '
import sys, json, re, base64, html
try: d = json.load(sys.stdin)
except ValueError:
    sys.stderr.write("vm.sh: NO ANSWER that can be read from the Proxmox host. The command MAY HAVE STARTED: look at the state of the machine before you send it again\n"); sys.exit(121)
if "exitcode" not in d and not d.get("exited"):
    sys.stderr.write("vm.sh: TIMEOUT, the command still runs in the guest (pid %s), its output is lost\n" % d.get("pid")); sys.exit(124)
out = d.get("out-data", "").replace("\r\n", "\n")
raw = d.get("err-data", "")
err = "\n".join(l for l in raw.splitlines() if not l.startswith(("#< CLIXML", "<Objs")))
# PowerShell writes its own errors as CLIXML when nobody watches: keep their text, readable
err += "".join(html.unescape(t).replace("_x000D__x000A_", "\n") for t in re.findall(r"<S S=.Error.>(.*?)</S>", raw, re.S))
# The result of a command that timed out stays in the guest agent; a later command that gets the same process id was
# answered with it once. Every script therefore prints its own marker first (pse), and another answer is refused.
m = re.search(r"-EncodedCommand (\S+)", sys.argv[1])
want = m and re.search(r"#ans-\d+-\d+-\d+", base64.b64decode(m.group(1)).decode("utf-16le"))
if want:
    first, _, rest = out.partition("\n")
    if first.strip().lstrip("\ufeff") != want.group(0):
        if not out.strip() and d.get("exitcode") and not (d.get("out-truncated") or d.get("err-truncated")): sys.stderr.write("vm.sh: NO MARKER: no output at all and exit code %s. Either the script does not parse (or begins with using / #requires) and nothing ran, or this is the answer of another command and yours MAY HAVE RUN: look at the state of the machine before you send it again\n" % d.get("exitcode") + err + "\n")
        else: sys.stderr.write("vm.sh: WRONG ANSWER: the guest agent gave the output of another command; this one may have run, its output is lost (wanted %s, first line was: %s)\n" % (want.group(0), first.strip()[:60] or "empty") + err + "\n")
        sys.exit(121)
    out = rest
sys.stdout.write(out)
if err.strip(): sys.stderr.write(err + "\n")
if d.get("out-truncated") or d.get("err-truncated"): sys.stderr.write("vm.sh: OUTPUT TRUNCATED by the guest agent\n")
sys.exit(d.get("exitcode", 1))' "$*"
  }
fi

# The guest agent can go quiet under load after it has started a command, and gx then asks again. The token, one per call,
# makes the second request a refusal instead of a second run (a setup once started three times without it).
# guard <s>: the second request waits up to s seconds for the end of the first run and gives its answer (ps keeps it in tok-*.out and .rc).
guard() { cat <<PS
\$t='$(psname "$WORK")\\run\\tok-$(date +%s)-$$-$RANDOM'; New-Item -ItemType Directory -Force (Split-Path \$t) | Out-Null
try { [IO.File]::Open(\$t,'CreateNew').Close() } catch { if(Test-Path \$t){
  \$end = (Get-Date).AddSeconds(${1:-0}); while(-not (Test-Path "\$t.rc") -and (Get-Date) -lt \$end){ Start-Sleep -Milliseconds 300 }
  if(Test-Path "\$t.rc"){ [Console]::Out.Write([IO.File]::ReadAllText("\$t.out")); exit [int][IO.File]::ReadAllText("\$t.rc") }
  'ALREADY STARTED: the guest agent lost contact after the start; this command was not run twice, its output is lost'; exit 126 }; 'the token file could not be written, nothing was run: ' + \$_.Exception.Message; exit 125 }
Get-ChildItem (Split-Path \$t) -Filter 'tok-*' | ? { \$_.LastWriteTime -lt (Get-Date).AddDays(-1) } | Remove-Item -Force -ErrorAction SilentlyContinue
PS
}
enc() { printf '%s' "$1" | iconv -f utf-8 -t utf-16le | base64 | tr -d '\n'; }
pse() { echo "powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -EncodedCommand $(enc "$(mark)$FROMFILE$(closed)"$'\n'"$1")"; }
FROMFILE=""; if [ "$CDS_TRANSPORT" = ssh ]; then FROMFILE='if($env:CDS_IN){ $x=[IO.File]::ReadAllText($env:CDS_IN); Remove-Item -LiteralPath $env:CDS_IN -Force; $env:CDS_IN=$null; [Console]::SetIn((New-Object IO.StringReader $x)) }; Get-ChildItem -LiteralPath $HOME -Filter "cds-in-*.txt" -ErrorAction SilentlyContinue | ? { $_.LastWriteTime -lt (Get-Date).AddHours(-1) } | Remove-Item -Force -ErrorAction SilentlyContinue; '; fi
mark() { [ "$CDS_TRANSPORT" = ssh ] || echo "[Console]::Out.WriteLine('#ans-$(date +%s)-$$-$RANDOM'); "; }

put() { # put <local> <win path>: base64 over stdin in 700 kB pieces
  # Each piece goes to its own offset and none cuts the file, so a piece that arrives twice or late does no harm.
  local src=$1 dst part off=0 want have; dst=$(psname "$2")
  local tmp; tmp=$(mktemp -d); split -b 700000 "$src" "$tmp/p."   # the guest agent takes 1 MiB of input per call: 700 kB is 933 kB as base64
  for part in "$tmp"/p.*; do
    [ -e "$part" ] || continue                       # an empty file has no pieces
    base64 < "$part" | tr -d '\n' | gx 120 "$(pse "\$d=[Convert]::FromBase64String([Console]::In.ReadToEnd()); New-Item -ItemType Directory -Force (Split-Path '$dst') | Out-Null; \$f=[IO.File]::Open('$dst','OpenOrCreate'); \$null=\$f.Seek($off,'Begin'); \$f.Write(\$d,0,\$d.Length); \$f.Close()")" || { echo "vm.sh put: a piece of $src did not arrive, $dst is incomplete" >&2; rm -rf "$tmp"; return 1; }
    off=$((off + $(wc -c < "$part")))
  done
  rm -rf "$tmp"
  # an older, longer file is cut to size here; the hash, not the size, shows a missing piece
  want=$(shasum -a 256 "$src" | cut -c1-64)
  have=$(: | gx 60 "$(pse "New-Item -ItemType Directory -Force (Split-Path '$dst') | Out-Null; \$f=[IO.File]::Open('$dst','OpenOrCreate'); \$f.SetLength($off); \$f.Close(); (Get-FileHash -LiteralPath '$dst' -Algorithm SHA256).Hash.ToLower()")" | tr -d '\r\n ') || true
  [ "$want" = "$have" ] || { echo "vm.sh put: $dst is not the same as $src (sha256 ${have:-unknown})" >&2; return 1; }
}
get() { # get <win path> <local>: base64 in 240 kB pieces
  local src dst=$2 off=0 n=240000 len rc=0; src=$(psname "$1")   # small pieces: the guest agent drops larger outputs
  len=$(: | gx 60 "$(pse "(Get-Item -LiteralPath '$src' -ErrorAction Stop).Length")" | tr -d '\r\n ') || rc=$?
  case "$rc,$len" in 0,|0,*[!0-9]*|[!0]*) echo "vm.sh get: cannot read $1 there" >&2; return $((rc ? rc : 1)) ;; esac
  : > "$dst"
  while [ "$off" -lt "$len" ]; do
    : | gx 120 "$(pse "\$f=[IO.File]::OpenRead('$src'); \$null=\$f.Seek($off,'Begin'); \$b=New-Object byte[] $n; \$r=\$f.Read(\$b,0,$n); \$f.Close(); [Convert]::ToBase64String(\$b,0,\$r)")" | base64 -d >> "$dst" || { rc=$?; echo "vm.sh get: $dst is not complete" >&2; return $rc; }
    off=$((off + n))
  done
  [ "$(wc -c < "$dst" | tr -d ' ')" = "$len" ] || { echo "vm.sh get: $dst has $(wc -c < "$dst" | tr -d ' ') bytes, expected ${len:-unknown}" >&2; return 1; }
}
once() { # once <local> <win path>: put, unless this exact file went up in the last hour
  local h m; h=$( (cat "$1"; printf '%s' "$2|${CDS_SSH:-}") | shasum | cut -c1-16); m="/tmp/cdsvm-$VMID-$(basename "$1")-$h"   # the target path counts too: another work folder has nothing yet
  [ -n "$(find "$m" -mmin -60 2>/dev/null)" ] && return 0
  put "$1" "$2" && touch "$m"
}
# Where the desktop session of the Windows user is. By the session name, which is not translated: "console", "rdp-tcp#N",
# or no name at all when the user has disconnected (the session lives on without a desktop).
SESSION=$(cat <<'PS'
function Get-Desk { $r = [pscustomobject]@{ State='none'; Id=-1; Locked=$false }
  foreach($l in (& "$env:SystemRoot\System32\query.exe" session 2>$null)){
    $f = @($l.TrimStart(' ','>') -split '\s+' | ? { $_ }); $i = [array]::IndexOf($f, '@USER@'); if($i -lt 0){ continue }
    $r.Id = [int]$f[$i+1]; $r.State = if($i -eq 0){'disconnected'}elseif($f[0] -eq 'console'){'console'}else{'rdp'} }
  $r.Locked = [bool](Get-Process LogonUI -ErrorAction SilentlyContinue | ? { $_.SessionId -eq $r.Id }); $r }
PS
)
SESSION=${SESSION//@USER@/$WUSER}
desk() { : | gx 40 "$(pse "$SESSION"$'\n''$d = Get-Desk; "$($d.State) $($d.Id) $(if($d.Locked){"locked"}else{"open"})"')"; }
script() { local s=${1:-}; [ "$s" = - ] && s=$(cat); printf '%s' "$s"; }

case "${1:-}" in
  ps)  s=$(script "${2:-}")
       printf '%s' "$s" | base64 | tr -d '\n' | gx "${3:-120}" "$(pse "$(guard $(( ${3:-120} > 15 ? ${3:-120} - 10 : 5 )))"$'\n''# a script file of its own per call, named after the token: with a shared one two calls at a time ran one script twice
$f = "$t.ps1"; try { [IO.File]::WriteAllText($f, [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String([Console]::In.ReadToEnd())) + "`r`n" + '"'$LAST'"', (New-Object Text.UTF8Encoding $true)) } catch { "the script file could not be written, nothing was run: " + $_.Exception.Message; exit 125 }
$rc = 1; $o = @(); try { $global:LASTEXITCODE = 0; $o = @(& $f); $rc = $LASTEXITCODE } finally {
  Remove-Item -LiteralPath $f -Force -ErrorAction SilentlyContinue
  # for a second request after the agent lost contact; the exit code last: it says that the answer is whole
  [IO.File]::WriteAllText("$t.out", ($o | Out-String -Width 400)); [IO.File]::WriteAllText("$t.r", "$([int]$rc)"); Move-Item "$t.r" "$t.rc" }
$o; exit $rc')" ;;
  ui)  s=$(script "${2:-}")                        # the script travels on stdin of the same guest call that runs it
       # as the user without elevation (the user's mapped drives and stored share logins are there); CDS_UI_ELEVATED=1: elevated
       if [ "${CDS_UI_ELEVATED:-0}" = 1 ]; then lvl=Highest task=cds-agent-ui-high; else lvl=Limited task=cds-agent-ui; fi
       wrap=$(sed -e "s/@USER@/$WUSER/" -e "s/@SECS@/${3:-120}/" -e "s/@LEVEL@/$lvl/" -e "s/@TASK@/$task/g" <<'PS'
# both refusals come before any file is written: the plain and the elevated task share ui.cmd, a running one must keep it
$desk = Get-Desk
if($desk.State -ne 'console' -or $desk.Locked){
  switch($desk.State){
    'rdp'          { 'REFUSED: somebody is connected by remote desktop and works on this screen; nothing was done. Wait until they have disconnected, then: vm.sh console' }
    'disconnected' { 'REFUSED: the desktop session is disconnected, it has no screen; nothing was done. Repair: vm.sh console' }
    'none'         { 'REFUSED: the user is not logged on; nothing was done. Reboot the machine (automatic logon)' }
    default        { 'REFUSED: the screen is locked; nothing was done. Unlock it, or reboot the machine (automatic logon)' } }
  exit 123 }
$w='@WORK@\run'; New-Item -ItemType Directory -Force $w | Out-Null
# the lock file covers the time between this check and the start; Windows frees it when this process ends
$lock = $null; try { $lock = [IO.File]::Open("$w\ui.lock",'OpenOrCreate','ReadWrite','None') } catch [IO.IOException] { } catch { 'the lock file could not be opened, nothing was run: ' + $_.Exception.Message; exit 125 }
if(-not $lock -or (Get-ScheduledTask -TaskName 'cds-agent-ui*' -ErrorAction SilentlyContinue | ? State -eq 'Running')){ 'BUSY: the previous ui command is still running in the desktop session; this one was not started. Look with: vm.sh shot. If the old one hangs, end it in the middle of its work with: vm.sh stopui'; exit 125 }
# fresh files per call, named after the token: a program started by the script inherits the handle
# of the output file and keeps it open for as long as it runs, so a fixed name could not be replaced
$id = (Split-Path $t -Leaf).Substring(4); $ps = "$w\ui-$id.ps1"; $out = "$w\ui-$id.out"; $done = "$w\ui-$id.done"
Get-ChildItem $w -Filter 'ui-*' | ? { $_.LastWriteTime -lt (Get-Date).AddHours(-6) } | Remove-Item -Force -ErrorAction SilentlyContinue
try {
[IO.File]::WriteAllText($ps, [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String([Console]::In.ReadToEnd())), (New-Object Text.UTF8Encoding $true))
# hidden through wscript: a visible console would take the focus and sit on top of what the script clicks
Set-Content "$w\ui.vbs" ('CreateObject("WScript.Shell").Run "cmd /c " & WScript.Arguments(0), 0, True') -Encoding ASCII -ErrorAction Stop
Set-Content "$w\ui.cmd" ('powershell -NoProfile -ExecutionPolicy Bypass -File "' + $ps + '" > "' + $out + '" 2>&1 & echo done > "' + $done + '"') -Encoding ASCII -ErrorAction Stop
} catch { 'the script files could not be written, nothing was run: ' + $_.Exception.Message; exit 125 }
$g = '//B //Nologo "' + $w + '\ui.vbs" "' + $w + '\ui.cmd"'     # a task made for another work folder would start the old script there
$have = Get-ScheduledTask -TaskName '@TASK@' -ErrorAction SilentlyContinue
if(-not $have -or $have.Actions[0].Arguments -ne $g){
  $a = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument $g
  $p = New-ScheduledTaskPrincipal -UserId '@USER@' -LogonType Interactive -RunLevel @LEVEL@
  Register-ScheduledTask -TaskName '@TASK@' -Action $a -Principal $p -Force | Out-Null
}
Start-ScheduledTask -TaskName '@TASK@'
$end=(Get-Date).AddSeconds(@SECS@)
while(-not (Test-Path $done) -and (Get-Date) -lt $end){ Start-Sleep -Milliseconds 150 }
if(Test-Path $out){ Get-Content $out }
if(-not (Test-Path $done)){ "TIMEOUT (still running in the desktop session; its output so far is above, the rest goes to $out)"; exit 124 }
PS
)
       printf '%s' "$s" | base64 | tr -d '\n' | gx $(( ${3:-120} + 30 )) "$(pse "$(guard)"$'\n'"$SESSION"$'\n'"${wrap//@WORK@/$(psname "$WORK")}")" ;;
  stopui) # ends the script itself; stopping only the scheduled task leaves the script running. Programs it started stay.
       : | gx 40 "$(pse "\$p = @(Get-CimInstance Win32_Process -Filter \"Name='powershell.exe'\" | ? CommandLine -like '*\\run\\ui*.ps1*'); \$p | % { Stop-Process -Id \$_.ProcessId -Force -ErrorAction SilentlyContinue }; \"ended: \$(\$p.Count)\"")" ;;
  session) desk ;;
  console) # give a disconnected session its screen back; never while somebody is connected
       read -r st id lock <<< "$(desk)" || true
       case "$st" in
         console) ;;
         disconnected) : | gx 40 "$(pse "$(guard)"$'\n'"tscon.exe $id /dest:console; exit \$LASTEXITCODE")" || exit $?; sleep 3 ;;
         rdp) echo "vm.sh console: refused, somebody is connected by remote desktop" >&2; exit 123 ;;
         *) echo "vm.sh console: no session of $WUSER (${st:-no answer}); reboot the machine (automatic logon)" >&2; exit 1 ;;
       esac
       once "$S/win/disp.ps1" "$WORK\\run\\disp.ps1"
       "$0" ui "& '$WORK\\run\\disp.ps1' ${CDS_SCREEN:-1600 1200}" 30 || exit $?; "$0" check ;;
  check) read -r st id lock <<< "$(desk)" || true; rc=0
       echo "session: ${st:-no answer} (id ${id:-?}, ${lock:-?})"; [ "$st $lock" = "console open" ] || { echo "  no UI work now"; exit 1; }
       want=${CDS_SCREEN:-1600 1200}; once "$S/win/res.ps1" "$WORK\\run\\res.ps1"
       have=$("$0" ui "& '$WORK\\run\\res.ps1'" 30) || rc=1
       echo "screen: $have (wanted $want)"; [ "$have" = "$want" ] || rc=1; exit $rc ;;
  pipe) gx "$2" "$(pse "$(guard)"$'\n'"$3")" ;;                   # caller's stdin -> the PowerShell process
  put) put "$2" "$3" ;;
  get) get "$2" "$3" ;;
  shot) out=${2:-${TMPDIR:-/tmp}/vm$VMID-$(date +%H%M%S).png}
       if [ "$CDS_TRANSPORT" = ssh ]; then        # taken inside the desktop session, then fetched
         S=$(cd "$(dirname "$0")" && pwd); once "$S/win/shot.ps1" "$WORK\\run\\shot.ps1"
         "$0" ui "& '$WORK\\run\\shot.ps1' '$WORK\\run\\shot.png' | Out-Null" 40 >/dev/null; get "$WORK\\run\\shot.png" "$out"
       else
         "${SSH[@]}" "pvesh create /nodes/$NODE/qemu/$VMID/monitor --command 'screendump /tmp/vm$VMID.ppm' >/dev/null && cat /tmp/vm$VMID.ppm" \
           | python3 -c 'import sys,PIL.Image as I; I.open(sys.stdin.buffer).save(sys.argv[1])' "$out"
       fi; echo "$out" ;;
  gui) shift; S=$(cd "$(dirname "$0")" && pwd); once "$S/win/gui.ps1" "$WORK\\run\\gui.ps1"
       args=""; for a in "$@"; do args="$args '${a//\'/\'\'}'"; done
       "$0" ui "& '$WORK\\run\\gui.ps1' $args" 90 || exit $?; sleep 1
       "$0" shot "${CDSVM_SHOT:-${TMPDIR:-/tmp}/vm$VMID-gui.png}" ;;
  key) [ "$CDS_TRANSPORT" = proxmox ] || { echo "vm.sh key: only with the proxmox transport" >&2; exit 2; }
       shift; for k in "$@"; do [[ "$k" =~ ^[a-z0-9_][a-z0-9_-]*$ ]] || { echo "vm.sh key: bad key name: $k" >&2; exit 2; }; done     # they go into the shell of the host
       for k in "$@"; do "${SSH[@]}" "qm sendkey $VMID $k"; done ;;
  *) sed -n 2,24p "$0"; exit 2 ;;
esac
