#!/usr/bin/env python3
"""results.py <output of opcua.py test>: the records of the tests -> results/<test>.json, each with date, library and checksum of the sources; the rest to the screen
results.py table                    : all records -> results.txt; stops when one of them was not judged since this build was loaded"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "../../scripts"))
import stamp  # noqa: E402

here = Path(__file__).parent
out = here / "results"
if sys.argv[1] == "table":
    rec = {p.stem: json.loads(p.read_text()) for p in out.glob("*.json")}
    rec, left = stamp.judged(here, rec)
    if left:
        raise SystemExit(f"{len(rec)} judged, {len(left)} NOT JUDGED since this build was loaded (their records are of an earlier run): {', '.join(left)}. No results.txt written")
    builds = {(r["library"], r["lib_sources_sha256"], r["sources"]) for r in rec.values()}
    (lib, ls, src), days = builds.pop(), sorted({r["date"][:10] for r in rec.values()})
    text = [f"{' to '.join(dict.fromkeys((days[0], days[-1])))}, one build, {lib}, library sources {ls}, sources {src}, soft PLC Control Win V3 x64. Made from the records in results/ (each has the values).",
            "", f"{sum(r['pass'] for r in rec.values())} of {len(rec)} passed"]
    text += [f"  {k:5s} {'pass' if rec[k]['pass'] else 'FAIL'}  {len(rec[k]['checks']):2d} checks  {rec[k]['what']}" for k in sorted(rec, key=lambda k: (k[0], int((re.search(r"\d+", k) or ["99"])[0]), k))]
    (here / "results.txt").write_text("\n".join(text) + "\n")
    print(text[2])
    raise SystemExit
build = stamp.of(here)
for line in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines():
    m = re.match(r"@(\w+) (\{.*)", line)
    if m:
        (out / f"{m.group(1)}.json").write_text(json.dumps({**build, **json.loads(m.group(2))}, indent=1) + "\n")
    else:
        print(line)
