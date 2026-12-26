# What this example added to the skill

Merged into the skill (2026-12-25):

| Where | What |
|---|---|
| `scripts/win/cdslib.py` | `load()` cleans before it builds: many incremental builds split the retain memory until nothing fitted |
| `scripts/win/visu.py` | `move` (water, bars, marks, flow), `curve` (a line whose points the PLC computes), buttons with a variable text |
| `scripts/webvisu.py` | step `reload` |
| `reference/project-and-plc.md` | retain memory and whole instances, reserved names, tests in plant time |
| `reference/operator-page.md` | movement, curves, dark and light, what a reload does, time to make pages |

Gaps: the choice of a style does not survive a reload; the alarm configuration of CODESYS cannot be filled by script yet.
How the choice of a style could be kept, **untested**: per signed-in user in a retained variable, or as a parameter in the address of the page.

Mistakes worth knowing: ST ignores case. A method with an input `TS` and a block variable `tS` compiled without a warning and never stored a sample.
A test run after a failed load judges the old program. It happened twice here; now `build.sh load` leaves a mark and the tests refuse to run without it.
A test bench whose clock starts at 0 after a restart, while the block under test remembers days, fails once in a while: retain both or neither.
The filter of `tests.sh` is a part of a name: `R1` also runs R10 to R15. Two filters that overlap share a rig and spoil each other.
