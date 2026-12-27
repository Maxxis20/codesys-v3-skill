#!/usr/bin/env python3
"""results.py <output of opcua.py test>: the records of the tests -> results/<test>.json, the rest to the screen"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "../../scripts"))
import stamp  # noqa: E402

build = stamp.of(Path(__file__).parent)                       # date, library in use, checksum of the sources that were loaded
out = Path(__file__).parent / "results"
for line in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines():
    m = re.match(r"@(\w+) (\{.*)", line)
    if m:
        (out / f"{m.group(1)}.json").write_text(json.dumps({**build, **json.loads(m.group(2))}, indent=1) + "\n")
    else:
        print(line)
