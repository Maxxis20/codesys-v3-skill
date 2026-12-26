# Prompt to reproduce: pumpstn

The prompt a user with the CODESYS skill installed would give their agent to get this example, or one like it. Not replayed by a fresh
agent yet. Written for the skill as of 2026-12-25.

## Short

> Use the CODESYS skill. Build a wastewater pumping station with three pumps as one type, test it on a plant model, then connect three of them in a
> chain with telemetry. Pages in dark and light with a button to change, and tests that run days of the plant in seconds.

## Full

> Use the CODESYS skill, the library DevLib of the example devlib and a soft PLC, no hardware. All numbers come from a data file.
>
> - Pump type: modes, thermal trip with three trips to a lockout, dry run, start limit, shortest run and rest, cleaning of a blocked impeller
>   (stop, backwards, full speed; three times, then locked), capacity against its own baseline, hours, starts, m3 and kWh.
> - Station type: three pumps, two with converters and one fixed; duty and assist by level, in turn or by hours; level controller with a lowest speed
>   that keeps the main clean; flush, daily pump-down, storm, overflow record with volume, generator with a limit of pumps, staggered starts.
> - Every sensor may fail: transmitter bad, frozen or contradicted by a float (then the floats run the pumps), hanging float, broken wire, flow meter at 0,
>   a signal that is no number. No failure may lock healthy pumps, and each has an alarm.
> - Plant model with pump curves, a common main solved by bisection, weir, floats, supply, storm and switches for faults.
> - No timers of the PLC: every block gets its time step, so that tests run thousands of times faster. Copies of one station for tests side by side.
> - Three stations in a chain: telemetry on change and every 60 s, stale after 180 s, a station holds back while the next one is full.
> - Pages: network, station picture with moving water, one pump faceplate for all pumps, set values with limits, figures, trends, alarm list. First
>   show the station picture in three numbered styles.
> - Tests with numbers for each function, a day with a storm, five dry days without an alarm, a restart during an overflow, and the pages by mouse in
>   both styles. A second agent reads the finished blocks; repair what it finds and add a test for each.

The levels, times and limits of this example come from a longer written specification; they are in `stations.json`.

## Made by hand before, once

- The PLC: certificates for OPC UA and the web server, trust for the test client (`reference/project-and-plc.md`, `reference/operator-page.md`).
- The login page: a template exported from the editor; the skill imports it.
