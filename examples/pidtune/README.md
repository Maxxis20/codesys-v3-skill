# pidtune: a PID auto-tuner beside every control loop

**On a real plant a person must be present during a test.** The tuner steps the valve up and down for some minutes and the measured value swings. It only
proposes: the controller keeps its tuning until somebody presses Apply, and Undo puts back the values from before the last Apply.

One block, `FB_Tune`, measures a loop with a relay test (Åström and Hägglund) and works out `Kp`, `Ti` and `Td`. Five loops use it here: three plant models
with `LibPid` of the library [devlib](../devlib/README.md) (version 2.3.0), and the two loops of the district heating example [dh-ex2](../dh-ex2/). One pop-up serves all of them. There is no `LibAnalog` in front of the controllers here, and `PvStart` of `LibPid` is not wired: after a bad PV the controller begins at once, on the first good value (up to 1.0.13 two calls later), so a wrong one there counts: numbers in [devlib](../devlib/README.md), "What is new in 2.0.0", point 1. From 2.3.0 on it also brings in the P action it missed in the fault, and takes one wrong first value for such: a fast loop then goes a little past its set value, see the box at the top of [devlib](../devlib/README.md). `LibAnalog` in front covers it. With 2.0.1 the binding of the tuner was changed (`src/40_bind.st`): what a client writes past the pop-up is no longer lost, see "Limits". With 2.1.0, 2.2.0 and 2.3.0 nothing was changed in the program here; every test passed on 2.3.0 in the first run. On 2.2.0 one of them, M12, passed only after the test itself was changed ("M12" below the table of the memory).
[PROMPT.md](PROMPT.md) says the task in a user's words.


**Proven** on the soft PLC Control Win V3 x64, 3.5.22.10, with plant models: 73 of 73 tests, one of them (T12) a restart of the PLC
(`results.txt`, `results-restart.txt` and one record each in `results/`, with date, library version and a checksum of the sources), and the pages by mouse in both styles, two browsers at the same time (`results-page.txt`). No I/O, no real valve, no real plant.

![Result with the proposal](img/dark-result.png)

| Plant page, TIC A being tuned | The oscillation as it forms |
|---|---|
| ![plant page](img/light-plant-marker.png) | ![relay](img/light-relay.png) |

`pages.sh` makes the other pictures, each in dark and light: the question before the start, an abort, after Apply, a refused value, a loop with a proportional band.

## What it does for a loop

![T6](img/T6.png)

Model B with a gain that is too high for it, a set value step of 10 %: overshoot 23 % before and 0 % after, settled in 112 s instead of 184 s.

## How a test runs

| Step | What happens | Goes on when |
|---|---|---|
| 1 Check | in Auto, PV good, no interlock, no other test in the group, room for the relay | all true; otherwise "not started" and the reason |
| 2 Settle | nothing is moved; the output is averaged and the noise measured | the PV stayed within 2 % of the set value for 30 s |
| 3 Relay | the output steps between mean + 10 % and mean - 10 %, each time the PV passes the set value by the hysteresis `h` | the last three cycles agree within 10 %; the first is dropped |
| 4 Result | the controller has the loop again; `Ku`, `Tu` and the proposal are shown | Apply, Discard, or a new start |

`Ku = 4 d / (pi * sqrt(a² - h²))`, `Tu` = length of a cycle, `d` = relay step, `a` = half of the PV swing. `h` is 0.5 % of span, or three times the measured
noise if that is more. A result needs `a >= 2 h`.

| Rule | Kp | Ti | Td | Measured on model A, step of 10 % |
|---|---|---|---|---|
| Calm PI (default), Tyreus and Luyben | Ku / 3.2 | 2.2 Tu | 0 | no overshoot, settled in 202 s |
| Fast PI, Ziegler and Nichols | 0.45 Ku | Tu / 1.2 | 0 | overshoot 16 %, 80 s |
| PID, Tyreus and Luyben | Ku / 2.2 | 2.2 Tu | Tu / 6.3, or 0 (below) | no overshoot, 93 s; not offered where the controller has no D part |

