# devlib: device library DevLib 1.0 for CODESYS, with faceplates and a demo plant

Motor, valve, measurement and PID controller as a **real CODESYS library** (`DevLib`, version 1.0.13), with one symbol and one faceplate per type inside
the library. A small tank plant uses them. Pin names and behaviour follow a written specification that sister versions for PLCnext, TIA Portal and TwinCAT share; the specification
is not published, and nothing here needs it.

**Proven** on CODESYS V3.5 SP22 Patch 1 with Control Win V3 x64 (soft PLC, plant model, no I/O): 81 of 81 tests (`results.txt`, one record a test in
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
| `cold.py` | what must hold in the first call after a download; run it right after `build.sh load` |
| `results-hiccup.txt` | 2 s without a call in Auto, steady and with a disturbance, beside a twin. Run on 1.0.11; `LibPid` has not changed since |
| `devlib_tests.py`, `tests.sh` | the tests; seventeen lanes at the same time, about 6 minutes; a lane that lost its connection gets its values back and runs again, up to four times, and what it had shown before the loss is printed. **A FAIL before the loss** is printed again at the end and makes the exit code 1; `results/` and the count of passed tests know the last run alone; the last line says beside it how many had failed before a loss. In the run of `results.txt` these lanes were repeated: TS1, TS7, TW1, TP2, PLANT once; TS5 lost it in all five tries and ran again alone, on the same build, all with "failed: none" |
| `restart_1.py`, `restart_2.py`, `restart.sh` | what survives a restart of the soft PLC |
| `page.steps`, `trend.steps` | the page test; 10 minutes of the plant for the picture of the trend |

```bash
S=../../scripts
$S/cds.sh start && $S/cds.sh plc start
./make.sh                          # library, project, pages, download: about 3 minutes
./tests.sh <host>
./restart.sh <host>
uv run $S/webvisu.py <host> 1600x900 page.steps --bench --login
```

User and password come from the environment (`CDS_PLC_USER`, `CDS_PLC_PASSWORD`).

## Use the library in another project

1. `./build.sh lib` installs it on the CODESYS machine; `library('DevLib')` in a job of `cds.sh` adds it to a project.
2. Declare the device in a global list and call it once in every cycle. Task cycle 100 ms, at most 1 s. **A controller that is not called in every cycle** (in an IF, in a step that is not active) and then goes to Auto waits two calls and begins in the third (up to 1.0.10: from old measured values); one that stays in Auto goes on with its old integral: see "not called for a while" below. **Call each measurement before the devices that are interlocked on it**: `Bad` is
   FALSE until its block has run once, so a motor called earlier would start in the first cycle on a broken signal.
   **Do not serve `TS` to clients, or leave it 0**: a client that writes 1 makes the times of a 100 ms block run ten times too fast. One that writes 0.001 makes them a hundred times too slow: a broken wire
   is reported after 50 s instead of 0.5 s. `ParLim` shows a `TS` that is less than half of the real time between two calls, below 0.001 (not taken) or above 1; it cannot show one that is too large within that.
   - **Repaired in 1.0.13: a task of about 1 s with `TS` 0 and `Td` above 0** (test SLOW). Up to 1.0.11 a call that came a few milliseconds late (more than 1 s after the one before) was taken for a pause, and that step was lost for the D part: on a ramp of the measured value (`Kp` 1, `Td` 60 s)
     the D part was -8.4 on average instead of -12.0 (offline port of the block's time, I and D lines). Now a pause with `TS` 0 is a call that comes more than three times the step before, and more than 50 ms, after the last one; there is no fixed second any more. In the PLC, calls 0.5, 0.9 and 1 s apart, 5 ms early or late: the D part within 0.01 of the right -3.00. **The price: when such a task MISSES a call, the output jumps**, see "The price of that rule" below.
   - **Do not call `LibPid` in a task slower than 1 s.** The block then calculates with 1 s, with `TS` 0 and with `TS` given: the I part is too slow and the D part too large, both by the factor of the cycle time. On the same ramp the D part is -24.0 at 2 s and -59.8 at 5 s
     instead of -12.0. `ParLim` shows it only when the pin `TS` is above 1; with `TS` 0 nothing shows it. (Offline port of the block's time, I and D lines, not run in the PLC.)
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
- **`LibPid` begins with the middle one of three good measured values** (from 1.0.10 on, tests A4t, A4v). It begins without a bump: in the call in which it takes over (Man to Auto, end of tracking, a bad signal that is good again, the
  first call after a restart) it works out its integral from the present output and the present error. Up to 1.0.9 ONE value 10 K wrong in exactly that call cost, in a model of a heated room in the PLC (20 % per K, `Ti` 400 s): the output up to 55 % too
  high and 45 % too low, more than 5 % off for 82 min, the room 3.5 K; after a restart 100 % and 3.8 K. Now nothing; behind the filter of `LibAnalog` too, from 1.0.13 on (see the point on `LibAnalog` below). Behind a bad signal or a restart it **waits for three good values in a row**, two calls longer; until then the output stays as it was.
  A signal that is bad again and again, never good for three calls, leaves the output held.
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

    | Case, `StartT` 0 | `FiltT` | 1.0.11 | 1.0.13 |
    |---|---|---|---|
    | pause in Auto, the level moved by 20 % meanwhile | 0 | 0.0 | -29.3, 0.1 s |
    | the same, by 5 % | 0 | 0.0 | -10.0, 0.1 s |
    | the same, by 20 % | 2 | -27.3, 2.4 s | -29.3, 2.5 s |
    | **calls of 1 s**, after a fault, `SafeOut` 0, +30 % wrong for one call | 2 | +0.9, 0 s | **+8.7, 120 s** |
    | after a fault, `SafeOut` 0, +30 % wrong for one call of 0.1 s | 2 | +25.9, 410 s | +27.9, 421 s |
    | pause in Man, then Auto, 30 % wrong for 0.5 s, up and down (two cases) | 2 | 7.6, 114 s | 10.4, 81 s |
    | the same, -30 % for 2 s | 2 | -32.5, 121 s | -35.3, 90 s |
    | the same, -30 % for 5 s | 2 | -50.4, 145 s | -53.1, 128 s |

    The test FST0 does not judge these: its limit is "1.0.11, every reading one call later", so what the one call costs passes it. This table does.
    With `StartT` above 0 (5 s for `LT01` of the demo) the block waits after the first call and after `Bad`, from the first good reading on: `Pv` stands still at the held value (at a restart at the first middle value), the output `Starting` is TRUE, and at the end the filter is SET to the mean of the middle values of the last second.
    So a reading that is wrong for up to `StartT` minus 1 s does not come through.
  - **`StartT` above 0 only with the wire `Starting` to `PvStart` of `LibPid`.** While `PvStart` is TRUE, a controller that is to begin holds its output (or `SafeOut`) and begins without a bump **two calls after `Starting` ends**: it still waits for three good values of its own, although the value is already checked. To begin at once would be better there (by a model; next version). One that works in Auto goes on. **Without the wire `StartT` is worse than 0**: the controller integrates against a value that stands still.
    The demo tank after a fault in which the level moved by 20 % (`FiltT` 0, `SafeOut` 0): up to 82.6 points of output off, 43.8 with nothing wrong at all (both in the PLC, FSTX); at a restart with a wrong reading 42.2 more than on 1.0.11 (model).
  - **`StartT` is 60 s at most**: above it 60 counts, below 0 it is off, and one that is no number is replaced by the last good one; `ParLim` shows all three (FPEAK). It is time without control, and a client that wrote 1E9 into it would hold the value for ever after the next fault. Nothing above 5 s was tried with a loop.
    A transmitter that needs minutes after its supply comes back must say so itself, with a current outside `BadLo` to `BadHi`.
  - **What `StartT` costs**: no control for that time after a restart and after a fault, and the display stands still. With nothing wrong, `FiltT` 2 s and `StartT` 5 s wired, after a fault of 60 s, beside 1.0.11: the deviation of the level added up is 5 to 24 % larger in calls of 1 s and up to 65 % in calls of 0.1 s, its peak up to 10.3 % of span higher; with `StartT` 0 within 1 % and 0.3 % of span (model only, not run in the PLC). **The limits do not wait**: during `StartT` `HH`, `H`, `L` and `LL` judge the middle value with their own delays, for a protection is not blinded by a comfort feature. A real high-high after a fault is seen at once;
    a wrong reading that lasts longer than the delay of the alarm can trip it, as before. One single wrong reading cannot, also with a delay of 0 (FPEAK).
  - **After a pause there is no `StartT`**: the filter goes on from its value and three readings are kept, as before. A pause is no sign of a broken sensor, and to stop the loop for 5 s after each hiccup of a task would cost more than it saves. The price: a reading that is wrong just behind a pause comes through the filter as on 1.0.11.
  - **In normal work nothing else changes**: each loop of the examples behind the new block, beside the same loop behind the old filter, 2000 s after a real change (FSIDE; limits set before the first run). Largest difference of the output, new minus old:

    | Loop | Nothing wrong, no noise | With noise |
    |---|---|---|
    | tank of the demo | +0.002 / -0.010 % | 0.5 % of span: +0.16 / -0.16 %, never more than 1 % |
    | well of pumpstn | +0.001 / -0.005 % | 0.5 %: +1.0 / -1.0 %, more than 1 % for 0.2 s in all; the level within 0.01 % |
    | vessel of batchmixer (`FiltT` 0) | +0.011 / -0.013 % | 0.05 %: +1.5 / -1.5 %, more than 1 % for 52 s in all; the temperature within 0.01 |
  - **The price**: every change comes one call later, and so does every limit alarm. **A peak of ONE call is never seen, not by `HH` or `LL` either, also with `DlyHHLL` 0** (FPEAK); a peak of two calls is. A task that is slow for the process needs a shorter cycle, or its own look at `Raw`. `PvMeas` is still the reading itself, without the middle one and without the filter.
  - **`Bad` is TRUE one call longer after a fault**, so that the status is as late as the value; everything that hangs on `Bad` is one call late too. The beginning of a fault is as fast as before. Without it a controller with `FiltT` 0 in calls of 1 s began on a wrong reading that 1.0.11 did not see: up to 60 points of output.
    **A step back against 1.0.11, with nothing wrong: in calls of 1 s, `BadAct` 1 (`SafeOut`) and `FiltT` 0, the output goes back to work one call = 1 s later, up to 2.3 points of output beside 1.0.11** (model of the demo tank; one call later alone would be 0.7). In calls of 0.1 s it is below 1 point.
  - **One call costs most after a pause in Auto with `FiltT` 0**: when the process moved by 20 % in the pause, the P part comes one call later than on 1.0.11, 29.3 points of output for one or two calls. After a pause, one good call is not enough for a new held value; two are.
  - **A wire that chatters while `Bad` stands** (broken for 20 calls, wrong for one or two, again and again) does not show its wrong readings with `StartT` above 0 (FPEAK).
  - **What it does not cover**, shown in FLIM, FST0 and FSTX. With `StartT` 0: **two wrong readings in a row** at a restart, after a fault, behind a pause or just before Man to Auto, as on 1.0.11. **A transmitter that repeats a wrong reading** is the same case: a slow one (a bus sensor that sends once a second) gives the same number for ten calls.
    With `StartT` above 0: a reading that is wrong for as long as `StartT` or longer comes through in full, and because the controller began later the output can be up to 28 points further off than on 1.0.11, 32 in calls of 1 s (model of the demo tank, 5 s wrong with `StartT` 5). Set `StartT` longer than the sensor can be wrong after its fault, plus 1 s.
    **A `FiltT` that is far too large** (a wrong parameter, or 1E9 written by a client) freezes the shown value, and `ParLim` does not show it; the same on 1.0.11 (by reading).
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
  - **The pause is taken from the real time between two calls, not from the cycle time that the block calculates with.** That one ends at 1 s and is the pin `TS` when it is given, so it cannot show a pause: a pause of a minute looks like a call after 1 s. With `TS` given, a pause is more than twice `TS`; with `TS` 0 it is more than three times
    the step before (and more than 50 ms). Up to 1.0.11 every call later than 1 s was one, also in a task of 1 s. A shorter one is not seen: 0.2 s without a call cost 0.5 %.
  - **The price of that rule: a slow task that misses one or two calls while the process moves, with `Td` above 0. The output jumps by up to 28 points for one or two calls** (in the PLC, test MISS). Up to three steps is no pause, and the block calculates with 1 s at most, so the D part takes the movement of 2 or 3 s for that of one.
    1.0.11 took every call later than 1 s for a pause and lost the D part of that call: 10 to 14 points, the other way. **Neither version is right there.** Output less that of the same controller called every time, in the first call behind the gap, `Kp` 4, `Ti` 120, `Td` 10, process going up (down: the same with the other sign); the plain law has the true time and misses the same calls.
    Closed loop: a disturbance that moves the process by 0.7 % a second comes with the gap. Ramp: the measured value goes 0.5 % a second, whatever the output does.

    | Task | loop, 1.0.13 | loop, 1.0.11 | loop, plain law | ramp, 1.0.13 | ramp, 1.0.11 | ramp, plain law |
    |---|---|---|---|---|---|---|
    | 1 s, one call missing | +13.2 | -14.0 | +4.3 | +9.6 | -10.2 | +0.0 |
    | 1 s, two missing, the next one just in time for three steps | +28.2 | -12.3 | +8.2 | +19.4 | -10.3 | +0.0 |
    | the same, 15 ms late: it is a pause | -12.4 | -12.4 | +8.1 | -10.3 | -10.3 | +0.0 |
    | 0.5 s, one missing | +1.1 | +1.1 | +1.1 | +0.0 | +0.0 | +0.0 |
    | 0.5 s, two missing | +6.7 | -13.5 | +2.9 | +4.7 | -10.1 | +0.0 |

    **Two missing calls of a 1 s task stand on the edge of "three steps": some milliseconds decide between a jump up and a jump down.** With `Td` 0 all of this is below 0.5 points, in both versions. In a task of 0.1 s the block sees the true time, so nothing of this comes up to a gap of 1 s; a gap of more than three steps is a pause there.
    What the rule bought: a 1 s task that is only some milliseconds late no longer loses its D part (test SLOW). With `Td` above 0 use a task of 0.5 s or faster that does not miss calls. Repair in the next version.
  - **A block that already waits is not set back again.** With a `TS` that is always too short (0.01 in a task of 100 ms), or with one call in 2 s, every call looks like one after a pause; the block would wait for ever. It begins in the third call (A4w), and a real pause is still found (A4x).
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
| Controller: the memory of the pause, just before the first call behind it (A4x) | the flag `fbTs.Gap`: nothing, it is worked out in each call before it is used. One of `xWaitOld`, `xWaitOl2`: nothing. One of `fbTs.tStep`, `fbTs.tStep2`: small: a pause that is none, two calls of waiting; large: nothing. A large number into both: the next pause is missed (by reading). One copy of `xGapOld`, `xGapOl2` or of `xSimOld`, `xSimOl2`: nothing (A4y); both: a kick of the derivative after a pause, or a switch of `Sim` that is not seen. **Both of `xWaitOld`, `xWaitOl2` TRUE in one gap, or the time of the last call `fbTs.tOld`: the pause is not seen, as on 1.0.10** (12.8 % after 5 s). Both FALSE before every call, in a block where every call looks like one after a pause (`TS` always too short, or one call in 2 s): it waits for ever and the output is held (by reading, not tested) |
| Controller: `Sim` switched in every call | each switch empties the three values: a controller that is to begin waits for ever, the output is held (a reader's model, not run in the PLC) |
| Measurement: `xGapOld` or `xGapOl2` TRUE just before the first call after a pause | one of the two does nothing (from 1.0.13 on, A4w). Both between the same two calls: the values from before the pause are kept, and when the signal breaks within two calls the held value is one from before the pause (by reading) |
| Measurement: a possible number into `rR1` or `rR2`, one of the last raw values; one into `rRun` or `rRun2`, the time of `StartT`, or into `rSet`, `rSet2`, `nSet`, the mean of its last second; TRUE into `xGoodOld` | nothing in the controller behind it (FLIM, FSTX). Into both `rR1` and `rR2` between the same two calls: one wrong value, as two wrong readings are. No number into both `rSet` and `rSet2` in the last second of `StartT` starts the mean again with fewer values: `Pv` was 0.12 % beside the twin, the level later ran 0.06 % beside it, and a limit switched up to 5 calls of 0.1 s earlier or later (measured in 2 of 6 rows, FLEFT; more on a flatter course), all else as the twin. A large number into both `rRun` and `rRun2` ends `StartT` in the next call; the same number into `rSet` and `rSet2` is taken for the mean (by reading) |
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
| A4t (`LibPid`) | begins from Man, tracking, a bad signal (output held or safe) and a restart with one value 10 K wrong, up and down, also cooling, noise, `Td` 30, from an output limit, in a fast loop: as without it. The price and two cases that are not covered stand in the record beside the plain law. On 1.0.9 23 of the 34 lines fail (`results-before.txt`) | pass |
| A4u (`LibPid`, `LibAnalog`) | one wild value in the last call before a fault of 5 s and 10 min, also with `Td`, cooling, in a fast loop, and with `LibAnalog` in front: the room at most 0.03 K off, the fast loop 0.2 %; two wild calls or more are not covered (the row with a limit has 3 s, which is 3 calls). On 1.0.9 12 of the 15 lines fail (`results-before.txt`; A4t and A4u ran there in a project that is not in this repository, checksum of its sources 4531e36389: the rigs of `demo/19_start.st` without the writes into memories that 1.0.9 does not have) | pass |
| A4v (`LibPid`, `LibAnalog`) | 90 and NaN written once into each of the six values that are kept for it (`rPv1`, `rPv2`, `rOut1`, `rOut2`, `rF1`, `rF2`), just before they are used: nothing | pass |
| A4w (`LibPid`, `LibAnalog`) | not called for 1, 5 and 60 s while the plant moves, then Man to Auto or the end of tracking, heating and cooling, `TS` 0 and 0.1: at most 0.8 % beside a twin that is called in every cycle; with `Td` 10 up to 6.7 %, 1 s long; in Auto before and after: the first step is that of the P part. It fails on 1.0.10 (`results-before.txt`) | pass |
| A4x (`LibPid`) | a `TS` that is always too short, with a pause; one write into each memory that belongs to the pause | pass |
| A4y (`LibPid`) | `Sim` switched off or on in the call in which Man goes to Auto, and one call before: at most 0.8 % beside a twin that had the same source all the time; one write into the memories of that switch and of the derivative. It fails on 1.0.10 | pass |
| FSIDE (`LibAnalog`, `LibPid`) | three loops behind the new block beside the same loops behind the filter of 1.0.11, with and without noise; on 1.0.11 every difference is 0.000, so the filter of the rig is the old one | pass |
| FONE (`LibAnalog`, `LibPid`) | one reading 30 % of the span wrong, up and down, at a restart (first and second reading) and one or two calls before Man to Auto: at most 0.1 % of output beside the twin without it. On 1.0.11 16 of the 17 lines fail (`results-before.txt`; the 17th has `FiltT` 0) | pass |
| FLIM (`LibAnalog`) | one write into each memory of the filter; cases that are not covered, shown without a limit | pass |
| FST0 (`LibAnalog`, `LibPid`) | `StartT` 0, nothing wired: a reading 30 % wrong after a fault, a restart and a pause, nothing wrong, the level moved, calls of 1 s, beside the same loop without a filter. Limits from an offline model, set before the first run: 1.0.11 with every reading one call later, or the same block with nothing wrong, plus 1 %; the rows in calls of 1 s against 1.0.11 itself | pass |
| FST5 (`LibAnalog`, `LibPid`) | `StartT` 5 s, wired: the same, a reading wrong for up to 4 s. Not above the same block with nothing wrong, plus 1 % | pass |
| FBAD (`LibAnalog`, `LibPid`) | what the late `Bad` costs with nothing wrong: calls of 1 s, `SafeOut` 0, `FiltT` 0, beside a loop with the `Bad` of 1.0.11: 1.7 to 2.3 % of output, within 0.3 of the model. On 1.0.11 the same rig shows 0.0 (`results-before.txt`) | pass |
| FSTX (`LibAnalog`, `LibPid`) | `StartT` 5 s and not wired: worse, as stated; wrong for 6 s, longer than `StartT` (shown); one write into each memory of the start | pass |
| FLEFT (`LibAnalog`, `LibPid`) | NaN left in both copies of the mean while `StartT` is 0, then `StartT` 5 s and a fault; the same written in the last second of `StartT`; wired and not: value, output, `Starting` and limits beside a twin that nobody wrote into. It fails in every row when the condition that starts the mean again is taken out of the block. **Two limits were changed after the first runs**: `Pv` beside the twin is judged too (stricter), and in the rows written in the last second a limit alarm may switch up to 10 calls beside the twin (wider: it was 'in the same call', missed by 5 calls and by 1). The raw output of the very first run was overwritten, its values were kept | pass |
| SLOW (`LibPid`) | the D part on a ramp in calls of 0.5, 0.9 and 1 s, 5 ms early or late, `TS` 0 and 1: right within 2 %, no call taken for a pause; 2 and 5 s shown | pass |
| MISS (`LibPid`) | one and two calls missing in tasks of 1 and 0.5 s, the process moving up and down, `Td` 10 and 0, beside the same controller called every time and the plain law with the true time: **shows the price of the pause rule**, each number within 0.3 of an offline port written down before the first run. **The test bench was repaired after that run**: all 34 rows had failed, on both versions, because its plain law had the wrong sign; the block's own values were as predicted already, and no prediction and no limit was changed. 1.0.11 beside it: `results-before.txt` | pass |
| FPEAK (`LibAnalog`) | peaks of one and two calls, a step, a wire that chatters while `Bad` stands, the calls until `Bad`, `HH` and the value after a fault with `StartT` 0 and 5 s; `StartT` 1E9, 60, -5 and no number | pass |
| CHAT (all but `LibPid`) | each of the nine delays with a cause that comes and goes, the time to the fault exact to the call, and the cause that is away long enough to be forgotten. On 1.0.11 32 of 47 fail, 5 of them only by the one call of the middle value | pass |
| SEEN (`LibMotor`, `LibValve`) | one and three calls of feedback in a start or a travel, a feedback in the last call of the time and one call later. On 1.0.11 5 of 13 fail | pass |
| TRK (demo) | level loop beside a twin: open limit switch of the outlet valve wrong for one call, 2 s and 10 s; both valves shut for 10 min, then open. Fails with the old tracking. After 10 s the valve block trips and shuts the outlet, the control valve goes from 71 to 0 %, and in this rig, whose pump has no interlock on the level, the tank fills up; in the plant P01 stops at 90 and 95 % | pass |
| A4e (`LibPid`, `LibAnalog`) | what the guards themselves may break: a held output spoiled, external values that are no number, an integral of 8E7; on 1.0.1 these and the new check in A4c failed | pass |
| A4f (`LibMotor`, `LibAnalog`) | 100 years of run hours stay; limits parked at 1E30 stay out of reach; a parameter spoiled together with its copy gets its start value; on 1.0.2 both failed; a parked `StartWin` lets the motor start: failed on 1.0.3 | pass |
| A4g (`FB_ALARMS`) | the length of the demo's alarm list written by a client: it stays inside its 64 lines | pass |
| M9, M10 | starts in `Sim` and the start limit; `Sim` off passes the start limit and the permissives; `TS` 1E-30 does not stop the supervision, 0.001 shows | pass |
| gap (`gap.sh`) | 5500 to 8400 writes into each block while it works, NaN into the inputs, wrong numbers and states into the outputs: nothing moves; every press of a button is taken. 6 of 6 (`results-gap.txt`) **at the fifth attempt**: in the four before it seven tests lost their OPC UA connection and were not judged (two of these attempts on the library before its last changes; `results-gap-lost.txt`). The calls fill the whole cycle here, 9.5 to 14 of 10 ms, so expect to repeat it. No check of a block failed in any of them. 0 of the first 5 on 1.0.3 | pass |
| D1 to D5, P02 | the plant. D4: a wire break (within the loop: `SafeOut` within 1 s, held for `StartT` after the repair, back without a jump). D5: an alarm that goes before it is acknowledged keeps its line in the list | pass |
| restart | latches, start history, counters, mode, parameters kept; run commands, timers, integrator fresh | pass |

The records of the rigs with a twin (A4k to A4y, TRK) say in which direction the output was off: `DiffUp` above, `DiffDn` below the twin.

M4, M5, P3, P4 and SIM of the controller give the block its time (`TS`) and run 5 to 10 times faster than real time. The plant tests run 30 times faster, D4 and D5 at real speed.
Each file in `results/` names the version of the library that the project used (not only the newest installed), a hash of its sources and the date. The tests of this folder ran once more after the last change of the demo (a new test bench, comments); the library was the same, so `results-gap.txt` and the records of [pumpstn](../pumpstn/), [pidtune](../pidtune/) and [batchmixer](../batchmixer/) are from the run before; the other result files have them in the first lines.
The first restart test failed: see point 3 above.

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
