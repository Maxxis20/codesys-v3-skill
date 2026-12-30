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

Part of the function block diagram and of the ladder in the CODESYS editor (not online; from the version before, the plant model is network 24 now):

![FBD](shot-fbd.png)
![ladder](shot-ld.png)

The outdoor sensor out of its range for more than 2 s, lamp and "fallback":

![sensor lost](shot-lost.png)

| File | What |
|---|---|
| `vars.st` | the variables, the same for all three |
| `st_body.st` | the controller in Structured Text |
| `gen.py` | the controller as 24 networks; writes `src/20_controllers.st`, `src/dh_fbd.json`, `src/dh_ld.json` |
| `src/10_blocks.st` | filter, delay, sensor check, PI controller, heating curve, plant model |
| `dh_tests.py` | the tests, about 5 minutes, plant and controllers at ten times real speed |
| `slow_tests.py`, `slow.sh`, `slow/slow.st` | filter, delay and PI controller alone at cycles of 20, 10 and 1 ms and at full length, a hold of the PI, about 90 s, in a project of its own (`results-slow.txt`) |
| `sensor.sh`, `sensor/` | sensors wrong, out of range, flickering, late at the start, pump trips of one call and from a chattering contact: each controller beside a twin, many calls in each task cycle, about 3 minutes, in a project of its own (`results-sensor.txt`; the versions before: `results-sensor-before.txt`) |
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
- **A temperature out of its range is replaced at once; after 2 s without a good value the controller stops** (`FB_SENSOR`). Until then it goes on with the middle one of the last three good values and keeps its
  integral. Then (`LOST`) the valve goes to 0 and the integral is cleared, and the outdoor temperature becomes its fallback. So the sentence of the task, "valid from -45 to 50, otherwise an alarm
  and the fallback 0", is met 2 s later than word for word; a value out of the range never reaches a controller. A single call is no fault, whatever its time step, once
  there was a good value: before the first one since the start it is a fault at once, and so it can be after a client wrote into the memory of the block.
- **The alarm (`FAULT`) and the stop are two things.** The alarm counts the bad time less the good time and comes at 2 s; it goes when good time has made up for it, up to 2 s after the sensor is good again. A sensor that is dead for more than half of the
  time gives the alarm, **and the controllers go on**, as long as a good value comes at least every 2 s. Eight patterns, 120 s each, from 1 good call of 95 to 50 of 101: one alarm, no valve moved, 0.0 K; while 10 or 30 l/min are tapped, 3 good calls a second: hot water at most 0.8 K off (`sensor.sh`, test 5).
  With only one good call every 1.9 s while 10 l/min are tapped the hot water is up to 5.5 K too cold, the same as in the version before (offline, a model).
  **The page shows both**: the red lamp is the alarm; the red field "stopped" beside it (outdoor sensor: "fallback") says that there was no good value for 2 s and the controller has stopped. The lamp alone: alarm, and the controller goes on.
  Neither the alarm nor the stop can come and go faster than every 2 s.

  What the block does more, each because the version before did it wrong. Measured in the PLC, each controller beside a twin that nobody disturbs, the same in all three languages
  (`sensor.sh`, `results-sensor.txt`; the version before in `results-sensor-before.txt`). The hot water is the controller minus its twin, + is too hot:

  | Case | before | now |
  |---|---|---|
  | a wire that breaks: 0.5 s 40 K too low, then 3 s out of range | +7.7 and -2.1 K | +2.7 and -3.6 K |
  | the same, 40 K too high | -17.6 K | -8.1 K |
  | 3 s out of range, and the first good value is 40 K too low | valve 1 opens by 72 %, valve 2 by 76 %, for one call | nothing |
  | 10 s with one good call every 3 s | the fault goes and comes: 6 changes | one fault |
  | 120 s with one good call every 1.9 s | no alarm; 0.0 K | the alarm after 2.04 s; 0.0 K |
  | not called for 3 s, 40 degC before and 60 after it, then out of range | holds 40 | holds 60 |
  | -1E11 written into its time `rT`, then a dead sensor | never a fault | a fault after 2 s |

  1. **The last values before a sensor fails are often wrong already.** When they are more than 10 K (`MAX_DIFF`) from the middle one of three values taken 1 s apart, the older one is held. 10 K is for the
     temperatures of this plant, with little margin: the hot water moves by up to 8.8 K in 2 s when 30 l/min are tapped at once (model). Choose more than yours can move in 2 s: with less, a real fast change just before a failure is taken for wrong, and the older value is held. Wrong values that last longer
     than about 1 s before the failure, or less than 10 K, are held as before.
  2. **A stop ends with the third good value**, and the controller begins with the middle one of them. Bad calls between them do not matter, as long as the good ones are less than 2 s apart.
     The price: a sensor with single good calls a little more than 2 s apart stops its controllers for good (120 s of it: hot water 49.5 K too cold, heating 19.4 K); the version before went on and off with it, about every second: 15.4 K and 5.6 K.
     Three good calls together end the stop: with 3 good and 103 dead by turns it goes on and off as the version before did, hot water 6.1 K too cold (before: 6.0 K; offline, a model).
  3. **After a pause in the calls the kept values are not used.** If the first value after the pause is out of range already, the one from before it is held for the 2 s. A pause is more than 1 s and more than three times the time between the two calls before, so a task
     of 1 s or slower works too (test 10: 20 ms, 0.1 s, about 1 s, 1.5 s).

  A short failure costs nothing: up to 1.5 s out of range at rest 0.0 % and 0.0 K; in a load change (0 to 10 l/min, dead from 2 s after it for 1.5 s) valve 1 4.5 % off, 0.4 K. A long one costs what it did before (within 0.2 K):
  3 s -6.0 K, 10 s -31.4 K. After a fault the controller starts from 0, not from where it was: the heating valve is more than 1 % off for 129 s.

  What stays: a wrong value INSIDE the range is taken for true. One call 10 K too low opens valve 1 by 17 % and valve 2 by 26 % for that call and leaves nothing behind.
