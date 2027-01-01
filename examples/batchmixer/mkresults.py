"""mkresults.py: results.txt from the records in results/. Only a record of the build that is loaded, made since it was loaded, counts; the others are NOT JUDGED. The numbers of the README are looked up in the records"""
import glob, json, pathlib, re, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "../../scripts"))
import stamp  # noqa: E402
rows = [json.load(open(f)) for f in glob.glob("results/*.json") if not f.endswith(".before.json")]
rows.sort(key=lambda d: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", d["test"])])
ok, left = stamp.judged(pathlib.Path(__file__).parent, {d["test"]: d for d in rows})
good, builds = sum(d["pass"] for d in ok.values()), sorted({f"{d.get('library')}, sources {d.get('sources')}" for d in ok.values()})
note = f", {len(left)} NOT JUDGED since this build was loaded: {', '.join(left)}" if left else ""
with open("results.txt", "w") as f:
    f.write(f"Soft PLC Control Win V3 x64. Made from the records in results/ (each has the values, the date and the build).\nBuild: {'; '.join(builds)}\n\n{good} of {len(rows)}{note}\n")
    for d in rows:
        f.write(f"  {d['test']:5}{'NOT JUDGED' if d['test'] in left else 'pass' if d['pass'] else 'FAIL'}  {len(d['checks'])} checks  {d['what']}\n")
bad = []
# a number in the README that comes from a record carries its place behind it as a comment: 75.9<!-- T13:hottest:.1f -->
for m in re.finditer(r"(-?[\d.]+)<!-- (\w+):([^:]*):(\.\df)(?::(\d+))? -->", open("README.md").read()):
    got = [c["got"] for d in rows if d["test"] == m[2] for c in d["checks"] if m[3] in c["check"]]
    v = got[0] if got else None
    v = v[int(m[5])] if isinstance(v, list) and m[5] else v
    if not isinstance(v, (int, float)) or format(abs(v), m[4]) != m[1].lstrip("-"):
        bad.append(f"README {m[1]}: the record {m[2]}, '{m[3]}' has {got}")
print(f"{good} of {len(rows)}{note}", *bad, sep="\n")
raise SystemExit(bool(bad) or good < len(rows))
