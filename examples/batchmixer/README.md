# batchmixer: a recipe-driven batch mixer with cleaning in place

A vessel of 1000 l on load cells, three materials by weight, agitator, jacket for steam and cooling water, transfer to two product tanks, cleaning in
place. Phases and the batch share one state model in the spirit of ISA-88. Plant model, operator pages in a dark and a light style. The devices come from the library
of [devlib](../devlib/README.md) (`LibMotor`, `LibValve`, `LibAnalog`, `LibPid`).

**State (2027-01-01): works on a soft PLC, Control Win V3 x64, with DevLib 2.3.0.** From 1.0.13 to 2.3.0 nothing was changed in the program of this example, and every test passed again with 2.3.0; measured values differ within the scatter from run to run. `StartT` of `LibAnalog` stays 0 here and `Starting` is not wired: after a start the filter begins as with DevLib 1.0.11, one call later; what that call costs in a few cases, and what changed behind a sensor fault with 2.3.0, stands in [devlib](../devlib/README.md). 178 tests pass and a whole batch run by mouse, all on one build. Four of them (A4d) had failed with DevLib 1.0.13 and were made narrower: two numbers that `LibAnalog` does not use here are exempt, see the table of the tests. The faults that the last readers had found are repaired, each with a test that
failed on the blocks before (V1 to V9, `results-before-2.txt`; Y1, Y2, Y3 and Y5, `results-before-3.txt`; Y4 passed there too and shows what the blocks did already); what is left stands under "Known and open".

**Bench only.** The interlocks here are program, not safety functions. The page "Model" writes faults into the plant model.

Prompt to reproduce: [PROMPT.md](PROMPT.md)

![the process page with a dose on hold](img/process-hold-dark.png)
![the operator must say what is true](img/question-dark.png)
![recipe, size and start checks](img/recipe-light.png)
![the batch report](img/report-light.png)

In the pictures the plant ran faster than the clock. In the report *Start* and *End* are the clock on the wall, *Duration* and the times of the steps are the plant's. The picture of the question is from the build that stands here;
the other three are from the build before it. Taken again on this build, only their dates, times and measured values were different.

| File | What |
|---|---|
| `materials.json`, `recipes.json`, `cip.json`, `themes.json` | every number of the dosing lines, recipes and cleaning steps; the colours |
| `gen.py` | these files -> `src/05_data.st`, `src/06_colours.st`, `src/50_unit.st` (from `gen/50_unit.st`), `page.gen.py` |
| `src/20_phase.st` | `FB_PHASE`: the state model of every phase and of the batch |
| `src/30_dose.st`, `src/seq_dose.json` | `FB_DOSE`: one dosing line, and its step chart |
| `src/32` to `38` | agitate, temperature, transfer, cleaning, with their charts `seq_*.json` |
| `src/42_recipe.st`, `src/44_proc.st` | master and control recipe; the batch and its report |
| `src/60_plant.st`, `src/80_rigs.st` | plant model; four more copies of unit and plant for the tests, each with its own clock |
| `src/65_view.st`, `page.py` | texts, trend and report file; the pages |
| `dose_tests.py`, `close_tests.py`, `phase_tests.py`, `batch_tests.py`, `memory_tests.py`, `chart_tests.py`, `late_tests.py`, `round4_tests.py`, `round5_tests.py` | run by `tests.sh`, four lanes at the same time |
| `restart_tests.py`, `restart.sh` | restart of the soft PLC in the middle of twenty-four situations, one of them in each step of a dose; each row checks that the cycle counter of the PLC began again |
| `once_tests.py` | one wrong reading, one write from outside, one press at the wrong moment |
| `check.py` | three searches over all sources, see below; `build.sh` runs it before each build |
| `ui.steps` | a whole batch by mouse, and the pictures |

```bash
export CDS_PLC_USER=...  CDS_PLC_PASSWORD=...
./build.sh new && ./build.sh load            # project, sources and pages into the soft PLC
for t in dose close phase batch memory chart once late round4 round5; do ./tests.sh <host> ${t}_tests.py; done;  ./restart.sh <host>
uv run ../../scripts/webvisu.py <host> 1600x900 ui.steps --bench --login
```

## How it works

