"""mkresults.py: results.txt from the records in results/; every record must be of one build, and the numbers of the README are looked up in them"""
import glob, json, re
rows = [json.load(open(f)) for f in glob.glob("results/*.json") if not f.endswith(".before.json")]
rows.sort(key=lambda d: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", d["test"])])
good, builds = sum(d["pass"] for d in rows), sorted({f"{d.get('library')}, sources {d.get('sources')}" for d in rows})
with open("results.txt", "w") as f:
    f.write(f"Soft PLC Control Win V3 x64. Made from the records in results/ (each has the values, the date and the build).\nBuild: {'; '.join(builds)}\n\n{good} of {len(rows)}\n")
    for d in rows:
        f.write(f"  {d['test']:5}{'pass' if d['pass'] else 'FAIL'}  {len(d['checks'])} checks  {d['what']}\n")
bad = [] if len(builds) == 1 and rows[0].get("sources") else [f"the records are not all of one named build: {builds}"]
# a number in the README that comes from a record carries its place behind it as a comment: 75.9<!-- T13:hottest:.1f -->
for m in re.finditer(r"(-?[\d.]+)<!-- (\w+):([^:]*):(\.\df)(?::(\d+))? -->", open("README.md").read()):
    got = [c["got"] for d in rows if d["test"] == m[2] for c in d["checks"] if m[3] in c["check"]]
    v = got[0] if got else None
    v = v[int(m[5])] if isinstance(v, list) and m[5] else v
    if not isinstance(v, (int, float)) or format(abs(v), m[4]) != m[1].lstrip("-"):
        bad.append(f"README {m[1]}: the record {m[2]}, '{m[3]}' has {got}")
print(f"{good} of {len(rows)}", *bad, sep="\n")
raise SystemExit(bool(bad) or good < len(rows))
