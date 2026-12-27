# What this example added to the skill

Merged into the skill (2026-12-26):

| Lesson | Place |
|---|---|
| Names that ST does not take, case ignored: `S`, `R`, `ST`, `Add`; so also `sT` for a text | `reference/project-and-plc.md`, reserved names |
| An output of a block cannot be written from outside, neither by a page nor by another block. A device that a page operates must be `VAR_INPUT` of its owner | `reference/operator-page.md` |
| A page object must not be called `Log`, nor like a function block that the program uses | `reference/operator-page.md` |
| A block for the pages that gets pointers from another block runs in cycle 1 before that one has set them: a null pointer stops the PLC. Ask for the first pass of the owner | `reference/project-and-plc.md` |
| A curve whose points are thinned out when it is full: judge the time of the next point again after the thinning. The page looked plausible and showed a wrong past | `reference/operator-page.md`: look at every picture, then check the numbers |

Mistakes worth knowing: the interlock lamps were inverted at first, and only a picture showed it. A start check that could never be true
stopped every batch, while 30 tests of the single phase passed. Changing a source while tests run in stages makes the later stages refuse to start,
because the tests compare the sources with what was loaded.
On a Mac, a backup with Time Machine can cut all connections to the PLC at once. A run that lost its connection proves nothing.