These are results on one model, not promises: on two equal lags with little dead time even the calm PI overshoots (16 % in a calculation).

**The PID rule leaves out its D part when the dead time is long.** `LibPid` filters D with `Td / 10`, so at high frequency the controller has 11 times its `Kp`. Where the dead time is much
longer than the lag this makes the loop unstable: at 6 times the lag a step swings up without end. The relay test therefore measures the apparent dead time as well: from a switch until the PV
has left its extreme by more than the noise (not its highest point: with a long dead time the top is flat, and noise puts that point anywhere on it). Above 0.34 `Tu` the rule proposes `Td` 0, and the pop-up says so; when the proposal is also cut to its limits it says only that, and the `Td` column shows the 0. The bound comes from 572 calculated relay tests (one and two lags, gain 0.5 to 2, with and without noise): up to there the loop
gain at the critical frequency stayed below 0.65, above 0.42 `Tu` it passed 1. Without the D part it stayed below 0.58 everywhere. In 3004 more with noise up to 1.2 % no plant with a loop gain above
0.8 came below 0.40 `Tu`. In the PLC: D1, D4, D6, D10, and DN with noise.

**The measured `Ku` is not the true one.** On model A it is 34 % too low (6.69 against 10.1), on model B 25 % (2.63 against 3.5); about a third of that comes from the hysteresis, the rest from the relay
method itself. `Tu` comes out 10 to 30 % too long. Mostly this makes the proposal calmer, but not always: with a dead time of 6 times the lag `Ku` came out 16 % too high in a calculation.

**What ends a test**: Abort, a bad PV, the PV more than 10 % of span from the set value, the time limit, leaving Auto, an interlock, a changed set value, span or direction, an
output limit that would cut the relay, a loop that does not become steady, cycles that differ, a swing no wider than the hysteresis, too much noise. The output then
goes back to its value before the test. `LibPid` goes on from there without a jump; the PI of the district heating adds its proportional part of the error at that moment, at most 100 / band x error (1.0 and 1.3 % in T13). The controller's own action for a bad PV, an interlock and a manual
output are stronger.

**After a restart** the applied tuning, the old values for Undo, a result that waits for Apply, times and log are back. A test that was running is over, with a line in
the log; nothing is applied. If the relay had the output at that moment, the first call gives `LibPid` the output from before the test, and it goes on from there (T12). The PI of the district
heating does not keep its I part over a restart, with or without a test: it starts from its P part.

## One conversion worked out

`LibPid` counts in % of output per % of span: no conversion. The district heating controller wants a proportional band in kelvin, its span is 100 K.

`Ku` 7.00, calm PI: `Kp` = 7.00 / 3.2 = 2.19 % per %. Band = span / Kp = 100 K / 2.19 = **45.7 K**; a smaller band is a higher gain. `Ti` is in seconds on both sides:
2.2 x 13.1 s = 28.8 s.

## The two district heating loops

| | TC1 hot water | TC2 heating |
|---|---|---|
| dead time added in the copy | 3 s | 10 s |
| Ku, Tu | 7.00, 13.1 s | 6.46, 43.3 s |
| before: band, Ti | 60.0 K, 15 s | 40.0 K, 60 s |
| applied (calm PI): band, Ti | 45.7 K, 28.8 s | 49.5 K, 95.3 s |
| overshoot of a 5 K step, before / after | 0 / 0 % | 0 / 0 % |
| for good within 1 K after, before / after | 35 / 47 s | 52 / 123 s |

![T13](img/T13.png)

**The new values are not better here.** Both loops were calm before, and the calm rule makes them slower. The test shows that the tuner measures and binds correctly.
The PV stops up to 0.5 K beside the set value because the controller of that example has a dead band of 0.5 K.

