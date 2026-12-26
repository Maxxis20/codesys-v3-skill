#!/usr/bin/env python3
"""results.py <output of opcua.py test>: the records of the tests -> results/<test>.json, the rest to the screen"""
import datetime
import hashlib
import json
import re
import sys
from pathlib import Path

here = Path(__file__).parent
out = here / "results"
build = {"library": "DevLib " + re.search(r"\d+\.\d+\.\d+\.\d+", (here / "faceplates.py").read_text()).group(),
         "lib_sources_sha256": hashlib.sha256(b"".join(f.read_bytes() for f in sorted((here / "lib").glob("*.st")))).hexdigest()[:16],
         "date": datetime.date.today().isoformat()}
for line in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines():
    m = re.match(r"@(\w+) (\{.*)", line)
    if not m:
        print(line)
        continue
    r = json.loads(m.group(2))
    s = r["samples"]
    r["samples"] = s[::max(1, len(s) // 60)]                 # enough for a curve
    (out / f"{m.group(1)}.json").write_text(json.dumps({**build, **r}, indent=1) + "\n")
