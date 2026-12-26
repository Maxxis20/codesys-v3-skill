#!/usr/bin/env python3
"""check_defaults.py [lib folder] : a REAL parameter has its start value in three places: at the pin, in the copy aGood that is put back when the pin is no number,
and in the call of its guard. If they differ, a pin spoiled in the very first call comes back with a wrong number. build.sh lib runs this first.
It also refuses a block that reads a pin, input or output, a second time: a client can write it between the check and the use."""
import re
import sys
from pathlib import Path

lib, bad, n = Path(sys.argv[1] if sys.argv[1:] else Path(__file__).parent / "lib"), [], 0
for f in sorted(lib.glob("*.st")):
    for kind, body in re.findall(r"^FUNCTION_BLOCK (\w+)$(.*?)^END_FUNCTION_BLOCK$", f.read_text(), re.S | re.M):
        good = re.search(r"aGood : ARRAY\[1\.\.(\d+)\] OF REAL := \[(.*?)\]", body)
        if not good:
            continue
        copies = [float(x) for x in good.group(2).split(",")]
        guards = re.findall(r"LibTake\(ADR\((\w+)\), ADR\(aGood\[(\d+)\]\), ADR\(t\1\), ([-\d.E]+), (?:TRUE|FALSE)\)", body)
        if sorted(int(i) for _, i, _ in guards) != list(range(1, int(good.group(1)) + 1)) or len(copies) != int(good.group(1)):
            bad.append(f"{kind}: {len(guards)} guards and {len(copies)} start values for {good.group(1)} copies")
            continue
        for pin, i, given in guards:
            at = re.search(rf"^    {pin} : REAL(?: := ([-\d.E]+))?;", body, re.M)
            three, n = (float(at.group(1) or 0) if at else None, copies[int(i) - 1], float(given)), n + 1
            if len(set(three)) != 1:
                bad.append(f"{kind}.{pin}: pin {three[0]}, copy {three[1]}, guard {three[2]}")
        for pin in set(re.findall(r"^    (\w+) : REAL\b", re.search(r"^VAR_INPUT RETAIN$(.*?)^END_VAR$", body, re.S | re.M).group(1), re.M)) - {g[0] for g in guards}:
            bad.append(f"{kind}.{pin}: no guard")
        names = [x.lower() for part in re.findall(r"^VAR[^\n]*$(.*?)^END_VAR$", body, re.S | re.M) for x in re.findall(r"^    (\w+) :", part, re.M)]
        bad += [f"{kind}.{x}: declared twice (capitals do not count)" for x in sorted(set(names)) if names.count(x) > 1]
        code = re.sub(r"//.*", "", body[body.rindex("END_VAR\n"):])
        for part, most in ((r"^VAR_INPUT(?: RETAIN)?$", 1), (r"^VAR_OUTPUT(?: RETAIN)?$", 1)):
            for pin in re.findall(r"^    (\w+) : \w+", "".join(re.findall(part + r"(.*?)^END_VAR$", body, re.S | re.M)), re.M):
                reads = len(re.findall(rf"(?<![\w.]){pin}\b(?!\.\d+ :=| :=)", code))
                if reads > most:
                    bad.append(f"{kind}.{pin}: read {reads} times in a call, once at most")
print(*bad, f"{n} parameters, {len(bad)} wrong", sep="\n")
sys.exit(bool(bad) or not n)