**A sensor of dh-ex2 out of its range**: the last good value goes on for 2 s, for controller and tuner alike, and a tuning test goes on with it: `Ku` and `Tu` are the same with 1 s of it in the relay test as without. Then it is a fault: the valve shuts and the test ends (X13). A sensor that is bad for more than half of the time, with a good value at least every 2 s, gives the alarm and ends the test too, but the controller goes on (X13).

**A trip of the heating pump** shuts valve 2 in the same call, in a tuning test too (T14, X15). The test goes on when the trip was shorter than 1 s: the tuner is told the value that the valve would have, and gets the valve back in the call after the trip.

| Trip, together shorter than 1 s | What the tuner does | Effect on the result |
|---|---|---|
| in the 30 s before the start, or while it settles | the settling begins again and waits until 30 s (`TSet`) have passed since the last trip: the dip comes only after the dead time | PLC (X16, six rows): `Ku` +0.7 to +1.5 %, `Tu` -0.6 to -1.1 %; the test takes longer: up to 61 s with one trip and 96 s with two, more with more, for each begins the wait again (calculated, the model below; X16 does not record the time) |
| in the relay test | the test goes on, and **the result gets a mark**: "4 Result, disturbed" on the pop-up, "disturbed by a trip" in the log | PLC (X15, X16, six rows): `Ku` at most 2.5 % off, `Tu` 2.8 % |

**The worst case comes from a calculation**, a model of this loop that gives the undisturbed test within 0.5 %: one or two trips of 0.1 to 0.9 s at every second or third second, three set values, dead time 3 to 20 s. With a trip before the relay `Ku` is -0.5 to +4.6 % off
and `Tu` -2.1 to +0.5 %; with one in the relay test `Ku` -4.2 to +5.3 % and `Tu` -3.2 to +3.6 %. A marked result can be applied: the operator decides, repeating the test is better.
**The version before** let the dip count as noise: with 0.9 s of trip while it settled `Ku` was 9.9 % lower and `Tu` 28 % longer (hysteresis 1.26 instead of 0.5 %), a trip 2 s before the start did nearly the same, and nothing said so (measured, `results-before.txt`).
Not covered, by reading: a dead time near `TSet` or longer. The dip then comes after the wait and counts as noise as before: set `settle` in `loops.json` to more than the dead time. The binding `FB_TuneBand` has the input `Upset` for it; `LibTune` has none, there an interlock goes in as `Held` and ends the test.

When the trips of one test add up to 1 s, the test ends ("interlocked, or tracked by something else"): the relay did not reach the valve, and `Ku` would be wrong. A new band or `Ti` given during such a trip acts after it, without a jump of the valve (X15). One exception, by reading, not tested: a band or `Ti` changed in the call in which 1 s in all ends the test, or later while that same trip still stands, is made from the last level of the relay. After the trip the valve is then up to one relay step off and comes back with `Ti`.

**The end of a tuning test hands the output back to the controller.** `LibPid` begins with the middle one of three measured values (from DevLib 1.0.10 on), so one wrong value there does nothing; what is not covered stands in [devlib](../devlib/README.md). The two loops of dh-ex2 have a PI of their own. A new band or `Ti`, from the pop-up or from Apply, gives it a new I part so that the valve does not move; that too is made from the middle one of three values now. A hot water value 30 K wrong in exactly that call: before, valve 1 was up to 56.5 % too far open or 39.1 % too far shut afterwards, beside the same wrong value one call later; now there is no difference to that (X14, `results-before.txt`).

As it is, the plant model of dh-ex2 has no dead time: the swing is only as wide as the hysteresis, and both tests end with "swing no wider than the hysteresis" (T13a).
So the copy here delays the measured value for controller and tuner alike.

## Bind it to your loop