- **The outdoor filter does not start from one value** (`MEAN` of `FB_LAG1`). With 900 s, a first call that is 30 K wrong was still there after 15 minutes: the set value of the heating 10.6 K too low
  or 9.4 K too high; a sensor that comes up 5 calls late left 1.6 K. Input modules often give 0 or nothing in the first calls. Now the output is the mean of all values since the start until the filter time is over:
  0.0 K after one minute in all three cases (`sensor.sh`, test 6; the 11.9 K and 101 s in its first line come from the plant model, whose lag takes the first valve position as its start). Wrong for longer is not covered so well: 3 s, 20 K wrong, are 1 K after one minute and 0.2 K after five (offline, a model).
  The price: until the filter time is over, the set value follows a real change of the outdoor temperature much faster than the filter would. 10 K warmer 2 min after a start: the set value up to 4.1 K, TV2 up to 7 % from what the plain filter gives, more than 1 % for 32 min (offline, a model).
- **The PI controller starts from an integral of 0**, after a start, a fault or a pump trip. So one wrong value in its first call moves the valve in that call only (tests 6 and 7), it does not stay in the integral.
- A fault of P1 is an alarm only: hot water flows through the exchanger without it. **A fault of P2 is an alarm and shuts TV2 in the same call** (`HOLD` of `FB_PI`), so TV2 is never open in a call in which the contact says that the pump stands. The integral stands still meanwhile
  and is kept; it is cleared when the contact has been there for 1 s in all (`FB_STAND`: the time stands still while the contact is away and is forgotten only after 1 s away without a break, so a contact that chatters cannot hold it off). After that TV2 stays shut for 1 s more when the trip has gone.
  So a single wrong call of the contact costs the heating nothing, and no pattern leaves the valve open while the pump stands. Measured beside a twin whose pump never trips, 13 patterns in three languages (`sensor.sh`, test 7), with the two versions before (the one before measured on the same bench, `results-sensor-before.txt`; the first one offline, in a model that gives the measured numbers of the two others):

  | P2 trips | TV2 open while it is tripped: first version / the one before / now | heating against the twin, K: first / before / now | TV2 more than 2 % off, s: first / before / now |
  |---|---|---|---|
  | one call | 0 / 0.02 / **0 s** | -4.5 / 0.0 / 0.0 | 92 / 0 / 0 |
  | 0.5 s | 0 / 0.5 / **0 s** | -4.5 / -0.4 and +0.2 / -0.4 and +0.2 | 91 / 3 / 3 |
  | 3 s | 0 / 1.0 / **0 s** | -4.6 / -4.7 / -4.7 | 91 / 90 / 91 |
  | every second call, 60 s | 0 / 1.0 / **0 s** | -10.6 / -19.2 / -19.2 | 104 / 88 / 89 |
  | 0.9 s there, 1.1 s away, 60 s | 0 / 27.0 / **0 s** | -10.1 / -5.5 and +2.8 / -5.8 and +2.0 | 99 / 234 / 199 |
  | 0.98 s there, 1.02 s away, 60 s | 0 / 29.4 / **0 s** | -10.6 / -6.3 and +3.1 / -6.7 and +2.1 | 102 / 245 / 206 |
  | 1.5 s there, 1.5 s away, 60 s * | 0 / 20.0 / **0 s** | -10.9 / -15.8 / -15.8 | 101 / 77 / 79 |
  | one call every 0.5 s, 60 s * | 0 / 1.0 / **0 s** | -5.8 / -13.8 / -13.8 | 140 / 51 / 52 |
  | 0.9 s there, 10 s away, 60 s | 0 / 5.4 / **0 s** | -6.1 / -0.8 and +1.0 / -0.9 and +1.0 | 136 / 127 / 124 |

  \* offline in all three columns, not among the 13 patterns.

  **Where it is worse.** Than the version before: with 0.9 or 0.98 s there and about 1 s away the heating gets 0.3 to 0.4 K colder, because the valve is really shut while the pump stands. Than the first version: a contact that chatters all the time counts as tripped, so the heating gets as cold as
  with a pump that stands (every second call: -19.2 against -10.6 K; one call every 0.5 s: -13.8 against -5.8 K), and trips of 1.5 s with 1.5 s between them keep TV2 shut for 1 s more each time (-15.8 against -10.9 K); and with less than 1 s there and at least 1 s away the integral is never cleared and grows between the trips, so TV2 is up to 24.6 % further open afterwards, the heating up to 2.1 K too warm (the first version: 4.3 %, never too warm).
  After these three patterns the loop comes to rest at the other edge of its dead band and stays there: TV2 +1.7 %, the heating +1.0 K, also 10 min later (offline, a model).
  **The command steps to 0 and back even for one call**, 24 % here. A valve with a stroke of 60 s moves 0.03 % in the 20 ms; a fast valve, a relay or a contactor behind this output follows every call of a contact that chatters. The version before gave no step for a single call.
  Where `FB_PI` is used alone: an input that is no number in the first call after a `HOLD` keeps the output at 0 as long as it lasts, not at the value from before the hold. In this program `F_GOOD` and the sensor block stop such a value before the controller, except one that a client writes in the middle of a pass, for that call (by reading).
  Single calls less than 1 s apart add up: one every 0.5 s clears the integral after 25 s (offline, a model).
