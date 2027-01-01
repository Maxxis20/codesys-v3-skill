# pumpstn: wastewater pumping station with three pumps, and a chain of three stations

One pump type, one station type, three stations in a chain with telemetry, a plant model, and operator pages in a dark and a light style. The pump, the
level measurement and the level controller are built on the library of [devlib](../devlib/README.md), version 2.3.0 (`LibMotor`, `LibAnalog`, `LibPid`). `StartT` of `LibAnalog` stays 0 here and `Starting` is not wired: after a fault the filter begins at the middle one of the last three good readings (up to 2.2.0 it went on from the held level), the controller begins at once and, when the fault took it out of Auto, brings in the P action it missed with a time of 10 s; what that means for wrong readings stands at the top of [devlib](../devlib/README.md). From 1.0.13 to 2.3.0 nothing was changed in the program of this example, and every test passed again with 2.3.0; measured values differ within the scatter from run to run.
A project keeps the version it was made with: after an update of the library run `./build.sh new`. `./build.sh load` prints the version in use.

**Proven** on CODESYS V3.5 SP22 Patch 1 with Control Win V3 x64 (soft PLC, plant model, no I/O): 85 of 85 tests of one station, 5 of 5 of the chain, a restart during an overflow (`results.txt`, one record a test in
`results/`, each with date, version of the library and checksum of the sources), and the pages operated by mouse in both styles (`results-page.txt`).
**Bench only.** The low float locks the pumps in the program here. In a real station it is wired to the starters, and the float backup is a relay circuit.

Prompt to reproduce: [PROMPT.md](PROMPT.md)

![the network of three stations](img/network-dark.png)
![one station](img/dark-station2-pump02.png)

| File | What |
|---|---|
| `stations.json` | every number: levels, times, limits, the three stations and which one follows. Versions of this example for other systems use the same file |
| `themes.json` | the colours of the three styles; dark (3) and light (2) are in use |
| `gen.py` | these two files -> `src/05_data.st`, `src/06_colours.st`, `src/60_main.st` (the chain, the clock, the test rigs), `page.gen.py` |
| `src/10_basics.st` | types, delays, sliding window, guards for signals and set values, volume balance |
| `src/20_pump.st` | `FB_Pump`: one pump; its cleaning is the sequence chart `src/seq_clean.json` |
| `src/30_station.st` | `FB_Floats` (backup, never reads the transmitter), `FB_Station`; the supply is the chart `src/seq_supply.json` |
| `src/40_plant.st` | plant model, recorder of the tests, `FB_Rig`: a separate copy of one station with its own time |
| `src/45_link.st` | telemetry with a switch for the link; curves of 24 h and 30 days |
| `src/50_page.st` | texts and colours of the pages, alarm list |
| `page.py` | the pages: network, station (one picture for all), figures, trends, alarms, faceplates |
| `station_tests.py`, `tests.sh` | one station, eight lanes at the same time, about 3.5 minutes |
| `chain_tests.py`, `chain.sh` | the chain, about 60 s |
| `restart_tests.py`, `restart.sh` | restart of the soft PLC during an overflow |
| `day.py`, `ui.steps`, `pages.steps` | nine days of the plant for the curves; the page test; the pictures |

```bash
export CDS_PLC_USER=...  CDS_PLC_PASSWORD=...
./build.sh new && ./build.sh load        # project, then sources and pages into the soft PLC: about 4 min; later without the pages 45 s
./tests.sh <host>; ./chain.sh <host>; ./restart.sh <host>
uv run ../../scripts/webvisu.py <host> 1600x900 ui.steps --bench --login
python3 results.py table                 # results.txt from the records; stops when one of them was not judged since this build was loaded (no record carries the time of the load: a reader can check the build only)
```

## How it works

- **One clock.** Every block gets its time step `TS` and the plant time from outside, no block uses a timer of the PLC. `G.Warp` runs the chain 0 to 600
  times faster than real time; the tests run it as fast as the PLC can (about 20 000 times), in the same steps of 0.5 s.
  `TS` of a station belongs to its caller: the seconds since the last call. More than 1 s counts as 1 s, too little makes every delay longer by the same factor.