- **One state model**: IDLE, RUNNING, HOLDING, HELD, RESTARTING, COMPLETE, STOPPING, STOPPED, ABORTING, ABORTED. A phase adds only its own work. A command
  that a state does not take is refused, with the reason on the page and in the log. A fault never leads to COMPLETE, only the operator's ACCEPT does.
- **One clock.** Every block gets its time step from outside, none uses a timer of the PLC. The page runs the plant 1 to 50 times faster, the tests as
  fast as the PLC can.
- **Dose**: tare, coarse and fine, fine alone, settle, weigh; up to three pulses if it is too little, then the operator decides. The mass that still falls after
  closing is learned from good doses, starting at 0.
- **The weight over a hold is never guessed.** The block knows from valves, pipe and filter how much was still falling. If the scale
  says anything else, the operator must choose: *the material is in the vessel* (the scale counts, the difference is booked as added) or *the scale is
  wrong* (the dose goes on by difference). RESTART is refused until then. No time answers it, and neither does a restart of the PLC. Both weights and the
  answer go into the report. STOP and ABORT stay possible; then the record says that the weight is not verified.
- **Raw material used**: the weight of the dose. If that weight is in doubt (a dose by hand that could not be weighed, broken off without a sure weight, a
  valve that did not shut), it is the drop of the tank's own level from START to the end, marked "estimated from the tank level". If the level is bad too,
  or the tank was filled meanwhile, valve time times flow, marked as well. **A closed limit that is lost on a shut valve is an alarm and an entry in the report, never kg**: then
  the level decides, without a level the scale. If the scale is bad too, nobody has measured what a valve let through that was told to be shut: the number is what the open valves gave, marked "at least,
  a valve did not shut" (Z5). **Accuracy of the level**: 1 % of the range of tank A (5500 kg) is 55 kg. The model has no error there, a real transmitter has: put its own figure here. If the level rises
  during the dose, somebody has filled the tank, and valve time times flow counts (Z6).
- **The weight is taken when the valve has been shut for long enough**, counted from the closing and not from the start of the step. A fine valve that shut 3 to 6 s late was weighed up to 0.46 kg too low
  before; now the difference is at most 0.07<!-- S13:3 to 6 s:.2f --> kg. The price: a dose of A or B settles about 1 s longer, each pulse too (worked out).
- **A valve that shuts late in a hold**: what it can have let through, by time and flow, is not booked as "added" when the operator says that the material is in the vessel. It came from the raw tank (Z4).
- **Material that comes when nobody has ordered it** (`FB_LATE`). While no dose is at work, no valve is told to open for 10 s and the outlet is shut, the scale tells 3 kg. The level of a raw tank tells 0.4 % of the tank (20 kg for
  A and B, 0.8 kg for C) whenever its OWN line has been at rest for 10 s, also while another line doses. An alarm in the head of every page and one entry in the log, with the kg, until it is acknowledged. What came
  since the START of a batch goes into its report as well ("at least x kg came that nobody ordered: the weights of all doses are in doubt"). It closes nothing: the valve is told to be shut already.
  It speaks up as well when somebody pours something into the vessel, when a raw tank is emptied, or when the scale drifts by 3 kg.
- **A valve or pump that is not shown shut** 10 s after its command has an alarm of its own, in every state, also with no dose at work: "valve or pump NOT shut, liquid may be flowing: shut the supply by hand". It goes when the
  valve is shown shut (V6).
- **A product tank that is full, or whose level is broken, stops its route valve and the transfer pump**, in a phase and by hand: from 2950 of 3000 kg on, and until the level is 10 kg lower (Y1). A TRANSFER is held with the cause "the product
  tank is full"; with room again RESTART goes on (Y2). In a hold the route to a full tank does not open by hand either. This is the program only: a real tank needs an overfill switch that is wired to the pump.
- **The vessel is too full**: an alarm and an entry at 950 and at 1000 kg, in the head of every page. It stays until it is acknowledged and the weight is below again (V7).
- **STOP and ABORT** shut everything at once, but the state ends only when the weight stands, 6 to 10 s later. With a dosing valve that is not shown shut it waits
  without a time limit, also through a power loss (Z3): STOPPED and ABORTED say that the weight is final. The way out is the key "Seen: valve is not shut" for a lost limit switch; an Acknowledge of the
  batch or the phase does not count. That key does not end it while the scale moves by 0.4 kg or more in 5 s; what flows more slowly, or without a good scale, see "Known and open". If the weight is not the expected one, or there is no scale, the last sure weight is booked and the record says "not verified".