**LibPid**: a `LibTune` beside it, called after `Pid.Pv` and before the PID; the lines are at the top of `src/40_bind.st`, a full example is `FB_Loop` in
`src/50_model.st`. An interlock goes to the tuner (`Held`, `HeldVal`), which passes it on. Keep the PID, the `ST_TuneKeep` and big arrays in lists of their own: a
block with retained pins pulls everything around it into the retain memory.

**Another controller**: a binding like `FB_TuneBand`. It gives the tuner PV and set value in % of span, the output and its limits, Auto and a bad PV, drives the
output while `Drv` is TRUE, and converts `Kp` and `Ti` both ways. `Upset` is TRUE in every call in which something disturbs the plant that the output does not show, such as a short trip of the pump.

**Call it in every cycle.** A tuner that is no longer called in the middle of a test leaves the output at the last level of the relay.

**Loops that influence each other** get the same `group` in `loops.json`: only one of them can be tested at a time. The lock is one INT for the group, passed to each tuner as `Grp`. After the
tuners the main program must free a lock that no test holds, or a tuner that is no longer called blocks every start of its group for good; `src/60_main.st` has the lines:

```
IF NOT (G.H[4].Live OR G.H[5].Live) THEN // every loop of the group
    G.aGrp[4] := 0;
END_IF
```

**On a real plant take the models away, and with them `G.Warp` and the buttons x1, x10, x60 of the plant page**: they make everything run up to 100 times faster, controllers and tuners too.

## Files

| File | What |
|---|---|
| `loops.json`, `themes.json` | every loop with its model, limits and times; the colours |
| `gen.py` | writes `src/05_data.st`, `06_colours.st`, `45_dh.st`, `46_dh_blocks.st`, `60_main.st` and `page.gen.py` |
| `src/10_types.st`, `20_measure.st`, `seq_tune.json`, `30_tune.st`, `40_bind.st` | **the tuner**: data and guards, settling and relay, the steps as a chart (SFC), the block, the bindings |
| `src/50_model.st`, `55_trend.st`, `56_page.st` | plant models, the trend of a test, texts of the pages |
| `src/70_rigs.st` | **tests only**: eight copies with a recorder of every pass |
| `page.py`, `dark.steps`, `light.steps`, `pages.sh` | the pages and their test by mouse |
| `tune_tests.py`, `tests.sh`, `restart_tests.py`, `restart.sh`, `results.py`, `plot.py` | the tests (about a minute), the restart, result files, the two diagrams |

## Build and test

```bash
./build.sh new && ./build.sh load                       # the library DevLib first: ../devlib/README.md; PAGES=Tuner ./build.sh load draws one page again
export CDS_PLC_USER=... CDS_PLC_PASSWORD=...
./tests.sh <host>; ./restart.sh <host>; ./pages.sh <host>; uv run plot.py
python3 results.py table                                # results.txt from the records; stops when one of them was not judged since this build was loaded (no record carries the time of the load: a reader can check the build only)
```

The models run in fixed passes of 0.1 s, `G.Warp` of them in 0.1 s of real time. For a real plant it stays at 1.

## What two readings of the finished blocks found

A second agent read the blocks without running them after all 41 tests of that time had passed, then read the repairs: eleven findings, then eight. A third, fresh agent read those eight
repairs and the pop-up: eight more, one of them a fault made by a repair. All are repaired except what is named under "Limits". The main ones:

| Fault | Now | Test |
|---|---|---|
| span or direction changed while a result waited: Apply gave a loop gain twice as high | refused with the reason, Undo too | Y1 |
| a NaN in a kept old value came through Undo and stayed, over restarts too | refused | Y2 |
| one NaN in an input of the substation stayed in its filter until a restart | the last good value stays; written straight into the memory of filter or PI, the block starts again | A4cd |
| a group lock without a test blocked every start | freed | Y4, Y5 |
| Apply at the proportional band controller moved the valve by 2.6 % at an error of 5 K (calculated) | below 0.2 % | Y3 |
| a result that waited could not be applied after a restart; a test cut off left no line in the log | it can; it does | T12 |
| found in the repair itself: a band that changes in every cycle would have held the valve for good | at most five cycles in a row are held | Y3 |
| two values written one after the other (Ti, then band) moved the valve by 12 %: made by the repair above | no jump | Y3 |
| a double click on Start, or a second browser, answered the question "Start the test?" | the answer has its own button | by mouse, X5 |