- **Duty and assist** by level; the converter pumps run 100 % for 60 s, then hold the level. The lowest speed (0.7 m/s in the main) is computed from
  the station's data. Beside the fixed pump a converter pump always runs at 100 %, slower it would deliver nothing.
- **The transmitter is doubted** for a bad signal, when it stands still although the balance says that the level moves, and when a float contradicts
  it. Then the floats run the station. It is believed again when the contradiction is gone and the reading
  moves. A living transmitter can still be wrong, so a second contradiction within a day stays until the operator resets.
- **The flow meter is checked against the pressure**: the loss in the main grows with the square of the true flow. So a meter stuck at 0 is found in
  seconds, also in a station below another one, and healthy pumps are not cleaned for it. What the pumps can give against
  that pressure is the upper limit, so a main that is partly shut does not blame the meter. Without a meter the volume goes on from the pressure.
- **Capacity** comes from the meter only, 15 to 60 s after a start with one pump at 100 %.
- **Telemetry**: on change and every 60 s. The overview turns the tile grey after 180 s and gives an alarm; the station itself does not notice. A station
  holds back while the next one is full, until its own 2.10 m or 5 min without data.
- **Kept over a restart**: clock, overflow record, totals, hours, starts, baselines, diagnosed faults, modes, set values, alarms with
  their time and acknowledgement, the last telemetry. An alarm that was there before gets 60 s after the start to be confirmed (storm and start limit 400 s).
- **Alarms**: 46 a station, from `gen.py`. One colour a priority in every style: 1 red, 2 orange, 3 yellow. The button in the header has the
  colour of the most important alarm and flashes while one is not acknowledged.

## One more station, one more pump

- **Station**: one entry in `stations.json` with its `downstream`, then `./build.sh load`. Program, telemetry, alarms and the pages' header follow from the
  file. The tiles of the network page and the columns of figures and trends are laid out for three; a fourth needs smaller ones in `page.py`.
  A fourth station was not built.
- **Pump**: the number three is fixed in the types (`ARRAY[1..3]`), in the model and in the station picture. Not a matter of data.

## Tests

| Tests | What | Result |
|---|---|---|
| P1 to P3, S1 to S11 | one station: start and stop levels, duty and assist, cleaning, sensor faults, storm, overflow, generator | pass |
| N1 to N3 | the chain: link cut, station below full, storm and one day's balance | pass |
| F1 to F15 | faults known from an earlier build of such a station. F14 is part of S9 | pass |
| E1 | tariff: starts at 1.40 m in dear hours for at most 2 h, not in a storm | pass |
| X1, R1 to R15 | faults that other readers found in this build, in three rounds. R12 was changed together with the low float (2026-12-31): it no longer waits for the low float to be up before the transmitter comes right. The float was up in both of its rows all the same, so only R16 tests the case with the float down | pass |
| R16 | a doubted transmitter comes right in the moment when the low float is down, four ways: not believed, the float not called bad; a jump of 3 s neither; a broken wire of the float is still found. On the version before 11 of its 18 rows fail (`results-before.txt`) | pass |
| K1 to K14, K15 | faults that readers found in the same station on another controller, tried here; K1 is part of the restart test, K7b of the chain | pass |
| B1 to B10 | faults of the fifth reading, see below | pass |
| B11 to B23, B25 to B28 | what a client can write, see below | pass |
| B24 | the run feedback of a pump that turns is missing for 0.5 and 2 s, while the speed still settles: no start counted, no alarm, the speed at most 0.35 % beside the same hour without it | pass |
| `ui.steps` | mode, manual speed, set value good and refused, faults, acknowledge, link, change of style; in both styles | pass |

Some values: Station 1 starts at 1.202 m and stops at 0.597 m. Day with storm: the station's own totals agree with the model within 0.2 %. Five dry
days without an alarm. Energy 0.096, 0.066 and 0.061 to 0.062 (it differs from run to run) kWh/m3 for the three stations.

**The tariff saves only 0.3 to 0.7 %** (four days, seven different levels at the start, Station 1): between 1.20 and 1.40 m lie 1.5 m3, that is little to shift. In a single day it is -0.9 to +0.2 %, for what is left in the well at its end is
worth more. **E1 compared single days until 2026-12-31 and missed once (73.05 against 72.96 EUR); the test was changed after that and compares four days now.** On the block before, two of seven single days cost more as well. The failed record and the seven starts are in `results-before.txt`.

