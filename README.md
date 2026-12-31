# codesys-v3: a Claude skill for CODESYS V3

Lets an AI coding agent (Claude Code) work in the CODESYS Development System V3.5 without hand clicking: it makes a project from text files, builds it, loads
a soft PLC, reads and writes values, and makes and photographs a WebVisu operator page. It uses the Python script interface of CODESYS, which runs without a window.

## Pictures

A district heating substation in Structured Text, function block diagram and ladder, all three running on the soft PLC at the same time; page and diagrams were made by script: [examples/dh-ex2](examples/dh-ex2/README.md)

![WebVisu operator page with three panels, one for each language, with live values](examples/dh-ex2/shot-normal.png)

The function block diagram of the same controller in the CODESYS editor, made from a text description: [examples/dh-ex2](examples/dh-ex2/README.md)

![Networks 1 to 6 in the CODESYS editor](examples/dh-ex2/shot-fbd.png)

A library with a motor, a valve, a measurement and a PID controller, each with its symbol and faceplate, on a small simulated tank plant. Here the feed pump was tripped by the high-high level switch, and its faceplate shows the first cause: [examples/devlib](examples/devlib/README.md)

![Tank plant with the faceplate of the tripped pump P01](examples/devlib/img/style1-trip-interlocks.png)

A tuner that finds the parameters of a controller with a relay test and proposes them; the operator applies them or not: [examples/pidtune](examples/pidtune/README.md)

![The tuner page with the result of a relay test](examples/pidtune/img/dark-result.png)

A batch mixer with recipes, dosing by weight, step charts, cleaning and a batch report; when the weight changes during a hold, the operator must say what is true: [examples/batchmixer](examples/batchmixer/README.md)

`pumpstn`, `pidtune` and `batchmixer` use the library of `devlib`. All three were built and tested on 2.0.1, the version in this repository. **From 1.0.x to 2.0.0 or later is a breaking change for every task slower than 1 s**, see the top of [examples/devlib](examples/devlib/README.md).

## Install

Clone it into your skills folder as `codesys-v3`:

```
git clone <address of this repository> ~/.claude/skills/codesys-v3
```

You need your own installation of CODESYS V3.5 on a Windows machine, Python 3 and, for the test tools, [uv](https://docs.astral.sh/uv/) and Chrome. The scripts run on that Windows machine in Git Bash,
or on another machine that reaches it over ssh or through a Proxmox guest agent (that machine also needs `shasum`, `perl` for ssh, and Pillow for screenshots of a VM); settings are in the head of `scripts/config.sh`. The first steps are in `SKILL.md`, "Once per machine and PLC".

## What is proven

Measured on CODESYS V3.5 SP22 Patch 1 (3.5.22.10), visualisation 4.9, soft PLC Control Win V3 x64, through the Proxmox guest agent:

- project, tasks, libraries and ST from text files; build with its messages
- SFC, FBD and ladder from a JSON description (`reference/sfc.md`, `reference/netw.md`)
- first user, login, full download, start and boot application of the soft PLC; online change
- values over encrypted OPC UA, test scripts with pass and fail
- WebVisu pages by script, operated and photographed in a browser

**Not tried:** any other version, a controller of a device maker, a real plant, CFC. The ssh and the local way of reaching the machine are written but untested.

## What is still by hand

- the certificates for OPC UA and for the web server, and the trust for each OPC UA client
- HTTPS for WebVisu: a setting in the configuration file of the PLC
- a page with a trend: made once at your installation (five clicks, steps in `reference/operator-page.md`), then used by script
- tables and alarm tables: by hand in the editor; no script here places them
- the login page was made once in the editor; the skill imports it from `templates/`

## Limits of the demo mode

Measured without a licence:

- The soft PLC ended by itself 2 h 5 min after its start, the program with it. Starting the service again gives the time back, and the boot application comes up by itself.
- WebVisu shows "Demo mode" in the top right corner for part of the time.
- An MQTT client ended 2 h 0 min after the start. A Modbus TCP server ran until the soft PLC itself ended. Measured once, both in the same run.

Demo mode and add-ons without a licence are for evaluation and tests. Check the vendor's licence terms before any other use.

## Before you use it

It is made for a test bench. A load replaces what runs on the PLC, and as installed WebVisu lets anyone on the network write values; a Modbus TCP server on the PLC has no login at all. Do not point it at a plant.

The scripts make a work folder and two scheduled tasks on the Windows machine and run code there as SYSTEM and as the desktop user. Use a machine of its own.
What exactly they change, and how to undo it: `reference/virtual-machine.md`.

## Contents

- `SKILL.md`: what the agent reads first
- `reference/`: project and PLC, operator page, virtual machine, the JSON descriptions
- `scripts/`: `cds.sh` (project, build, load), `opcua.py` and `webvisu.py` (values and pages), `textfit.py`, `vm.sh` (the Windows machine), `st2cds.py`, `sfc.py` and `netw.py`
  (text to project objects), `config.sh` (settings), `win/` (what runs on the Windows machine)
- `templates/`: two exports of the CODESYS editor, made for this skill: the login page and a trend recorder. They hold settings in the file format of that editor
  and names from its libraries.

Not a CODESYS product and not connected with the CODESYS Group. CODESYS is a trademark of CODESYS GmbH; other names belong to their owners.