- **Product of an aborted or stopped batch**: TRANSFER is refused and the route valves stay shut, by hand too, until the operator releases it. That is logged.
- **The soak begins when the vessel has been within 1 K for 20 s.** The integral that carried the ramp is taken away once at that moment; without the 20 s one wrong sample did it too early.
- **A dose whose scale does not come to rest at the tare** is held after 60 s with a cause of its own (V9). Only the tare waits for the scale to rest. Behind the feed a dose waits for a time and for the valve to be shut; the same 60 s are only
  a backstop there.
- **By hand in a hold**: a dosing valve of the dose's own material may be opened. It is weighed until it is shut and settled, and counts to the target. If scale and
  valve disagree, nothing is booked and the question comes at once.
- **Batch**: it owns every device, so they stay in auto; in a hold the operator may help by hand. A phase that holds itself holds the batch.
- **The steps of the charts can be written over OPC UA**, with the rest of the unit. Each block remembers the active steps after its call; others before the next one mean that a client wrote
  them: the chart starts again, the phase is HELD with a cause of its own, and RESTART goes on at the right place. Before, a second step in a dose of 300 kg put 467 kg into the vessel with 301 in the
  report, and a cleaning ended "clean" without its caustic time. A client that writes the remembered number (`nSteps`) as well is not seen.
- **After a restart** of the PLC an active phase is HELD with the cause "power loss" and its outputs are off. Time without the PLC counts against a
  clean vessel and caustic contact. TEMP takes neither START nor RESTART in the first 16 s: until then nobody knows whether its reading is right. A batch that is restarted
  in that time is held again.
- **Report**: the last ten batches in the PLC, all of them in `batch_reports.csv` in the folder of the controller, fields parted by `;`.

- **A ramp of the temperature starts from a value that stands.** At START, at a new set value and at RESTART the reading counts only if it lies within 1 K of the middle one of
  the last 30 s; else that one counts. The start is never outside of 10 to 85 degC. One reading 10 K too high at the start of a cooling step made the vessel hotter before.
  A reading that is wrong for 10 s around a RESTART still costs up to 1.2<!-- S3:-10 K for 10 s: vessel:.1f:1 --> K: the controller was at work in the hold and answers it, and the middle one of
  30 s is up to 0.5 K behind a ramp that was under way. A reading that is wrong for more than 15 s is taken for the true one: 16 s at +10 or -10 K cost 5.3 and 13.6 K with 800 kg, as
  before this rule (offline, a model).
- **The controller is let go only when the reading has stood for three calls** (the same test; three from DevLib 1.0.10 on, for `LibPid` begins with the middle one of the last three. Let go in the first good call, it began with a wrong one: the vessel up to 13 K off, lab run on the build before this one, found by S1): at a start, after a hold with the heating off and at the start of the soak. `LibPid` starts without a bump, so
  it works out its integral from the reading of that pass, up to DevLib 1.0.9 from that ONE, now from the middle one of three. One that was 10 K wrong there left the vessel 7 K off its twin on a build before this rule (lab run, no record here); S14 is the same case on this one. The price: a jump of more than 1 K keeps it waiting for up to 15 s.
  A reading that never stands (it moves faster than about 4 K/min) holds the phase after 60 s with a cause of its own, "the temperature reading does not stand" (Z10); before, it waited without an end.
- **It starts from neither heating nor cooling.** Before it is let go it tracks for one pass with the set value of this start. Without that a ramp began with what the last set value had asked for: with
  full cooling after a cold start, and the vessel was colder after 5 min of "heating" (S15).
- **The scale**: of the last three readings the middle one counts, so a single wrong one is not seen at all. The price is 0.1 s.
- **Limit switches and running feedbacks**: one that goes missing without a command still counts for just under 1 s. Then the interlock acts as before. So a wire that comes loose
  is found up to 1 s later.