## What the readers found

Other agents read the blocks three times, and the faults found in another build were tried here; every fault below had passed all tests of its time.

1. First read, 19 faults, the worst: one dropped scan of the thermal inputs stopped all pumps for 15 min. All repaired.
2. Second read, 12 faults, the worst: one thermal trip was counted again at every loss of the supply. All repaired.
3. **Third read, only the 12 repairs of the second: eight right, four incomplete, none had made anything worse.**
   - The flow meter was still blamed for a partly shut main while the transmitter was dead. Now, with the level unknown, it is judged only within a minute of
     the high float and with one pump.
   - Alarms were kept over a restart but cleared in the first pass and called again as new; the same with a dead link.
   - A transmitter with an offset was believed again every day without an operator, against this text.
   - Two older faults in the same blocks: "frozen" during a steady overflow when a pump tripped (3 of 8 trips in the first run of its test), and a thermal
     contact that closes for one pass counted as a new trip.
   - Tests that proved too little: the restart test closed the thermal switch by itself, because the model forgot its faults. They are retained now.

   The new checks for the meter, the offset, the overflow and the contact failed on the program before their repair. The checks added to the restart
   test ran only on the repaired one. The repairs of the third read were not read again.

4. **Faults of another build (2026-12-26).** The same station was built for another make of controller, and its readers found 14 faults there. Each got a test here,
   run first on the blocks as they were. Nine were not present: K1 to K6, K9, K11, K13. Five were, in whole or in part, and are repaired:
   - K12: on the generator, which carries one pump, a run feedback that hangs held the only place. No pump ran: 212 m3 over the weir in 3 h. Now a feedback without
     current holds no place; a welded contactor, with current, still does.
   - K7: one value that is no number, written over OPC UA into the clock of the plant, **stopped the whole program** (access violation: the hour is an index). The clock now
     goes on from its last good value.
   - K14: high float hanging, transmitter dead: a wave of 1 to 3 s at the low float started the next pump at once, at the bottom of the well. Now the well gets
     its 180 s. An opening shorter than 1 s counts too (fifth point).
   - K8: three pumps running and a dip of 3 s that the voltage signal does not show: all three drives in fault until somebody resets. Two or more pumps that lose their
     feedback together now count as a loss of voltage. **One pump alone** cannot be told from a fault of its drive: it goes into fault and the next one starts.
   - K10: a low float that never goes down and a dead transmitter: all three pumps ran dry in turn, locked, and the well overflowed. Now the first dry stop ends the
     emptying, and the others are kept for the next filling.
   K15 came up on the way: a transmitter that comes back at the reading at which it died, after pumps had run meanwhile, was reported as frozen until somebody reset it. Repaired.

5. **An independent read of the repairs of point 4.** What it found, and what holds now:
   - Three thermal switches that open together counted as a loss of voltage: hot motors started again after a minute, without a trip. A lost feedback counts for
     the supply only while the thermal switch is closed.
   - One pump whose start pulls the voltage of all down stopped the station again and again. After the second time that pump is kept out of Auto, with an alarm,
     until the operator resets; never more than one, and not when no other is left.
   - A main that is shut for 25 min made the pumps stop for "dry run" and lock. The pressure tells the two apart: alarm "Rising main shut", no lock.
   - A dip that the voltage signal does not show has its own alarm. Feedbacks that drop one second apart, or one that hangs, no longer put the healthy drives in fault.
   - On the generator a converter pump that stands still while its feedback stays on gives its place to another one.
   - Waves of 0.5 s at the low float, transmitter dead: no pump starts at the bottom of the well.
   - **What a client can write into the memory of a station**: seconds, sums, places in lists. Each is checked in every call and goes back into what it can be; a set value is read
     once per call.

