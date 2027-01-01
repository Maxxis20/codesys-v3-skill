"""restart.sh: the controller restarts with a tuning applied, one written past the pop-up, a result that waits and a test that runs. Loops of the main program."""
import json
import sys
import time
from pathlib import Path

Fail = getattr(sys.modules["__main__"], "Failed", AssertionError)
F = Path(__file__).parent / "results" / "restart-before.json"
OLD = [2.0, 120.0]


def until(p, name, ok, secs):
    t = time.monotonic()
    while not ok(v := p.get(name)):
        if time.monotonic() - t > secs:
            raise Fail(f"{name} is {v} after {secs} s")
        time.sleep(0.05)


def pid(p, i):
    return [p.get(f"G.Dh.DHW_PID_{k}") for k in "PI"] if i == 4 else [p.get(f"G.Pid[{i}].{k}") for k in ("Kp", "Ti")]


def test_before(p):
    p.write("G.Warp", 60)
    for i in (1, 2, 3, 4):
        p.write(f"G.H[{i}].OpAbort", True)
    time.sleep(1)
    for i in (1, 2, 3):
        for k, v in (("OpMode", 2), ("OpSp", 50.0), ("Kp", 2.0), ("Ti", 120.0), ("Td", 0.0)):
            p.write(f"G.Pid[{i}].{k}", v)
        p.write(f"Kept.Keep[{i}].xOld", False)
    p.write("G.Dh.DHW_PID_P", 60.0)
    p.write("G.Dh.DHW_PID_I", 15.0)
    time.sleep(8)
    for i in (1, 3, 4):                                      # three results at the same time, in three groups
        p.write(f"G.H[{i}].OpStart", True)
    for i in (1, 3, 4):
        until(p, f"G.H[{i}].nStep", lambda v: v == 4, 40)
    for i in (1, 4):
        p.write(f"G.H[{i}].Who", "somebody")
        p.write(f"G.H[{i}].OpApply", True)
    time.sleep(1)
    d = {"applied": pid(p, 1)}
    p.write("G.Pid[1].Kp", 1.23)                             # past the pop-up
    p.write("G.Dh.DHW_PID_P", 51.0)
    p.write("G.Dh.DHW_PID_I", 21.0)
    p.write("G.H[2].OpStart", True)
    until(p, "G.H[2].nStep", lambda v: v == 3, 20)
    p.write("G.Warp", 1)
    time.sleep(1)
    d["C"] = {k: p.get(f"G.H[3].{k}") for k in ("Ku", "Tu", "PKp", "PTi", "sRes", "Fresh")}
    d["sApp"] = p.get("G.H[1].sApp")
    d["cycle"] = p.get("G.nCycle")
    d["out0"], d["sp"] = p.get("G.Loop[2].Tune.Core.Settle.Out0"), p.get("G.Pid[2].OpSp")
    if p.get("G.H[2].nStep") != 3 or not d["C"]["Fresh"]:
        raise Fail("no running test, or no waiting result")
    F.write_text(json.dumps(d))


def test_after(p):
    d, c = json.loads(F.read_text()), []

    def check(what, got, want):
        same = got == want or isinstance(want, list) and all(abs(a - b) < 1e-4 * max(1, abs(b)) for a, b in zip(got, want))
        c.append({"check": what, "expected": want, "got": got, "ok": bool(same)})
    n = p.get("G.nCycle")
    c.append({"check": "the controller was restarted: its cycle counter, which is not kept, began again", "expected": f"< {d['cycle']}", "got": n, "ok": n < d["cycle"]})
    time.sleep(1)
    check("written past the pop-up after an Apply: Kp, Ti of TIC A", pid(p, 1), [1.23, d["applied"][1]])
    check("the same: band, Ti of TC1", pid(p, 4), [51.0, 21.0])
    check("time and user of the Apply", [p.get("G.H[1].sApp"), p.get("G.H[1].sBy")], [d["sApp"], "somebody"])
    check("test of TIC B that was cut off: step, reason", [p.get("G.H[2].nStep"), p.get("G.Loop[2].Tune.Core.Reason")], [0, 23])
    out, pv = p.get("G.Pid[2].Out"), p.get("G.Pid[2].Pv")
    print(f"    TIC B, {p.get('G.MT'):.1f} s after the start: output {out:.2f} %, before the test {d['out0']:.2f} %; PV {pv:.2f} %")
    check("its output is the one from before the test, not a level of the relay, within 0.5 %", abs(out - d["out0"]) < 0.5, True)
    check("its PV stays, within 0.3 %", abs(pv - d["sp"]) < 0.3, True)
    check("its lock", p.get("G.aGrp[2]"), 0)
    check("its tuning", pid(p, 2), OLD)
    check("its line in the log", [p.get("Kept.Evt.aLine[1].sTag"), p.get("Kept.Evt.aLine[1].sWhat")], ["TIC B", "aborted"])
    check("result of TIC C that waited", {k: p.get(f"G.H[3].{k}") for k in d["C"]}, d["C"])
    p.write("G.H[3].OpApply", True)
    p.write("G.H[1].OpUndo", True)
    p.write("G.H[4].OpUndo", True)
    time.sleep(1)
    check("Apply after the restart: TIC C", pid(p, 3), [d["C"]["PKp"], d["C"]["PTi"]])
    check("Undo after the restart: TIC A", pid(p, 1), OLD)
    check("Undo after the restart: TC1", pid(p, 4), [60.0, 15.0])
    p.write("G.H[3].OpUndo", True)
    p.write("G.H[2].OpStart", True)
    time.sleep(1)
    check("TIC B can be started again: step", p.get("G.H[2].nStep"), 2)
    p.write("G.H[2].OpAbort", True)
    time.sleep(0.5)
    p.write("G.H[2].OpAbort", True)
    F.unlink()
    print("@T12 " + json.dumps({"test": "T12", "what": "restart of the controller; also G8", "bench": "CODESYS 3.5.22.10, Control Win V3 x64, stopped and started",
                                "pass": all(x["ok"] for x in c), "checks": c}))
    bad = [f"{x['check']}: {x['got']}, expected {x['expected']}" for x in c if not x["ok"]]
    if bad:
        raise Fail("; ".join(bad))
