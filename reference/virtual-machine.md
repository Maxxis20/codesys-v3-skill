# CODESYS on a virtual machine: the desktop session

CODESYS needs a logged-on desktop session, also with `--noUI`. Clicks and screenshots need that session to have a screen.
The machine logs its user on automatically at start; the scripts work in that session, on the console.

Measured on Windows 11 Pro (26300) with CODESYS 3.5.22.10, with a FreeRDP client that logs on as the same user.

## What a remote desktop connection does

| | session | screen | programs | UI work |
|---|---|---|---|---|
| nobody connected | on the console | as set | run | works |
| a person is connected | the **same** session moves to remote desktop | the size of the client | go on running | would land under the person's hands: refused |
| they **disconnected** | stays, with no screen | the last client's size | go on running, a `--noUI` script too | screenshots fail ("The handle is invalid"), keys fail ("Access is denied"), the mouse does not move: refused |
| they **signed out** | gone, nobody is logged on | - | **all ended**, a resident CODESYS too | refused; Windows does not log the user on again by itself |

UI Automation still lists windows in a disconnected session. That does not mean that clicking works.
A screenshot taken from the hypervisor shows the lock screen while somebody is connected or has disconnected, not the desktop.

## What the scripts change on the Windows machine

- The work folder `C:\agentwork\codesys` (`CDS_WORK`): projects, jobs, results, the encrypted password `plc.bin`. Scripts are run from it, as SYSTEM, as the desktop user and on
  request elevated. The first call therefore closes it and `C:\agentwork` to everybody but SYSTEM, the administrators and the Windows user of the settings (`CDSVM_USER`).
  **Whoever can act as that Windows user can get code run as SYSTEM**: it should be an account that is an administrator anyway, on a machine for this work.
  It can lie on a file server: `CDS_WORK='\\<server>\<share>\<folder>'` in the settings, tried with a small project (new, load, open again, build, tests). Then SYSTEM and the desktop user both need
  rights there and nobody else may write, and `CDS_PLC_BIN` names a LOCAL file for the stored password.
- `cds.sh start` empties `<work folder>\host`. `cds.sh new <name>` replaces a project of that name.
- Two scheduled tasks, `cds-agent-ui` and `cds-agent-ui-high` (elevated): they start what `vm.sh ui` runs on the desktop.
- `cds.sh plc start` restarts the Windows service of the soft PLC.
- Scripts run with `-ExecutionPolicy Bypass` for their own process; the setting of the machine stays.
- No firewall rule and no port is changed.

To undo it: delete the work folder and the two tasks.

## What to do

```bash
scripts/vm.sh check      # session on the console and not locked, screen as wanted (CDS_SCREEN, "1600 1200")
scripts/vm.sh session    # console | rdp | disconnected | none, session id, open | locked
scripts/vm.sh console    # after a disconnect: the session back on the console, screen size set, then check
```

- `vm.sh ui` and `gui` refuse with exit code 123 when the session is not on the console. Nothing is done then.
- `vm.sh console` takes about 25 seconds and changes nothing for running programs. It refuses while somebody is connected.
- After a sign-out only a restart of the machine helps (automatic logon). Start the resident CODESYS again afterwards.
- Working by hand on the machine: connect, do the work, **disconnect; do not sign out**. Then `vm.sh console`.
- `console` uses `tscon <id> /dest:console` as SYSTEM.