6. **What a client can write, a second time.** Three tests, all three failed on the blocks of point 5:
   - B12: inputs of the library blocks that the station does not use. `Sim` of the level measurement or a pump in local mode, written once, stayed for good: no pump ran, the
     well overflowed, and no reset helped. The station now sets these inputs in every call.
   - B13: the kept good set of the set values. When that was spoiled too, a refused value was replaced by no number, for good. Now the values of the project come back.
   - B11: no number, 1E9 and -1E9 written into the inputs and outputs all the time, while the station works through two days. The inflow of a day came out as half. Station and pump
     now read each of their inputs once, calculate in copies and write their outputs at the end; a clock that jumps by more than an hour counts only when it is still there in the next
     call. The test does not hit every place inside a call: that part rests on reading the program.

7. **An independent read of point 6 and of the whole station** found four faults that had to be repaired before publishing, and nine smaller ones. Tests B16 to B19 failed on the
   blocks before:
   - B16: the outputs of the two step charts were set only when a step began. One write of `fbSupply.Ok` stopped every pump until the next loss of the mains, `fbClean.Busy` took a pump
     out of Auto and Manual, and no reset helped. The charts now set all their outputs in every call.
   - B17: the time that an alarm has waited. No number in it hid the alarm for as long as its cause stood.
   - B18: the volume behind the check of the flow meter ran up to 1E9 litres, after 470 days at Station 3, and started at 0 there: the inflow was 0 for a while and the meter could be
     blamed. It now counts from the oldest sample of the last two minutes; a record that a client spoiled starts
     again, and the station keeps its last inflow until it is full. And `Emptied`, written into a pump, made the transmitter "frozen".
   - B19: a wrong nominal flow in one call threw the learnt capacity of a pump away. A new value now counts when it is there in two calls one after the other.
   - B20 writes into the indexes of the test bench while it runs. It was not run on the program before, which it could have stopped.

8. **An independent read of the repairs of point 7**: all hold. Four smaller faults, tests B21 to B23 failed on the blocks before:
   - B21: `fbClean.Busy` was read before the chart had set it. One write stopped a pump that ran in Manual, and it stayed stopped until somebody started it again.
   - B22: the volume behind the check of the flow meter had a bound that was narrower than its inputs. With more than about 1.4 m3/s over the weir its record started again and again,
     and the station kept the last inflow for the whole flood, without an alarm. The bound now follows from the largest flow that the block takes.
   - B23: OPC UA serves the flags of the steps too. `Backwards._x` or `FlushIt._x` written TRUE made a second step active in the cleaning chart of a pump: the pumps did not
     come to rest; `MainsRun._x` written FALSE left the supply chart without any active step. The station counts the active steps before each call, and when it is not one, it puts the chart back to its start: after a write to the supply chart
     the pumps wait 60 s, as after a dip.
   - A button was read and cleared in any case: a press between the two was lost. It is now cleared only when it was seen.

9. **The whole cleaning has a time limit of its own, outside of its chart** (test B25). Dry run and a dead drive are not watched while a pump cleans. Every step ends by its time, but a client that wrote 0 into
   the timer of the step (`fbClean.ET`) again and again held the pump in `Backwards` or `FlushIt` for as long as it went on (400 s in the test, which ended there). Now the cleaning ends after 130 s at most: the sum of its steps and 10 s.

10. **That limit acted through the chart, and it does not any more** (tests B25, B26, on DevLib 1.0.11; `results-before.txt` has them on the block before). A client that writes the flags of the steps before every call sets the chart back into the step before its transition counts: the pump turned backwards for 900 s of 900,
    or flushed, dry too, without dry run protection. Now the pump follows the chart for 130 s, whatever the chart says after that. The limit runs on what the chart says, not on what the pump does: else it would end one call later and the cleaning would start again.
    And when the limit ended a cleaning in `Backwards`, the pump went forwards in the next call without a stop (B25, once in the run). Now it stops, and starts after 5 s and its rest at the earliest.
11. **The number of capacity measurements could be written** (test B27). `nCap` = 10 while the baseline was being learnt made one from what lay in the record: after "New baseline" of a repaired pump the values from before the repair, 28.2 l/s instead of 35.0, and when it wore again no warning came (99.9 % shown).
    The block now counts the measurements that are there in each call, and "New baseline" empties the record.

## Pages

