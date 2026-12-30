"""opcua.py <host> --bench test memory_tests.py : A4c and A4d on the whole unit. A client of OPC UA can write past the inputs, into everything that a block
remembers. NaN, both infinities and 3E38 go into every served REAL and LREAL of the unit, one after the other: after a pass the number must be one again,
the outputs inside their limits, and at the end the unit must still make a good dose. A NaN that reaches a comparison or a conversion can stop the PLC."""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from rig import *  # noqa: E402,F403

HUGE = 3e38
SLOW = r"\.U\.Evt\.|\.aHist\["                            # log and kept reports: looked through in turn, all within 2 s
# DoseB and DoseC are the block of DoseA, only the pump of C is another path; of the ten kept reports one; SubstVal and SimVal
# are set values of the library that no page writes; Evt, Sc and Rc inside a block are the same variables as those of the unit; the lines A and B have no pump
SKIP = r"^\.Dose[BC]\.(?!Pmp)|^\.DoseB|^\.DoseA\.Pmp|\.aHist\[[1-9]\]|\.SubstVal$|\.SimVal$|\.F\.|^\.Cmd|\.Tm\.|\.Mat\.|^\.\w+\..*\.?Evt\.|^\.\w+\.Evt\.|^\.\w+\.Sc\.|^\.Proc\.Rc\."

# the mean of the last second of StartT in a LibAnalog: the block writes both copies before it reads them, and with StartT 0, as here, it does neither.
# What a client writes stays there; the outputs and the dose at the end are judged with it
REST = r"\.rSet2?$"