**Found by looking at the pictures**: with two browsers on two loops the curve of the PV was drawn 50 pixels too low, for good, in both. The pop-up now has a pair of lines
for each loop; after that the curve was right in every pop-up looked at then (no record of it is shipped; `results-page.txt` has two browsers).

## Tests

Measured values in `results/<test>.json`. T1 to T14 test the functions, G1 to G12 twelve faults known from another build (G8 is part of T12), A4c is the test of the device library for every new parameter.

| Test | What | Measured |
|---|---|---|
| T1, T2 | models A and B | Ku 6.69, Tu 47.8 s; Ku 2.63, Tu 19.8 s |
| T3 | first step, hand-back | 10.0 %; no move at the hand-back |
| T4 to T6 | what the proposals do | above |
| T7 | plant gain times 5 and times 8 | a result at x5; at x8 the PV guard, in the same pass |
| T8 to T10 | time limit (set to 240 s), Abort, Man, PV bad | output, lock and tuning as they must be |
| T11 | noise of ±0.3 % | h 0.93 %, no chatter, Ku 5.79, Tu 53.2 s |
| T12a, T12b, T12 | output near its limit; cooling; restart in a relay test | step cut to 5 % or refused; as T1; the output is the one from before the test |
| DN | the measured dead time against the model's: 1, 2, 3 and 10 times the lag, noise 0, ±0.6 and ±1.2 % | 0.1 to 0.9 s too long. `Td` kept at 1 lag, 0 at 3 and 10; at 2 lags it is 0, but with ±1.2 % noise it is kept (0.338 `Tu`, just below the bound). At 1 lag and ±1.2 % the test ends without a result: swing no wider than the hysteresis |
| D1, D4, D6, D10 | dead time 1, 4, 6 and 10 times the lag, each rule applied, set value step of 5 % | no overshoot, the last third steady within 0.6 %. PID rule: `Td` 2.5 s at 1 lag, 0 at the others. The tuner before this repair, with its D part, swung by 52 and 62 % at 6 and 10 lags and passed at 1 and 4 (measured in the same tests; no record of it is shipped) |
| T13a, T13, T14 | district heating; group lock | above; the other loop does not move |
| X15 | trips of the heating pump shorter than 1 s, with and without a tuning test; 1 s in all in one test | above |
| X16 | such a trip 12 and 2 s before the start, at three places while it settles, two trips, 1 s after the hand-over, and in the relay; the mark; valve 2 until the relay begins | above; the valve is that of the same trip without a test |
| G1 to G12 | the twelve faults of another build | none is here |
| A4c, A4cb, A4cd | NaN, both infinities and 3E38 into every REAL parameter, at rest and in the relay; A4c also from the first call on | the last good value comes back, the test gives its result |
| X1 to X14, Y1 to Y7 | own ones | in `results/` |
| M1 to M12 | what a client can write into the memory, next section | in `results/` |
| W2 | a client's write placed inside the call in which the operator applies, undoes or types, 40 rows, heating loop and band controller | the operator's number in every pin of the act; 17 rows fail on the binding before the repair |
| W1 | `Kp` written straight into the controller, 2 to 4 and back, with an error of 5 %, heating and cooling: step of the output at most 0.5 % | 0.0 %; before the repair 10.0 and 9.9 % (`results-before.txt`) |