- **The delays of the temperature alarms and of the summer stop (`FB_DELAY`) start again with every call in which their cause is away.** For a slow temperature that is meant so. A sensor whose readings jump over the limit and back at least once in 300 or 600 s gives no temperature alarm.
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
  in the middle of a call acts on the networks after it for that one call; an alarm delay can start again. Give clients write access to set values and buttons only.
  A client can write the memory of the blocks too (OPC UA shows whole instances): filter, delay and PI start again when theirs is no number (tests 9 and 10). The PI keeps its integral three times: a possible number written into one copy is seen, and the two that agree go on (`slow_tests.py`, test 4; before, 4000 written there put the output to 100 %). A possible number in the other memories does this (by reading and in a model):

  | Written | What happens |
  |---|---|
  | `FB_SENSOR`: 0 into `rT` and `rOld` at least every 2 s | a dead sensor is never a fault: the value stays held, only the temperature alarms come, after 300 and 600 s. Into `rT` alone: alarm and stop come; into `rOld` alone: the alarm comes, the stop does not |
  | `FB_SENSOR`: 0 into `nGood` just before a bad call | alarm and stop from that one call; the stop ends with the third good value. TRUE into `xLost` or `xFlt` while the sensor is good: nothing, but when the next call after a write into `xLost` is a bad one, the controller stops at once and not after 2 s |
  | `FB_SENSOR`: 3 into `nGood` during a stop | it ends with the next good value, and the controller begins with old kept values, for one call |
  | `FB_STAND`: 0 into `rOn` more than once a second | a trip of P2 does not clear the integral; TV2 is shut all the same, the alarm stands |
  | `FB_PI`: a different number into each of two or three copies of the integral at once | the output goes on from its last value; during a `HOLD` from the last one before it, not from the 0 (`slow_tests.py`, test 5). A write into `rLast` in the same moment decides that value |
  | `FB_LAG1`: 0 into `rRun` | the outdoor filter takes the next value whole, right or wrong; it is right again after about 1 min |
  | `FB_LAG1`: 1E11 into `rY` | the outdoor temperature is far out and the set value of the heating at the end of its curve, 20 degC, for about 5.5 h: the filter starts again only when its memory is no number |

  The lines of `F_GOOD` are in the program, not in the controllers: take them along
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
