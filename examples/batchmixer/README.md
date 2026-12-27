# batchmixer: a recipe-driven batch mixer with cleaning in place

A vessel of 1000 l on load cells, three materials by weight, agitator, jacket for steam and cooling water, transfer to two product tanks, cleaning in
place. Phases and the batch share one state model in the spirit of ISA-88. Plant model, operator pages in a dark and a light style. The devices come from the library
of [devlib](../devlib/README.md) (`LibMotor`, `LibValve`, `LibAnalog`, `LibPid`).

**State (2026-12-27): works on a soft PLC, Control Win V3 x64, closed for the bench.** 144 tests pass and a whole batch run by mouse, all on one build. Ten
faults that a last reader found are not repaired: see "Known and open" before you use any of it.

**Bench only.** The interlocks here are program, not safety functions. The page "Model" writes faults into the plant model.

Prompt to reproduce: [PROMPT.md](PROMPT.md)

![the process page with a dose on hold](img/process-hold-dark.png)
![the operator must say what is true](img/question-dark.png)
![recipe, size and start checks](img/recipe-light.png)
![the batch report](img/report-light.png)

In the pictures the plant ran faster than the clock. In the report *Start* and *End* are the clock on the wall, *Duration* and the times of the steps are the plant's.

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
| `dose_tests.py`, `close_tests.py`, `phase_tests.py`, `batch_tests.py`, `memory_tests.py`, `chart_tests.py` | run by `tests.sh`, four lanes at the same time |
| `restart_tests.py`, `restart.sh` | restart of the soft PLC in the middle of twenty situations, one of them in each step of a dose |
| `once_tests.py` | one wrong reading, one write from outside, one press at the wrong moment |
| `check.py` | three searches over all sources, see below; `build.sh` runs it before each build |
| `ui.steps` | a whole batch by mouse, and the pictures |

