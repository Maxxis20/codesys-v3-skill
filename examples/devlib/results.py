#!/usr/bin/env python3
"""results.py <output of opcua.py test>: the records of the tests -> results/<test>.json, the rest to the screen"""
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "../../scripts"))
import stamp  # noqa: E402

here = Path(__file__).parent
out = here / "results"
build = stamp.of(here)                                            # with the checksum of the sources that the library in use was made from
now = hashlib.sha256(b"".join(f.read_bytes() for f in sorted((here / "lib").glob("*.st")))).hexdigest()[:16]
if now != build["lib_sources_sha256"]:
    raise SystemExit(f"results.py: the project uses {build['library']} made from {build['lib_sources_sha256']}, lib/ is {now}: ./build.sh lib, new, load first")
known = {}
for line in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines():
    m = re.match(r"@(\w+) (\{.*)", line)
    if not m:
        t = re.match(r"test_(\w+) .*PASS$", line)
        if t and t.group(1) in known:                        # it failed as it must: a fault that is written down, no pass
            line = line[:-4] + "KNOWN FAULT  " + known[t.group(1)]
        elif known and re.match(r"\d+ of \d+ passed$", line):
            line += f", {len(known)} of them a known fault"
        print(line)
        continue
    r = json.loads(m.group(2))
    if "known_fault" in r:
        known[m.group(1)] = r["known_fault"]
    s = r["samples"]
    r["samples"] = s[::max(1, len(s) // 60)]                 # enough for a curve
    (out / f"{m.group(1)}.json").write_text(json.dumps({**build, **r}, indent=1) + "\n")
