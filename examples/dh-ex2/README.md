# dh-ex2: a district heating substation, the same controller in three languages

Hot water (TC1) and heating (TC2) of a small house, written in Structured Text, as a function block diagram and in ladder. The three run at
the same time in one task, each with its own simulated plant, and must give the same values.

**Proven** on CODESYS V3.5 SP22 Patch 1 with Control Win V3 x64: `dh_tests.py` passed 12 of 12 (`results.txt`), and the page was operated with
the mouse by script (`page.steps`, `results-page.txt`). No I/O modules, no real plant.

Prompt to reproduce: [PROMPT.md](PROMPT.md)

The prompt was replayed on 2026-12-26 by a fresh AI agent (Claude Opus 5.6) that had the task, a description of operation and this skill as first published with this example, without the examples, and
nothing else. It took 15 min 38 s from the start to its final report, with CODESYS closed at the start: the three controllers, the page and its own tests, 13 of 13 passed. Checked again afterwards with other
tests: build without errors, pump trips, a tapping step and an outdoor step right, the three agree. Its version, unlike the one in this folder, does not see an outdoor value that is no number (NaN) as a
fault. The files here are not from that run.

![normal](shot-normal.png)

Part of the function block diagram and of the ladder in the CODESYS editor (not online):

![FBD](shot-fbd.png)
![ladder](shot-ld.png)

| File | What |
|---|---|
| `vars.st` | the variables, the same for all three |
| `st_body.st` | the controller in Structured Text |
| `gen.py` | the controller as 23 networks; writes `src/20_controllers.st`, `src/dh_fbd.json`, `src/dh_ld.json` |
| `src/10_blocks.st` | filter, delay, PI controller, heating curve, plant model |
| `dh_tests.py` | the tests, about 5 minutes, plant and controllers at ten times real speed |
| `page.py` | the operator page, one panel for each controller |
| `page.steps` | the page test, at real speed |

```bash
S=../../scripts
python3 gen.py
$S/cds.sh start && $S/cds.sh plc start
$S/cds.sh new dhex2 && $S/cds.sh up src page.py          # about 75 s
uv run $S/opcua.py <host> --bench test dh_tests.py
uv run $S/webvisu.py <host> 1600x900 page.steps --bench --login
```

User and password come from the environment (`CDS_PLC_USER`, `CDS_PLC_PASSWORD`).

- `SIM_SPEED` multiplies the time of controller and plant alike: 1 is real time, and anything below acts as 1, so that nobody can stop the time and with it
  every delayed alarm (test 12). The tests shorten the filter and the long delays too.
- A fault of P1 is an alarm only: hot water flows through the exchanger without it. A fault of P2 closes TV2.
- A loop rests anywhere inside the 0.5 degree dead band of its controller. The tests take 0.8 degrees as "at the set value".
- The three are compared when settled (0.5 degrees, 2 %), not in the middle of a change: the test writes to them one after the other. After different
  histories they may rest up to 1 degree apart, at different places of the dead band: the tests then start all three again from cold.
- The valves of the three can differ a little although the temperatures agree: a loop rests at the edge of its dead band, where the proportional part
  drops in or out. That step is 0.83 % for TV1 and 1.25 % for TV2 (picture above: TV2 24.3, 24.3 and 23.0 %).
- **No NaN stays in a controller.** `PLC_PRG` checks every REAL input before the controllers run: NaN, infinite, larger than 2^40 or too near 0 to
  divide by goes back to the last good value (`F_GOOD`, test 8). Without it a NaN in a set value would act in every
  cycle until somebody writes a number. It checks numbers, not limits.
  A client can write the memory of the blocks too (OPC UA shows whole instances): filter, delay and PI start again when theirs is no number (tests 9 and 10). The lines of `F_GOOD` are in the program, not in the controllers: take them along
  when you copy one.
- **A measured temperature that is no number is a sensor fault** with its alarm (test 11). The range check is written as "not inside": `NOT (X >= lo AND X <= hi)`. The
  usual `X < lo OR X > hi` is FALSE for a NaN and would let it through to the controller. Tested on Control Win V3 x64; other controllers may treat the comparison differently.
- At real speed the heating loop needs up to about three minutes to settle from cold; the page test waits for it (limit 240 s).
- All shapes, values, lamps and buttons of the page are made by script. The login page is a **template made once by hand** in the editor.

How it is built: the controllers are function blocks (`FB_DhSt`, `FB_DhFbd`, `FB_DhLd`) with instances in the global list
`G`, and what the page and the tests write is `VAR_INPUT`, because code of a page may not write a program's own variables. The plant model
starts at -5 degC outdoors: starting from 0, the 900 s filter showed a wrong outdoor temperature for most of the first hour.

The "Demo mode" sign in the picture is drawn by a soft PLC without a licence; it stops by itself after about two hours.

Not tested: a real controller or I/O; the delays at their real lengths (5 to 60 minutes); TE1 and TE2A out of their range (only as no number); two people on the page.