- **Over-temperature trips on ONE reading** of 95 degC, without a delay. That is meant so: a trip rather too often than too late. What a false one costs stands under "Known and open".
- **No client may write to `G`, except for tests.** The whole unit is served for reading and writing so that the tests can work. What cannot be true is refused, but a believable
  number written into the memory of a block is taken for true: a tare written 100 kg too high makes the dose pour 100 kg too much, and the report says that all is well. For a real
  plant take `readwrite` out of `src/70_main.st` and serve single variables.

## What `check.py` looks for

1. **Inputs**: every input of every block instance is set in each call, or just before it, in every branch. One that a call leaves out keeps what a client wrote, for good: `LocRem` of a motor written once made
   it ignore its interlocks and ABORT, `Sim` of the temperature transmitter blinded the trip. Free are only the inputs of the operator, listed in the script. It also reports a constant
   given in a call and written elsewhere.
2. **Array indexes**: each is a literal, the variable of a `FOR` loop in the same block or method, a `LIMIT` with a number on both sides, or the script names the line that limits it, and that line must be there.
3. **Commands**: each is cleared only after it was copied, or one that comes in between is lost.

It reads text. It cannot see a write through a pointer, a write by a client between the setting and the call, whether a limit is the right one, or whether the line that limits an index comes before
its use on every way. `S7` and `A4i` test the first two kinds in the PLC.

## One more material, one more recipe

- **Material**: one entry in `materials.json`, then `./build.sh load`. Block, interlocks, start checks, texts, pages and the picture follow. The pages
  are laid out for three lines. A fourth was not built.
- **Recipe**: one entry in `recipes.json`: phases in order, each value with its lowest and highest. `gen.py` refuses a recipe that a phase would refuse.
  The recipes stay in the PLC as masters, a changed file replaces them, and a batch that is still active then can only be ended.

## Tests

Four copies of the unit with its plant run at the same time, as fast as the PLC can. Records: `results/`, list: `results.txt`, pages: `results-page.txt`.

What stands behind "before" comes from runs of the same tests on the older blocks; of Z1 to Z12 and S13 that run is in `results-before.txt`, of V1 to V9 in `results-before-2.txt`, of Y1 to Y5 in `results-before-3.txt` (there the version of the library was rewritten by a script, from four parts to three, nothing else), of the others there is no record here.

**Repeats.** A lane of `tests.sh` that loses its connection runs again, up to four times; what it had shown before is printed. A FAIL from before a loss is printed again at the end, is counted there and makes the exit code 1. In the run of these records two lanes lost it: L2 once in the chart tests and L4 twice in the tests S1 to S15. Nothing had failed before; they ran again by themselves, and their records are from the repeats.

