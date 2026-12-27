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
| `src/10_blocks.st` | filter, delay, sensor check, PI controller, heating curve, plant model |
| `dh_tests.py` | the tests, about 5 minutes, plant and controllers at ten times real speed |
| `slow_tests.py`, `slow.sh`, `slow/slow.st` | filter, delay and PI controller alone at cycles of 20, 10 and 1 ms and at full length, about 90 s, in a project of its own (`results-slow.txt`) |
| `sensor.sh`, `sensor/` | both sensors out of range, each controller beside a twin, about 4 minutes, in a project of its own (`results-sensor.txt`) |
| `gap.sh`, `gap/` | NaN written while the controllers work, about 3 minutes, in a project of its own (`results-gap.txt`) |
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
- **A temperature out of its range is replaced at once and is a fault after 2 s** (`FB_SENSOR`). Until then the controller goes on with the middle one of the last three good values and keeps its
  integral. Then the alarm comes, the valve goes to 0 and the integral is cleared, and the outdoor temperature becomes its fallback. So the sentence of the task, "valid from -45 to 50, otherwise an alarm
  and the fallback 0", is met 2 s later than word for word; a value out of the range never reaches a controller. A single call is not a fault, whatever its time step, once
  there was a good value: before the first one since the start it is a fault at once, and so it can be after a client wrote into the memory of the block.
  Before, one call was a fault at once. Measured in the PLC, each controller beside a twin that nobody disturbs, both sensors at the same time, the same in all three languages (`sensor.sh`, `results-sensor.txt`):

  | Both sensors | before: valve 1, valve 2; hot water, heating (largest difference) | now |
  |---|---|---|
  | 500 degC or no number for one call | shut: 5.6 and 23.6 % off; 2.2 and up to 2.9 K too cold | nothing, no fault |
  | -200 degC for 1.5 s | shut; up to 8.5 and 3.3 K too cold | nothing, no fault |
  | a wire that breaks: 0.5 s 40 K too low, then 3 s out of range, then good again | 67.5 and 76.4 % off; hot water 14.3 K too COLD, heating 3.6 K too cold | 75.6 and 76.4 % off; hot water 7.7 K too HOT, heating 2.0 K too cold |
  | 10 s out of range | shut; 35.4 and 6.0 K too cold | shut; 31.3 to 31.4 and 5.2 K too cold |

  **The price of the 2 s: a wire that breaks through believable low values makes the hot water hotter than before.** The low value is held until the fault comes, so valve 1 stays open at about 81 % for
  2.5 s instead of 0.5: 65.2 degC beside a twin at 57.5; before, 1.7 K too hot at most. A break that lasts ends cold either way (49.5 K too cold after a minute), and the hot peak now comes before it.
  The bench records only the size of a difference; which way it goes, and the numbers of this paragraph, are from a model of the same loops that gives the records within 0.4.

  After a fault the controller starts from 0, not from where it was: 2.1 s out of range leave the heating valve more than 1 % off for about 2.3 minutes (offline, a model). ONE good call is enough for that
  start, so a bad contact makes the controller go on and off; and a sensor that is good for one call every 2 s or less is never a fault at all.

  What stays: a wrong value INSIDE the range is taken for true. One call 10 K too high moves the valves for that call, by up to 24 %, and leaves nothing behind. Two or more wild values in a row just before the
  sensor fails are what is held for the 2 s. If the input module gives a new value only every few calls, one wild value fills all three places.
- A fault of P1 is an alarm only: hot water flows through the exchanger without it. A fault of P2 closes TV2.
- A loop rests anywhere inside the 0.5 degree dead band of its controller. The tests take 0.8 degrees as "at the set value".
- The three are compared when settled (0.5 degrees, 2 %), not in the middle of a change: the test writes to them one after the other. After different
  histories they may rest up to 1 degree apart, at different places of the dead band: the tests then start all three again from cold.
- The valves of the three can differ a little although the temperatures agree: a loop rests at the edge of its dead band, where the proportional part
  drops in or out. That step is 0.83 % for TV1 and 1.25 % for TV2 (picture above: TV2 24.3, 24.3 and 23.0 %).