**W2 guards the repair of Apply, Undo and typed values against a client's write in the same call** ("Limits"). `gen.py` writes `src/75_act.st`, copies of the two bindings in `40_bind.st` with a call put in at three places, and stops when a copy differs from the original in anything but the names and these calls. That call writes the pin in the middle of the tuner's own call: 40 rows, the operator's number must stand wherever the operator writes, the client's everywhere else.
The same test on the binding from before the repair, in copies made the same way: 17 of the 40 rows fail, and so does `tests.sh` (run once, on DevLib 2.1.0, `results-w2-before.txt`). M12 hits those few microseconds by chance only.

## What a client can write into the memory

Everything here is served for reading and writing, because the tests need it: a test setup only. In a plant clients get the buttons and the set values, nothing else.
A client that can write the inner variables can write in the middle of a test. The block therefore reads each value that the test rests on once per call, keeps a second copy of what the relay test rests on
(output, step, hysteresis and set value at its start), and ends the test with the reason "the memory of the tuner was changed from outside" when they differ.

| Test | Written | Now | On the blocks before |
|---|---|---|---|
| M1, M1b, M2 | no number, 1E11, -1E11 into every number of the tuner, the relay and the settling, each in a test of its own | the output stays between the two levels of the relay; the test ends with a reason or with the right result | failed |
| M2b | the flags "settled", "has a result", "a test runs" set | no result that nobody measured | failed |
| M3 | what is kept over a restart: parameters together with their good copy, old tuning, a result that no loop can have | start values; Undo and Apply refused | failed |
| M4 | the counters of the dead time and of the trend, which are indexes: -30000, -5, 601, 32767 | inside their arrays | not run there: it could have stopped the PLC |
| M5 | the memory of the plant model | the bench repairs itself | failed |
| M6 | memory of the proportional band binding | valve and tuning stay numbers in their range | failed |
| M7 | wrong numbers into 17 pins all the time, 12 s, through test after test | output and tuning right at every look | not run there |
| M8 | the number of the step, its time, the flag "a test runs" set to FALSE | right again in the next call, or the test ends with that reason | failed: with the flag FALSE the chart waited for ever, kept the group lock, and neither Abort nor a new start helped |
| M9 | the flags of the chart's steps (`Seq.Swinging._x`), which OPC UA serves too: none, two, or another one active (14 cases) | the tuner remembers the active step of its last call: any other one, and the chart starts again, a running test ends with that reason and gives the output from before the test | failed: with the flag of the active step FALSE the chart stood still, no new test could start, and a running one never ended and kept the group lock |
| M10 | "settled" or "has a result" in the second test of a loop, at another output | ends with that reason, the output stays: settling and relay forget the test before | failed: the relay went on around the output of the first test, or the result of the first test came back |
| M11 | the Id of the loop changed in a test, then a step flag or "a test runs" | the lock is free | failed: the group lock stayed taken |
| M12 | mode button and typed `Kp`, `Ti`, written while the block works all the time | each one counts within 1 s: 400 rounds in the suite and 400, 398 and 401 alone, none lost, none later than 0.3 s (`results-m12.txt`) | passed too, 401 rounds: a write has to fall into a few microseconds, so this test alone is no proof |

**M12 failed in its first run on DevLib 2.2.0** (`results-first-2.2.0.txt`): one press of the mode button and one typed `Kp` of 394 rounds were counted as lost. The test looked for 0.3 s, called what was not there by then lost and went on, so an answer of the connection that came late could not be told from a lost press. Which of the two it was is not proven.
The test was changed, the blocks were not: it now looks until the value is in force, 3 s at most, lists what takes longer than 0.3 s and counts as lost what takes longer than 1.0 s, limits that were set before the new runs. To see that it still finds a lost press, it ran on a binding with planted faults (the record is `results-m12.txt`, the binding is not in this repository): it found each of 7 presses dropped or held back for 2 s and each of 3 dropped `Kp`, and listed 3 presses held back for 0.6 s as late.

What stays open:

| Write | Effect |
|---|---|
| a possible number into the result that waits (`Ku`, `Tu`) or into the kept old tuning | not recognised: Apply or Undo takes it. The pop-up shows the proposal before the click |
| a possible number into a time or a peak of the relay during a test | a wrong half cycle; three cycles must agree, so mostly a longer test. Three written alike give a wrong result |
| `Ti` or a gain straight into the controller | the client's own value: nobody can tell it from an operator's |
| the same in the very call in which one of them is typed on the page | into another pin than the typed one: taken (it could be lost up to the version with DevLib 2.0.0, see "Limits"). Into the typed one: the operator's value stands, unless the client writes after the tuner in that call. For a district heating loop a typed `Kp` is a write to `PBand` |
| the same in the very call of Apply or Undo | **lost, into whichever tuning value of that loop**, for both write them all; only a write after the tuner's own stays. Undo does not bring it back (by reading). See "Limits" |
| the value that already stands in the pin | cannot be told from no write; nothing is lost, for it is the same number |
| a number that is none (NaN) into `Kp`, `Ti` or `Td` of `LibPid` | the controller goes on with its last good value and shows `ParLim`; the pin keeps the NaN until somebody writes or types that value. Up to the version with DevLib 2.0.0 typing another of the three put it right by the way (by reading) |
| `Relay.High` in a test | the output changes between its two levels early |
| `RunT` set back to 0 again and again | the time limit never comes. With a valve that sticks the relay never switches, and the output stays at one level of the relay as long as the writes go on |
| possible numbers into all of `Settle.Out0`, `Dz`, `Hz`, `SetT`, and then `Settle.Done` | a relay around that output, and that output after the test |
| the remembered step of the chart (`nSteps`) together with the step flags | the check sees no difference: the relay starts again from its first cycle. The valve does not stay at a level of the relay |
| the dead time written small during a test (`Relay.aL`, `rLagC`, or `Relay.Lag` just before the result) | the PID rule keeps its D part on a loop with a long dead time |
| the time since the last trip (`rCalm`), or the mark (`xUpset`) | the settling waits longer or not at all; a mark too much or missing |
| the measured dead time (`Keep.rLag`) of a result that waits | the PID rule with a D part that the loop does not stand, or without one that it could have |

A press of a button is cleared only when the block has seen it; a typed value or a mode that comes just after the look counts in the next call (M12; the four buttons of the tuner by reading only).

## Limits

- **A client's direct write to a tuning value, past the pop-up: lost now and then up to the version with DevLib 2.0.0, repaired in the one with 2.0.1.** The tuner now writes only the value that the operator changes and leaves the others alone. It looks at the pin once more just before the controller is called. Measured on the soft PLC with a client on OPC UA, before and after:

  | Written while the tuner works all the time | version with DevLib 2.0.0: lost | this binding, run with DevLib 2.1.0: lost |
  |---|---|---|
  | `Kp`, `Ti`, `Td` of `LibPid`, while another of the three is typed on the page in every pass | 23 of 1370, 32 of 1354, 35 of 1370 | 0 of 1509, 0 of 1464, 0 of 1509 |
  | `PBand` and `Ti` of the district heating loops, nothing typed | 155 of 1370, 175 of 1354 | 0 of 1509, 0 of 1464 |
  | a number that no block writes, for comparison | 0 of 1370 | 0 of 1509 |

  **What these numbers count:** the bench calls tuner and controller in a loop for 15 ms of each 20 ms, about 7500 passes of 2 µs in each cycle, so that about three of four writes meet a pass. A plant calls them once a cycle. There the same share of a pass is met far less often: by calculation, in a task of 100 ms on this PC, 0.5 to 3.5 writes in a million were lost before, and about 1 in a million still steps the output (next point). A slower controller needs longer for a pass, and it is more by that factor. "Typed on the page in every pass" was a program that wrote the field of the pop-up in every pass, not a hand on the page. The bench is not in this repository; its result is in `results-before.txt`. Test W1 is, and shows the step of the next point.