```bash
export CDS_PLC_USER=...  CDS_PLC_PASSWORD=...
./build.sh new && ./build.sh load            # project, sources and pages into the soft PLC
for t in dose close phase batch memory chart once; do ./tests.sh <host> ${t}_tests.py; done;  ./restart.sh <host>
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
  the level decides, without a level the scale. If the scale is bad too, nobody has measured what a valve let through that was told to be shut: it is not in the number. **Accuracy of the level**: 1 % of the range of tank A (5500 kg) is 55 kg. The model
  has no error there, a real transmitter has: put its own figure here. Filling during a dose is seen only when the level ends higher than it began.
- **STOP and ABORT** shut everything at once, but the state ends only when the weight stands, 6 to 10 s later. With a dosing valve that does not shut it
  waits until nothing moves. If the weight is not the expected one, or there is no scale, the last sure weight is booked and the record says "not verified".
- **Product of an aborted or stopped batch**: TRANSFER is refused and the route valves stay shut, by hand too, until the operator releases it. That is logged.
- **The soak begins when the vessel has been within 1 K for 20 s.** The integral that carried the ramp is taken away once at that moment; without the 20 s one wrong sample did it too early.
- **By hand in a hold**: a dosing valve of the dose's own material may be opened. It is weighed until it is shut and settled, and counts to the target. If scale and
  valve disagree, nothing is booked and the question comes at once.
- **Batch**: it owns every device, so they stay in auto; in a hold the operator may help by hand. A phase that holds itself holds the batch.
- **The steps of the charts can be written over OPC UA**, with the rest of the unit. Each block remembers the active steps after its call; others before the next one mean that a client wrote
  them: the chart starts again, the phase is HELD with a cause of its own, and RESTART goes on at the right place. Before, a second step in a dose of 300 kg put 467 kg into the vessel with 301 in the
  report, and a cleaning ended "clean" without its caustic time. A client that writes the remembered number (`nSteps`) as well is not seen.
- **After a restart** of the PLC an active phase is HELD with the cause "power loss" and its outputs are off. Time without the PLC counts against a
  clean vessel and caustic contact.
- **Report**: the last ten batches in the PLC, all of them in `batch_reports.csv` in the folder of the controller, fields parted by `;`.

- **A ramp of the temperature starts from a value that stands.** At START, at a new set value and at RESTART the reading counts only if it lies within 1 K of the middle one of
  the last 30 s; else that one counts. The start is never outside of 10 to 85 degC. One reading 10 K too high at the start of a cooling step made the vessel hotter before.
  A reading that is wrong for 10 s around a RESTART still costs up to 1.2<!-- S3:-10 K for 10 s: vessel:.1f --> K: the controller was at work in the hold and answers it, and the middle one of
  30 s is up to 0.5 K behind a ramp that was under way. A reading that is wrong for more than 15 s is taken for the true one: 16 s at +10 or -10 K cost 5.3 and 13.6 K with 800 kg, as
  before this rule (offline, a model).
- **The controller is let go only when the reading stands** (the same test): at a start, after a hold with the heating off and at the start of the soak. `LibPid` starts without a bump, so
  it works out its integral from the ONE reading of that pass. One that was 10 K wrong there left the vessel 7 K off its twin on a build before this rule (lab run, no record here); S14 is the same case on this one. The price: a jump of more than 1 K keeps it waiting for up to 15 s.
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

1. **Inputs**: every input of every block instance is set in each call, or just before it. One that a call leaves out keeps what a client wrote, for good: `LocRem` of a motor written once made
   it ignore its interlocks and ABORT, `Sim` of the temperature transmitter blinded the trip. Free are only the inputs of the operator, listed in the script. It also reports a constant
   given in a call and written elsewhere.
2. **Array indexes**: each is a literal, has the name of a loop variable, has a `LIMIT`, `MAX` or `MIN` in the expression, or the script names the line that limits it, and that line must be there.
3. **Commands**: each is cleared only after it was copied, or one that comes in between is lost.

It reads text, and three forms pass without a closer look: an index called `i`, `j` or `m`, by its name alone; one inside `LIMIT(`, `MAX(` or `MIN(`, also when that sets only one bound; and an
input that is set only in one branch of an `IF`. It cannot see a write through a pointer, a write by a client between the setting and the call, whether a limit is the right one, or whether the line that limits an index comes before
its use on every way. `S7` and `A4i` test the first two kinds in the PLC.

## One more material, one more recipe

- **Material**: one entry in `materials.json`, then `./build.sh load`. Block, interlocks, start checks, texts, pages and the picture follow. The pages
  are laid out for three lines. A fourth was not built.
- **Recipe**: one entry in `recipes.json`: phases in order, each value with its lowest and highest. `gen.py` refuses a recipe that a phase would refuse.
  The recipes stay in the PLC as masters, a changed file replaces them, and a batch that is still active then can only be ended.

## Tests

Four copies of the unit with its plant run at the same time, as fast as the PLC can. Records: `results/`, list: `results.txt`, pages: `results-page.txt`.

What stands behind "before" comes from runs of the same tests on the older blocks; the records of those are not here.

| Tests | What | Result |
|---|---|---|
| T1 to T8 | the first task, one dosing phase | pass |
| T9 to T12, T19 to T22 | the first task: temperature, agitator, steam valves, outlet, cleaning, routes | pass |
| T13 to T16, T23 to T25 | whole batches of the three recipes, one at 500 kg, abort, holds, recipe limits. 18 is part of T13, 17 is P1 and P2 | pass |
| W1 to W16 | the weight over a hold: scale off, poured in, by hand, other material, a restart, both answers | pass |
| X1 to X15, R1 to R10, Q1 to Q16 | faults that were looked for or that the readers found | pass |
| A4c, A4d | NaN, infinity and 3E38 into every parameter and every number that the unit remembers | pass |
| N1 to N6 | raw material used with a weight in doubt, a spoilt weighing by hand, a valve that does not shut, STOP and ABORT without a scale, release for the transfer | pass |
| N7, N8 | a closed limit lost for 100 s on a shut valve, and a real leak, with the level of the raw tank and the scale good and bad: before, up to 280 kg were booked that never left the tank | pass |
| N9, N10 | HOLD while the tolerance question waits, then RESTART: weighed again, asked again, in a batch too; ACCEPT in each pass around the decision: taken or refused, nothing is dosed after it | pass, on the blocks before too |
| A4i | -7, 32000 and -32000 into every number that ends in an array index: one of them stopped the PLC before | pass |
| C1 to C5 | the flag of the active step cleared and a second one set, in each of the five charts, while it works and at rest | pass |
| X17 | the temperature sensor shows the set value too early, at the end of the ramp, for one call and for 2, 5 and 10 s, beside a twin: before, the soak began 3 K too cold and the heating lost 28 % at once | pass |
| X18 | running and speed feedback of the agitator missing for one call and for 0.5 s while heating, beside a twin: before, one call held the phase, the integral fell from 64 to 20 % and the vessel was up to 2.3 K colder; for 5 s the phase holds | pass |
| P1 to P12 | the PLC stopped and started in the middle of a dose, a soak, a transfer, a cleaning, an open question, a dose by hand, a STOP, an ABORT | pass |
| S1 to S3 | the temperature sensor 3 and 10 K wrong, both ways, for one call, 2 s and 10 s, at the start of a ramp, at a new set value and at a RESTART, beside a twin: before, the ramp started where the wrong reading was | pass |
| S4 to S7 | the local switch of the four motors, the simulation input of the temperature and of the cleaning's sensors written by a client; then every input that is no operator's, over 600 of them: before, the agitator turned on in the empty vessel after ABORT, and the vessel went past 97 degC | pass |
| S8 | the scale 9 kg wrong for one reading in each part of the settling | pass |
| S9 | each limit switch and feedback missing for 0.1 and 0.5 s: before, one of 0.1 s held the dose | pass |
| S10, S11 | two commands between two passes: HOLD and ABORT come through; wrong numbers into the open phase and into the recipe number of a running batch: the second one stopped the PLC before | pass |
| S12, S13 | what a lost agitator, a false trip and a late valve cost, see "Known and open" | pass, measured |
| S14, S15 | the sensor 10 K wrong in the pass in which the controller is let go: before, the vessel 7 K off at the start of a soak; where the output starts, after four different pasts | pass |
| C6, C7 | HOLD, STOP and ABORT from each step of a dose and of a transfer | pass |
| C8 | a cleaning: HOLD and RESTART in each step, 2 to 7; STOP and ABORT in steps 2, 3 and 7 only (first rinse, caustic, drain) | pass |
| P13 to P20 | the PLC stopped and started in each step of a dose | pass |
| `ui.steps` | a whole batch by mouse with a hold, a decision and the report; pictures in both styles | pass |

Some values: three doses of 300 kg from in-flight 0 end 0.68<!-- T2:error of the three:.2f:0 -->, 0.47<!-- T2:error of the three:.2f:1 --> and 0.27<!-- T2:error of the three:.2f:2 --> kg too high, learned in-flight 0.67<!-- T2:learned:.2f:2 --> kg. Batch of 800 kg: 520.7, 260.6 and 20.01 kg for
520, 260 and 20; hottest 75.9<!-- T13:hottest:.1f --> degC for a set value of 75.

## What the readers found

Other agents read the blocks six times. What they found had passed all tests of its time.

1. The dosing block: 8 faults and 4 small ones. Worst kind: a weight booked that was not in the vessel.
2. The repairs of that: 6 faults, 1 plausible, 1 small.
3. All other blocks: 11 faults, 1 plausible. Three of four faults known from an earlier build of this mixer were partly open here too.
4. The repairs of 2 and 3: 5 faults, 4 small ones, 1 question of design. All of 1 to 4 are repaired.
5. The repairs of 4, and the additions of raw material used, valve that does not shut, weight over a power loss and release for the transfer: 7 faults of weight and
   3 others. **They are not repaired; the build is closed at this point.** They are the list below.
6. One reader from outside, before this example went public: what ONE wrong reading, ONE write from outside or ONE press at the wrong moment does. 4 faults that had to go, 12 smaller
   ones. All are repaired or stand below. The tests for them (S1 to S15) found two more: the controller took its start from one reading, and from the set value of the time before.

## Known and open

Found by reading and walked through in the program; no test shows them but D (F was larger until N8). A to G concern a weight. The sizes are worked out from the
rates of `materials.json` (A: 3 kg/s coarse, 0.4 kg/s fine) and the limits in `src/30_dose.st`, not measured. The program sets **no upper limit** for a leak that
goes on: the most that can be missing is what the raw tank still holds.

| | What happens | Result | How large |
|---|---|---|---|
| A | Power loss in the one pass (0.1 s) in which a RESTART turns into RUNNING, after a weight question was answered | the same question comes again; answered again it is booked twice | the difference in the question, once more: 20 kg poured in give 20 kg wrong, with "the scale is wrong" 320 kg in the vessel for 300 |
| B | STOP or ABORT with a dosing valve that leaks slowly | the state ends after 10 s, what comes later is booked nowhere | A valve that shows "not shut": leaks below 0.08 kg/s, up to 4.8 kg a minute. One that shows "shut" and leaks at its seat: below about 0.17 kg/s, 10 kg a minute, and no alarm says so: the vessel can overflow. Without a scale below 0.2 kg/s: 12 kg a minute. Without scale and level any leak: 180 kg a minute through the coarse valve of A |
| C | The same at any leak, if the scale is broken and the power goes off and on while it waits | the state ends after 10 s, what comes later is booked nowhere | up to 180 kg a minute |
| D | A fine valve that needs 3 to 8 s longer to shut | the weight is taken too early; a dose slightly out of tolerance can end COMPLETE | 0.5<!-- S13:3 to 6 s:.1f --> kg too low for 3, 4, 5 and 6 s, measured (S13): when the weight is taken, about 1.2 s of the 0.4 kg/s is still in the pipe and in the filter of the scale. At 8 s the valve's own alarm holds the dose. Tolerance of A at 300 kg: 1.5 kg |
| E | A valve that shuts 2 to 3 s late at a HOLD, then "the material is in the vessel" | its kg are booked as added, not as raw material, without a mark | 6 to 9 kg (3 kg/s for 2 to 3 s); the weight in the vessel is right |
| F | A valve that does not shut, and both the level signal and the scale are bad | what it lets through is not in the estimate | up to 180 kg a minute; the entry says "estimated" |
| G | The raw tank is filled during a dose with less than the dose takes, and the weight is in doubt | the estimate from the level is too low | by what was filled in, at most the dose itself |
| H | Power loss in the one pass after an answer, or after a dose was broken off | the answer or "not verified" is missing in the batch report; the event log has it | no weight wrong |
| I | STOPPING waits longer than 100 s for a valve | its alarm comes again every 100 s | no weight wrong |
| J | ABORT of a batch after its TRANSFER is done | the page offers a release for a vessel that is empty; a cleaning clears it | no weight wrong |

Also known:

- **A wrong temperature that stays within 1 K of the set value for longer than 20 s still starts the soak**, and the integral of the ramp is taken away. Shorter ones do
  not (X17). The 20 s are also the price: the soak begins 20 s later.
- **The wait for a temperature that stands has no limit and no message.** A reading that moves faster than about 4 K/min never stands: at 4.5 K/min not within 900 s, at 6 K/min it went on until
  the trip at 95 degC (offline, a model). All that time the phase shows RUNNING in step 1 with its output at 50 %, neither heating nor cooling, and the time limit of the step cannot end it, because the wait
  sets it back. The page does not show the wait. The ramp itself is 2 K/min at most, so it takes a sensor that drifts, or a vessel that something else heats or cools.
- **In the first 3 s after a start of the PLC the reading is judged by 1 to 3 s of samples, not 30.** A START 1 s after it, with a reading 10 K wrong for 2 s, starts the ramp there: the vessel is up to 5.5 or
  13.3 K off (offline, a model).
- **A new set value for the temperature is lost when the procedure gives the phase a command in the same pass** (read in the program, not measured). In the soak the phase then keeps the old one until
  its time limit holds it, after up to 1800 s + 120 s for each minute of soak.
- **What a real loss of the agitator costs**: without it the steam is shut and the phase holds. Feedback missing for 1.5 s, RESTART a minute later: the vessel is up to 4.4<!-- S12:1.5 s, restarted:.1f:2 --> K behind a run without the loss, about
  4 min of a ramp of 1 K/min. A single false reading of 96 degC trips as well and costs 4.1<!-- S12:96 degC, restarted:.1f:2 --> K in the same way (S12).
- **Two or more wrong weights in a row** in the last 1.5 s of the settling go into the mean: 9 kg for 0.2 s moves the booked weight by up to 1.3 kg (worked out). A single one does nothing (S8).
- **An interlock that is lost for 1 s or longer holds the phase**, also when it is only the switch that has failed: outlet, bottom valve, supply and return for a dose, the agitator for the heating.
- There is no route to a drain or a reject tank. The product of an aborted batch can only go to a product tank, after a release by the operator.
- After a hold late in the fine feed, with nothing learned yet and a target of 240 kg or less, a dose of A can end above its tolerance. The operator then gets the
  decision "too much".
- A small dose of C with the agitator running may ask about the weight without a reason: its tolerance of 0.1 kg is as large as the noise of the scale.
- Tests that prove less than one may think: the restart with a valve that does not shut (P12) sees the valve shut, for the model forgets that fault; no restart test covers the
  release for the transfer.

## Deviations from the first task

1. The weight over a hold is not judged by the program (a later decision; the first text let the program decide).
2. T5: the time-out comes at 219 s, not 205 s. Its own formula gives 219 with a pre-act of 12 kg.
3. The user level on the recipe page is a placeholder, not the user management of CODESYS.
4. Records of the tests are JSON files, not `results-<n>-<name>.txt`. The trend is drawn by the PLC, without zoom and cursor.
5. Not built: the stretch goals (two vessels, electronic signature, lot numbers).

## Not tested

Real hardware, a power cut without an orderly stop of the PLC, an online change, two browsers at once, a fourth material.