- **No NaN stays in a controller.** `PLC_PRG` checks every REAL input before the controllers run: NaN, infinite, larger than 2^40 or too near 0 to
  divide by goes back to the last good value (`F_GOOD`, test 8). Without it a NaN in a set value would act in every
  cycle until somebody writes a number. It checks numbers, not limits. **A client can also write in the middle of a pass**, after that check: so filter, delay, sensor check, PI and curve read their
  inputs once, check that copy and hold their output for the call when it is no number, and the alarm limits are compared as "not inside", so that such a limit does not start a delay again. `gap.sh` writes
  thousands of NaN into each controller while it works: with the first version outputs jumped, some were no number, and standing alarms went away; now nothing moves (`results-gap.txt`).
  The time step `TS` counts from 0 to 1 s only: one write of 1E11 ended the summer stop's delay of an hour before.
  What stays open: the networks hand signals such as `TE1`, `TV1` or `P2_RUN` to each other through the output pins, as a diagram does. A wrong but possible number that a client writes into such a pin
  in the middle of a call acts on the networks after it for that one call; an alarm delay can start again. One write of -1E11 into the time of `FB_SENSOR` (`rT`), or a 0 every second, and a dead
  sensor is never a fault: the value stays held, and only the temperature alarms come, after 300 and 600 s. Give clients write access to set values and buttons only.
  A client can write the memory of the blocks too (OPC UA shows whole instances): filter, delay and PI start again when theirs is no number (tests 9 and 10). The PI keeps its integral three times: a possible number written into one copy is seen, and the two that agree go on (`slow_tests.py`, test 4; before, 4000 written there put the output to 100 %). The lines of `F_GOOD` are in the program, not in the controllers: take them along
  when you copy one.
- **The memory of filter, delay and integral is LREAL.** In the first version it was REAL, and the tests, ten times faster and with a filter of 10 s, did not show what that costs: with
  900 s the steps of the filter get smaller than its last digit and it stops short of its input. Measured from 25 to 15.5 degC: 0.02 degC at a cycle of 20 ms, 0.04 at 10 ms, 0.86 at 1 ms; there
  the summer stop would never have ended at 15.5 (start limit 16). The delay of 3600 s came 3 s early at 20 ms and 71 s late at 1 ms, and with an integral time of 3600 s an error of 0.5 degC added nothing at all.
  Now all three are right at every cycle (`slow_tests.py`, tests 1 and 2: 0 of 2 with the old blocks, 2 of 2 with these).
- **At 0 and 100 % the integral of the PI stands still; it is not set.** The first versions set it from the limit and the proportional part (`I := 100 - P`), a form that is found in many programs. One wrong sample of the
  measurement then moves the integral, and when the sample is gone the valve stands at 0 or 100 % until `TI` has worked it back. One sample 60 K off, with the right output at 50 %: before 100 or 0 % one second later,
  now the same output as the plain law (`slow_tests.py`, test 3).
- **A measured temperature that is no number counts as out of range** (`sensor.sh`; one call of it does nothing: test 11). `FB_SENSOR` tests its bits before it compares. The alarm limits are written as
  "not inside": `NOT (X >= lo AND X <= hi)`. The usual `X < lo OR X > hi` is FALSE for a NaN and would let it through to the controller. Tested on Control Win V3 x64; other controllers may treat the comparison differently.
- At real speed the heating loop needs up to about three minutes to settle from cold; the page test waits for it (limit 240 s).
- All shapes, values, lamps and buttons of the page are made by script. The login page is a **template made once by hand** in the editor.

How it is built: the controllers are function blocks (`FB_DhSt`, `FB_DhFbd`, `FB_DhLd`) with instances in the global list
`G`, and what the page and the tests write is `VAR_INPUT`, because code of a page may not write a program's own variables. The plant model
starts at -5 degC outdoors: starting from 0, the 900 s filter showed a wrong outdoor temperature for most of the first hour.

The "Demo mode" sign in the picture is drawn by a soft PLC without a licence; it stops by itself after about two hours.

Not tested: a real controller or I/O; the delays of 5 to 60 minutes in the whole controller at real speed (the delay block alone: yes); two people on the page.
