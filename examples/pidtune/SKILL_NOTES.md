# What this example added to the skill

Merged into the skill (2026-12-25):

| Where | What |
|---|---|
| `scripts/win/visu.py` | pages as native dialogs: `Page(..., dialog=True)`, `p.opens(...)`, `p.closes(...)` |
| `scripts/webvisu.py` | `until VAR=text` |
| `reference/operator-page.md` | dialogs, curves with several browsers |

**Bind the tuner to any loop**: README, "Bind it to your loop". **The pop-up** gets the number of the loop and works on `G.H[nLoop]`.

Mistakes worth knowing:

- A dialog works on a **copy** of its parameters. With a structure as VAR_IN_OUT the page looked right and no click reached the PLC. Only the test by mouse showed it.
- One line element whose array depends on a parameter is drawn wrong when two browsers show different arrays. One picture in a series showed it; a single browser never did.
- `VisuUsageType` 1 is a dialog, 2 a keypad: with 2 the build says "Identifier 'flags' not defined".
- `create_open_dialog` needs a list for the results, `[]`; None gives "Object reference not set".
- Tests that asked the PLC every 0.02 s how far it is took 2:13 min. A stop condition inside the test copy ("stand still at cycle n") brought the same tests to 27 s.
- All connections closed at once twice: the VPNs of the Mac, not the PLC. The tools say "not judged"; repeat.
- An `ACTION` of a function block has its own `VAR_TEMP`: the proposal calculated there stayed 0 in the body. Now a function with `VAR_IN_OUT`.
- `r` is a reserved word in ST (as `R` and `S`): "Unexpected token 'r'".
- The number of a step was set in its `entry` only. One write from a client, and the block around the chart worked with a step that was not active. Set outputs in `main` too.
- A chart that waits for a block, and a block that has forgotten the test, wait for ever: each of the two must notice that the other is not there.