| Tests | What | Result |
|---|---|---|
| T1 to T8 | the first task, one dosing phase | pass |
| T9 to T12, T19 to T22 | the first task: temperature, agitator, steam valves, outlet, cleaning, routes | pass |
| T13 to T16, T23 to T25 | whole batches of the three recipes, one at 500 kg, abort, holds, recipe limits. 18 is part of T13, 17 is P1 and P2 | pass |
| W1 to W16 | the weight over a hold: scale off, poured in, by hand, other material, a restart, both answers | pass |
| X1 to X15, R1 to R10, Q1 to Q16 | faults that were looked for or that the readers found | pass |
| A4c, A4d | NaN, infinity and 3E38 into every parameter and every number that the unit remembers. `rSet` and `rSet2` of `LibAnalog` keep what was written: with `StartT` 0 the block does not use them; the outputs and the dose afterwards are judged with it. These two were exempted after A4d had failed on them, in all four parts; nothing else had failed | pass |
| N1 to N6 | raw material used with a weight in doubt, a spoilt weighing by hand, a valve that does not shut, STOP and ABORT without a scale, release for the transfer | pass |
| N7, N8 | a closed limit lost for 100 s on a shut valve, and a real leak, with the level of the raw tank and the scale good and bad: before, up to 280 kg were booked that never left the tank | pass |
| N9, N10 | HOLD while the tolerance question waits, then RESTART: weighed again, asked again, in a batch too; ACCEPT in each pass around the decision: taken or refused, nothing is dosed after it | pass, on the blocks before too |
| A4i | -7, 32000 and -32000 into every number that ends in an array index: one of them stopped the PLC before | pass |
| C1 to C5 | the flag of the active step cleared and a second one set, in each of the five charts, while it works and at rest | pass |
| X17 | the temperature sensor shows the set value too early, at the end of the ramp, for one call and for 2, 5 and 10 s, beside a twin: before, the soak began 3 K too cold and the heating lost 28 % at once | pass |
| X18 | running and speed feedback of the agitator missing for one call and for 0.5 s while heating, beside a twin: before, one call held the phase, the integral fell from 64 to 20 % and the vessel was up to 2.3 K colder; for 5 s the phase holds | pass |
| P1 to P12 | the PLC stopped and started in the middle of a dose, a soak, a transfer, a cleaning, an open question, a dose by hand, a STOP, an ABORT. Each record has the cycle counter of the PLC, which is not kept, before and after. P4, the cleaning: the controller was off for some seconds only, and the clock of the test rig was moved by 700 s, as if it had been off that much longer | pass |
| S1 to S3 | the temperature sensor 3 and 10 K wrong, both ways, for one call, 2 s and 10 s, at the start of a ramp, at a new set value and at a RESTART, beside a twin: before, the ramp started where the wrong reading was | pass |
| S4 to S7 | the local switch of the four motors, the simulation input of the temperature and of the cleaning's sensors written by a client; then every input that is no operator's, over 600 of them: before, the agitator turned on in the empty vessel after ABORT, and the vessel went past 97 degC | pass |
| S8 | the scale 9 kg wrong for one reading in each part of the settling | pass |
| S9 | each limit switch and feedback missing for 0.1 and 0.5 s: before, one of 0.1 s held the dose | pass |
| S10, S11 | two commands between two passes: HOLD and ABORT come through; wrong numbers into the open phase and into the recipe number of a running batch: the second one stopped the PLC before | pass |
| S12 | what a lost agitator and a false trip cost, see "Known and open" | pass, measured |
| S13 | the fine valve shuts 3 to 6 s late at the end of a dose; at 8 s its alarm holds the dose | pass |
| S14, S15 | the sensor 10 K wrong in the pass in which the controller is let go: before, the vessel 7 K off at the start of a soak; where the output starts, after four different pasts | pass |
| C6, C7 | HOLD, STOP and ABORT from each step of a dose and of a transfer | pass |
| C8 to C11 | a cleaning: HOLD and RESTART, STOP, ABORT in each step, 2 to 7 | pass |
| P13 to P20 | the PLC stopped and started in each step of a dose | pass |
| Z1, Z7 | power loss (its first pass written into the blocks, no restart) in the one pass behind an answer: before, the question came again and 20 kg were booked twice; the entry was missing in the batch report | pass |
| Z2, Z3 | leaks of 0.07 to 0.9 kg/s behind a STOP, by the scale, and by the level when the scale is broken, with and without the operator's answer to the alarm of the valve; 20 min without a leak: no alarm. By the scale the amount in the alarm is behind by what flows in about 13 s; 20 s after the valve has shut it is within 2 kg of what came. The power loss of Z3 is written into the blocks, no restart | pass |
| Z4 to Z6 | a valve that shuts late in a hold, a leak that nobody measures, a tank that is filled during a dose | pass |
| Z8, Z9 | STOPPING for 5 min: one alarm; ABORT behind the TRANSFER: nothing to release | pass |
| Z10 to Z12 | a temperature that never stands, a reading 10 K wrong right after a start of the PLC, a new set value together with a HOLD of the batch: before, the vessel's set value began 10 K off, and the new one was forgotten | pass |
| Z13 | the coarse valve of A sticks fully open, then ABORT, STOP or HOLD: nothing here can stop it, all alarms come, see "Known and open" | pass |
| V1 | A shows shut and leaks 0.06 and 0.15 kg/s while B and C are dosed: alarm, and the kg in the report | pass |
| V2 | ACCEPT and a dose broken off, both without a batch, then a batch: none of it in its report. Before, the old decision was kept for it | pass |
| V3 to V5 | by hand, without a phase: agitator and supply pump of the cleaning with a broken scale; the pump of C, the transfer pump and the return pump on nothing: before, all ran on | pass |
| V6, V7 | a valve that is not shown shut, a vessel that gets too full: before, no message, and STOPPED while the valve was open | pass |
| V8 | two wrong readings of the scale in a row (45 kg, up and down), a spike of the raw tank level: before, a false alarm and "the tank was filled" | pass |
| V9 | the scale never rests before a dose: before, it waited without an end | pass |
| Y1, Y2 | a product tank gets full, by hand and in a TRANSFER; its level is broken: before, the pump put 3398 kg into a tank of 3000 | pass |
| Y3 | the pump of C by hand with a broken level: before, it ran on | pass |
| Y4 | the key "Seen" while 3 and 0.5 kg/s still come does not end STOPPING or ABORTING; it did not on the blocks before either | pass |
| Y5 | a scale that is wrong by 6 or 9 kg for 1 to 5 s, a push of 30 kg for 3 and 5 s: no material; 5 kg that do come, slowly or at once, are found. Before, all eight disturbances raised the alarm and stood in the report | pass |
| P21 to P24 | Z1, Z3 and one half of Z7 with a real restart, in the very pass | pass |
| `ui.steps` | a whole batch by mouse with a hold, a decision and the report, then material that nobody has ordered; pictures in both styles. The scale has no noise in this run, or a good dose of C may ask for a decision | pass |

