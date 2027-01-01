# devlib: device library DevLib 2.0 for CODESYS, with faceplates and a demo plant

> **BREAKING CHANGE in 2.0.0, for every task slower than 1 s.** With `TS` 0 the blocks now count the true time between two calls, up to 30 s. Up to 1.0.13 they counted 1 s for each call, however slow the task was.
> **A loop that was tuned on 1.0.13 in such a task can swing on 2.0.0, and in a slow enough task it does not settle at all.** Example (offline port; process that integrates, task of 20 s, `Kp` 2, `Ti` 60, `Td` 0, `LibAnalog` with `FiltT` 2 in front): the level still swings by 18.7 % after 6000 s, where 1.0.13 is quiet.
> The slowest task in which that loop settles is 19 s, before 23 s. With `Td` 10 it is the other way round: 19 to 30 s, before 4 to 11 s.
> **Before the update in such a task: convert the parameters ([rule](#converting-a-task-slower-than-1-s)) and start in Man.** Delays are concerned too: not converted, they are over in T times fewer calls (`DevDly` 60 s in a task of 20 s: after 3 calls, before after 60).
> **Two things more change in such a task when only the version is changed.** `ParLim` compares the times with the true step: every time above 0 that is shorter than the task now sets it, also one of 1 s or more, which stayed dark up to 1.0.13. In a task of 20 s the default `FiltT` 2 of `LibAnalog` does, and `FbTime` 5 of `LibMotor`. It only shows, no output hangs on it; with converted times it is dark again.
> And the simulated loop behind `Sim` of `LibPid` runs with the true time: with the default tuning it swings by 20 % in a task of 20 s, where it came slowly to rest on 1.0.13 ([more](#converting-a-task-slower-than-1-s)).
> Tasks up to 1 s are not concerned by this, nor is a block whose pin `TS` is given: that one still ends at 1 s. Above 30 s a call the block is still wrong, by the factor task / 30. All other changes: [What is new in 2.0.0](#what-is-new-in-200).
>
> **KNOWN FAULT of 2.1.0 and 2.2.0, not repaired yet: behind a sensor fault in the run `LibAnalog` can show the value from BEFORE the fault for one call, with `Bad` FALSE.** When the process has moved meanwhile, the controller begins on that old value, gets the true one in the next call and answers the whole way with its P part: up to 100 % of output in one call (`FiltT` 0). It happens
> - **with `BadDly` 0 behind every such fault, also when every reading is right**;
> - **with `BadDly` up to one call** (the default 0.5 s in calls of 0.5 s and slower) when one of the first two readings behind the fault is wrong, on the side of the old value and beyond it.
>
> **Cover until the next version: `BadDly` of one and a half to two calls** (1.5 to 2 s in calls of 1 s), enough with `FiltT` 0 only, **or `StartT` above 0 with its wire**, which also covers `FiltT` above 0. A `BadDly` of up to one call is no cover. With `FiltT` above 0 a part of the old value comes out behind `Bad` on every version: [numbers and prices](#known-fault-the-value-from-before-a-sensor-fault).
>
> **CHANGED BEHAVIOUR in 2.2.0: when `Bad` goes after a sensor fault, as long as the block has not yet had three good readings since its start.** Two cases, each by one call:
> - **Later with `BadDly` 0**, after a restart into a fault and also after a fault right behind the first good call: in the third good call, up to 2.1.0 in the second. After a restart into a fault one wrong reading came through there.
> - **Earlier when `BadDly` is more than one call and at most two** (0.5 s in calls of 0.25 s up to less than 0.5 s, 1 s in calls of 0.5 s up to less than 1 s, 2 s in calls of 1 s up to less than 2 s), after a restart into a fault: in the third good call, up to 2.1.0 in the fourth.
>
> Once the block has had three good readings nothing changes: [What is new in 2.2.0](#what-is-new-in-220).
>
> **CHANGED BEHAVIOUR in 2.1.0, also for a program that writes nothing:** after a sensor fault `Bad` goes one call earlier, and with it the alarms and all else that waits for it; a pause in the calls begins later (two missed calls are none any more, with `TS` given nor is any gap up to 50 ms); `ParLim` shows other values of `TS`. All of it, with numbers: [What is new in 2.1.0](#what-is-new-in-210).
>
> **THE LARGEST STEP BACK against 1.0.13: two wrong readings after a sensor fault, in calls of 1 s. With `FiltT` 0, `StartT` 0 and the output held through the fault, a reading 30 % too high for 2 s behind it takes the level 15.7 % away from the set value (2.0.0: 15.8 %); on 1.0.13 it stayed there. The cover is `StartT` above 0 with its wire (`Starting` to `PvStart` of `LibPid`), longer than the reading can be wrong: with 5 s a reading wrong for 2 or 4 s does nothing, and one wrong for 5 s takes it as far away again.**
> With `SafeOut` 0 the level is far off already when the fault ends: the same reading makes 48.8 % of 35.0 %, one 30 % too LOW brings it back sooner (24.5 instead of 34.7 %).
> **`FiltT` above 0 is no cover**: output held, level 5.9 % off with 2 s and 2.6 % with 5 s (2.0.0: 9.8 and 5.0; 1.0.13: 5.9 and 4.1). Tank of the demo, `Kp` 2, `Ti` 120. Held output: tests FST0 and FCOV in the PLC; `SafeOut` 0 and the numbers of 1.0.13 with a filter: offline model (`results-level.txt`).

Motor, valve, measurement and PID controller as a **real CODESYS library** (`DevLib`, version 2.2.0), with one symbol and one faceplate per type inside
the library. A small tank plant uses them. Pin names and behaviour follow a written specification that sister versions for PLCnext, TIA Portal and TwinCAT share; the specification
is not published, and nothing here needs it.

**Proven** on CODESYS V3.5 SP22 Patch 1 with Control Win V3 x64 (soft PLC, plant model, no I/O): 85 of 85 tests (`results.txt`, one record a test in
`results/`), a rig that writes NaN while the blocks work (`results-gap.txt`), a restart test (`results-restart.txt`), and both page styles operated with the mouse by script (`results-page.txt`).
**Not a safety function**: a real overfill or emergency stop is hardwired or in a safety controller. `SafIlk` is only its image here.

Prompt to reproduce: [PROMPT.md](PROMPT.md)

![style 1, P01 tripped, its interlocks](img/style1-trip-interlocks.png)
![style 2, the same](img/style2-trip-interlocks.png)

| File | What |
|---|---|
| `lib/*.st` | the library: helpers, `LibMotor`, `LibValve`, `LibAnalog`, `LibPid`, fault texts, colours and state texts for pages |
| `faceplates.py` | the 22 pages inside the library, and the call that checks, compiles and installs it |
| `devices.json` | the devices of the plant, one entry each |
| `gen.py` | `devices.json` -> `demo/20_main.st` and `page.gen.py` |
| `demo/10_plant.st` | tank model with fault switches, alarm list |
| `project.py`, `page.py` | library reference and cycle of the demo project; the overview in two styles |
| `check_defaults.py` | every parameter has the same start value at the pin, in its last-good copy and in its guard, and no block reads a REAL pin twice; `build.sh lib` runs it first |
| `gap.sh`, `gap/` | NaN written into the pins and the memory while the blocks work, about 90 s, in a project of its own |
| `pair.sh`, `pair/` | 1.0.13 beside the version here and the plain law of a PID in one task, about three minutes, in a project of its own (`results-pair.txt`). `pair/1*.st` to `5*.st` are the sources of 1.0.13 with `Old` in the names, `port.py` is the offline copy of 1.0.13, 2.0.0, 2.1.0 and 2.2.0. Its form 2.0.0 stands for 2.0.1: the two differ only after a write into their memory and for a measured value more than 100 spans from `PvLo`, and no row here has either; `loops.py` has the loops, `pair_tests.py` plays each call of them again in the PLC |
| `pair/level.py` | with that port, no PLC: how far the level is from its set value on 2.2.0, 2.0.0 and 1.0.13, thousands of cases (`results-level.txt`) |
| `pair/third.py` | with that port, no PLC: what a rig does not show whose reference loop has the same version (`results-third.txt`, `pair/plc-1.0.13.json`) |
| `cold.py` | what must hold in the first call after a download; run it right after `build.sh load` |
| `results-release.txt` | in which good call `Bad` goes after a fault and after a restart into one, one wrong reading there, client writes, a signal that comes and goes: 48 rows on 2.2.0 and on 2.1.0 |
| `results-release-pid.txt` | the controller behind it: 480 loops on 2.2.0 and on 2.1.0, beside the plain law |
| `results-release-port.txt`, `pair/release.py` | the same question with the offline port, no PLC: every pattern of 12 good and bad calls, other times of `BadDly` and of the call, and the loop behind it |
| `results-stale.txt`, `pair/stale.py` | the known fault of 2.1.0 and 2.2.0 with the offline port, no PLC: the value from before a fault comes out behind it; which settings cover it |
| `results-pause.txt` | the run hours over a pause, and a task that hangs again and again, in the PLC, on 2.2.0 and 2.1.0 |
| `results-restart-fault.txt` | the older and smaller record of the same question as `results-release.txt`: in which good call `Bad` goes after a fault and after a restart into one, and whether one wrong reading comes through, on 2.1.0 and 2.0.1 |
| `results-pair-first-2.1.0.txt` | the first run of `pair.sh` on 2.1.0, one row failed |
| `results-writes.txt` | a client writes into the start values of the D part: the effect with 2.0.0 and 2.0.1, each loop run in the PLC with both |
| `results-online.txt` | the library changed online from 2.0.0 to 2.0.1 under a loop in Auto |
| `results-edge.txt` | which gap between two calls counted as a pause on 2.0.1, `TS` given and not |
| `results-step.txt` | which time a block with `TS` 0 counts: the second call after a start, a pause, a client write into the time of the last call; 2.2.0, 2.1.0 and 2.0.1, by the real clock |
| `results-lost-2.0.1.txt` | the second run of the suite on 2.0.1: 75 passed, 10 not judged, a lane lost its connection five times |
| `results-hiccup.txt` | 2 s without a call in Auto, steady and with a disturbance, beside a twin. Run on 1.0.11 and not since: from 2.0.0 on the D part stands still for two calls more |
| `devlib_tests.py`, `tests.sh` | the tests; seventeen lanes at the same time, about 6 minutes; a lane that lost its connection gets its values back and runs again, up to four times, and what it had shown before the loss is printed. **A FAIL before the loss** is printed again at the end and makes the exit code 1; `results/` and the count of passed tests know the last run alone; the last line says beside it how many had failed before a loss. In the run of `results.txt` these lanes were repeated once: TM1, TM2, TM3, TP1 and TS7, all with "failed: none" |
| `restart_1.py`, `restart_2.py`, `restart.sh` | what survives a restart of the soft PLC |
| `page.steps`, `trend.steps` | the page test; 10 minutes of the plant for the picture of the trend |

```bash
S=../../scripts
$S/cds.sh start && $S/cds.sh plc start
./make.sh                          # library, project, pages, download: about 3 minutes
./tests.sh <host>
./restart.sh <host>
./pair.sh <host>                   # 1.0.13 beside this version, replaces the program on the PLC
python3 pair/level.py; python3 pair/third.py
uv run $S/webvisu.py <host> 1600x900 page.steps --bench --login
```

User and password come from the environment (`CDS_PLC_USER`, `CDS_PLC_PASSWORD`).

## Use the library in another project

1. `./build.sh lib` installs it on the CODESYS machine; `library('DevLib')` in a job of `cds.sh` adds it to a project.
2. Declare the device in a global list and call it once in every cycle. Task cycle 100 ms, at most 1 s for a new project. **A controller that is not called in every cycle** (in an IF, in a step that is not active) and then goes to Auto waits two calls and begins in the third (up to 1.0.10: from old measured values); one that stays in Auto goes on with its old integral: see "not called for a while" below. **Call each measurement before the devices that are interlocked on it**: `Bad` is
   FALSE until its block has run once, so a motor called earlier would start in the first cycle on a broken signal.
   **Do not serve `TS` to clients, or leave it 0**: a client that writes 1 makes the times of a 100 ms block run ten times too fast. One that writes 0.001 makes them a hundred times too slow: a broken wire
   is reported after 50 s instead of 0.5 s. `ParLim` shows a `TS` that is less than two thirds of the real time between two calls, in two steps one after the other (from 2.1.0 on; before: less than half, in one step), below 0.001 (not taken) or above 1; it cannot show one that is too large within that, nor one between two thirds of the time and the time.
   - **A `TS` that is given must be the time of the task, and the task not slower than 1 s. In a slower one leave it 0, that is right there** (from 2.0.0 on). By reading, not run; the same on 1.0.13:
     every call counts `TS`, but 1 s at most. A task of 20 s with `TS` 20: all times are 20 times too long (`DevDly` 60 ends after 1200 s), and `ParLim` is on all the time.
     With a `TS` smaller than 2/7 of the task, and a task slower than 50 ms, every call looks like one after a pause (up to 2.0.1: smaller than half). The same task with `TS` 1: the times are as wrong, `ParLim` is on too, and a controller that goes from Man to Auto holds its output for two calls and begins in the third, 40 s later (see "A block that already waits" below).
   - **With `TS` given, a call that comes later than 3.5 times `TS` (and later than 50 ms) is a pause**; up to there it counts `TS`. **`ParLim` has a rule of its own: it is on while the shorter of this step and the one before is more than 1.5 times `TS`.** Calls that are missing once light nothing; a `TS` that is wrong for the task does. Both compare whole ms (test SLOW).
     **Repaired in 2.1.0, a known fault up to 2.0.1 (`results-edge.txt`): with a given `TS` of 0.01, 0.02, 0.04 or 0.08 s ONE missed call counted as a pause**, `ParLim` was on for that call and the D part of `LibPid` stood still for two calls. The rule was "more than twice `TS`", one missed call is exactly twice, and the REAL of these numbers lies a little below them. By calculation it concerned 489 of the 1000 values from 0.001 to 1.000 s.
     **Where the clock jitters by a large part of the step `ParLim` is no sharp sign** (offline, every call up to 2 ms early or late; that model is not in this repository): in a task of 10 ms it is on in 76 % of the calls with `TS` 0.005 and in 8 % with `TS` 0.007; in a task of 20 ms with `TS` 0.014 in 0.7 %. With the right `TS` it was never on. It only shows; no output hangs on it.
   - **With `TS` 0 the block knows its step from the clock.** A call that comes up to 3.5 times the step before (and up to 50 ms always) counts its true time, 30 s at most. A later one is a pause: it counts at most 1 s, or one step in a task slower than 1 s, and never more than the true time: 0.4 s without a call in a task of 0.1 s count 0.4 s. **So a delay can be late after a pause, never early** (`results-step.txt`; a feedback fault with `FbTime` 1 s, which comes 1.1 s after the start command in calls of 0.1 s, came after 1.1 s with a pause of 0.4 or 0.8 s in it, after 2.2 s with one of 2 s and after 5.2 s with one of 5 s). Two phrases in the comment of `LibCycle` (`lib/10_helpers.st`) are out of date: "more than three steps" is 3.5 steps from 2.1.0 on, and "counts 1 s" means at most 1 s. The comment is corrected with the next version. The first call after a start counts 0, the second its true time, but 1 s at most: 0.3 s counted 0.3 s, 1.5 s counted 1 s.
     In the PLC, calls 0.5, 0.9, 1, 2 and 5 s apart, 5 ms early or late: the D part on a ramp is right within 2 % (test SLOW). Up to 1.0.13 it was two times too large at 2 s and five times at 5 s, and the I part as much too slow.
     **Repaired in 2.1.0, a known oddity up to 2.0.1 (`results-edge.txt`): two missed calls lay exactly on the edge of three steps, and 1 ms decided.** By calculation 8 of the 25 combinations of up to 2 ms early or late were a pause. Now the edge is 3.5 steps, in the middle between two and three missed calls: in tasks of 19 ms and more two missed calls are never a pause and three always are (0 and 25 of 25 combinations). In tasks of 13 to 18 ms that holds up to 1 ms early or late; with 2 ms three missed calls are no pause in 1 to 7 of the 25, and two are one in 1 of 25 at 17 ms (all by calculation, not run). Gaps of 50 ms and less never are: in a task of 10 ms that is up to four missed calls.
     After a pause the D part stands still for two calls.
     **A very long gap is found too**, tested in the PLC with 20 days, 24.9 days and 30 days. The clock of the PLC itself runs over after 49.71 days: a gap of that length, or a little longer, looks like a short one, and no comparison can see that (by calculation).
   - **A task slower than 1 s** is possible from 2.0.0 on, but not recommended for `LibPid`. **The middle one of three in `LibAnalog` is one call of dead time there: 20 s in a task of 20 s**, as on 1.0.13. Above 30 s a call the time is wrong.
3. **Never give a retained pin a start value in the declaration.** `P01 : LibMotor := (OpMode := 2)` sets `OpMode` again at every restart and
   undoes what the operator chose. Set such pins once, as `gen.py` does:

```
VAR_GLOBAL RETAIN
    P01_Set : BOOL;
END_VAR
...
IF NOT P01_Set THEN
    P01.OpMode := 2;
    P01.MaxStarts := 20;
    P01_Set := TRUE;
END_IF
```

   The retained pins are those under `VAR_INPUT RETAIN` in `lib/*.st`. The others (`Sim`, `OvlOk` ...) may have a start value.
   After an online change these flags are still set: a parameter changed in `devices.json` then does nothing until a full download.
4. Do not put the device into a `VAR_GLOBAL RETAIN` list: then its timers and edges are retained too.
5. **Trend: record a plain copy, not a pin of these blocks.** The trend recorder stored only zeros for every variable of an instance that has
   retained pins, without an error, while the page showed the right values. `gen.py` makes the copies `TrendPv`, `TrendSp`, `TrendOut`.
6. Page: a Frame with `DevLib.SymMotor` or `DevLib.FpMotor` (`Valve`, `Analog`, `Pid`) and the device as parameter `Dev`; `page.py` shows it.

Adding a device to the demo: one entry in `devices.json`, a place for its symbol in `AT` of `page.py`, `./build.sh load`. `P02` was made so.

## Pins

The pins are declared at the head of each file in `lib/`. More than the common specification asks for:

| Type | More pins |
|---|---|
| all | `TS` in: 0 = the block measures its cycle; 0.001 to 1 = seconds since the last call, for tests. `Unack` out |
| `LibMotor` | out `RunCmd` (the command, also in `Sim`), `StartWait` (s), `IlkAct` |
| `LibValve` | out `Mode`, `OpenCmd`, `Travel`, `IlkAct` |
| `LibAnalog` | in `StartT` (s, 0 = off; above 0 only with the wire, see below). Out `PvMeas` (before the filter), `Starting` (`StartT` runs) |
| `LibPid` | in `PvStart` (`Starting` of the `LibAnalog` in front). Out `Err`, `Trk`, `PvUsed`, `AlmDev` |

`Status` is a WORD, its bits are listed in `lib/*.st`. Operator pins are inputs that the block itself clears.

## Behaviour worth knowing

- **Motor**: a start while the feedback of the run before is still there: that feedback may drop once; it
  must be back `FbTime` after the start, else code 1.
- A reset with another cause still there (overload open, feedback of a stopped motor) keeps the fault and changes its code to that cause.
- **Limits out of order** (`ParLim`): `LimHH` and `LimLL` stay as set, `LimH` acts at most at `LimHH`, `LimL` at least at `LimLL`.
- 0 is allowed for a delay, a filter time or `Ti` (= none). Below 0, or above 0 but shorter than one cycle, sets `ParLim`. So does every parameter that cannot
  work: a negative `StartWin`, `MaintHrs`, `MaintStarts`, `SpRate`, `DevLim` or `Hyst`, `SafeOut` outside 0 to 100, `BadLo` above `BadHi`, a span of 0 (from 1.0.4 on).
- A `Raw` that is no number (NaN) is bad: test A5. Its bits are tested before anything compares it. Control Win V3 x64 **kept running** when an
  earlier version compared the NaN directly, and the comparison gave "bad"; the TwinCAT runtime of the sister version stopped with a floating point exception (seen there, not published here). Other
  CODESYS controllers were not tried.
- A **parameter** that is no number (NaN, infinite, or above 1.1E12, where products could overflow) goes back to its last good number in the same
  call, or to the pin's start value if that copy is spoiled too; the number is retained. **Each call reads a pin once, into a copy that no client reaches, checks the copy and calculates with
  nothing else** (from 1.0.4 on). Outputs are the same: each block calculates in copies and writes its outputs at the end; the limit checks do not read `Pv` back.
  What stays open: see "What a client can still do". A client can write in the middle of a call. Up to 1.0.3 a NaN that came between the check and the use still acted for one call: the rig (`gap.sh`) saw
  the controller's output jump, high-high go away for its whole delay and the start limit open. In a plant that needs a write within some microseconds of a 100 ms cycle. **`ParLim` shows it until somebody resets or acknowledges** (from 1.0.2 on; before that it was silent). `OutLo` and `OutHi` act within 0 to 100.
- **A limit or a delay parked at a huge number** (1E30, "never") becomes 1E12 with its sign and stays out of reach; `ParLim` shows it once (from 1.0.3 on). In 1.0.3 a
  `StartWin` parked that way blocked every start for good; from 1.0.4 on a motor without a start in its history may start, however long the window is. Up to 1.0.2 it was
  thrown away and the last good limit, or the start value, acted again: an alarm that somebody had switched off that way came back.
- `SpExt`, `TrkVal` and `SimVal` are signals, not parameters: one that is no number and in use keeps the value in force **and shows**: `ExtBad` of the controller (an alarm,
  bit 11 of `Status`, a line on the faceplate; from 1.0.2 on), `ParLim` of the measurement. The controller treats such a `Pv` as bad.
- **The memory of a block repairs itself** (from 1.0.1 on). OPC UA serves the inner variables of a library block too, and a client can write them. In 1.0.0 a NaN
  in the integral of `LibPid` stayed there and the output stood at 100 % for good. A value that is thrown away is not set to 0 but starts again from what is still known; the table below says what each one costs. A wrong but possible number
  cannot be recognised, except in the memories of the controller that are kept in several copies. The general limit for a number that a block remembers is 1.1E12; from 1.0.7 on the controller's output, derivative and ramp and the filter of the measurement have the
  range of their own function (test A4h). **The integral has no range, it is kept four times** (three times up to 1.0.8): the block writes all copies at the end of a call, and when they
  differ at the start of the next one, a client wrote some of them; what most of them say is right, and the controller goes on as if nobody had written (tests A4i, A4m, A4s). A copy that is no number, infinite or beyond 1.1E12 has no vote; one good copy that is left alone is
  kept (A4p). When no two agree, or two stand against two, the integral starts again from the output. "It was in Auto in the last call" is kept four times as well, the mode of the last call and the remembered output three times (from 1.0.9 on, A4r, A4s): up to 1.0.7 ONE
  write into the first, up to 1.0.8 ONE write into the others moved the output. **An online change of a project from 1.0.8 to 1.0.9, and from 1.0.9 to 1.0.10,** in Auto was tried on the soft PLC, with one block at a time. All of this is a lab run without a record here: an integral at the limit of the output, a set value on its ramp and a
  held output went on without a difference. A motor start that waited for its feedback in that moment was not counted (1.0.8 to 1.0.9, lab run). With three controllers and a motor in 4 kB the change was refused, "Out of retain memory", and nothing changed (lab run): during the change that memory holds the old and the new blocks.
  From 1.0.7 the login for the change was refused (lab run): use a download. **What the additional copies cost in time for each call and in memory has not been measured.** Working the integral out again from the output is worse: with the output at a limit it cannot be done. A range would be wrong: after Man to Auto with a large error the integral is rightly far outside of 0 to 100, and a limit that pulls it back
  gives a wrong output when the error turns (test A4k: the library beside the plain law of a PID). 1.0.5 and 1.0.6 had such limits and were never published. **The derivative starts at 0 when the controller takes over**, from Man, tracking or a held output (test A4l): up to 1.0.6 a jump of the measurement
  just before went into the integral with the wrong sign and stayed for the time of `Ti`. What remains stands below, under "What it does not cover". The largest rightful integral is far below (run hours in seconds: 3E9 in 100 years; the
  integral at a gain of a million: 8E7, tested).
- **`LibPid` begins with the middle one of three good measured values** (from 1.0.10 on, tests A4t, A4v), **but from 2.0.0 on not behind a bad signal and not at the end of `Starting`: there it begins at once**, see [What is new in 2.0.0](#what-is-new-in-200). It begins without a bump: in the call in which it takes over (Man to Auto, end of tracking, a bad signal that is good again, the
  first call after a restart) it works out its integral from the present output and the present error. Up to 1.0.9 ONE value 10 K wrong in exactly that call cost, in a model of a heated room in the PLC (20 % per K, `Ti` 400 s): the output up to 55 % too
  high and 45 % too low, more than 5 % off for 82 min, the room 3.5 K; after a restart 100 % and 3.8 K. Now nothing at Man to Auto, at the end of tracking and after a restart; behind the filter of `LibAnalog` too, from 1.0.13 on (see the point on `LibAnalog` below). **Behind a bad signal, from 2.0.0 on, that holds only with `LibAnalog` in front: with `LibPid` alone the one wrong value counts in full** (tests A4t, A4u: the room 3.5 K off; [What is new in 2.0.0](#what-is-new-in-200), point 1). Behind a restart it **waits for three good values in a row**, two calls longer; until then the output stays as it was (up to 1.0.13 behind a bad signal too).
- **An output that is held through a bad signal (`BadAct` 0), and a value that `LibAnalog` holds (`SubstMode` 0), are the middle one of the last three** (from 1.0.10 on, test A4u): the last value before a sensor fails is often wild. Up to 1.0.9
  one value 10 K wrong in the last call before a fault of 10 min: the room 1.8 to 2.3 K off. **Both blocks are needed**: `LibAnalog` says "bad" only after `BadDly`, and until then a held wild value looks good to the controller; with the
  change in the controller alone nothing was won (lab run, no record here).
- **What that costs, with nothing wrong** (A4t, beside the plain law): a set value step of 1 K inside the two calls in which it waits acts through the integral only, the room up to 0.45 K beside, the output more than 5 % beside for 29 min; a value that
  really moves by 0.5 K/s while it takes over: the output 10 to 20 % beside for 3 to 5 s, the room 0.00 K.
- **What it does not cover**, as costly as before: a value that is wrong for two calls or longer right after a bad signal is good again; any TWO wrong ones of the three values, for two defeat the middle one: in the call in which Man goes to Auto or tracking ends and the one
  before it (+20 % of output for 269 s), or in the last two calls before a fault with a held output (-20 % for 200 s). Both are as on 1.0.9, for a value 10 too high; the numbers are a reader's model, not a test of this folder. The tests have it longer: the limit rows of A4t with 2 and 3 calls, the one of A4u
  with 3 s, which is 3 calls, not 2.
- **`LibAnalog` passes on the middle one of the last three good raw values, in front of its filter, always** (from 1.0.13 on, also with `FiltT` 0; tests FONE, FSIDE, FPEAK). A filter spreads one wrong reading over many calls, so behind it all three values of the controller were wrong.
  On 1.0.11 one reading 30 % of the span wrong cost, in the PLC, in calls of 0.1 s (`results-before.txt`): the loop of the demo tank after a restart (`FiltT` 2 s, `Kp` 2, `Ti` 120) up to 40 % too low or 54 % too high, more than 1 % off for about 500 s, the level up to 16 % off;
  one or two calls before Man to Auto 2.6 % for 75 s; the well of pumpstn 16 % after a restart and 10 % at Man to Auto, for up to 33 min. Now at most 0.02 % of output.
  - **The start of the filter: `StartT`, from 1.0.13 on, 0 = off.** With 0 the filter begins as before behind the middle value: at the first call from the first reading, after `Bad` and after a pause it goes on from the value it held. Whoever changes nothing gets 1.0.11, one call later, and **that one call costs more than its name says in some cases: up to 29.3 points of output more than 1.0.11 after a pause in Auto, 7.8 in calls of 1 s, 2.8 after a pause in Man, 2.0 after a fault.**
    183 cases ran in the PLC on both versions (loop of the demo tank: `Kp` 2, `Ti` 120; a pause is 5 s); in 13 the output is better by more than 1 point than on 1.0.11, by up to 51, and in these 9 worse. Largest difference to the same loop without a filter that never sees a wrong reading, and the time with more than 1 %:

    | Case, `StartT` 0 | `FiltT` | 1.0.11 | 1.0.13 | 2.0.0 |
    |---|---|---|---|---|
    | pause in Auto, the level moved by 20 % meanwhile | 0 | 0.0 | -29.3, 0.1 s | as 1.0.13 |
    | the same, by 5 % | 0 | 0.0 | -10.0, 0.1 s | as 1.0.13 |
    | the same, by 20 % | 2 | -27.3, 2.4 s | -29.3, 2.5 s | as 1.0.13 |
    | **calls of 1 s**, after a fault, `SafeOut` 0, +30 % wrong for one call | 2 | +0.9, 0 s | +8.7, 120 s | by the level, below |
    | after a fault, `SafeOut` 0, +30 % wrong for one call of 0.1 s | 2 | +25.9, 410 s | +27.9, 421 s | by the level, below |
    | pause in Man, then Auto, 30 % wrong for 0.5 s, up and down (two cases) | 2 | 7.6, 114 s | 10.4, 81 s | as 1.0.13 |
    | the same, -30 % for 2 s | 2 | -32.5, 121 s | -35.3, 90 s | as 1.0.13 |
    | the same, -30 % for 5 s | 2 | -50.4, 145 s | -53.1, 128 s | as 1.0.13 |

    **Read this table with care: it is the distance of the output from another loop, not of the level from its set value.** After a fault with `SafeOut` 0 a filter still brings the old value, and that drives the level back sooner; the difference is then no harm.
    So the two rows after a fault stand here once more, **measured from the set value** (offline port for all versions; from the first good reading on, 2000 s; `results-level.txt`). 2.0.0 is nearer to it than 1.0.13 in both, though its output is further from that other loop, and 2.1.0 is nearer again:

    | After a fault of 60 s, `SafeOut` 0, `FiltT` 2, +30 % wrong for one call | 1.0.13: peak, added up | 2.0.0 | 2.1.0 and 2.2.0 | plain law |
    |---|---|---|---|---|
    | calls of 1 s | 32.3 %, 6706 % s | 30.4 %, 6248 % s | 27.7 %, 5544 % s | 34.1 %, 7286 % s |
    | calls of 0.1 s | 26.7 %, 5264 % s | 26.3 %, 5162 % s | 26.0 %, 5055 % s | 33.9 %, 7243 % s |

    In the first table the columns of 1.0.11 and 1.0.13 ran in the PLC. "As 1.0.13": nothing has changed behind a pause (by reading; two of these cases are in FST0, with the same numbers); the same holds for 2.1.0.
    The test FST0 does not judge these: its limit is "1.0.11, every reading one call later", so what the one call costs passes it. This table does.
    With `StartT` above 0 (5 s for `LT01` of the demo) the block waits after the first call and after `Bad`, from the first good reading on: `Pv` stands still at the held value (at a restart at the first middle value), the output `Starting` is TRUE, and at the end the filter is SET to the mean of the middle values of the last second.
    So a reading that is wrong for up to `StartT` minus 1 s does not come through.
  - **`StartT` above 0 only with the wire `Starting` to `PvStart` of `LibPid`.** While `PvStart` is TRUE, a controller that is to begin holds its output (or `SafeOut`) and begins without a bump in the call in which `Starting` ends (from 2.0.0 on; two calls later on 1.0.13). One that works in Auto goes on. **Without the wire `StartT` is worse than 0**: the controller integrates against a value that stands still.
    The demo tank after a fault in which the level moved by 20 % (`FiltT` 0, `SafeOut` 0): up to 82.4 points of output off, 43.7 with nothing wrong at all (both in the PLC, FSTX); at a restart with a wrong reading 42.2 more than on 1.0.11 (model).
  - **`StartT` is 60 s at most**: above it 60 counts, below 0 it is off, and one that is no number is replaced by the last good one; `ParLim` shows all three (FPEAK). It is time without control, and a client that wrote 1E9 into it would hold the value for ever after the next fault. Nothing above 5 s was tried with a loop.
    A transmitter that needs minutes after its supply comes back must say so itself, with a current outside `BadLo` to `BadHi`.
  - **`StartT` is no better start. It is a cover against readings that are wrong for some time after a fault, and it is paid for with a slower return when nothing is wrong**: tank of the demo, fault of 60 s, `SafeOut` 0, `FiltT` 2, calls of 1 s, nothing wrong: the peak of the level's distance from the set value was 35.5 % with `StartT` 5 s wired and 30.3 % with `StartT` 0 on 2.0.0, added up 18 % more; on 2.1.0 `StartT` 0 has 27.7 %.
    In none of 80 such cases was it better (offline model of 2.0.0: two processes, calls of 0.1 and 1 s, `FiltT` 0 to 10 s, output held, `SafeOut` 0 and 30).
  - **What `StartT` costs**: no control for that time after a restart and after a fault, and the display stands still. With nothing wrong, `FiltT` 2 s and `StartT` 5 s wired, after a fault of 60 s, beside 1.0.11: the deviation of the level added up is 5 to 24 % larger in calls of 1 s and up to 65 % in calls of 0.1 s, its peak up to 10.3 % of span higher; with `StartT` 0 within 1 % and 0.3 % of span (model of 1.0.13 only, not run in the PLC). **The limits do not wait**: during `StartT` `HH`, `H`, `L` and `LL` judge the middle value with their own delays, for a protection is not blinded by a comfort feature. A real high-high after a fault is seen at once;
    a wrong reading that lasts longer than the delay of the alarm can trip it, as before. One single wrong reading cannot, also with a delay of 0 (FPEAK).
  - **After a pause there is no `StartT`**: the filter goes on from its value and three readings are kept, as before. A pause is no sign of a broken sensor, and to stop the loop for 5 s after each hiccup of a task would cost more than it saves. The price: a reading that is wrong just behind a pause comes through the filter as on 1.0.11.
  - **In normal work nothing else changes**: each loop of the examples behind the new block, beside the same loop behind the old filter, 2000 s after a real change (FSIDE; limits set before the first run). Largest difference of the output, new minus old:

    | Loop | Nothing wrong, no noise | With noise |
    |---|---|---|
    | tank of the demo | +0.002 / -0.010 % | 0.5 % of span: +0.16 / -0.16 %, never more than 1 % |
    | well of pumpstn | +0.001 / -0.005 % | 0.5 %: +1.0 / -1.0 %, more than 1 % for 0.2 s in all; the level within 0.01 % |
    | vessel of batchmixer (`FiltT` 0) | +0.011 / -0.013 % | 0.05 %: +1.5 / -1.5 %, more than 1 % for 52 s in all; the temperature within 0.01 |
  - **The price**: every change comes one call later, and so does every limit alarm. **A peak of ONE call is never seen, not by `HH` or `LL` either, also with `DlyHHLL` 0** (FPEAK); a peak of two calls is. A task that is slow for the process needs a shorter cycle, or its own look at `Raw`. `PvMeas` is still the reading itself, without the middle one and without the filter.
  - **`Bad` goes in the call in which `BadDly` is over**, from 2.1.0 on, as on 1.0.11; from 1.0.13 to 2.0.1 it was TRUE one call longer. The value of that call is the middle one of three all the same: behind a fault in the run the one from before the fault is among them, so one wrong reading does not come through. **But that old value itself can come out when the process has moved in the fault: [known fault](#known-fault-the-value-from-before-a-sensor-fault).** After a restart into a fault there is none from before, and `Bad` waits for the third good one.
    **Repaired in 2.2.0: with `BadDly` 0 it did not wait there.** Up to 2.1.0 `Bad` went in the SECOND good call after a restart into a fault, on two values, and one wrong reading in that call came through: 30 % too high gave 80 instead of 50 % for that call, and `HH` with it. Now it goes in the third good call with any `BadDly` that is over by then, and that reading stays behind `Bad` (`results-release.txt`, 48 rows on both versions).
    **The price: `Bad` stays one call longer after a restart into a fault with `BadDly` 0**, also when nothing is wrong, and the controller begins one call later. Measured from the plain law that begins in the first good call (`Kp` 4, `Ti` 120, `Td` 10, fault of 30 s, in the PLC, `results-release-pid.txt`): in calls of 1 s the level is up to 0.25 % further off with nothing wrong (0.60 to 0.85 %: a tank, output held, `FiltT` 0; single cases in the record) and up to 0.39 % with one reading 30 % wrong in the first or third call; in calls of 0.1 s less than 0.05 %. With the wrong reading in the second call it is at most 1.3 % off instead of 23 %. **A step back by chance: the largest distance from the SET VALUE is up to 3.75 % greater there** in the eight cases with the output held at 0 and that reading too high (single cases in the record): on 2.1.0 the wrong reading threw the output wide open, and that lifted the fallen level sooner.
    **Later too, by one call: a fault right behind the first good call after a start, `BadDly` 0.** There 2.1.0 already had three values, the one from before the fault among them. With right readings the call is lost for nothing: the level is up to 0.34 % further off in calls of 1 s (0.51 to 0.85 %: a tank, output held, `FiltT` 0) and up to 0.04 % in calls of 0.1 s. Only with one wrong reading it is good for something: when the process has moved in the fault and the wrong reading lies on the side of the value from before, the middle one of three is that OLD value, and 2.1.0 gave it out for a call. Behind every later fault 2.2.0 does so too ([known fault](#known-fault-the-value-from-before-a-sensor-fault)). All by the offline port (`results-release-port.txt`), not run in the PLC.
    A signal that is good for two calls and bad for one goes good in the 4th good reading and not in the 2nd; the output and the level are the same. Keep `BadDly` above 0 where you can: then a single good call in a fault does not end it. The beginning of a fault is as fast as before.
    **Repaired in 2.1.0, a step back of 1.0.13 to 2.0.1 against 1.0.11**: with nothing wrong, in calls of 1 s with `BadAct` 1 (`SafeOut`) and `FiltT` 0, the output went back to work one call = 1 s late, up to 1.5 points of output beside a loop that has `Bad` as early as 1.0.11 (2.3 on 1.0.13). Now it is at most 0.7 points (FBAD).
  - **One call costs most after a pause in Auto with `FiltT` 0**: when the process moved by 20 % in the pause, the P part comes one call later than on 1.0.11, 29.3 points of output for one or two calls. After a pause, one good call is not enough for a new held value; two are.
  - **A wire that chatters while `Bad` stands** (broken for 20 calls, wrong for one or two, again and again) does not show its wrong readings with `StartT` above 0 (FPEAK).
  - **What it does not cover**, shown in FLIM, FST0 and FSTX. With `StartT` 0: **two wrong readings in a row** at a restart, after a fault, behind a pause or just before Man to Auto, as on 1.0.11. In a task that hangs again and again they cost most: see "Not covered" under "Missing calls" below. **A transmitter that repeats a wrong reading** is the same case: a slow one (a bus sensor that sends once a second) gives the same number for ten calls.
    With `StartT` above 0: a reading that is wrong for as long as `StartT` or longer comes through in full, and because the controller began later the output can be up to 28 points further off than on 1.0.11, 32 in calls of 1 s (model of the demo tank, 5 s wrong with `StartT` 5). Set `StartT` longer than the sensor can be wrong after its fault, plus 1 s.
    A `FiltT` that is far too large froze the shown value up to 1.0.13 and nothing showed it; from 2.0.0 on it ends at 60 s and `ParLim` shows it (FMAX).
- **A fault that comes and goes is found** (from 1.0.13 on, test CHAT). The delays of `LibAnalog` (`BadDly`, `DlyHL`, `DlyHHLL`), of `LibMotor` (feedback lost, feedback without a command) and of `LibValve` (end position lost, both at once) count the time WITH the cause. They forget it when the cause has been away, without a break, for as long as the delay itself.
  Up to 1.0.11 every good call set them back: 32 of the 47 lines of CHAT fail there, 27 because no fault came in 10 min and 5 only because the limit alarms came one call earlier than now. A cause without a break is found in the same call as before; the limit alarms one call later, for the middle one of three.
  - **The price: an alarm on a noisy value at its limit comes sooner.** A value that is above `LimH` for 10 calls and below for 3 (inside the hysteresis) alarms after 6.6 s with `DlyHL` 5 s; before, never. An alarm that has cleared past the hysteresis takes the whole delay again; before the alarm the hysteresis has no part in it, only the time away counts.
  - With `BadDly` 0.5 s and calls of 0.1 s, three bad calls, a good one and three bad ones are a fault now (0.6 s after the first); before they were none.
  - **Not covered**: a cause that is there for a short time and then away for longer than the delay. With `BadDly` 0.5 s, two bad calls and five good ones, again and again: never a fault.
  - **The price for motors and valves: a feedback contact or an end switch that bounces adds up to a fault**, also on a healthy drive; up to 1.0.11 it never did. In the PLC (CHAT), one call of 0.1 s lost in every 0.5 s: `LibMotor` with `FbLoss` 1 s gives fault 3 after 5 s, `LibValve` (2 s, fixed) fault 4 after 10 s.
    One call lost every 2 s with `FbLoss` 2 s: fault 3 after 40 s (offline port of the independent read). Only the time between two losses counts: as long as the delay or longer, and nothing adds up. Repair the contact, or set `FbLoss` for it; the test FLK went from 2 to 4 s for this reason.
- **One call of feedback does not end the supervision of a start or of a travel** (from 1.0.13 on, test SEEN). The running feedback, or the end position, must stand for 0.3 s before the block takes it as arrived. Up to 1.0.11 a contact that closed for one call made `LibMotor` wait only for a lost feedback: fault 3 one second later, also for a motor whose real feedback came in time,
  and `LibValve` in the same way with fault 4. Now a start without a feedback is fault 1 after `FbTime`, whatever the contact did in between, and a feedback that is there in the call in which the time ends is in time.
- **A controller that was not called for a while forgets its old values** (from 1.0.11 on, tests A4w, A4x). Called in Man, then not called while the plant moves, then called in Auto: 1.0.10 began from a measured value from before the pause. Beside a twin that is called in every cycle, in a model
  that moves by 0.7 % a second (`Kp` 4): after 1 s without a call 2.6 % of output beside, after 5 s 12.8 %, after 60 s 49.7 %, and still more than 1 % beside when the record ended 30 s later (after 1 s: for 16 s). 1.0.9 did not have this fault. Now 0.8 % at most, never more than 1 %, up and down, with `TS` 0 and with `TS` given.
  - **The first calls after a pause wait as those after a restart do**: the output stands still for two more calls, and the controller begins without a bump in the third. What is not as after a restart: the output, the ramp of the set value and the parameters go on from where they were (by reading).
  - **The pause is taken from the real time between two calls, not from the cycle time that the block calculates with.** That one ends at 1 s and is the pin `TS` when it is given, so it cannot show a pause: a pause of a minute looks like a call after 1 s. With `TS` given, a pause is more than 3.5 times `TS`; with `TS` 0 it is more than 3.5 times
    the step before (and more than 50 ms in both). Up to 2.0.1 it was twice and three times. Up to 1.0.11 every call later than 1 s was one, also in a task of 1 s. A shorter one is not seen: 0.2 s without a call cost 0.5 %.
  - **Missing calls: up to 3.5 steps the block is the plain law with the true time** (from 2.0.0 on up to three steps, from 2.1.0 on up to 3.5; test MISS). Output less that of the same controller called every time, in the first call behind the gap, `Kp` 4, `Ti` 120, `Td` 10, process going up (down: the same with the other sign).
    Closed loop: a disturbance that moves the process by 0.7 % a second comes with the gap. Ramp: the measured value goes 0.5 % a second, whatever the output does.

    | Task | loop, from 2.1.0 on | loop, 1.0.13 | loop, plain law | ramp, from 2.1.0 on | ramp, 1.0.13 | ramp, plain law |
    |---|---|---|---|---|---|---|
    | 1 s, one call missing | +4.3 | +13.2 | +4.3 | +0.0 | +9.6 | +0.0 |
    | 1 s, two missing, the next one just in time for three steps | +8.2 | +28.2 | +8.2 | +0.0 | +19.4 | +0.0 |
    | the same, 15 ms late: 3.015 steps (2.0.0: a pause, -12.4 and -0.4) | +8.1 | -12.4 | +8.1 | +0.0 | -10.3 | +0.0 |
    | 1 s, three missing: it is a pause | -10.5 | not run | +11.3 | -0.6 | not run | +0.1 |
    | 0.5 s, one missing | +1.1 | +1.1 | +1.1 | +0.0 | +0.0 | +0.0 |
    | 0.5 s, two missing | +2.9 | +6.7 | +2.9 | +0.0 | +4.7 | +0.0 |

    With `Td` 0 all rows with one or two missing calls are below 0.7 points.
    **The price of the pause rule: a task that hangs again and again.** Calls every 0.1 s, but every fourth one comes after 1 s: each of these is a pause, so the D part stands still in two calls of every four. P and I count the true time, for a pause of up to 1 s counts in full. After a disturbance worth 20 % of output the output is up to 6.7 % off the plain law with the true time (`Td` 10; 10.2 % with `Td` 30, nothing with `Td` 0), the level up to 0.3 % (`Td` 30: 0.6 %); the largest distance from the set value is no larger than that of the plain law. 2.0.0 gives the same numbers.
    `Kp` 4, `Ti` 120, a process of 60 s and an integrating tank. **Measured in the PLC** (2.2.0 and 2.1.0, `results-pause.txt`), within 0.01 of the offline port; 2.0.0 by the port.
    **Not covered, from 2.0.0 on: such a task AND two wrong readings, the first two behind one of its pauses.** One reading 30 % wrong in both calls, `Td` above 0, every fourth call after 1 s: the process goes up to 16.9 % off in calls of 0.1 s and 39 % in calls of 0.02 s; without the hold of the D part it would be 4.3 and 4.8 %. In a held call the old D value stands in the output, so the kick of a wrong start value fades in two calls of every four only. `LibAnalog` with `FiltT` 0 in front does not help: two wrong readings defeat its middle one of three as well.
    It needs both: with one pause alone the two wrong readings cost up to 3.0 % with the hold and 2.4 % without, and one wrong reading is what the hold is for (one pause, first reading wrong: 0.7 % with it, 2.4 % without). To hold the D part only after more than 1 s would change nothing in tasks of 0.286 s and slower, for there every pause is longer than 1 s: calls of 0.3 s, every fourth after 1.1 s, give 9.7 % (3.3 % without a hold).
    All of it is measured from the plain law with the true time and right readings: two lags, 20 and 3 s with `Kp` 2, `Ti` 20, `Td` 6, and 60 and 6 s with `Kp` 4, `Ti` 60, `Td` 10, the worse of the two. **Two rows measured in the PLC** (`results-pause.txt`): calls of 0.1 s, every fourth after 1 s, 16.9 % and 12.6 % on the two processes, where the plain law with right readings is 0; 20.8 % and 15.7 % from the set value, the plain law 4.8 % and 3.1 %. The rows of other cycle times and those without the hold: offline port.
    **Not covered under "Missing calls", in one table:**

    | What | How much | Run |
    |---|---|---|
    | The run hours of `LibMotor`, and the age of its starts (`StartWin`), over a pause | a pause counts 1 s at most, one step in a slower task, the rest is missing. In calls of 0.1 s: 5 s without a call, 4.0 s missing; 30 s, 29.0 s missing. Task of 2 s, 30 s: 28.0 s. `TS` 0.1 given: one `TS` counts, 4.9 of 5 s missing | measured in the PLC (`results-pause.txt`) |
    | A task that hangs again and again, `Td` above 0 | output up to 6.7 % off the plain law with the true time (`Td` 30: 10.2 %), level up to 0.3 % (0.6 %) | measured in the PLC (the same) |
    | The same and two wrong readings, the first two behind a pause | level up to 16.9 % off | measured in the PLC (the same) |
    **The price of true time up to 3.5 steps: `LibPid` WITHOUT `LibAnalog` in front, `Td` above 0, a task that hangs for 3 to 3.5 steps, and a wrong reading in the very next call.** The D part takes that reading, where a pause let it stand still: the peak of the level's distance from the set value is up to 5.1 % larger with `Td` 30, 3.2 % with `Td` 10 and 0.8 % with `Td` 0 (one reading 30 % wrong).
    The same is paid for every gap up to three steps, on 2.0.0 too. Behind `LibAnalog` it is at most 0.01 %. With nothing wrong true time is nearer to the set value or equal (within 0.01 %), except in tasks of 5 s with `Td` 30, where the peak is up to 2.7 % larger. (Offline port, 5184 loops; bench not in this repository.)
  - **A block that already waits is not set back again.** With a `TS` that is always too short (0.01 in a task of 100 ms), every call looks like one after a pause; the block would wait for ever. It begins in the third call (A4w), and a real pause is still found (A4x).
  - `LibAnalog` had the same fault in the value that it holds: 5 s without a call, one good call, then a broken signal, and it held a value from before the pause. Now the last good one.
  - **In Auto before and after the pause** it does not begin again: the integral goes on from where it stood, as in every version before and as the textbook law does. The derivative starts from the present value: up to 1.0.10 it took the whole way since the last call for the movement of one cycle, and with `Td` 10 the output jumped by 50 %
    after 5 s without a call, 13 % of it from the P part. Now 13 % (A4w).
    Beside the twin that is called in every cycle, from the first call behind these 5 s on, while the plant moved by 3.3 %: 1.8 % of output with `Td` 0, more than 1 % for 8 s, the same on 1.0.10; 7.2 % with `Td` 10, where 1.0.10 had 29.7 %. A block that is always called too late keeps its derivative as it was.
    **2 s without a call** (a task that hiccups; `results-hiccup.txt`, one run on 1.0.11, shown and not judged): in a steady loop nothing, 0.00 %. When a disturbance of 40 % comes with the pause and the plant moves by 1.4 % in it: 0.35 % of output with `Td` 0;
    with `Td` 10 up to 12.4 % for 1.2 s, more than after 5 s: it answers the disturbance too late, because the derivative of the twin already works and this one begins at the present value. The textbook law, called in the same way, answers too much: 32 %.
- **A switch of `Sim` empties the three values too** (from 1.0.11 on, test A4y): Sim switched on or off in the same call in which Man goes to Auto, and two of the three were from the other source. 1.0.10 was 12.6 to 12.8 % of output off when the two values were 3.3 % apart. One call later was right already there: only one of the three is old then.
  **The controller cannot see a change of the source in front of it**: `Sim` of the `LibAnalog`, a second sensor, a value chosen by the program. Who switches there keeps the controller in Man or tracking for two more calls, or gives `PvBad` for one call with the switch (by reading, not tested).
- **A program that lets the controller go at a moment of its own choice must wait until the measurement has been good for three calls**: one that lets go in the first good call was right up to 1.0.9 and is wrong now, for the two calls before it are in the middle one of three. The batch mixer did that; on 1.0.10 its vessel went up to 13 K off (lab run), now `src/34_temp.st` of [batchmixer](../batchmixer/README.md) waits for three.
- **`LibMotor` counts a start in `Starts` and `StartsSvc` when the running feedback comes behind a command** (from 1.0.8 on, test FLK). Up to 1.0.7 a feedback that was missing for a moment while the motor ran was counted as a start, and one without any command too. A motor that somebody starts past the block is therefore not counted; its run hours are. **One exception, from 1.0.9 on:** after any command that ended without a feedback the block waits 10 s more for it. That is made for a contactor that pulls in after `FbTime`, when the block has already taken the command away (fault 1; test CNT, not counted in 1.0.8). But a start by hand at the switch within these 10 s is counted too, also behind a short command that the operator has stopped (by a reader's model, not run in the PLC). The start limit was never touched: it counts commands.
- **`LibPid` with `BadAct` 0 (hold the output)**: if the measurement jumps for two calls or longer before it is reported bad (up to 1.0.9: for one), the held output contains the jump times `Kp`, and with `Td` above 0 the kick of the derivative as well; it can stand
  at 0 or 100 % (measured once on the soft PLC with 1.0.8, this and the next number; no shipped test records them: with `Td` 10 and a jump of 10 %, 100 % held instead of 40 %, and still there 15 s after healing). After healing the controller goes on from there without a step, and only the integral brings it back, in the time of `Ti`; with `Ti` 0 nothing does. Not repaired. The default, `BadAct` 1 (`SafeOut`), holds nothing;
  after healing it goes on from `SafeOut`. `Td` 0 makes it smaller and does not cure it: measured with `Kp` 2, 60 % held instead of 40 %; in a model
  with `Kp` 10, 100 %. Where the output must be held, report the bad signal before the measurement moves (short delay in the block of the measurement).
- A signal that is out of range or no number in the **first call** after a start is bad at once, without `BadDly`: a motor interlocked on `Bad`
  gets no `Out` and counts no start. Every later change takes `BadDly`.
- **Starts in `Sim` are not in the start history** and do not use up the start limit; `Sim` off while the motor runs is one start, because the contactor pulls in then
  (from 1.0.4 on). **It passes the same gate as every start**: past the start limit or without a permissive the motor stops instead. A valve has neither; its interlocks act in `Sim` too.
- A negative `Kp` acts as 0 and sets `ParLim`: the direction is `Dir`. The integral stands meanwhile, also at a limit of the output (test SIM; in 1.0.3 it wound from 60 to 474 there in 80 s of block time).
- **After a restart the output of a controller in Auto starts from 0, or from `OutLo`** and moves from there with `Kp` and `Ti`; the mode, the set value and the parameters are kept.
- **`SpLo` or `SpHi` tightened while the set value in force lies outside of the new limit**: with `SpRate` above 0 it goes to the new limit on the ramp, without a step; with `SpRate` 0 at once (test A4j).
- The age of a start does not count the time the PLC stood still: the start limit errs to the safe side.
- **After a restart a motor in Auto whose `AutoCmd` is on starts in the first cycle.** Hold the request back if a person must release it.

## Known fault: the value from before a sensor fault

Of 2.1.0 and 2.2.0, which are the same here in all 6720 loops compared. By the offline port (`pair/stale.py`, `results-stale.txt`), **not run in the PLC**.

The middle one of three is made of the last three good readings, and behind a fault in the run two of them are from before it. In the first good call it is made of old, old, new: that IS the old value. In the second it is old, new, new: the old value comes out only when one of the two new ones is wrong on its side and beyond it. From the third on all three are new.
Up to 2.0.1 `Bad` went one call later and hid the first of these calls.

Fault of 30 s in which the process moves (output held, `SafeOut` 30 or 0, a load of 15 % either way or none; a process that integrates and one of 60 s; `Kp` 2 and 4, `Td` 0 and 10), `FiltT` 0. Level and output are measured **from the plain law on right readings that takes over in the first good call**; the plain law itself steps by up to 5.4 % in calls of 0.1 s and 32.6 % in calls of 1 s.

| `BadDly` | calls every | readings | 2.0.1: largest step of the output / level off | 2.2.0: largest step of the output / level off |
|---|---|---|---|---|
| 0 | 0.1 s | all right | 5.4 % / 0.09 % | **100 % / 27.4 %** |
| 0 | 1 s | all right | 32.6 % / 1.3 % | **100 % / 27.0 %** |
| 0 | 1 s | one 30 % wrong, in good call 1 or 2 | 100 % / 23.5 % | 100 % / 27.0 % |
| 0.5 s | 0.1 s | all right, or one wrong | 5.4 % / 0.7 % | 5.4 % / 0.6 % |
| 0.5 s | 1 s | all right | 32.6 % / 2.1 % | 32.6 % / 1.3 % |
| 0.5 s | 1 s | one 30 % wrong, in good call 1 or 2 | 32.6 % / 2.8 % | **100 % / 22.9 %** |
| 0.5 s | 1 s | one 30 % wrong, in good call 3 | 63.8 % / 2.3 % | 60.7 % / 1.5 % |
| 1.5 s | 1 s | all right, or one 30 % wrong in good call 1 or 2 | 32.6 % / 4.1 % | 32.6 % / 2.8 % |
| 1.5 s | 1 s | one 30 % wrong, in good call 3 | 32.6 % / 4.1 % | 63.8 % / 2.3 % |

The steps of 60.7 and 63.8 % are not this fault: no old value is shown there. A wrong reading in the call in which the controller begins, or right behind it, holds the middle one back for a call, and the D part (`Td` 10) answers when it catches up. 2.0.1 does it too, with other times of `BadDly`.

- **The step goes towards the set value.** So by the distance from the SET VALUE the level comes back sooner: added up it is, with `BadDly` up to 1 s, at most 138 % s worse than with the plain law and up to 3600 % s better, and it overshoots by at most 0.7 % more. What is wrong is a false value shown as good, and a valve or drive thrown from one end to the other in one call.
- **Since when.** With right readings: since 2.1.0. With `BadDly` 0 and one wrong reading in the first or second good call: `LibAnalog` since 1.0.13; there `LibPid` waited for three values behind a fault and did not follow it, from 2.0.0 on it begins at once. 1.0.11 and before have no middle one of three in front of the filter (by reading): no old value, but the wrong reading itself comes through.
- **Cover 1, `FiltT` 0: `BadDly` of one and a half to two calls.** `Bad` then goes in the third good call, and no old value is among the three: not one case in calls of 0.1 and 1 s. 0.9 and 1 s in calls of 1 s do nothing. The price (by reading): `BadDly` acts at the beginning of a fault too, so `Bad`, `SafeOut` and every interlock on `Bad` come that much later. A call that comes late can make the second good call the one in which `BadDly` is over.
- **Cover 2, any `FiltT`: `StartT` above 0 with its wire** (`Starting` to `PvStart` of `LibPid`). Run with 5 s: no old value, no step larger than that of the plain law (at most 0.2 % more). The price: nobody controls for that time; the level is up to 6.3 % further off, and its distance from the set value added up is up to 751 % s larger.
- **`FiltT` above 0 is another matter, and older.** The filter goes on from the held value, so a part of the old value is in `Pv` when `Bad` goes, on every version from 1.0.13 on, with right readings and with the defaults too (`FiltT` 2, `BadDly` 0.5, calls of 0.1 s): largest step of the output 57.8 % on 2.2.0, 55.2 % on 2.0.1, 100 % on 1.0.13. In calls of 1 s the old value adds to it: level off 18.5 % on 2.2.0, 11.5 % on 2.0.1, 5.6 % on 1.0.13. A longer `BadDly` lowers that only in part (11.1 % with 1.5 s); `StartT` is the cover.

## What is new in 2.2.0

**Only the end of `Bad` in `LibAnalog` after a sensor fault, and only as long as the block has not yet had three good readings since its start**: after a restart into a fault, or a fault right behind the first good call. Of all 4096 patterns of 12 good and bad calls, each with nine times of `BadDly`, none differs anywhere else (offline port, `pair/release.py`). No pin and no parameter is new or gone. In the memory `nGood2` is new and `xGoodOld` is gone. **An online change from 2.1.0 was not run**; by reading the new counter begins at 0, which delays nothing once three good readings have passed.

1. **`Bad` goes when `BadDly` is over and three good readings are there**: the middle one of three had three values before this call, or two good readings have come since the fault and this is the third. Up to 2.1.0 the second condition was "good for `BadDly` in the last call already", and with `BadDly` 0 that was true in the second good call. Good call in which `Bad` goes after a restart into a fault:

   | `BadDly` | calls every | 2.1.0 | 2.2.0 | run |
   |---|---|---|---|---|
   | 0 | 0.1 and 1 s | 2 | **3** | PLC |
   | 0.5 s | 0.1 s | 6 | 6 | PLC |
   | 0.5 s | 0.2 s | 4 | 4 | offline port |
   | 0.5 s | 0.3 s | 4 | **3** | PLC |
   | 0.5 s | 1 s | 3 | 3 | PLC |
   | 1 s | 0.5, 0.6 and 0.8 s | 4 | **3** | offline port |
   | 2 s | 1 and 1.5 s | 4 | **3** | offline port |
   | 0.3 s | 0.15, 0.2 and 0.25 s | 4 | **3** | offline port |

   - **Later, with `BadDly` 0**: the table has the restart into a fault. The same, 2 to 3, after **a fault right behind the first good call since a start** (offline port). There 2.1.0 had three values already, and with right readings the call is lost for nothing: numbers under "`Bad` goes in the call in which `BadDly` is over" above.
   - **Earlier, when `BadDly` is more than one call and at most two**, after a restart into a fault: in the third good call. It still stands on three good readings; 2.1.0 waited one call more than its own rule needed. In the PLC this was run at ONE setting, `BadDly` 0.5 s in calls of 0.3 s, and there only the call in which `Bad` goes; the other times and the loop behind them are by the offline port: the level at most 0.01 % further off the plain law and up to 1.2 % nearer, no peak greater (six settings, `results-release-port.txt`). When the signal breaks again right behind that third good reading, 2.1.0 had not gone good at all, and 2.2.0 had.
   - After three good readings, so behind every fault in the run but that first one, nothing changes. The [known fault](#known-fault-the-value-from-before-a-sensor-fault) there is the same as on 2.1.0.
   - The price, and what the controller does behind it, stand under "`Bad` goes in the call in which `BadDly` is over" above. Of 480 loops run on both versions 320 are the same: all with `BadDly` 0.5 (calls of 0.1 and 1 s) and all behind a fault in the run (`results-release-pid.txt`). In the other 160 `Bad` goes later: in 112 by one call, and the controller starts that much later; in the 48 in which the signal comes and goes in the 4th instead of the 2nd good reading, and there output and level are the same.
2. **`HH` no longer sees a wrong reading that was held over a second fault**: up to 2.1.0 it was set by such a reading before that fault and stood while `Bad` was TRUE.
3. A comment in `LibCycle` was wrong and is put right: a pause begins after three and a half steps and counts 1 s at most, one step at most in a slower task, never more than the true time. The code is the same.

## What is new in 2.1.0

The second digit says it: **a program that writes nothing gets other outputs than with 2.0.1, by the rules below:** `Bad` and all that hangs on it, the pause, and `ParLim`. No pin, no parameter and no memory is new or gone, and nothing has to be changed in a project. **An online change from 2.0.1 to 2.1.0 was not run.** The memory is the same, so none is expected to bump; the one that was run is 2.0.0 to 2.0.1 (below).

1. **After a sensor fault `Bad` goes one call earlier: in the call in which `BadDly` is over**, with `BadDly` 0 the first good one. Behind a fault in the run the last two good readings from before it are still there, so the middle one has three values from the first good call on; when the process has moved meanwhile, that middle one can be the OLD value ([known fault](#known-fault-the-value-from-before-a-sensor-fault)). After a restart into a fault there are none, and three good readings are needed, as before; not so with `BadDly` 0 on this version, see 2.2.0. From 1.0.13 to 2.0.1 `Bad` always waited one call more.
   In good readings: calls of 0.1 s the sixth (before the seventh), calls of 0.5 and 1 s the second (before the third); after a restart into a fault the sixth, third and third. With `BadDly` 0: the first (before the second), after a restart into a fault the second, as before.
   - **What hangs on `Bad` comes one call earlier too**: `HH`, `H`, `L`, `LL` and their alarms behind a fault (FPEAK: `HH` in the fifth good call and not in the sixth), the end of `AlmBad` and of its bit in `Status`, and the start of the controller behind it.
   - **With nothing wrong the level is nearer to its set value**, measured from it beside 2.0.0 in 720 cases (three processes, `FiltT` 0 to 10 s, calls of 0.1 to 1 s, output held, `SafeOut` 0 and 30, faults of 30 and 60 s; offline port, `results-level.txt`, which names 2.2.0 now: with `BadDly` 0.5 and these calls the two are the same): in none is the peak or the level added up worse; the peak is nearer in 467, by more than 0.5 % in 128.
   - **With ONE reading 30 % wrong behind the fault** (2592 cases): the peak is worse in none and nearer in 1527. **A step back: added up the level is worse in 10 of them**, by at most 5.8 % s (259 to 265).
   - **A step back: the overshoot to the other side, taken alone, can be larger**: with nothing wrong in 43 of the 720 cases, at most +1.0 % (1.6 to 2.6 %), with one wrong reading in 252 of the 2592, at most +1.8 % (2.1 to 3.9 %). A process that integrates in nearly all of them, the tank of the demo in none.
   - **Two wrong readings stay not covered**, as on 2.0.0. Measured from the set value, two readings one after the other 30 % wrong about the call in which `Bad` goes, 2592 cases (`results-level.txt`): against 2.0.0 the peak is nearer in 1436 and worse in 471, by more than 0.5 % worse in 67 of 864 cases in calls of 0.1 s, 34 of 864 in 0.5 s and 59 of 864 in 1 s. **The largest step back: 0 to 23.0 % in calls of 0.1 s** (integrating process, `Kp` 4, `Ti` 120, `Td` 10, `FiltT` 0, output held, the fourth and fifth good reading wrong: on 2.0.0 the controller was still waiting there); 1.1 and 1.7 % in calls of 0.5 and 1 s. As much the other way round, up to 20.2, 20.5 and 20.8 %. The cover is `StartT`.
   - The block of 2.1.0 beside 2.0.0 and the plain law of a PID in the PLC: 768 runs each, every call within 0.0004 % of the port. After a restart into a fault, calls of 0.5 and 1 s, it is 2.0.0 to the last bit. This bench is not in the repository; `pair.sh` is.
2. **A pause begins at 3.5 usual steps**, no longer at three (at twice a given `TS`). Two missed calls count their true time (jitter of the clock: see `TS` above). **With `TS` given a gap of up to 50 ms is never a pause**: in a task of 10 ms two, three and four missed calls were one on 2.0.1 (more than twice `TS`), now they are not, and the D part goes on. **A `TS` that is too small makes every call look like one after a pause only below 2/7 of the task**, before below half of it: with one between the two a controller waited there and began in the third call, now it begins at once (by reading, in a task slower than 50 ms). The price stands under "Missing calls" above.
3. **`ParLim` for a wrong `TS` looks at two steps**: on when the shorter one is more than 1.5 times `TS`. Up to 2.0.1 one missed call lit it, and a `TS` of just half the task did so in 40 to 60 % of the calls only; now it is on in every call there and never for a call that is missing once. New is also that it is on with a `TS` between 1/2 and 2/3 of the task. Its bit in `Status` goes with it. Its limits stand under `TS` above.
4. The comparisons of a given `TS` are made in whole ms. With 0.01, 0.02, 0.04, 0.08 s and 489 of 1000 such numbers one missed call was a pause.

**Expectations changed because the form changed**, all but the last two rows written down before their first run on 2.1.0 (what the new rows gave on 2.0.1, where they must fail, is in `results-before.txt`):

What the numbers are measured from: FBAD, the output less that of the same loop with the `Bad` of 1.0.11; FCOV and FST0, the output less that of the same loop without a filter (the third loop), not the level; MISS, the output less that of the same controller called every time, first the closed loop, then the ramp; pair bench and FPEAK, good calls. "Within 0.3" is the distance from the number of the offline model, "at most" a limit, "seen" what the PLC gave.

| Test | on 2.0.1 | on 2.1.0 |
|---|---|---|
| FBAD, four rows: what the late `Bad` costs | -0.9 to -1.5 % of output, within 0.3 | at most 1.0 %: the price is gone (seen: at most 0.7 %) |
| FCOV, two wrong readings, `FiltT` 2 and 5, output held | -35.4 and -16.9 % | -21.7 and 9.1 % on either side |
| FCOV, the same, `SafeOut` 0 | 50.2 and 39.6 % | 45.7 and 36.8 % |
| FCOV, `StartT` 5 wired, `SafeOut` 0: wrong for 2 and 4 s, and for 5 s | at most 4.5 %; 56.6 % | **at most 5.7 %**; 55.4 % |
| FST0, after a fault, `FiltT` 2, nothing wrong: the level moved by 20 %; `SafeOut` 0 | at most 25.5; 30.3 % | **at most 26.7; 31.8 %** |
| MISS, 3.015 steps | a pause, -12.4 and -0.4 % | true time, +8.1 and 0.0 %; rows with three missing calls beside them |
| pair bench, `Bad` goes | one call later than `BadDly` | with `BadDly` |
| FPEAK, three rows: good calls until `Bad` goes and `HH` comes, `BadDly` 0.5 s in calls of 0.1 s | 6 | 5 |

The two wider limits (bold) are measured beside a loop without a filter that begins in the call in which `Bad` goes, so that loop begins earlier too: they say what the filter does, not that the level is worse. That is point 1, from the set value.

These first runs were made on a build of 2.1.0 that was not published. In it one client write into `xMid` or `xMid2` let `Bad` go early behind a restart into a fault; a reader found it and it was repaired before the release. The records of 2.1.0 in this folder say which library sources they ran on or carry a later time than the repaired build (2026-12-31, 16:22); all other records are of 2.2.0 now, and those of 2.1.0 stand in the version of this repository before it. The first run of FBAD, FCOV, FST0, MISS and SLOW passed in all 117 rows. **The first run of the whole suite passed 84 of 85** (`results-first-2.1.0.txt`): FPEAK still asked for the 6 calls of 2.0.1, the block gave 5 as point 1 says. The first run of the pair bench had one row that failed (`results-pair-first-2.1.0.txt`): "`Bad` goes" in calls of 0.1 s still asked for the same time as 1.0.13, and it is one call earlier now (0.5 against 0.6 s). Both expectations had been forgotten and were completed; no block was changed.

## What is new in 2.0.1

Two faults of 2.0.0 are repaired, both in `LibPid` and both only for a client that writes into the memory of the block. **A program that writes no memory gets the same output as with 2.0.0, to the last bit**: 192 beginnings (16 states, with and without `LibAnalog` in front, calls of 0.1 and 1 s, heating and cooling), both versions side by side in the PLC. **One exception, reachable without a write: a measured value more than 100 spans away from `PvLo`**, for example a scale of 0 to 1 on a signal of 150. In the third good call behind a pause or a fault, `Td` above 0, 2.0.0 started the D part from the middle one of three; 2.0.1 gives a D part of 0 in that call, as both versions do in every other call with such a value. By reading, not run; none of the 192 beginnings leaves the span that far. Nothing has to be changed in a project. The bench of that comparison is not in this repository; its result is `results-writes.txt`.

- **To see the new tests (LAST, the new rows of A4z) fail on 2.0.0**: take `lib/` and the version in `faceplates.py` from commit `9febc55` of this repository, take the lines from `NEW-2.0.1 begin` to `NEW-2.0.1 end` out of `demo/` (they name memories that 2.0.0 does not have), build the library and the project again and run `./tests.sh <host> TS4 TW2`. The rows that write into the new copies fail there too, but only because nothing is written; they are left out in `results-before.txt`, which has what it gave here.
- **An online change from 2.0.0 is enough, and the output does not bump** (run on the soft PLC, `results-online.txt`): a loop in Auto with `Td` 10 on a process that moves all the time, changed from 2.0.0 to 2.0.1 while it ran. All 12000 calls gave the output of an instance that had made them all on 2.0.0 before, to the last bit, in a plain instance and in one in `RETAIN`. The new copies begin at 1E30, "not written yet", and say nothing in the first call; the old memory counts alone there, as in 2.0.0. From the end of that call on all copies stand.
  Not tried: an instance in a `PERSISTENT` list, and another runtime. If the new copies came up as 0 there and not as 1E30, two of the three would agree on 0, and the D part would begin that one call from 0: the output can then stand at a limit for seconds, as after a client's write on 2.0.0 (by reading). In doubt set such a loop to Man for the change; one call in Man writes all copies.
- **Call an instance from one task only.** Called from two, one can interrupt the other between the lines that write the copies; they then differ although no client wrote. By reading.
- **The copies are compared as REAL, without a look at their bits first** (`rNew1` with `rNew1b`, `rNew2` with `rNew2b`, `rXOl2` and `rXOl3` with 1E30). Everywhere else the block looks at the bits before it compares. On Control Win NaN and both infinities in these copies do no harm (test A4d). On a controller that stops at a comparison with NaN it was not tried.

- The measured value of the last call has three copies, and the two start values of the D part have two and a check against the span. New memories: `rXOl2`, `rXOl3`, `rNew1b`, `rNew2b`. What a client can still do with them: see [the table](#what-a-client-can-still-do).
- The first run of the suite on 2.0.1 passed 84 of 85 (`results-first-2.0.1.txt`). The one that failed, A4d, has a list of the memories that hold 1E30 for "no value"; the two new copies were missing in it. The list was completed; no block was changed. The next run passed 75 and judged 10 not at all (lane TS5 lost its connection five times; `results-lost-2.0.1.txt`), the one after it is `results.txt`.
- **The expected bound was missed and stays on record:** at most 6 % of output off in one call after 1E11 into `rNew1` or `rNew2` was the limit written before the run; the runs gave up to 25.3 %, 2.0.0 the same with one such write into `rNew2` and up to 31.6 % with one into `rNew1`. Measured from the same version in the same loop without the write.

## What is new in 2.0.0

This is the **common form of 2026-12-31**: the sister versions for PLCnext, TIA Portal and TwinCAT get the same rules. "Port" is an offline copy of the block's lines; it was compared with the block in the PLC in 466 rows of up to 1200 calls each, beside 1.0.13 and the plain law of a PID in the same task. The largest difference of the output was 0.0004 %.
Three single runs of that comparison were left out: a task of 20 s with `Td` 10, `FiltT` 2 and the numbers of 1.0.13, on 1.0.13 itself, and the conversion of that case on both versions. There the level swings out of the range of the transmitter. The bench is shipped: `pair.sh`, record in `results-pair.txt`.

**What the numbers below are measured from.** Output: beside the plain law of a PID that sees no wrong reading. Level: from its set value.

1. **After a bad signal `LibPid` begins at once**, in the first good call, and no longer waits for three good values. `LibAnalog` in front still takes the middle one of three. What came last counts: a fault or `Starting` lets the block begin at once; a pause behind it, or a switch of `Sim`, makes it wait for three again.
   - **The price: `LibPid` alone, without `LibAnalog`, with ONE wrong value in the first call after a fault.** The level goes up to 20.2 % away from its set value with `Kp` 2 (`Td` 10: 18.6 %) and up to 24.8 % with `Kp` 4 (`Td` 10: 23.0 %), where it stayed at the set value on 1.0.13 (one value 30 % wrong, output held through the fault, a process that integrates; port, `results-level.txt`). The cover is `LibAnalog` in front, or its `StartT`.
   - Two wrong values in a row behind `LibAnalog`, after a fault or at the end of `StartT`: peak up to 23 % further off, with `FiltT` 2 s and `StartT` 0 at most 7 %; about as many cases are better by as much.
     **In calls of 1 s with `FiltT` 0 and `StartT` 0, a reading 30 % wrong for 2 s after a fault was covered on 1.0.13 and is not now**: output 60 points off (in the PLC, FST0). The levels and the cover stand in the box at the top. One case with a held output is 0.03 % worse than the larger one of 1.0.13 and the plain law; that broke a limit which was set before, and the limit was not widened.
   - **No worse with nothing wrong: port only** (the port equals the block in 466 replayed rows). Measured from the set value: in 720 cases (three processes, `FiltT` 0 to 10 s, calls of 0.1 to 1 s, output held, `SafeOut` 0 and 30, faults of 30 and 60 s) the level is in none further from the set value than on 1.0.13, neither at its peak (the larger of both sides) nor added up, and in 144 its peak is more than 0.5 % nearer.
   - **A step back: the overshoot to the other side, taken alone, can be larger.** With nothing wrong in 33 of these 720 cases by more than 0.05 % of level, at most +1.16 % (4.87 to 6.03 %); with ONE reading 30 % wrong in the first three calls behind the fault in 176 of 2592 cases, at most +1.34 % (5.62 to 6.97 %).
     Both largest ones: a process that integrates, `Kp` 2, `Ti` 60, `FiltT` 10, `SafeOut` 0, load 15 %, calls of 1 s. Peak and added up are worse in none of the 2592 either, and the tank of the demo is never among them (port, `pair/level.py`, record in `results-level.txt`).
2. **At the end of `StartT` it begins at once too**, two calls earlier than before. With `Kp` 4, `Td` 10 and `FiltT` 0 the output is up to 4.4 % further off for some calls than on 1.0.13, and the level is better in each of these cases. This broke a limit too (132 of 8640 rows).
   A reading wrong for exactly as long as `StartT` was still covered on 1.0.13, by the two calls of waiting; now it is not.
3. **True time**, see the box at the top, "Converting" below, and "Missing calls" above. A task of up to 1 s that misses calls, with one wrong reading: 27 of 432 cases are worse than on 1.0.13, by 0.6 % of output at most. Task of 2 s: nothing wrong 6 of 180 worse, by 1.4 % at most; one wrong reading 19 of 144, by 6.1 % at most.
   **A pause call counts at most 1 s for the filter of `LibAnalog` too.** The middle one of three raw values stands in front of the filter and keeps its two values over a pause, so this call passes an old good value and not the new reading: one wrong reading behind a pause of 5 s does nothing, two let 9.5 % of the second one in with `FiltT` 2 and 2.0 % with `FiltT` 10 (port, calls of 0.1 s).
   **When the call behind the pause call is as late again**, it is no pause any more and counts its true time: of two wrong readings 92 % of the second one is in the filter at once (`FiltT` 10: 40 %; 1.0.13: 42 and 10 %). A filter that works with the true time does the same. One wrong reading does nothing there either (port).
   The run hours of `LibMotor` were too few by the factor of the cycle time in a task slower than 1 s; they are right now, as long as the task runs: a pause in the calls is missing in them but for 1 s ("Not covered under Missing calls" above).
4. **`FiltT` ends at 60 s**, and `ParLim` shows a larger one. 60 s is a judgement: a filter as slow as that hides the process from the controller. Who has more gets 60.
5. **The D part starts from the middle one of the first three values and stands still for two calls** after a pause in Auto. That is for one wrong value in the first call: `LibPid` alone, calls of 0.1 s, output off added up over time 396 before and 45 % s now.
   **The price: two wrong values from the first call after a pause.** Behind `LibAnalog` with `FiltT` 0, calls of 0.1 s: 157 before and 377 % s now, peak of the level 5.1 and 6.2 %. `LibPid` alone: 157 and 378 % s, the peak up to 1.9 % higher (36 cases).
6. **`ParLim` compares a time with the settled step**: the shorter one of this step and the step before, less 5 %. One late call says nothing. A task of 1 s with times of 1 s (`FbLoss` starts with that) stays dark while two calls in a row do not both come more than 53 ms late (5.3 %); beyond that it flickers.
   **1.0.13 had this fault in faster tasks**: in a task of 0.5 s with times of 0.5 s and calls 5 ms early and late `ParLim` was on in about half of all calls (test SLOW, also at 0.9 s; `results-before.txt`). The price: a time up to 5 % shorter than the task no longer shows; it acts as one step, as before. No delay and no output uses this number.

The held output through a fault is the middle one of the last three, as before.

**What the middle one of three in `LibAnalog` costs with nothing wrong** (one call of dead time, on 2.0.0 `Bad` one call later as well): peak of the level 0.03 % of span higher in the mean and 0.83 % at worst (on 2.0.0; calls of 1 s, after a fault with a held output; at 0.1 s 0.01 and 0.24 %). Beside the plain law the whole block, with `BadDly`, is 0.14 % higher in the mean and 1.93 % at worst (restart into a fault, 1 s).
**What it buys with one reading 30 % wrong**: that reading adds at most 1.0 % to the peak, without the middle one and with the plain law up to 23 %. (Port, 864 and 9792 cases, every beginning, `FiltT` 0, `StartT` 0.)

### Expectations changed

The first run of the suite on 2.0.0 passed 79 of 83 (`results-first-2.0.0.txt`). No block was changed after it; four tests were, and one was added, FCOV: its numbers were written down before its own first run, so there were 84. **Each of these is an expectation changed because the form changed**, or, where it says so, because the test was wrong:

| Test | Old expectation | First run | New expectation | Why |
|---|---|---|---|---|
| FST0, two rows (`FiltT` 0, calls of 1 s, 30 % wrong for 2 s after a fault) | output at most 2.5 % beside the loop that sees nothing wrong | 60.0 % | at most 61 % | expectation changed because the form changed: the price of (1), the box at the top |
| FBAD, four rows | -2.0, -2.1, -2.3, -1.7 %, each within 0.3 | -1.19, -1.27, -1.52, -0.85 % | -1.2, -1.3, -1.5, -0.9 %, each within 0.3 | expectation changed because the form changed: the output is back at work two calls earlier |
| A4u, wild in the last call before the fault and in the first one behind it | on 1.0.13 as without the wrong values; for 2.0.0 first "no worse than the plain law" | room +3.48 K, plain law +2.56 K | the same numbers as without the wild value before the fault | expectation changed because the form changed: the first value counts at once. The comparison with the plain law was wrong: that one was helped by its own wild output, held for 10 min |
| A4d, `rNew1` and `rNew2` | after a write of no number the memory is below 1.1E12 | 1E30 | 1E30 | expectation changed because the form changed: two new memories whose mark for "none" is 1E30 |

The new numbers of FST0 and FBAD are those of an offline model that ran after the PLC: it explains them, it did not predict them. Changed before the first run, because the form changed: the numbers of MISS, the rows of 2 and 5 s in SLOW (shown before, judged now), and the rows behind a bad signal in A4t (before: as without the wrong value; now: no worse than the plain law).

### Converting a task slower than 1 s

T is the time between two calls in seconds. **Multiply every time by T: `Ti`, `Td`, `FiltT`, `StartT` and all delays. Divide `SpRate` by T.** Then 2.0.0 does what 1.0.13 did, call for call: proven in the port in 27 of 27 cases that can be converted, and in 11 of them in the PLC, with a difference of 0.0000 % (2, 5 and 20 s; `Td` 0 and 10; alone and behind `FiltT` 2).
`Td` times T is right, though it looks wrong: the old block divided the way of T seconds by 1 s, so its D part was T times too strong. Example, 5 s: `Ti` 120, `Td` 10, `DevDly` 60 become 600, 50, 300. The first step after a start counts 1 s at most, so a delay whose cause is there from the first call on ends one call later. `SpRate`, `StartT` and the delays were converted in the port only.

**What cannot be converted:** a `FiltT` or `StartT` whose product is above 60 s (`FiltT` 10 at 20 s: the level is up to 31 % off); a task slower than 30 s; the times fixed inside the blocks (0.3 s for a feedback that comes, 1 s for both end switches, 2 s for a lost end position, 1, 5 and 30 s in the simulations). These are as long as written now, that is, fewer calls than before.
Converted parameters keep the old behaviour, with its faults. A new tuning with the true time is better.

**The law of `Sim` in `LibPid` has not changed, but its time is the true one now, so the simulated loop of a slow task does change: with the default tuning it settles up to 18 s per call.** On 1.0.13 it settled in every task up to 30 s, slowly (port: 0.6 % off after 6000 s at 20 s). At 19 s it swings by 7.9 %, at 20 s by 20 %, at 30 s by 40 %. A simulated loop in a slower task says nothing about the real one.

## What a client can still do

The demo serves everything for reading and writing, because the tests need it. **That is a test setup only: in a plant, clients get write access to set values and buttons, nothing else.**
A client that can write the outputs and the memory of a block can do this (found by reading the code; not every row was tried):

| Write | Effect |
|---|---|
| Motor: `Tripped` or `Fault` FALSE when the cause is gone | cleared without a reset; in Auto with `AutoCmd` on the motor starts in the next call |
| Motor: inner `xCmd` TRUE with `xOutOld` | a start past the start limit and the permissives; interlocks and trips still win |
| Motor: `xOutOld` TRUE before a start, or an age in `aAge` 1E9 | the start is not in the history: start limit escaped |
| Motor: `StartsSvc`, `rSecSvc` | maintenance is due later. Two of `xCount`, `xCoun2`, `xCoun3` FALSE between a command and its feedback, in one gap between two calls: that one start is not counted (up to 1.0.8 one write was enough). The 10 s that a late feedback has are ONE number, `rGone`, without a guard: one write of 11 or more there loses that start, no number (NaN) begins the 10 s again |
| Measurement: `HH`, `H`, `L`, `LL` FALSE while the value is inside the hysteresis | the limit stays off until the value passes it again and the delay has run; in the demo P01 starts at 89.5 % with `LimHH` 90. `gap.sh` tests it far above the limit only, where it comes back in the next call |
| Measurement: `fbGood.ET` large | `Bad` clears without `BadDly` |
| Controller: the same number into three of `rI`, `rI2`, `rI3`, `rI4`, all within one gap between two calls | taken as the integral: a step of the output, up to its whole range, then the loop settles with `Ti`. A huge one, or any with `Ti` 0, stays until the mode is switched to Man and back. Two equal wrong numbers beside one copy that is no number (three writes) are taken in the same way: the output 58 % too high, 40 % still left after 10 min (a reader's model, not run in the PLC). So is one number beside three that are none (four writes; the same model). Two of them, or one number beside two that are none: the integral starts again from the output. The price, 0.2 s after a jump of -10 % with `Td` 10: 22.7 % too high, then 19.3 % too low, more than 1 % off for 429 s, 0.5 % left after 10 min (A4s). Starting again is the neutral choice, not the smallest loss possible: in that case the one good copy was still there; up to 1.0.8 the wrong number was taken there, 52 % off and still 50 % after 9 min |
| Controller: three of the four copies `xPidOld`, `xPidOl2`, `xPidOl3`, `xPidOl4` (it was in Auto in the last call), all within one gap | FALSE in Auto: the integral starts again from the output. TRUE just before Man changes to Auto: no bumpless start, a step of up to 80 %. Two of them do nothing from 1.0.9 on (A4s; 1.0.8: 23 % too high, 19 % too low and more than 1 % off for 429 s, and the step of 80 %) |
| Controller: two of the three copies of the last mode, `nModeOld`, `nModeOl2`, `nModeOl3`, or of the remembered output, `rLast`, `rLast2`, `rLast3`, within one gap | 3 (it was in Cas) while the set value is on its ramp: the present ramp value is written over the operator's `OpSp`, for good; -1 (never called): the set value jumps to its target; a number from 0 to 100 into the output while it is held (`BadAct` 0 and a bad measurement): that is the held output. ONE write does nothing from 1.0.9 on (A4s; `results-before.txt` has 1.0.8: `OpSp` 17 too low and the output 16 % with it, for good; 39 % too high and 103 s; 50 % too high and 530 s) |
| Controller, measurement: two of `rPv1`, `rPv2` just before the controller takes over, two of `rOut1`, `rOut2`, `rLast` or of `rF`, `rF1`, `rF2` just before a fault, within one gap | a wrong start of the integral, a wrong held output or value: as one wrong measured value on 1.0.9. ONE write does nothing (A4v) |
| Every block with `TS` 0: the time of the last call, `fbTs.tOld`, written ahead of the clock | never a negative step: the block takes it for a pause. **ONE write makes this one call count 1 s (one step in a task slower than 1 s): a delay ends up to 1 s early, and the I part of the controller goes 1 s too far** (run, `results-step.txt`: a feedback fault due after 1.1 s came after 0.2 s; the output went 1.0 % in that call instead of 0.1 %). The next call counts its true time again. With both copies of the step, `fbTs.tStep` and `fbTs.tStep2`, written large as well, three writes: 30 s at most. With `TS` given the time stays `TS`, so no delay and no I part moves; but the call counts as a pause (run), so the D part stands still for two calls (by reading). `ParLim` stays off on 2.1.0, for it looks at the shorter of two steps; on 2.0.1 it is on for that call (both by reading) |
| Controller: the memory of the pause, just before the first call behind it (A4x) | the flag `fbTs.Gap`: nothing, it is worked out in each call before it is used. One of `xWaitOld`, `xWaitOl2`: nothing. One of `fbTs.tStep`, `fbTs.tStep2`: small: a pause that is none, two calls of waiting; large: nothing. A large number into both: the next pause is missed (by reading). One copy of `xGapOld`, `xGapOl2` or of `xSimOld`, `xSimOl2`: nothing (A4y); both: a kick of the derivative after a pause, or a switch of `Sim` that is not seen. **Both of `xWaitOld`, `xWaitOl2` TRUE in one gap, or the time of the last call `fbTs.tOld`: the pause is not seen, as on 1.0.10** (12.8 % after 5 s). Both FALSE before every call, in a block where every call looks like one after a pause (`TS` always too short): it waits for ever and the output is held (by reading, not tested) |
| Controller: the memory of "begin at once" and of the start of the D part, between two calls behind a pause (A4z) | one write into `xSoon`, `xSoon2`, `nNew`, `rNew2` or `rNew2b`: the level within 0.01 % of the same without a write. **One write into `rNew1` alone (or `rNew1b`): the output is up to 31.6 % off in the call in which the D part starts, and in 4 of 232 rows it touches a limit for 1 or 2 calls; on 2.0.0 the same 31.6 %, and a limit in 2 of 232 rows.** The other value stands for it, and that one is a call older. The level is nearer to the set value than on 2.0.0: its largest distance is not raised (+0.000 %), on 2.0.0 by 0.158 %. TRUE into both `xSoon` and `xSoon2` while the controller waits: it begins on the next value, with nothing against one wrong one; 3 into `nNew` before every call: no D part (both by reading). **`rNew1` and `rNew2`: repaired in 2.0.1.** Each has a second copy (`rNew1b`, `rNew2b`). A value whose copies differ, or that is more than 100 spans away from `PvLo`, counts as bad: the other value stands for it, and for both the present one. On 2.0.0 200 into both held the output at a limit for up to 14.0 s, and 1E11 into both for up to 5 calls; now neither reaches a limit (span 0 to 100, `Kp` 4, `Ti` 120, `Td` 10; offline port, checked in the PLC, `results-writes.txt`). What stays with both written: the one call in which the D part starts can be up to 25.3 % of output off. All these numbers are measured from the same version in the same loop without the write. **Not covered: the same number into both copies of both in one gap: up to 14.0 s at a limit, the level up to 5.6 % further from the set value, as on 2.0.0** |
| Controller: the measured value of the last call, `rXOld`, `rXOl2`, `rXOl3`, `Td` above 0 | **ONE write does nothing: repaired in 2.0.1** (test LAST). There are three copies, and the two that agree win. When no two agree the present measured value is taken, for it is the only number that no client can have written into the memory: the D part of that one call is missing. While the measured value is bad too, there is none: then the block takes `PvLo`, not the present reading (by reading; it needs two writes). Up to 2.0.0 there was one copy, and one write of a number near the span put the output at a limit for seconds, at any time in Auto: steady at 35 %, span 0 to 100, 200 written, `Kp` 4, `Ti` 120, `Td` 10: 4.0 s in calls of 0.1 s and 5.0 s in calls of 1 s, the measured value 4.6 and 5.7 % away from the set value; `Td` 30: 10.1 and 11.0 s, 10.5 and 11.3 %. **Not covered: the same number into two copies in one gap between two calls: the same seconds as before.** The worst of 20 numbers tried (60 to 9900 and the same negative): 7.0 s at a limit and 6.3 % away with `Td` 10, 15.0 s and 12.7 % with `Td` 30. With `Td` 0 nothing happens. Process of this example: 1 % for each %, 60 s |
| Controller: `Sim` switched in every call | each switch empties the three values: a controller that is to begin waits for ever, the output is held (a reader's model, not run in the PLC) |
| Measurement: `xGapOld` or `xGapOl2` TRUE just before the first call after a pause | one of the two does nothing (from 1.0.13 on, A4w). Both between the same two calls: the values from before the pause are kept, and when the signal breaks within two calls the held value is one from before the pause (by reading) |
| Measurement: a possible number into `rR1` or `rR2`, one of the last raw values; one into `rRun` or `rRun2`, the time of `StartT`, or into `rSet`, `rSet2`, `nSet`, the mean of its last second; 3 into `nGood` | nothing in the controller behind it (FLIM, FSTX). Into both `rR1` and `rR2` between the same two calls: one wrong value, as two wrong readings are. No number into both `rSet` and `rSet2` in the last second of `StartT` starts the mean again with fewer values: `Pv` was 0.12 % beside the twin, the level later ran 0.06 % beside it, and a limit switched up to 5 calls of 0.1 s earlier or later (measured in 2 of 6 rows, FLEFT; more on a flatter course), all else as the twin. A large number into both `rRun` and `rRun2` ends `StartT` in the next call; the same number into `rSet` and `rSet2` is taken for the mean (by reading) |
| Measurement: `xMid`, `xMid2`, the two copies of "the middle one had three values" | **ONE write does nothing wrong** (run, `results-release.txt`): TRUE into one of them during a fault into which the PLC was restarted does nothing; FALSE into one of them during a fault in the run does nothing with `BadDly` 0.5, for the first good call sets both again; with `BadDly` 0 `Bad` stays one call longer. **Not covered: TRUE into both in that fault, two writes**: `Bad` goes in the second good call and not in the third (`BadDly` 0.5, calls of 1 s), and a wrong reading in that call comes through, 80 instead of 50 %, with `HH` (run on 2.1.0, `results-restart-fault.txt`; on 2.2.0 by reading, these lines are the same. With `BadDly` 0 run on 2.2.0: `Bad` goes in the first good call). Up to 2.1.0 ONE write of TRUE into `xGoodOld` between the first and the second good call did the same; that memory is gone |
| Measurement: `nGood`, `nGood2`, the two copies of "good readings since the fault" (new in 2.2.0) | **3 into ONE of them does nothing**, in the fault or behind the first good call: the smaller one counts. **0 into one of them between the first and the second good call after a restart into a fault, `BadDly` 0: `Bad` goes in the 4th good call and not in the 3rd**; in the fault 0 or -32768 does nothing. **Not covered: 3 into both, two writes**: `Bad` goes in the first good call, and a wrong reading in the second one comes through, 80 instead of 50 %, with `HH`; the same as TRUE into both `xMid` and `xMid2` (all run, `results-release.txt`). Who writes 0 into one of them AND FALSE into `xMid` or `xMid2` before every call holds `Bad` for ever (by reading) |
| Measurement: `Bad` FALSE in the call before a fault heals | `StartT` does not run after this fault, the filter goes on from the held value (by reading). The same without a client when the signal heals while `Sim` is on |
| Controller: a number near the span into the ramp `rSp` | the set value in force jumps there and ramps back with `SpRate`: at most the time for 2 x span, and for the distance of the set value below `PvLo` if it lies there; with `SpRate` 0 it is back in the same call. The other side of this check: with `SpLo` and `SpHi` parked far outside, the ramp works only from one span below to one span above the span of the measurement; to a set value further out it goes by a step |
| a button (`OpStart`, `OpStop`, `OpReset` and the others) | as if the operator had pressed it. No press is lost: a block clears a button only when it has seen it (from 1.0.7 on; before, a press between the reading and the clearing was lost: about 2 % of the presses, 29 of 1456, measured with 1.0.6 in the rig of `gap.sh`, whose blocks fill most of the cycle; that record is not shipped. None now, `results-gap.txt`) |
| Measurement: `StartT` made large; controller: `PvStart` TRUE where nothing is wired to it | after the next fault or restart the value stands still for up to 60 s (`ParLim` shows a larger number); a controller that is to begin holds its output for as long as the pin is TRUE, one that works goes on. Write both in every call where the program does not use them, as pumpstn and batchmixer do |
| any inner delay: `ET` large | what it delays comes at once: an alarm, a limit, a fault of the motor or the valve |
| a delay that adds up: `Away` large, or `ET` 0 | the time counted so far is forgotten, the delay runs once more in full. Written before every call: the fault is never found (by reading) |
| Valve: `OpenCmd` changed again and again | the travel time starts again each time: a stuck valve is not found |

## What a thrown-away value costs

| Value | Starts again from | Lost |
|---|---|---|
| `LibPid`: output | the last output that `OpOut` followed (in 1.0.1 from `SafeOut`, and with `BadAct` 0 it stayed there) | nothing in Auto; in Man it is the operator's value |
| `LibPid`: integral, any number written into one of its four copies, also a possible one | what most of them say | nothing. Two or three copies that are no number (NaN, infinite, beyond 1.1E12) in the same call: the good one is taken, nothing lost (from 1.0.8 on; 1.0.7 threw it away, up to 59 % off, test A4p). No two agree, two against two, or none left: the present output, as when Auto is switched on. At rest that costs nothing; 0.2 s after a jump of the measurement with `Td` 10 the output was up to 42 % off (test A4n), with none left up to 59 % (A4q), for the time of `Ti`, with `Ti` 0 until the mode is switched to Man and back. The same number in three copies is not recognised, see above |
| `LibPid`: derivative | 0 | one derivative kick is missing |
| `LibPid`: set value in force, ramp | no number: `OpSp`, or the external one in the same call; more than one span outside of the span: the same, also with `SpLo` and `SpHi` parked at 1E30 | the rest of a set value ramp. A number nearer than that is not recognised: from there it ramps back with `SpRate` |
| `LibPid`: simulated process | the present output | the simulated value jumps |
| `LibAnalog`: filter, also a number that the transmitter cannot show | the measurement, or the value last shown when that is bad; a wrong number while the signal is bad: the end of the range | the filter time once |
| `LibMotor`: run hours | the hours last shown | less than the last digit shown |
| `LibMotor`: a start in the history | a start just now | the start limit can block earlier than it must, up to `StartWin` |
| any delay or timer | 0 | the delay runs once more in full |

## Tests

| Tests | What | Result |
|---|---|---|
| M1 to M5 | motor: start, stop, trips and first cause, supervision, start limit, counters | pass |
| M6, M7, M8 | faults 2 and 4, held start button, permissive, trip while stopped; restart with the old feedback; welded contactor | pass |
| V1, V2, V3 | valve: travel, interlocks; both limits, lost end position, not closed, fail open | pass |
| A1 to A5 | measurement: scaling, limits, delays; substitute, `Sim`, limits out of order, NaN | pass |
| P2 to P6, PC | controller: step, limits, bumpless changes; NaN, derivative after a bad PV; cascade, tracking, bad PV with hold | pass |
| SIM (motor, valve, PID) | `Sim` of each type | pass |
| A4b (`cold.py`, `restart_2.py`) | no good signal in the first call, cold and warm: motor in Auto behind it, start counter | pass |
| A4c (one a type; `cold.py`, `restart_2.py`) | NaN and both infinities into every REAL parameter; a NaN in every call from the first on, also over a restart | pass |
| A4d (one a type) | NaN, both infinities and 3E38 written by a client into every REAL and LREAL that a block remembers, its delays included. **Two are exempt, `rSet` and `rSet2` of `LibAnalog`**: with `StartT` 0 the block neither reads nor cleans them. They were taken out after the test had failed on them; what a NaN left there does later is FLEFT | pass |
| A4h (`LibPid`, `LibAnalog`) | 1E11 and -1E11, numbers that the general check lets pass, into each number that the block remembers. On 1.0.4 the integral held the output at 100 %, a held output stood at 1E11, the ramp and a filter of 60 s were gone for good | pass |
| A4i (`LibPid`) | numbers from -4000 to 4000 into the integral, also possible ones: the output stays and answers the next error at once | pass |
| A4j (`LibPid`) | limits of the set value tightened: no step with a ramp; `SpLo` and `SpHi` parked at 1E30: a number of 1E11 in the ramp is gone in the next call | pass |
| A4k (`LibPid`) | beside the plain law of a PID on the same loop, in the PLC (it begins with the middle one of three, as the library does): Man to Auto with an error of +45 and -45 %, then one sample 60 % off, a set value that crosses the measurement for 10 s, or noise of 2 %; `Ti` 120 and 0, `Td` 0 and 10: 18 runs of 300 s, the outputs differ by less than 0.05 %. On 1.0.6, with its limit on the integral, up to 50 % apart | pass |
| A4k, second part, no verdict | what beginning with the middle one of three changes: the library beside the plain law **that begins from the last value**, both on the same signal with noise of 2 %, `Kp` 2. The library stood 2.4 % above it, with `Td` 10 up to 24.5 % above; never below. That is one draw of the noise: with another the sign can be the other. The difference stayed for the whole 300 s (more than 0.5 % apart for 294 to 295 s, with `Td` 10 for 157 and 262 s; with `Td` 10 the noise drives both outputs to the same limit again and again, by the law, not recorded), for in this rig the plain law drives the loop, and nothing takes the difference out of the integral of the library. With each law in a loop of its own (A4t, a heated room, noise of 0.1 K, 20 % per K, `Td` 0 and 30) the plain law was at most 0.8 % above and 0.3 % below the library, the room within 0.05 K | shown |
| A4l (`LibPid`) | the measurement jumps by 40 % 0.3 s before the controller takes over, from Man and from tracking: 24 runs beside the plain law; the derivative starts at 0 there. Before the repair up to 98 % apart | pass |
| A4m (`LibPid`) | 4000 written in the PLC into each of the four copies of the integral, one per call, 0.2 s after a jump of the measurement of 1 % and of 10 % (output at its limit): 24 runs beside the plain law, as if nobody had written. With two copies and a start from the output instead: 16 % apart after 1 %, 42 % after 10 %, where the output stands at its limit | pass |
| A4n (`LibPid`) | three different numbers in three of the four copies, in the same call: 24 runs; the integral starts again from the output. The record says what it costs: with `Td` 10 up to 42 % too high or 24 % too low, at most 0.2 % with `Td` 0 and jumps of up to 10 % | pass |
| A4o (`LibPid`) | NaN, both infinities, 2E12 and -2E12 into one copy of the integral, the remembered output or the pin `Out`, 0.2 s after a jump, beside a twin: 250 runs without a difference | pass |
| A4p (`LibPid`) | the same into two copies in the same call: 150 runs without a difference; on 1.0.7 all 150 off (`results-before.txt`) | pass |
| A4r (`LibPid`) | FALSE into the first three of the four copies of "it was in Auto", one at a time; no test writes into the fourth copy alone, of this memory or of the integral (by a reader's model a write there does nothing): 30 different runs beside a twin, each five times, without a difference; on 1.0.7, with its one copy, all 10 off, each five times (`results-before.txt`) | pass |
| FLK (`LibMotor`) | running feedback missing six times for 0.1 to 0.5 s, falling late, and coming without a command: 2 starts counted; 9 on 1.0.7 (`results-before.txt`). `FbLoss` is 4 s in it from 1.0.13 on, for the times without feedback add up now | pass |
| CNT (`LibMotor`) | FALSE into each of the three copies of "a start whose feedback has not come yet"; a feedback 2 s after the fault "no feedback": the start is counted; 11 s after it, without a command: none. On 1.0.8 both starts were lost (`results-before.txt`) | pass |
| A4s (`LibPid`) | possible values written in one gap: the last mode, the remembered output, "it was in Auto" (two copies), the integral (two copies, and one beside two that are no number), in a ramp, with a bad measurement, behind a jump, before Man goes to Auto. Each controller of the twin has its own loop, 10 min: no difference, but for the integral, which starts again from the output. On 1.0.8 all kinds were off (`results-before.txt`) | pass |
| A4q (`LibPid`) | the same into all four copies: starts again from the output; up to 59 % too high or 38 % too low | pass |
| A4t (`LibPid`) | begins from Man, tracking and a restart with one value 10 K wrong, up and down, also cooling, noise, `Td` 30, from an output limit, in a fast loop: as without it. **Behind a bad signal (output held or safe) one wrong value counts from 2.0.0 on**: no worse than the plain law, the room up to 3.5 K off. The price and two cases that are not covered stand in the record beside the plain law. On 1.0.9 23 of the 34 lines fail (`results-before.txt`) | pass |
| A4u (`LibPid`, `LibAnalog`) | one wild value in the last call before a fault of 5 s and 10 min, also with `Td`, cooling, in a fast loop, and with `LibAnalog` in front: the room at most 0.03 K off, the fast loop 0.2 %; two wild calls or more are not covered (the row with a limit has 3 s, which is 3 calls), nor a wrong value in the first call behind the fault without `LibAnalog` (from 2.0.0 on). On 1.0.9 12 of the 15 lines fail (`results-before.txt`; A4t and A4u ran there in a project that is not in this repository, checksum of its sources 4531e36389: the rigs of `demo/19_start.st` without the writes into memories that 1.0.9 does not have) | pass |
| A4v (`LibPid`, `LibAnalog`) | 90 and NaN written once into each of the six values that are kept for it (`rPv1`, `rPv2`, `rOut1`, `rOut2`, `rF1`, `rF2`), just before they are used: nothing | pass |
| A4w (`LibPid`, `LibAnalog`) | not called for 1, 5 and 60 s while the plant moves, then Man to Auto or the end of tracking, heating and cooling, `TS` 0 and 0.1: at most 0.8 % beside a twin that is called in every cycle; with `Td` 10 up to 6.7 %, 1 s long; in Auto before and after: the first step is that of the P part. It fails on 1.0.10 (`results-before.txt`) | pass |
| A4x (`LibPid`) | a `TS` that is always too short, with a pause; one write into each memory that belongs to the pause | pass |
| A4z (`LibPid`) | one write into each memory of "begin at once" and of the start of the D part, just before the second call behind a pause: within 3 % of the same without a write. From 2.0.1 on also 1E11 and 200, each sign, into both start values and into both copies of the first one, behind a pause and a fault, the plant up and down: the same 3 %. On 2.0.0 all 24 rows with both values written fail, up to 72.7 % of output off (`results-before.txt`). 200 into both copies of both is shown without a limit: not covered | pass |
| LAST (`LibPid`) | 200 and -150 written once into each of the three copies of the last measured value, steady and with the plant moving, `Td` 10 and 30, calls of 0.1 and 1 s, heating and cooling: not one bit beside a twin. Different numbers into two copies: at most 8 % for the one call. The same number into two copies: shown, not covered. On 2.0.0 the same write holds the output at a limit for 4.0 to 14.0 s (`results-before.txt`) | pass |
| A4y (`LibPid`) | `Sim` switched off or on in the call in which Man goes to Auto, and one call before: at most 0.8 % beside a twin that had the same source all the time; one write into the memories of that switch and of the derivative. It fails on 1.0.10 | pass |
| FSIDE (`LibAnalog`, `LibPid`) | three loops behind the new block beside the same loops behind the filter of 1.0.11, with and without noise; on 1.0.11 every difference is 0.000, so the filter of the rig is the old one | pass |
| FONE (`LibAnalog`, `LibPid`) | one reading 30 % of the span wrong, up and down, at a restart (first and second reading) and one or two calls before Man to Auto: at most 0.1 % of output beside the twin without it. On 1.0.11 16 of the 17 lines fail (`results-before.txt`; the 17th has `FiltT` 0) | pass |
| FLIM (`LibAnalog`) | one write into each memory of the filter; cases that are not covered, shown without a limit | pass |
| FST0 (`LibAnalog`, `LibPid`) | `StartT` 0, nothing wired: a reading 30 % wrong after a fault, a restart and a pause, nothing wrong, the level moved, calls of 1 s, beside the same loop without a filter. Limits from an offline model, set before the first run: 1.0.11 with every reading one call later, or the same block with nothing wrong, plus 1 %; the rows in calls of 1 s against 1.0.11 itself; two of these, wrong for 2 s after a fault, show the price of 2.0.0 (model: 60 points of output, limit 61) | pass |
| FST5 (`LibAnalog`, `LibPid`) | `StartT` 5 s, wired: the same, a reading wrong for up to 4 s. Not above the same block with nothing wrong, plus 1 % | pass |
| FCOV (`LibAnalog`, `LibPid`) | calls of 1 s, a reading 30 % wrong behind a fault: with `StartT` 5 s wired it is covered for 2 and 4 s, not for 5 s; `FiltT` 2 and 5 s without `StartT` do not cover it. Numbers from the offline model, before the run | pass |
| FBAD (`LibAnalog`, `LibPid`) | `Bad` goes in the call in which `BadDly` is over, nothing wrong: calls of 1 s, `SafeOut` 0, `FiltT` 0, beside a loop with the `Bad` of 1.0.11: at most 1 % of output (2.0.1: 0.9 to 1.5 %, 1.0.13: 1.7 to 2.3 %) | pass |
| FSTX (`LibAnalog`, `LibPid`) | `StartT` 5 s and not wired: worse, as stated; wrong for 6 s, longer than `StartT` (shown); one write into each memory of the start | pass |
| FLEFT (`LibAnalog`, `LibPid`) | NaN left in both copies of the mean while `StartT` is 0, then `StartT` 5 s and a fault; the same written in the last second of `StartT`; wired and not: value, output, `Starting` and limits beside a twin that nobody wrote into. It fails in every row when the condition that starts the mean again is taken out of the block. **Two limits were changed after the first runs**: `Pv` beside the twin is judged too (stricter), and in the rows written in the last second a limit alarm may switch up to 10 calls beside the twin (wider: it was 'in the same call', missed by 5 calls and by 1). The raw output of the very first run was overwritten, its values were kept | pass |
| SLOW (`LibPid`) | the D part on a ramp in calls of 0.5, 0.9, 1, 2 and 5 s, 5 ms early or late, `TS` 0 and 1: right within 2 %, no call taken for a pause; `ParLim` is off with a `DevDly` as long as the task and on with 0.9 s in a task of 1 s. From 2.1.0 on also which gap is a pause and when `ParLim` shows a wrong `TS`: 41 rows on both sides of each edge, gaps up to 30 days; on 2.0.1 23 of them fail | pass |
| MISS (`LibPid`) | one and two calls missing in tasks of 1 and 0.5 s, the process moving up and down, `Td` 10 and 0, beside the same controller called every time and the plain law with the true time: the table under "Missing calls", each number within 0.3 of an offline port written down before the run. 1.0.11 beside it: `results-before.txt` | pass |
| FMAX (`LibAnalog`) | `FiltT` 61 s and 1E9: a step goes as with 60 s, and `ParLim` is on; with 60 s it is off | pass |
| FPEAK (`LibAnalog`) | peaks of one and two calls, a step, a wire that chatters while `Bad` stands, the calls until `Bad`, `HH` and the value after a fault with `StartT` 0 and 5 s; `StartT` 1E9, 60, -5 and no number | pass |
| CHAT (all but `LibPid`) | each of the nine delays with a cause that comes and goes, the time to the fault exact to the call, and the cause that is away long enough to be forgotten. On 1.0.11 32 of 47 fail, 5 of them only by the one call of the middle value | pass |
| SEEN (`LibMotor`, `LibValve`) | one and three calls of feedback in a start or a travel, a feedback in the last call of the time and one call later. On 1.0.11 5 of 13 fail | pass |
| TRK (demo) | level loop beside a twin: open limit switch of the outlet valve wrong for one call, 2 s and 10 s; both valves shut for 10 min, then open. Fails with the old tracking. After 10 s the valve block trips and shuts the outlet, the control valve goes from 71 to 0 %, and in this rig, whose pump has no interlock on the level, the tank fills up; in the plant P01 stops at 90 and 95 % | pass |
| A4e (`LibPid`, `LibAnalog`) | what the guards themselves may break: a held output spoiled, external values that are no number, an integral of 8E7; on 1.0.1 these and the new check in A4c failed | pass |
| A4f (`LibMotor`, `LibAnalog`) | 100 years of run hours stay; limits parked at 1E30 stay out of reach; a parameter spoiled together with its copy gets its start value; on 1.0.2 both failed; a parked `StartWin` lets the motor start: failed on 1.0.3 | pass |
| A4g (`FB_ALARMS`) | the length of the demo's alarm list written by a client: it stays inside its 64 lines | pass |
| M9, M10 | starts in `Sim` and the start limit; `Sim` off passes the start limit and the permissives; `TS` 1E-30 does not stop the supervision, 0.001 shows | pass |
| gap (`gap.sh`) | 5300 to 6900 writes into each block while it works, NaN into the inputs, wrong numbers and states into the outputs: nothing moves; every press of a button is taken. 6 of 6 at the first attempt on 2.2.0 (`results-gap.txt`), at the tenth on 2.1.0. The calls fill the whole cycle here, 10.5 to 11.7 of 10 ms, so it can lose its connection, the more so when the computer that runs the script is loaded: in the nine attempts on 2.1.0 before, eleven of 54 parts lost theirs and gave no result, on 1.0.13 four attempts were lost; no check of a block failed in any of them (`results-gap-lost.txt`). 0 of the first 5 on 1.0.3 | pass |
| D1 to D5, P02 | the plant. D4: a wire break (within the loop: `SafeOut` within 1 s, held for `StartT` after the repair, back without a jump). D5: an alarm that goes before it is acknowledged keeps its line in the list | pass |
| restart | latches, start history, counters, mode, parameters kept; run commands, timers, integrator fresh | pass |

The records of the rigs with a twin (A4k to A4y, TRK) say in which direction the output was off: `DiffUp` above, `DiffDn` below the twin.

M4, M5, P3, P4 and SIM of the controller give the block its time (`TS`) and run 5 to 10 times faster than real time. The plant tests run 30 times faster, D4 and D5 at real speed.
Each file in `results/` names the version of the library that the project used (not only the newest installed), a hash of its sources and the date. All records here are from the same library and the same demo. `results-first-2.0.0.txt`, `results-first-2.0.1.txt` and `results-first-2.1.0.txt` are the first runs of the suite on these versions, see "Expectations changed", "What is new in 2.0.1" and "What is new in 2.1.0"; the block was the same, the tests were not. The records of [pumpstn](../pumpstn/), [pidtune](../pidtune/) and [batchmixer](../batchmixer/) say in their first lines which library they ran on.
The first restart test failed: see point 3 above.

### What each test is measured from

Many tests compare the output with a second loop. A second loop of the SAME version cannot show a fault that both share. (On 1.0.13 both waited two calls after a fault, and the difference did not show it.) So this is what stands beside the block:

| Beside the block | Tests |
|---|---|
| **the plain law of a PID in ST** (`FB_SIDE`, `FB_PLAINPID`) | A4k, A4l, A4m, A4n. The plain law closes the loop there and begins from the middle one of three, as the library does; in the second part of A4k, which has no verdict, from the last value |
| **both**: a twin of the same version, and the plain law with a limit of its own | A4t, A4u: the "limit" rows are judged against the plain law, in the "price" rows it has a limit too, all others against the twin (one row of A4u against the row above it). MISS: the block and the plain law, each against a twin that is called every time, both numbers fixed beforehand |
| a twin of the same version; the plain law runs too and is recorded, without a limit | A4v, A4w, A4x, A4y, A4z, LAST (without the plain law); some rows of A4w, A4y and A4z against fixed numbers or against the run without a write |
| **a twin of the same version only**, nothing wrong or nothing written there | A4o, A4p, A4q, A4r, A4s, FONE, FLIM, FLEFT, the writes of FSTX, TRK (the whole level loop twice) |
| **a third loop without a filter, with a `LibPid` of the same version** | FST0, FST5, FCOV, FBAD, the other rows of FSTX |
| the filter of 1.0.11 in ST, with a `LibPid` of the same version behind it | FSIDE |
| 1.0.13 beside it, in the same task | none of the suite: the new tests ran on 1.0.13 by themselves (`results-before.txt`). `pair.sh` has 1.0.13, 2.2.0 and the plain law in one task (`results-pair.txt`) |
| no second loop: fixed numbers, times or states | all others |

**What carries the claim where the reference is of the same version:**
- **Twin (A4o to A4s, A4v, A4x to A4z, FONE, FLIM, FLEFT, writes of FSTX).** The claim is "a write, or one wrong reading, changes nothing (or this much)". The same block without it is the right reference for that. That the block without it does the right thing is not shown there but by A4k, A4l and A4t, against the plain law, and by the replay below. The same holds for TRK.
- **Third loop (FST0, FST5, FCOV, FBAD, FSTX: 55 rows).** The offline port gives the PLC's numbers in all 55 within 0.0005 % of output. With the plain law as the third loop instead, the port gives the same numbers: 54 rows within 0.002 %, one 0.05 % beside (a pause in Man, then Auto: there `LibPid` waits two calls). So on 2.2.0 this reference hides nothing; 2.0.0 gave the same picture. **On 1.0.13 it did**: in 59 of 108 rows after a fault (`StartT` 0) the port gives other numbers beside the plain law, by up to 2.3 %; with `StartT` 5 in 59 of 108 too, by up to 1.5 % (`pair/third.py`, record in `results-third.txt`).
- **FSIDE** shows the filter alone, not the controller.
- **Replay (`pair.sh`):** 470 rows of up to 1200 calls, `LibAnalog` with `LibPid` and `LibPid` alone, each call of the port again in the PLC, the plain law too: at most 0.0004 % apart. The comparisons with the plain law and with 1.0.13 under "What is new in 2.0.0" were made with this port.

## Pages

- One faceplate per type, shared by all devices, for both styles: the parameter `nStyle` chooses the colours.
- **The open faceplate, its tab and the style belong to the browser**, not to the PLC.
- Two level numbers: the tank shows the level of the plant model, LT01 its signal after the 2 s filter, so LT01 is about 0.8 % behind while the
  tank fills (0.4 % a second).
- **"Demo mode" at the top right** is drawn by the PLC when it has no licence for the web visualisation (its log: `No valid license found for the
  webvisualization`). Measured in Chrome: once, from about 31 to 70 s after the program starts, whenever the browser was opened; not again in the
  10 minutes watched. It is 160 x 40 pixels, 10 from the edges, in every window size, while the page scales: nothing lies there at 1600 x 900,
  in a much smaller window it covers the style buttons. The page works the same; the whole PLC stops after 2 hours.
- **Made by hand once, as templates:** the login page and the trend element. The script imports them and sets the trend's three variables.

## Choices and limits

**LIC01 tracks on the command of the outlet valve, not on its limit switch** (`TrkOn := NOT XV01.Out`, in `devices.json`). Until December 2026 it was
`NOT XV01.Opened`: the open limit switch missing for one call of 0.1 s put the output 71 % off, more than 1 % off for 522 s, and the level 19 % off, beside a twin in the
PLC. Now it changes nothing (test TRK). A switch that is missing longer is the business of the valve block: it trips and shuts the valve, with its alarm, and then LIC01 tracks.

1. The trend is one page for level, set value and output, opened by a button beside LIC01, not a tab of the faceplate: a trend needs a recorder
   of the project and cannot live in the library. LT01 has no trend of its own.
2. The alarm list is a block of the demo, not the CODESYS alarm configuration, which the skill cannot fill by script yet: no history, no time
   stamps. It shows what is active or not acknowledged: an alarm that goes before anybody acknowledges it stays, marked "gone, not acknowledged".
3. The two styles are two pages with a button between them, not both on one page.
4. `TS` can be written over OPC UA in the demo, because the tests need it. No page shows it.
5. A variable speed motor, a positioning valve and a totaliser are not built.

## Not tested

Real I/O and a real controller; a power cut (Control Win writes retained values when its service stops in order); an online change of the whole demo; two browsers at
once; long delays at full length; `Td` together with `Ti` in a closed loop.

The blocks started from the source of the TwinCAT version of this library; changed here: see "Behaviour", retention, texts, pages. Each version was then
read against the other: six faults were found here, all missed by the tests of that time and now covered.
