# Prompt to reproduce: pidtune

The prompt a user with the CODESYS skill installed would give their agent to get this example, or one like it. Not replayed by a fresh agent yet. Written for the skill
as of 2026-12-25.

## Short

> Use the CODESYS skill. Build a PID auto-tuner as a block of its own that I can put beside any control loop. It measures the loop with a relay test and proposes Kp, Ti and Td;
> nothing changes until I press Apply, and Undo puts the old values back. One pop-up for all loops, dark and light.

## Full

> Use the CODESYS skill, the library DevLib of the example devlib and a soft PLC, no hardware. All loops come from a data file.
>
> - Tuner: check, settle, relay with hysteresis, result, as a chart. Hysteresis three times the noise. A result needs three cycles alike and a swing of at least twice the
>   hysteresis. Three rules: calm PI, fast PI, PID; no D part where the dead time is
>   long against the period, proven with closed loops in the PLC.
> - Every way a test can end gives the output back as it was before the test, without a jump, and says why. Bad PV, interlock and a manual output are stronger than the tuner.
> - Bindings: for the library's PID through its tracking pins, and for a PI with a proportional band. Loops of one plant share a lock.
> - Tuning, old values, result and log survive a restart. A value that is no number never gets into a controller, whoever writes it.
> - Plant models with dead time, noise, gain change; tests in model time on copies side by side; numbers for each test.
> - Pop-up: on the left values and tuner, on the right the trend of the test. A marker on the plant page while a loop is tuned.
> - Test the pages by mouse in both styles with two browsers at the same time, and look at every picture. A second agent reads the finished blocks and then the repairs; add
>   a test for each finding.

## Made by hand before, once

The certificates and the login page, as in the example pumpstn.