Some values: three doses of 300 kg from in-flight 0 end 0.72<!-- T2:error of the three:.2f:0 -->, 0.53<!-- T2:error of the three:.2f:1 --> and 0.28<!-- T2:error of the three:.2f:2 --> kg too high, learned in-flight 0.70<!-- T2:learned:.2f:2 --> kg. Batch of 800 kg: 520.7, 260.6 and 20.01 kg for
520, 260 and 20; hottest 75.9<!-- T13:hottest:.1f --> degC for a set value of 75.

## What the readers found

Other agents read the blocks seven times. What they found had passed all tests of its time.

1. The dosing block: 8 faults and 4 small ones. Worst kind: a weight booked that was not in the vessel.
2. The repairs of that: 6 faults, 1 plausible, 1 small.
3. All other blocks: 11 faults, 1 plausible. Three of four faults known from an earlier build of this mixer were partly open here too.
4. The repairs of 2 and 3: 5 faults, 4 small ones, 1 question of design. All of 1 to 4 are repaired.
5. The repairs of 4, and the additions of raw material used, valve that does not shut, weight over a power loss and release for the transfer: 7 faults of weight and
   3 others. All repaired in the round after 6, with the tests Z1 to Z9 and S13.
6. One reader from outside, before this example went public: what ONE wrong reading, ONE write from outside or ONE press at the wrong moment does. 4 faults that had to go, 12 smaller
   ones. All are repaired or stand below. The last three of them have the tests Z10 to Z12. The tests for them (S1 to S15) found two more: the controller took its start from one reading, and from the set value of the time before.
7. A last reader before that round was published: a leak under another line's dose, an old decision in a later report, five protections that worked only through a phase, a false alarm from a glitch. Repaired, with the tests V1 to V9,
   except what stands below. Writing them turned up one more: a dose whose scale never rests waited without an end.
8. The last read of that round: a full product tank stopped nothing, the pump of C trusted a broken level, wrong readings of the scale for a second or two were reported as material. Repaired, with the tests Y1 to Y5.

## Known and open

- **A dosing valve that sticks open cannot be stopped by anything in this program, and the vessel runs over** (Z13). There is no second shut-off behind the dosing valves, and the program has no hand on
  the pump of the raw material line. Coarse valve of A stuck fully open at about 200 kg, then ABORT, STOP or HOLD: the log says "a dosing valve does not shut" after 6.2<!-- Z13:does not shut:.1f:0 --> s, the valve shows
  its fault and the alarm "shut the supply by hand" comes after about 10 s, every output is off, and 3 kg/s go on. The vessel of 1000 l is full after 265<!-- Z13:1000 kg in the vessel:.0f --> s, with an alarm at 950 and at 1000 kg.
  After nine and a half minutes 1900<!-- Z13:kg in the end:.0f:0 --> kg had come. HOLD shows HELD after 10 s all the same: a hold says nothing about the weight. **These are messages only.** A real plant needs a high level switch
  in the vessel that is wired, without this program, to a shut-off of its own in each feed line (and to the pump of the line).
  As long as the valve is not shown shut the outlet stays locked too, by hand as well, and TRANSFER and CIP are refused: the vessel cannot be pumped out to gain time.