def reals(p, base):
    """every served REAL and LREAL below base, found by asking the PLC; of an array with 32 and more numbers the first, the middle and the last"""
    ua = sys.modules["__main__"].ua
    out, todo, arr = [], [p.node(base)], {}
    cut = len(p.node("G").nodeid.Identifier) - 1
    while todo:
        kids = [k for n in todo for k in n.get_children()]
        todo = []
        for k in kids:
            n = k.nodeid.Identifier[cut:]
            if re.search(SKIP, n[len(base):]):
                continue
            t = None
            if k.read_node_class() == ua.NodeClass.Variable:
                t = k.read_data_type_as_variant_type() if not k.get_children() else None
            if t in (ua.VariantType.Float, ua.VariantType.Double):
                m = re.match(r"(.*)\[[^\]]*\]$", n)
                arr.setdefault(m[1] if m else n, []).append(n)
            elif t is None:
                todo.append(k)
    for v in arr.values():
        out += v if len(v) < 32 else [v[0], v[len(v) // 2], v[-1]]
    return out


def names_of(r, part):
    """asking takes minutes, so the list is kept until the next download, and a lane asks only if no other lane has it"""
    f, key = Path(__file__).parent / ".memory_names.json", (Path(__file__).parent / ".loaded").read_text()
    d = json.loads(f.read_text()) if f.exists() else {}
    if d.get("key") != key:
        d = {"key": key, "names": [n[len(r.b):] for n in reals(r.p, r.b + ".U")]}
        f.write_text(json.dumps(d))
    return [r.b + n for n in d["names"]]


def sane(r):
    c = {k: r.g("U.Cmd." + k) for k in ("Heat", "Cool", "AgSpd", "Outlet", "Steam", "CSup")}
    spd, co, fi = r.g("U.Cmd.Spd"), r.g("U.Cmd.C"), r.g("U.Cmd.F")
    bad = [k for k in ("Heat", "Cool", "AgSpd") if not 0.0 <= c[k] <= 100.0] + [f"Spd{i}" for i, v in enumerate(spd, 1) if not 0.0 <= v <= 100.0]
    if c["Outlet"] and (any(co) or any(fi)):
        bad.append("outlet and a dose valve open")
    return bad


def busy(r):
    """a dose, the agitator and the temperature control are at work; what a spoiled number has held is ended and started again"""
    for ph, par in (("Agi", (40, 0)), ("Temp", (50, 1, 30)), ("DoseA", (300, 0))):
        if r.state(ph) != RUNNING:
            r.cmd(ph, ABORT); r.cmd(ph, ACK); r.cmd(ph, RESET)
            if ph == "DoseA":
                r.w("Pl.Mass", 200.0); r.run(15)
            r.start(ph, *par)


def spoil(p, part):
    r = Rig(p, part + 1, f"A4d{part + 1}", f"NaN, infinity and 3E38 into every number that the unit remembers, part {part + 1} of 4")
    names = names_of(r, part)
    mine, bad, seen = names[part::4], [], 0
    r.w("Pl.Mass", 200.0); r.run(15)
    good = lambda g: math.isfinite(g) and abs(g) <= 1.1e13
    fast, slow = [n for n in mine if not re.search(SLOW, n)], [n for n in mine if re.search(SLOW, n)]
    for i, n in enumerate(fast):
        if i % 10 == 0:
            busy(r)
            seen += r.state("DoseA") == RUNNING
        was = p.get(n)
        for v in (NAN, INF, -INF, HUGE):
            p.write(n, v)
            r.run(0.2)
            g, s = p.get(n), sane(r)
            if s or not (good(g) or re.search(REST, n)):
                bad.append(f"{n[len(r.b) + 1:]} after {v}: {g} {s}")
                p.write(n, 0.0); r.run(0.2)
        if abs(p.get(n)) > 1.0e11 and abs(was) < 1.0e11:         # a limit is cut to 1E12 and stays: with that in BadLo the signal is bad for the rest of the test
            p.write(n, was); r.run(0.2)
    busy(r)
    for v in (NAN, INF, -INF, HUGE):                         # looked through in turn: all are written, then one wait for all
        for n in slow:
            p.write(n, v)
        s = sane(r); r.run(2.5); s += sane(r)
        bad += [f"{n[len(r.b) + 1:]} after {v}: {p.get(n)}" for n in slow if not good(p.get(n))] + s
    r.notes.append(f"numbers found {len(names)}, written here {len(mine)}; a dose was at work at {seen} of {(len(fast) + 9) // 10} looks")
    r.check("a dose was at work", "at 9 of 10 looks", [seen, (len(fast) + 9) // 10], seen >= 0.9 * ((len(fast) + 9) // 10))
    r.check("numbers written", "more than 50", len(mine), len(mine) > 50)
    r.same("numbers that stayed wrong, or outputs outside their limits", bad, [])
    n = r.g("U.nCall"); r.run(1)
    r.same("the unit is still called", r.g("U.nCall") - n, 10)
    for ph in ("DoseA", "Agi", "Temp", "Trf", "Cip"):
        r.cmd(ph, ABORT); r.cmd(ph, ACK); r.run(20); r.cmd(ph, RESET)
    for d in ("XvC", "XvF"):
        r.w(f"U.DoseA.{d}.OpReset", True)
    r.w("U.Soiled", False); r.w("Pl.Mass", 0.0); r.run(30)
    r.start("DoseA", 300, 0)
    r.until(lambda: r.state("DoseA") != RUNNING, 300)
    r.same("afterwards a dose of 300 kg", r.ph("DoseA", "State", "HoldCause"), [COMPLETE, 0])
    r.near("true content", r.g("Pl.Mass"), 300, 3)
    r.done()


def pins(p):
    r = Rig(p, 1, "A4c1", "no number in what an operator can set at a dose")
    names = [f"U.{d}.{x}" for d in ("DoseA", "DoseC") for x in ("Ph.P1", "Ph.P2", "Ph.P3")] + ["U.DoseC.Pmp.OpSpd", "U.CleanHrs"]
    for when in ("IDLE", "RUNNING"):
        left = []
        for n in names:
            for v in (NAN, INF, -INF, HUGE):
                r.w(n, v); r.run(0.2)
                g = r.g(n)
                if not math.isfinite(g) or abs(g) > 1e12 or sane(r):
                    left.append(f"{n} {v} -> {g}")
        r.same(f"{when}: pins that stayed wrong", left, [])
        if when == "IDLE":
            for v in (NAN, INF, HUGE, -5.0, 0.0):
                r.w("U.DoseA.Ph.P1", v); r.cmd("DoseA", START)
                r.check(f"START with target {v}", "refused", r.ph("DoseA", "State", "Refused"), r.state("DoseA") == IDLE)
            r.start("DoseA", 300, 0); r.run(5)
    r.until(lambda: r.state("DoseA") != RUNNING, 300)
    r.near("the dose that was at work: true content", r.g("Pl.Mass"), 300, 1.8)
    r.done()


for _i in range(4):
    exec(f"def test_L{_i + 1}_A4d{_i + 1}(p):\n    spoil(p, {_i})\n")
def test_L2_A4i(p):
    """a written number that ends in an array index: outside the array it can stop the PLC, so after a pass it must be a place in it again"""
    r = Rig(p, 2, "A4i", "numbers that end in an array index: -7, 32000 and -32000 into each")
    b = {"Pl.kPipe": (0, 14), "Pl.kMed": (0, 199), "U.Evt.nLook": (0, 199), "U.Evt.N": (0, 2000000001), "U.Rcp.EdStep": (0, 12), "U.Rcp.nCtl": (0, 3), "U.Proc.iS": (1, 12),
         "U.Proc.kNow": (0, 7), "U.Proc.nLook": (0, 9), "U.Proc.nHist": (0, 2000000001), "U.Proc.Rep.nDec": (0, 1001), "U.Cip.nAt": (0, 6), "U.DoseA.Feed.kP": (0, 63), "U.Sc.k": (0, 127)}
    left = []
    for n, (lo, hi) in b.items():
        was = r.g(n)
        for v in (-7, -32000, 32000):
            r.w(n, v); r.run(0.1)
            g = r.g(n)
            if not lo <= g <= hi:
                left.append(f"{n} {v} -> {g}")
        r.w(n, was); r.run(0.1)
    r.same("outside the array after a pass", left, [])
    n = r.g("U.nCall"); r.run(1); r.same("the unit is still called", r.g("U.nCall") - n, 10)
    r.done()


test_L1_A4c1 = pins
