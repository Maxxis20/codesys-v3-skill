---
name: codesys-v3
description: Drive the CODESYS Development System V3.5 without hand clicking - make a project by script, import SFC, FBD and ladder generated from text, build and read the messages, load a CODESYS Control Win soft PLC, read and write values over OPC UA, build a WebVisu operator page. Use when the task is to build, change, inspect or test a CODESYS V3 project, or when the user mentions CODESYS, Control Win, WebVisu, PLCopenXML or a .project file.
---

# CODESYS V3, scripted

**State: in work.** Measured on CODESYS V3.5 SP22 Patch 1 (3.5.22.10) with visualisation 4.9 and the soft PLC Control Win V3 x64. No other
version, no controller of a device maker and no real plant was tried.

CODESYS has a Python script API and runs scripts without a window (`--noUI --runscript`). That is the way for everything here. Clicks are
left for the few things that have no call, and those are named below.

## What is proven

| Part | State | Details |
|---|---|---|
| Silent installation | proven | `reference/project-and-plc.md` |
| Commands, files and screenshots on the CODESYS machine | proven through a Proxmox guest agent; over plain ssh `ps`, `pipe` and `put` proven, the rest **untested** (scp must be allowed there too; a key login cannot open a file share); on the machine itself **untested** | `scripts/vm.sh`, `reference/virtual-machine.md` |
| Resident session without a window: jobs go to one CODESYS that keeps the project open | proven | `scripts/cds.sh` |
| Project, tasks, libraries, ST by script; build with its messages | proven | `reference/project-and-plc.md` |
| A library of your own, compiled and installed, with pages inside | proven | `reference/project-and-plc.md`, `examples/devlib` |
| SFC, FBD and ladder from a text description | proven; CFC not tried | `reference/project-and-plc.md` |
| Soft PLC: first user, login, load, start, boot application | proven | `reference/project-and-plc.md` |
| Values over OPC UA, encrypted, the server's certificate pinned | proven; **certificates by hand** | `reference/project-and-plc.md` |
| Operator page in WebVisu: shapes, texts, buttons, lamps, value entry, reusable symbols | proven, by script | `reference/operator-page.md` |
| Curves whose points the PLC computes, movement, dark and light by a button | proven, by script | `reference/operator-page.md`, `examples/pumpstn` |
| Pop-ups as native dialogs, one for many devices; PID auto-tuner beside any loop | proven, by script | `reference/operator-page.md`, `examples/pidtune` |
| Trend | proven, but the page with the trend is **made once by hand** at your installation (five clicks, `cds.sh trend-template`); after that script imports and places it and sets variables, scales and time | `reference/operator-page.md` |
| Table, alarm table | seen working when made by hand in the editor; **no script here places them and no template ships** | `reference/operator-page.md` |
| WebVisu login page and HTTPS | proven; the login page is a **template made by hand**, certificate and HTTPS are **set by hand** once per PLC | `reference/operator-page.md` |
| Add-ons with the CODESYS Installer: list them, install them, without an account | proven with two packages | `reference/project-and-plc.md` |
| Modbus TCP server, MQTT client on the PLC, by script | proven on the soft PLC; without a licence MQTT and BACnet end after 2 h, Modbus with the runtime (each measured once) | `reference/project-and-plc.md` |

Never tell the user that a part marked "by hand" was made without a click.

## Once per machine and PLC

```
scripts/vm.sh check                  # is the desktop free, the screen right? settings: head of scripts/config.sh
scripts/cds.sh start                 # the resident CODESYS, about 10 s
scripts/cds.sh plc start             # the soft PLC of that machine
<print the password> | scripts/cds.sh put-password      # the user of the PLC; the user types it or a vault prints it, never you
scripts/cds.sh new first             # a project must be open for the next line
scripts/cds.sh first-user            # makes the user CDS_PLC_USER (default: agent) with that password; the PLC must have none yet
                                     # by hand: the certificates of OPC UA and WebVisu (reference/project-and-plc.md, operator-page.md)
scripts/cds.sh certs                 # their fingerprints, read on the PLC machine
uv run scripts/opcua.py <host> --pin <sha256>           # line with OPCUAServer
uv run scripts/webvisu.py <host> --pin <sha256>         # the web server's
```

`opcua.py` and `webvisu.py` take the user and the password from the environment of their one command: `CDS_PLC_USER` and `CDS_PLC_PASSWORD`. `CDS_PLC_USER` must
be the same for `cds.sh start`.

## The way through a task

```
scripts/cds.sh start                 # if it does not run yet; cds.sh plc start: the soft PLC
scripts/cds.sh new demo              # project with a Control Win and the task MainTask; later: open demo
scripts/cds.sh up <source folder> [page.py]    # sources, symbols, page with login, build, full download, start
uv run scripts/opcua.py <host> --bench test my_tests.py
uv run scripts/textfit.py page.py src/page.st         # is a text cut by its box? no PLC needed
uv run scripts/webvisu.py <host> 1600x900 page.steps --bench --login    # clicks, checks, pictures
scripts/cds.sh stop                  # saves the project
```

1. Sources are text: `*.st` (form: head of `scripts/st2cds.py`), `*.json` for SFC, FBD and ladder.
2. `PLC_PRG` or `MAIN` goes into MainTask. Everything else must be called from there, or it may not be compiled.
3. Fix until the build has 0 errors: `cds.sh` ends with exit code 1 when it has some, and loads nothing.
4. Anything else: `cds.sh job my_script.py`, with the functions of `scripts/win/cdslib.py` and the script API of CODESYS.
5. Compare values on the soft PLC; a clean build is not a test.
6. Make the page, open WebVisu in a browser, look at every picture, then click and check the value in the PLC.

## Limits

- **Control Win without a licence is a demo that stops after 2 hours** (measured: 2 h 5 min after its start the whole service ended). Start the service again; the boot application
  comes back by itself.
- **The engineering connection is not encrypted here.** Keep it inside the one machine that runs both CODESYS and the soft PLC.
- As installed, WebVisu is plain HTTP without a login and lets anyone write values. Keep its port closed until login and HTTPS are set up.
- A Modbus TCP server on the PLC listens on every address and has no login at all.
- What the scripts change on the Windows machine: `reference/virtual-machine.md`.

## Rules

- A login with full download replaces what runs on the PLC. Check that the target is the test PLC, never a plant.
- One CODESYS and one command at a time. Save before `close()`: an unseen question holds the script.
- Exit codes 121, 124 and 126 of `vm.sh` mean that the command may have run or still runs: look at the machine before you repeat it. 123 and 125: nothing was started. Up to 2026-12-31 the script gave 125 also where it now gives 121 (no output came back): a caller that repeats a command after 125 did it twice there.
- Do not click while a person is connected by remote desktop; the scripts refuse. Afterwards: `vm.sh console`.
- Passwords travel on stdin (`cds.sh put-password`, `vm.sh pipe`), never as an argument, in a script or in a log.
- A password goes only to a server that shows the stored certificate. The scripts refuse otherwise; pin a new one only after reading its fingerprint on the PLC.