- Header: network, three stations, figures, trends, alarms, and **light / dark**. The button opens the same page in the other style, only in this browser.
- **The choice does not survive a reload** (tested): the browser signs in again and starts with the network page in dark.
- Three styles were drawn for the choice ([img/styles.png](img/styles.png)): 1 grey with colour only for what is not normal, 2 light, 3 dark.
- The curves are lines whose points the PLC computes, not the trend element of CODESYS: that one is a template, one a project, and its recorder stores zeros
  for blocks with retained variables. They have no zoom and no cursor. They start again after a restart of the PLC.
- The page "Model" and the link switches write faults into the plant model. They do not belong into a real station.
- "Demo mode" at the top right is drawn by a PLC without a licence for the web visualisation. The header leaves that corner free.

## Choices made

1. Capacity and inflow: the meter and a volume balance over 120 s instead of a regression and the volume method. F1 shows why.
2. Dry run: the limit of the current falls with the speed, and with several pumps running. The low float stops the pumps but does not count as a dry run,
   else three normal low levels would lock a pump.
3. The shortest run of 120 s ends early 0.1 m below the stop level: the motor stays covered.
4. One more input: voltage at the pumps, for F7.
5. Telemetry is a block inside one controller with a switch, not a network. `FB_Link` is the place for one.
6. The alarm list is a block, not the alarm configuration of CODESYS: 20 lines, no history. The curves of capacity hold one value a day.

## Known limits

- **A running feedback that is missing for a moment** is no start any more (up to `LibMotor` 1.0.7 it counted one more in the display; test FLK of [devlib](../devlib/README.md)), and the level control goes on (B24). Longer than 4 s is a fault of the drive.
- **One wrong level is not seen**, not by the display, not by the controller and not by the alarms (from DevLib 1.0.13 on: `LibAnalog` passes on the middle one of the last three). The price is one call. Two wrong ones in a row are not covered, nor is a level that stays wrong:
  see "What it does not cover" in [devlib](../devlib/README.md). The same loop in the PLC with one level 30 % of the span wrong just before the controller takes over: tests FONE and FSIDE there. After a restart no pump runs in the first 60 s.
- **With the tariff in use the page shows set values that do not work at that moment. Known fault, not repaired; in this example since its first version, found on 2026-12-31 by reading, not in a test.** In a dear hour (for 2 h at most, not in a storm) the station starts the first pump at 1.40 m, or 0.05 m below the assist level if that is lower,
  and holds the level 0.1 m to 0.2 m below that, 1.20 m at most; in a cheap hour it holds 0.05 m above the stop level. "Level controller" and, in a dear hour, "Start duty" can still be typed, the marks "Control" and "Duty" beside the well move with what was typed, and nothing says that the station works with other levels (a typed start duty above 1.40 m does count).
  The typed value is kept and works as soon as the hour is over. If it has to work at once: set "Electricity tariff" to "Ignore". While the next station asks this one to hold back, "Start duty" is replaced in the same way.
- **"Manual speed" does nothing for a pump of fixed speed (Pump03 of each station), and nothing while another pump of the station runs: then a pump in Manual runs at 100 %.** The second is meant so, for a slow pump beside another one would turn without any flow. The window takes the number all the same and does not say that it is not used; "Speed" in the same window shows the real one.
  Known fault of the page, not repaired; since the first version of this example, found on 2026-12-31 by reading, not in a test. The number typed is kept and counts as soon as the pump runs alone.
- **A doubted transmitter against a low float that is down**: only a reading that has risen by 0.1 m and stands there for 5 s proves the float bad, in the signal and behind its filter; with the float down no pump runs, so a true level can only rise.
  Before, a reading that came right slid down through the band above the float and was taken for that proof (R16; a jump of 3 s still was in the first repair, `results-before.txt`). What stays: a wrong transmitter that itself rises by 0.1 m and stays there for 5 s is believed.
- **A transmitter that reads too little** is found only when a float or the weir contradicts it: at 1.0 m too little the pumps start at a true 2.2 m, and
  nothing reports it until the high float lifts at 2.3 m.
