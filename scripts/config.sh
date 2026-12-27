# config.sh - settings shared by the scripts; sourced, not run.
#
# Where the scripts run:
#   - on the Windows machine that runs CODESYS, in Git Bash (what Claude Code uses there): nothing to set.
#   - on another machine, reaching the Windows machine over ssh (OpenSSH server there, scp allowed too, key login, PowerShell as
#     the remote shell, the user an administrator): CDS_TRANSPORT=ssh, CDS_SSH="ssh -i <key> <user>@<host>" and
#     CDSVM_USER (the Windows user logged on at the screen).
#   - on another machine, reaching a Windows VM on a Proxmox host through the qemu guest agent: CDS_TRANSPORT=proxmox
#     and CDSVM_NODE, CDSVM_NODE_IP, CDSVM_ID, CDSVM_USER (root ssh by key to the host).
# CDS_CONFIG names another settings file than <work folder>/config (to switch between machines).
# Settings come from the environment or from the file <work folder>/config (plain NAME=value lines, shell syntax);
# the work folder is ~/.codesys-skill (CDS_HOME).
CDS_HOME=${CDS_HOME:-$HOME/.codesys-skill}
if [ -n "${CDS_CONFIG:-}" ]; then . "$CDS_CONFIG"; elif [ -f "$CDS_HOME/config" ]; then . "$CDS_HOME/config"; fi
CDS_WORK=${CDS_WORK:-'C:\agentwork\codesys'}               # work folder on the CODESYS machine
CDS_PLC_BIN=${CDS_PLC_BIN:-"$CDS_WORK\plc.bin"}          # the stored PLC password, encrypted for that one machine; with a work folder on a file server set a local path
if [ -z "${CDS_TRANSPORT:-}" ]; then
  case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) CDS_TRANSPORT=local;; *) CDS_TRANSPORT=proxmox;; esac
fi
PY=python3                                             # one that really runs: on Windows "python3" may be the Store's stub
for c in python3 python py; do "$c" -c 'import sys' >/dev/null 2>&1 && { PY=$c; break; }; done
# Scripts are run from the work folder, some of them as SYSTEM or elevated: whoever can write there can run code with these rights. A folder
# made below C:\ is open to every signed-in user by default, so this PowerShell text closes it (and C:\agentwork above it) to all but SYSTEM, the
# administrators and one Windows user. It does nothing when the folder is closed already, to nobody else and with none of them as the owner.
psname() { printf '%s' "$1" | sed "s/'/''/g"; }              # a name inside '...' of PowerShell: its own quotes doubled
closed() { cat <<PS
\$cw = '$(psname "$CDS_WORK")'; \$sid = [Security.Principal.SecurityIdentifier]; \$cu = '$(psname "${CDSVM_USER:-${USERNAME:-}}")'
try { \$cu = (New-Object Security.Principal.NTAccount \$cu).Translate(\$sid).Value } catch { "no Windows user '\$cu' there (CDSVM_USER); nothing was run"; exit 125 }
foreach(\$cd in @(if((Split-Path (Split-Path \$cw) -Leaf) -eq 'agentwork'){ Split-Path \$cw }) + \$cw){
  if(Test-Path -LiteralPath \$cd){ \$ca = [IO.Directory]::GetAccessControl(\$cd); \$ci = @(\$ca.GetOwner(\$sid).Value) + @(\$ca.GetAccessRules(\$true, \$true, \$sid) | % { \$_.IdentityReference.Value })
    if(\$ca.AreAccessRulesProtected -and -not (\$ci | ? { \$_ -notin 'S-1-5-18', 'S-1-5-32-544', \$cu })){ continue } }
  \$null = [IO.Directory]::CreateDirectory(\$cd); \$null = icacls \$cd /setowner '*S-1-5-32-544' /T /C /Q 2>&1; \$null = icacls \$cd /reset /T /C /Q 2>&1
  \$null = icacls \$cd /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' "*\${cu}:(OI)(CI)M" /Q 2>&1
  if(\$LASTEXITCODE -eq 0){ \$null = icacls \$cd /inheritance:r /Q 2>&1 }; if(\$LASTEXITCODE -ne 0){ "the work folder \$cd could not be closed to other users; nothing was run"; exit 125 } }
PS
}
export CDS_HOME CDS_WORK CDS_PLC_BIN CDS_TRANSPORT PY
if [ -n "${CDS_SSH:-}" ]; then export CDS_SSH; fi