- **Repaired here, a known fault of the versions with DevLib 2.0.1 and 2.1.0 before: a client's write could make Apply, Undo or a typed value skip one value without a word.** The tuner wrote a pin only while it still held what was read at the start of the call. A client's write to the same pin inside that call won, the event list said "applied" or "undone" all the same, and the tuning was mixed.
  Now what the operator does is written whatever stands in the pin by then: Apply and Undo write all their values, a typed value its own pin. Pins that the operator did not change are left alone as before.
  - Shown on the soft PLC with a write placed exactly between the reading and the writing (`results-act.txt`, all 40 rows before and now; the bench is not in this repository): Apply, Undo and a typed value, each pin of both kinds of loop, 17 cases. Before, the client's number stood in the pin in all 17; now the operator's does in all 17. In 23 more cases (no client, a write after the tuner, into another pin, or with nothing typed or applied) the result is the same before and after.
    The first run of that bench judged none of the rows with Apply, Undo or a typed value: it had left the direction of the loop at its default, and the tuner refused the prepared result. The next two, before and after the repair, ran on a build of DevLib 2.1.0 that was not published; both were run again on the published one, with the same rows.
  - **The price: a client's write that falls into that one call, between the tuner's reading and its writing, is lost, and with Apply and Undo that goes for every tuning value of the loop**, not only for one: both write them all (`Kp`, `Ti`, `Td`; `PBand` and `Ti` of a district heating loop). With a typed value only the typed pin is written, and a client's write into another one stays. Before the repair the client's number stood in all these cases. A write that comes after the tuner's own stays, in any pin. Shown for the pin that the client writes, one at a time.
  - **Undo does not bring such a lost value back** (by reading): Apply keeps the values that it read at the start of the call, so Undo puts back what stood there before the client's write.
  - A client's write that came before the call is overwritten too, when the operator types the same value, or Apply or Undo writes it, in that call. The last one wins, as with two operators.
- **A direct write to `Kp` in Auto no longer steps the output** (test W1). `Kp` from 2 to 4 with an error of 5 % moved it by 10 %. Now the controller tracks its own output for that one call, as with a typed value. It does so for five changes in a row at most: a program that changes `Kp` in every call does not stop its controller. The sixth change in a row steps again.
  A write in the few microseconds between the last look and the controller's own reading still steps: 65 of 1437 writes in the loop of the bench above (46 of 1339 on the version with DevLib 2.0.1), not of the cycles of a plant. `PBand` of the district heating loops has the same small window, and the repair did not make it smaller: 24 of 1509 writes; 8 of 1362 on the version with DevLib 2.0.1, 19 of 1370 before it.
  In the first call of the tuner after a download there is no `Kp` of a call before to compare with, so a write just before it is not seen as a change (by reading).
- **A client that writes `Td` 0 in Auto takes the D part away in one call**: the output steps by what the D part is at that moment, by nothing while the measured value stands still. By reading, not run. A `Td` typed in the pop-up does not step.
- **The PID rule and long dead time**: above 0.34 `Tu` of apparent dead time it is a PI (above). The bound is calculated for one and two lags with a gain of 0.5 to 2; other plants were not looked at.
- A manual output written exactly at the relay's present level is not seen as the operator's own: the output goes to its value before the test.
- **Users and roles are not set up**: anybody who can sign in can start a test and apply. The name of the user is kept with Apply and Undo. On a plant give these buttons to
  the service role.
- A reload of the browser starts in dark again.
- Not tested: a real valve with dead band and stiction, integrating processes such as a level, a noisy flow loop, a power cut (the PLC was stopped and started), real I/O.
- The tuning function of CODESYS's own libraries was not looked at or compared.
- Not built: step test, correction for uneven half cycles, integrating processes, two parameter sets, loop report.
