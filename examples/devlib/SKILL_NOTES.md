# What this example added to the skill

Merged into the skill (2026-12-25):

| Where | What |
|---|---|
| `scripts/win/cdslib.py` | `make_library`: sources and pages -> checked, compiled, installed library; `messages`: the messages of any check or build |
| `scripts/win/visu.py` | pages with parameters and pages inside a library, `frame`, `switch`, `goto`, colour expressions, a trend with several variables |
| `scripts/opcua.py` | `test <file> <part of a name>`: only some tests, so that several runs can share the PLC |
| `reference/project-and-plc.md` | library by script, retained variables |
| `reference/operator-page.md` | shared faceplates, choice per browser |

Gaps: the alarm configuration of CODESYS cannot be filled by script yet; one trend a project; no way found to ask for the number of the browser.