- **"Manual" of a device jumps back to "Auto" more often than its window says. Known fault of the page, not repaired; since the first version of this example, found on 2026-12-31 by reading, not in a test.** The window says "In a batch the devices stay in Auto, except in a hold". The program also writes Auto in every call in four cases that it does not name:
  a phase that was started alone, without a batch, keeps its own devices in Auto until it is held; in the hold of a batch only the devices of a phase that is itself HELD can go to Manual, those of a phase that does not run cannot; while a DOSE in a hold asks what happened to the weight, the devices of that dose cannot;
  and while the over-temperature trip stands, the cooling valve cannot, in a hold and without any phase too. Nothing is lost by it but the press. To work by hand: HOLD the phase that has the device, answer the question of the weight, acknowledge the trip. The window of the temperature controller has no mode, set value or output to type; its `Kp` and `Ti` always count.
- **The key "Seen: valve is not shut" can end STOPPING while liquid still flows.** It holds the state only when a good scale moves by 0.4 kg or more in 5 s, which is about 0.08 kg/s. With a broken scale it looks at the level of the raw
  tank, 1 kg in 5 s or 0.2 kg/s; with both broken at nothing. The tests themselves end the state with that key while something flows: 0.07 kg/s with a good scale (Z2), 0.18 kg/s with the scale broken (Z3), 0.9 kg/s with scale and
  level broken (Z5). While the weight moves faster than that the key does not end the state (Y4).
- **One press of that key answers the alarm of every line that has it**, and the head of the page names only one of them, the one with the highest number. Look at all three lines before you press it.
- **A weight that is wrong by more than 3 kg for longer than about 7 to 12 s, up or down, is reported as material that came**: the larger the error, the sooner (+100 kg from 7.2 s on, +9 kg from 9.2 s, +4 kg from 12.4 s). A weight that was too LOW counts
  when it comes back: 9 kg too low for 11 s is reported as 6 kg that came. These numbers are a reader's model of the block, not run on the PLC; Y5 shows on the PLC that errors of up to 5 s do nothing. The price: while a real leak runs, the amount in the alarm and the
  report is behind by what flows in about 13 s (10 s for the smallest weight, 3 s for the mean; the same model). When the flow stops, it catches up.
