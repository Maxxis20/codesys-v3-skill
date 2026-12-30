# Prompt to reproduce: devlib

The prompt a user with the CODESYS skill installed would give their agent to get this example, or one like it. Not replayed by a fresh
agent yet. Written for the skill as of 2026-12-25.

## Short

> Use the CODESYS skill. Make a CODESYS library with four device blocks, motor, valve, measurement and PID controller, each with a symbol and a
> faceplate inside the library. Show them on a small tank plant with a page, and test every block on the soft PLC, also over a restart.

## Full

> Use the CODESYS skill. Library `DevLib` 1.0 and a demo project for Control Win V3 x64, no hardware, cycle 100 ms.
>
> - `LibMotor`: Off / Manual / Auto / Local, four safety interlocks that latch a trip, four process interlocks that do not, four start permissives,
>   first cause, feedback supervision (after start, after stop, lost), overload, start limit in a sliding window, run hours and starts with a
>   service interval, simulation.
> - `LibValve`: single solenoid, two limit switches, fail position, travel supervision, four interlocks, Manual / Auto, simulation.
> - `LibAnalog`: 4 to 20 mA, bad signal outside 3.6 to 21 mA with hold or substitute, filter, HH / H / L / LL with hysteresis and delays,
>   suppression, simulation. The middle one of the last three readings goes into the filter. After a restart and after a bad signal it can wait
>   some seconds, show that on an output, and start the filter from the mean of the last second; `LibPid` holds its output meanwhile.
> - `LibPid`: Manual / Auto / Cascade, tracking, bumpless changes, set value ramp, anti-windup, safe output on a bad measurement, deviation alarm.
> - Every interlock and `...Ok` input: 1 = healthy. Buttons act on the rising edge. A parameter that makes no sense is limited and shown.
> - Latches, counters, start history, operator mode and parameters survive a restart of the PLC, everything else starts fresh.
> - Demo: tank 0.5 m2 and 2 m, feed pump P01, spare P02, outlet valve XV01, level LT01, controller LIC01 on FCV01, high level switch LSHH01. The
>   devices come from a data file: a new device is a new entry.
> - The overview in two styles, grey with colour only for what is not normal, and traditional green and red. A click on a symbol opens the faceplate
>   of its type with tabs. An alarm that nobody acknowledged flashes.
> - Tests with numbers for each function, a restart test, and a test that operates the pages with the mouse.

The exact pin names, defaults and test limits of this example come from a longer written specification; its result is in the head of each file in `lib/`.

## Made by hand before, once

- The PLC: certificates for OPC UA and the web server, trust for the test client (`reference/project-and-plc.md`, `reference/operator-page.md`).
- The login page and the trend element: templates exported from the editor; the skill imports them.
