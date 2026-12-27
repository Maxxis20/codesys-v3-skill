# Prompt to reproduce: batchmixer

The prompt a user with the CODESYS skill installed would give their agent to get this example, or one like it. Not replayed by a fresh
agent yet. Written for the skill as of 2026-12-26.

## Short

> Use the CODESYS skill. Build a batch mixer that runs recipes: three materials by weight, agitator, heating and cooling, transfer, cleaning in place, a
> batch report. Test it on a plant model. Pages in dark and light with a button to change.

## Full

> Use the CODESYS skill, the library DevLib of the example devlib and a soft PLC, no hardware. Materials, recipes and cleaning steps come from data files.
>
> - One state model for every phase and for the batch: IDLE, RUNNING, HOLDING, HELD, RESTARTING, COMPLETE, STOPPING, STOPPED, ABORTING, ABORTED. Refused
>   commands are logged with the reason. A fault holds the phase, it never completes it.
> - One dosing type for all materials: tare, coarse and fine, learned in-flight, tolerance, up to three pulses, time-out, no flow, weighing fault.
> - The weight over a hold is never guessed: if the scale says anything else than what was still falling, the operator decides whether the material is in
>   the vessel or the scale is wrong. The answer and both weights go into the batch record. No time and no restart answers for the operator.
> - Temperature with ramp, holdback and soak; heating and cooling never together, by an interlock below the controller; trip at 95 degC that
>   stays until it is acknowledged.
> - Transfer to one of two tanks, never with cleaning liquid in the vessel. Cleaning with water, caustic and acid by time, temperature and conductivity.
> - Recipes with limits for every value, scaled by the batch size, start checks as a list, a report per batch, the last ten kept.
> - The step charts as SFC, from text files. No timers of the PLC: every block gets its time step.
> - Four copies of unit and plant for tests side by side. After the first dosing phase works, test it to the end before the rest is built.
> - Write "no number" and huge numbers into every parameter and every remembered value; no output may leave its limits and the PLC must not stop.
> - A restart of the PLC in the middle of each phase. A whole batch by mouse, with a hold and a decision.
> - Agents that only read go over the dosing block, over the rest and over the repairs; repair what they find and add a test for each.

The masses, rates, times and limits come from a longer written task; they are in `materials.json`, `recipes.json` and `cip.json`.

## Made by hand before, once

- The PLC: certificates for OPC UA and the web server, trust for the test client (`reference/project-and-plc.md`, `reference/operator-page.md`).
- The login page: a template exported from the editor; the skill imports it.