- A broken wire of the low float locks the pumps at once, but is reported as such only when the reading has risen by 0.1 m and stood there for 5 s (91.5 s at 10 l/s, before 86.5 s: R16, `results-before.txt`; longer at night).
  A reading that falls proves nothing any more: behind a broken wire that can only be a level that falls over the weir, and then the wire is reported only when the level rises again (by reading). The pumps are locked in both cases, before and now; only the report is later.
- An impeller half blocked (`Rag` = 0.4) at an inflow near its capacity: the pump may run for hours at its lowest speed and never start again, so
  no capacity is measured in that time. The start of the next flush measures it.
- Without a licence the soft PLC stops after 2 hours.

## What a client can still do

OPC UA shows whole blocks here, for the tests. In a plant give clients write access to set values, modes and buttons only. With write access to everything (each row that says a value comes back is tested: B14 to B21, B25 to B28):

| Written | Worst case |
|---|---|
| set values `P_Set`, inside their limits and in order | works with them; they are the operator's |
| `OpMode`, `ManSpd`, `ByHours`, `TariffOn` and the buttons | as if the operator had done it. A pump in Manual still stops at the low float and at a fault |
| any number that is possible, into a measured value, a total, run hours, a baseline, a record of an overflow | not recognised. A measured value is right again in the next call, a total stays wrong; a baseline until "New baseline" |
| 1E11 into the memory of the level controller or the filter of the level | the controller goes on as before (also for a possible number in one of the four copies of the integral that the library keeps), the filter from the measurement (with DevLib 1.0.4 the speed stayed at a limit) |
| outputs of the step charts (`fbSupply.Ok`, `OnGen`, `fbClean.Busy`, `Run`, `Rev`) | right again in the next call, and nothing of it stays: a pump in Manual runs on (B21) |
| the step timer of the cleaning, `fbClean.ET`, again and again | the step is held, dry run is not watched, for 130 s at most; then the cleaning ends (B25). Who writes `fbLong.ET` as well holds it for longer |
| flags of a step (`fbSupply.MainsRun._x`), one write | no step or two are active: the chart starts again, a minute without pumps, or a cleaning that ends (B23) |
| `xBusy1` or `xBusy2` FALSE, one of the two, also before every call | nothing: the stop between backwards and forwards stays (B28; on the block before it was skipped). Both between the same two calls, just before the time limit ends a cleaning that is held in `Backwards`: the stop is skipped (by reading) |
| flags of two steps between the same two calls, the active one FALSE and another one TRUE | not recognised, one step is active as it should be: the chart goes on from there. `fbClean.Backwards`: the pump turns backwards for the time of a cleaning, also one without a converter, and is flushed. Written again and again: for 130 s, then the pump leaves the cleaning and dry run is watched again, whatever the chart says (B26); `fbSupply.GenRun` or `MainsRun`: the pumps start before the supply has been stable for its time |
| the number of capacity measurements, `nCap` | nothing, it is counted in each call (B27) |
| `Fresh` of the float backup | the rest and the start limit do not count, or count, until that run of the floats ends |
| `LtCode`, `MeterBad`, `HfBad`, `LfBad`, `nOut` | a fault that is not there, with its alarm, until the operator resets or the station finds the opposite; or a known fault is forgotten and has to be found again |
| a time inside its range, into a delay that runs | the delay ends at once, once |
| no number, or an impossible one, into a total | the total starts again at 0 |
| `aAlm`, `aUn` | a standing alarm that is cleared is back in the next call as a new one, one without a cause goes in the next call; or an alarm is taken as acknowledged |
| `ThermLock`, `DryLock`, `Blocked` to FALSE | a locked pump may start again, as after a reset. The thermal lock comes back at once while three trips lie within 24 h |
| `Cmd` of a station | wrong until the next call, 0.1 s; a program that copies `Cmd` to outputs right after the call never sees it, except for a write in between |
| other outputs of a pump while the station works | the station reads them several times in a call: one call may be wrong, the next is right. `Emptied` alone does not make the transmitter frozen: it counts only together with the wait of 10 min that begins in the same call |
| data of the build (`Data`, `C`) | not possible: these lists carry no symbol, a client does not see them |

## Not tested

Real I/O and a real controller; a power cut (Control Win writes retained values when its service stops in order); an online change; two browsers at once; a
fourth station; months of running, except by the tests of single functions.