- **The pump of C stops when the level of its raw tank is broken**, in a dose too: nobody knows then whether the tank is empty (Y3). The dose is held until the level is good again.
- **A scale that sways never tares.** The tare needs the weight to stay within 0.5 kg for 3 s. With noise up to 0.4 kg (standard deviation) it takes 3 s each time, and at 1.5 kg 2 of 200 doses are held. But the scale of a vessel with a running
  agitator that sways slowly by 1 kg up and down never tares: every dose with the agitator running is then held after 60 s (a reader's model, not run on the PLC). Look at your own scale before you use this.
- **A dosing valve that shows shut and leaks while ANOTHER line doses puts its leak into that dose.** The scale cannot tell the two apart. The alarm comes when 20 kg of A or B (0.8 kg of C) are missing in the raw tank, or 3 kg
  after the last dose, when no line is at work; until then the report shows the doses in tolerance. It then says how much came at least, not into which dose, and it corrects no weight. A leak that ends before that is seen by nobody:
  up to 20 kg. A leak that is large enough takes the next dose over its tolerance, and the operator is asked. No test checks that question; in V1 the dose of B, with 88 kg of A in it, was still
  waiting after 600 s. With the levels of a real transmitter the limit may have to be wider.
- **What is left of a leak behind a dose.** The alarm comes after 3 kg, or 20 kg of A by the level when the scale is broken: at 0.1 kg/s that is after half a minute and after more than three. Behind the end of a
  batch its report is closed and is not changed: the kg stand in the log only. **Without scale and level nobody sees anything**: up to 180 kg a minute through the coarse valve of A. The program sets no
  upper limit for a leak that goes on: the most that can come is what the raw tank holds.
- **A tank that is filled more slowly than the dose takes** does not rise, so nobody sees it. If the weight is in doubt as well, the estimate from the level is too low by what was filled in.
- **What came through a valve that shut late** is worked out at full flow, so it is the most that it can have been. If somebody poured something in during the same hold, that much of it is taken for raw material (up to 3 kg for each s with A).
- **A wrong temperature that stays within 1 K of the set value for longer than 20 s still starts the soak**, and the integral of the ramp is taken away. Shorter ones do
  not (X17). The 20 s are also the price: the soak begins 20 s later.
- **What a real loss of the agitator costs**: without it the steam is shut and the phase holds. Feedback missing for 1.5 s, RESTART a minute later: the vessel is up to 4.4<!-- S12:1.5 s, restarted:.1f:3 --> K behind a run without the loss, about
  4 min of a ramp of 1 K/min. Two false readings of 96 degC in a row trip as well and cost 4.1<!-- S12:96 degC, restarted:.1f:3 --> K in the same way (S12). One alone does nothing, and a real peak of one reading is not seen either (from DevLib 1.0.13 on; before, one tripped).
- **Two or more wrong weights in a row** in the last 1.5 s of the settling go into the mean: 9 kg for 0.2 s moves the booked weight by up to 1.3 kg (worked out). A single one does nothing (S8).
- **A typed value is written over by a block only when the block corrects it**: `F_Back` writes when the value differs from what was read and the pin still holds what was read; the mode of a device only while its phase has it. Until 2026-12-31 the
  blocks wrote back in every call, and a write of a client that came in between was lost: with the blocks called 18000 times in a cycle 229 of 6368 writes (speed, valve position, limits of the valve, mode, up to 9 % for `P1` to `P3`), now 0 of 6432
  (measured; no record of it is shipped. A first run with 2000 calls in a cycle lost nothing in either version and said nothing, so the bench went to 18000).
  What stays: in a call that corrects something, a write between the comparison and the correction, some instructions apart, is lost. While the valve is interlocked its position goes to 0, and in Auto it follows the valve, both on purpose.
- **One wrong reading of a raw tank level** counts as "the tank was filled" only if the level is still up 5 s later. A spike of more than about 5 % of the range can outlive that in the filter (worked out).
- **An interlock that is lost for 1 s or longer holds the phase**, also when it is only the switch that has failed: outlet, bottom valve, supply and return for a dose, the agitator for the heating.
- **The dry run of the transfer pump by hand** is found by the weight: it must fall by 15 kg in 15 s. A pump by hand that gives less than 1 kg/s, or the last 15 kg of a vessel, stops after 15 s. So does one with a broken scale.
- There is no route to a drain or a reject tank. The product of an aborted batch can only go to a product tank, after a release by the operator.
- After a hold late in the fine feed, with nothing learned yet and a target of 240 kg or less, a dose of A can end above its tolerance. The operator then gets the
  decision "too much".
- A small dose of C with the agitator running may ask about the weight, or about its tolerance, without a reason: the tolerance of 0.1 kg is as large as the noise of the scale. In P1 3 kg are ordered and
  3.035<!-- P1:asked about C:.3f --> come; when the scale reads 3.11 (lab run, no record here) the batch waits for an ACCEPT.
- Tests that prove less than one may think: Z1, Z3 and Z7 do not restart the PLC, they write what the first pass after a power loss finds into the blocks; the same with a real restart are P21 to P24, but for the answer "it is in
  the vessel" inside a batch (Z7). A restart makes the model forget its faults: P12 sees the valve shut, P22 and P23 put the fault back before the first pass. No restart test covers the release for the transfer.
- **No record for TEMP**: a wrong reading that lasts 1, 3 or 5 s (S1 to S3 have one call, 2 s and 10 s), and a restart of the PLC in the middle of a ramp (P2 is one in the soak).

## Deviations from the first task

1. The weight over a hold is not judged by the program (a later decision; the first text let the program decide).
2. T5: the time-out comes at 219 s, not 205 s. Its own formula gives 219 with a pre-act of 12 kg.
3. The user level on the recipe page is a placeholder, not the user management of CODESYS.
4. Records of the tests are JSON files, not `results-<n>-<name>.txt`. The trend is drawn by the PLC, without zoom and cursor.
5. Not built: the stretch goals (two vessels, electronic signature, lot numbers).

## Not tested

Real hardware, a power cut without an orderly stop of the PLC, an online change, two browsers at once, a fourth material.
