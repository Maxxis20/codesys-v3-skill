"""opcua.py <host> --bench test batch_tests.py [_L1_ ...] : recipes, the procedure and the report. tests.sh runs the lanes side by side."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from rig import *  # noqa: E402,F403


def bad_numbers(r, pins, alive):
    """A4c: NaN, infinity and 3E38 into every pin; the PLC must run on and the pin be a number again after one pass"""
    left = []
    for pin in pins:
        for v in (float("nan"), float("inf"), 3e38):
            r.w(pin, v)
            r.run(0.2)
            x = r.g(pin)
            if x != x or abs(x) > 1e12:
                left.append(f"{pin} {v} -> {x}")
    r.check(f"{len(pins)} pins x NaN, infinity, 3E38", "all numbers again, the controller runs", left, not left)
    n = r.g(alive)
    r.run(1)
    r.check("the unit is still called", "10 more passes", r.g(alive) - n, r.g(alive) - n == 10)


PN = {1: "DoseA", 2: "DoseB", 3: "DoseC", 4: "Agi", 5: "Temp", 6: "Trf"}
CHECKS = ("Rcp", "Stock", "Empty", "Clean", "Outlet", "Dest", "NoCip", "Dev", "Auto", "Free")
RECIPES = {1: ("BASE-SYRUP", 800, {1: 520, 2: 260, 3: 20}), 2: ("LIGHT-BLEND", 600, {1: 540, 2: 57, 3: 3}), 3: ("COOKED-MIX", 700, {1: 330, 2: 350, 3: 20})}
TOL = {1: (0.005, 1.0), 2: (0.005, 1.0), 3: (0.02, 0.1)}


def load(r, rcp, size=None):
    r.w("U.Clean", True); r.w("U.CleanAt", r.t)
    r.w("U.Rcp.OpSel", rcp); r.w("U.Rcp.OpSize", float(size or RECIPES[rcp][1])); r.w("U.Rcp.OpLoad", True)
    r.run(1)


def pcmd(r, c):
    r.w("U.Proc.Ph.OpCmd", c); r.run(0.2)


def ps(r):
    return r.g("U.Proc.Ph.State")


def checks(r):
    """the ticks that are missing"""
    return [c for c in CHECKS if not r.g("U.Chk." + c)]


def report(r, at="U.Proc.Rep"):
    h = {k: r.g(f"{at}.{k}") for k in ("Id", "Rcp", "Ver", "Size", "Oper", "Start_", "End_", "tStart", "tEnd", "Result", "Cause", "Mass", "nStep")}
    h["cons"] = {m: r.g(f"{at}.aCons[{m}]") for m in (1, 2, 3)}
    h["steps"] = [{k: r.g(f"{at}.aS[{i}].{k}") for k in ("Phase", "Done", "Target", "Actual", "Dur", "Holds", "HoldSec", "Alarms", "Acts")} for i in range(1, h["nStep"] + 1)]
    return h


def least(rcp, size):
    """sum of the step times by the recipe's own numbers, s"""
    f = size / RECIPES[rcp][1]
    rate = {1: (3.0, 0.4, 12), 2: (2.0, 0.3, 9), 3: (0.2, 0.04, 1)}
    s = sum((m * f - rate[k][2]) / rate[k][0] + rate[k][2] / rate[k][1] + 10 for k, m in RECIPES[rcp][2].items()) + size / 3.0 + 40
    return s + {1: 55 * 60 + 600 + 40 / 0.5 * 60, 2: 300, 3: 65 * 60 + 1200 + 45 / 0.5 * 60}[rcp]


def whole(r, rcp, size=None):
    """one batch from START to COMPLETE with the checks of tests 13 to 16 and 18"""
    name, nominal, doses = RECIPES[rcp]
    size = size or nominal
    raw = {m: r.g(f"Pl.aStock[{m}]") for m in (1, 2, 3)}
    tot0 = {m: r.g(f"U.{PN[m]}.Tot") for m in (1, 2, 3)}
    load(r, rcp, size)
    r.check("start checks", "all ticked", checks(r), r.g("U.Proc.AllOk"))
    hot = 0.0
    pcmd(r, START)
    r.check("START", "RUNNING, clean is used up by the first dose", ps(r), ps(r) == RUNNING)
    while ps(r) == RUNNING and r.t < 20000:
        r.run(20)
        hot = max(hot, r.g("Pl.Tv"))
    r.check("end", "COMPLETE", [ps(r), r.g("U.Proc.Ph.HoldCause"), r.g("U.Proc.iS")], ps(r) == COMPLETE)
    p = report(r)
    bad = []
    for s in p["steps"]:
        if s["Phase"] in doses:
            want = doses[s["Phase"]] * size / nominal
            tol = max(want * TOL[s["Phase"]][0], TOL[s["Phase"]][1])
            if abs(s["Target"] - want) > 0.01 or abs(s["Actual"] - want) > tol + 0.001:
                bad.append([s["Phase"], want, s["Target"], s["Actual"]])
    r.check("every dose", "scaled target, in tolerance", bad or [[s["Target"], s["Actual"]] for s in p["steps"] if s["Phase"] < 4], not bad)
    t = [s for s in p["steps"] if s["Phase"] == 5]
    r.check("temperature steps end", "within 1 K of the set value", [[s["Target"], s["Actual"]] for s in t], all(abs(s["Target"] - s["Actual"]) <= 1.05 for s in t))
    if t:
        r.check("hottest", "set value + 2 K at most", hot, hot <= max(s["Target"] for s in t) + 2)
    r.check("left in the vessel", "< 5 kg", r.g("Pl.Mass"), r.g("Pl.Mass") < 5)
    r.check("report", "every step done, number, start and end, no hold", [p["Id"], p["Rcp"], p["Result"], [s["Done"] for s in p["steps"]]],
            p["Rcp"] == name and p["Result"] == 5 and all(s["Done"] and s["Dur"] > 0 and s["Holds"] == 0 for s in p["steps"]) and len(p["Id"]) == 13 and p["Id"][0] == "B" and p["End_"] >= p["Start_"] > "2026")
    dur = p["tEnd"] - p["tStart"]
    r.check("duration", "at most 1.3 x the sum of the step times", [dur, 1.3 * least(rcp, size)], dur <= 1.3 * least(rcp, size))
    drop = {m: raw[m] - r.g(f"Pl.aStock[{m}]") for m in (1, 2, 3)}
    tot = {m: r.g(f"U.{PN[m]}.Tot") - tot0[m] for m in (1, 2, 3)}
    r.check("consumption = totals = drop of the raw tanks", "1 % or 0.3 kg", [p["cons"], tot, drop],
            all(abs(p["cons"][m] - tot[m]) < 0.01 and abs(drop[m] - tot[m]) <= max(0.01 * drop[m], 0.3) for m in drop))
    r.check("mass before the transfer = sum of the doses", "+- 2 kg", [p["Mass"], sum(p["cons"].values())], abs(p["Mass"] - sum(p["cons"].values())) <= 2)
    r.check("heating and cooling together", "0 passes", r.g("Pl.nBoth"), r.g("Pl.nBoth") == 0)
    pcmd(r, RESET); r.run(3)
    r.check("RESET", "every phase IDLE", [r.state(x) for x in PN.values()], all(r.state(x) == IDLE for x in PN.values()) and ps(r) == IDLE)
    r.check("START again", "refused: the vessel is not clean any more", checks(r), "Clean" in checks(r) or r.g("U.Clean"))
    return p


def test_L1_T13(p):
    r = Rig(p, 1, "T13", "a whole batch BASE-SYRUP, 800 kg; its report adds up (T18)")
    whole(r, 1)
    r.done()


def test_L2_T14(p):
    r = Rig(p, 2, "T14", "a whole batch LIGHT-BLEND, 600 kg; numbers and the ring of reports")
    a = whole(r, 2)
    r.w("Pl.Mass", 0.0); r.run(8)
    b = whole(r, 2)
    r.check("batch numbers", "one after the other", [a["Id"], b["Id"]], int(b["Id"][-3:]) == int(a["Id"][-3:]) + 1 or a["Id"][:9] != b["Id"][:9])
    h = [r.g(f"U.Proc.aHist[{i}].Id") for i in (0, 1)]
    r.check("the ring of the last ten", "both", h, h == [a["Id"], b["Id"]])
    r.done()


def test_L3_T15(p):
    r = Rig(p, 3, "T15", "a whole batch COOKED-MIX, 700 kg")
    whole(r, 3)
    r.done()


def test_L4_T16(p):
    r = Rig(p, 4, "T16", "BASE-SYRUP at 500 kg: scaled to 325, 162.5 and 12.5 kg")
    q = whole(r, 1, 500)
    r.check("targets", "325, 162.5, 12.5", [s["Target"] for s in q["steps"] if s["Phase"] < 4], [round(s["Target"], 2) for s in q["steps"] if s["Phase"] < 4] == [325, 162.5, 12.5])
    r.done()


def test_L2_T19(p):
    r = Rig(p, 2, "T19", "the outlet told to open while a dose runs")
    r.start("DoseA", 300, 0); r.run(30)
    r.w("U.XvOut.OpMode", 1); r.run(0.2); r.w("U.XvOut.OpOpen", True); r.run(5)
    r.check("by hand", "it stays shut, refused in the log", [r.g("U.Cmd.Outlet"), len(r.events(0, 111, 7))], not r.g("U.Cmd.Outlet") and len(r.events(0, 111, 7)) >= 1)
    r.w("U.XvOut.OpMode", 2); r.run(1)
    r.start("Trf", 1); r.run(5)
    r.check("by TRANSFER", "START refused: another dose", [r.state("Trf"), r.g("U.Trf.Ph.Refused")], [r.state("Trf"), r.g("U.Trf.Ph.Refused")] == [IDLE, 104])
    r.until(lambda: r.state("DoseA") == COMPLETE, 200)
    r.check("the dose", "300 +- 1.5 kg", r.g("U.DoseA.KgEnd"), abs(r.g("U.DoseA.KgEnd") - 300) <= 1.5)
    r.done()


def test_L1_T23(p):
    r = Rig(p, 1, "T23", "ABORT and STOP in the middle of a batch")
    load(r, 1); pcmd(r, START)
    r.until(lambda: r.g("U.Proc.iS") == 3 and r.g("U.DoseB.Net") > 60, 600)
    t0 = r.t
    pcmd(r, ABORT); r.run(12)
    off = r.off_after(["CA", "FA", "CB", "FB", "FC", "Out", "Pump", "Ag", "Steam", "Heat"], t0)
    r.check("every output", "safe within 1 s", off, off <= 1.0)
    q = report(r)
    r.check("report", "aborted by the operator, B as far as it came, not done", [q["Result"], q["Cause"], q["steps"][2]], q["Result"] == 9 and q["Cause"] == 5 and q["steps"][2]["Phase"] == 2 and not q["steps"][2]["Done"] and q["steps"][2]["Actual"] > 55 and q["steps"][3]["Phase"] == 0)
    r.check("RESET before the acknowledgement", "refused 611", (pcmd(r, RESET), r.g("U.Proc.Ph.Refused"))[1], r.g("U.Proc.Ph.Refused") == 611 and ps(r) == ABORTED)
    pcmd(r, ACK); pcmd(r, RESET); r.run(3)
    r.check("after ACK and RESET", "all IDLE", [ps(r)] + [r.state(x) for x in PN.values()], ps(r) == IDLE and all(r.state(x) == IDLE for x in PN.values()))
    r.check("START", "refused: vessel not empty, not clean", checks(r), "Empty" in checks(r) and "Clean" in checks(r))
    r.w("Pl.Mass", 0.0); r.run(8)
    load(r, 2); pcmd(r, START); r.run(60); pcmd(r, STOP); r.run(12)
    r.check("STOP", "STOPPED, report closed, all off", [ps(r), r.g("U.Proc.Rep.Result")], ps(r) == STOPPED and r.g("U.Proc.Rep.Result") == 7 and r.off_after(["CA", "FA"], r.t - 12) < 3)
    r.done()


def test_L3_T24(p):
    r = Rig(p, 3, "T24", "a hold of the batch and a phase that holds itself; the operator's hands off the phases")
    load(r, 2); pcmd(r, START)
    r.until(lambda: r.g("U.Proc.iS") == 3 and r.g("U.DoseB.Net") > 10, 600)
    pcmd(r, HOLD); r.run(15)                                 # the scale needs about 10 s to settle, an earlier RESTART is refused (318)
    r.check("HOLD of the batch", "batch, dose and agitator HELD; the agitator turns", [ps(r), r.state("DoseB"), r.state("Agi"), r.g("U.Agi.Spd")], [ps(r), r.state("DoseB"), r.state("Agi")] == [3, 3, 3] and r.g("U.Agi.Spd") > 25)
    r.cmd("DoseB", RESTART)
    r.check("RESTART of the dose by the operator", "refused 310", [r.state("DoseB"), r.g("U.DoseB.Ph.Refused")], [r.state("DoseB"), r.g("U.DoseB.Ph.Refused")] == [3, 310])
    pcmd(r, RESTART); r.run(14)
    r.check("RESTART of the batch", "all RUNNING", [ps(r), r.state("DoseB"), r.state("Agi")], [ps(r), r.state("DoseB"), r.state("Agi")] == [1, 1, 1])
    r.w("U.Agi.Ph.P1", 90.0); r.run(6)
    r.check("another speed typed into the panel of AGITATE", "the recipe's stays: 30 %", r.g("U.Agi.Spd"), abs(r.g("U.Agi.Spd") - 30) < 1.5)
    r.until(lambda: r.g("U.Proc.iS") == 5 and r.g("U.Agi.rAt") > 60, 900)
    r.w("Pl.AgTrip", True); r.run(4)
    r.check("trip of the agitator", "AGITATE HELD, the batch too", [r.state("Agi"), ps(r), r.g("U.Proc.Ph.HoldCause")], [r.state("Agi"), ps(r), r.g("U.Proc.Ph.HoldCause")] == [3, 3, 12])
    r.w("Pl.AgTrip", False); r.w("U.Agi.Ag.M.OpReset", True); r.run(1)
    pcmd(r, RESTART)
    r.until(lambda: ps(r) in (COMPLETE, HELD), 2000, 5)
    q = report(r)
    r.check("the rest", "COMPLETE; the report counts the holds of the steps", [ps(r), [s["Holds"] for s in q["steps"]]], ps(r) == COMPLETE and [s["Holds"] for s in q["steps"]] == [0, 0, 1, 0, 1, 0])
    r.check("operator actions in the report", "HOLD and RESTART of the batch at step 3, RESTART at step 5, none elsewhere", [s["Acts"] for s in q["steps"]], q["steps"][2]["Acts"] >= 2 and q["steps"][4]["Acts"] >= 1 and all(q["steps"][i]["Acts"] == 0 for i in (0, 1, 3, 5)))
    r.done()


def test_L4_T25(p):
    r = Rig(p, 4, "T25", "recipes: limits, levels, versions; a phase that cannot start holds the batch")
    load(r, 1, 290)
    r.check("size 290 of 300 to 850 kg", "refused, message 3", [r.g("U.Rcp.nCtl"), r.g("U.Rcp.Msg")], [r.g("U.Rcp.nCtl"), r.g("U.Rcp.Msg")] == [0, 3])
    load(r, 1)

    def edit(step, *v):
        r.w("U.Rcp.EdStep", step); r.run(0.2)
        for i, x in enumerate(v, 1):
            r.w(f"U.Rcp.EdP{i}", float(x))
        r.w("U.Rcp.EdSave", True); r.run(0.2)
        return r.g("U.Rcp.Msg")
    a = edit(6, 86, 1, 10)
    r.check("86 degC, limit 85", "refused, message 2, the old value stays", [a, r.g("U.Rcp.aC[6,1]"), r.g("U.Rcp.EdP1")], a == 2 and r.g("U.Rcp.aC[6,1]") == 75 and r.g("U.Rcp.EdP1") == 75)
    a = [edit(6, float("nan"), 1, 10), edit(6, 70, 3e38, 10)]
    r.check("no number, 3E38", "refused", a, a == [2, 2])
    a = edit(6, 70, 1.5, 5)
    r.check("70 degC, 1.5 K/min, 5 min", "taken, marked as edited", [a, r.g("U.Rcp.aC[6,1]"), r.g("U.Rcp.Edited")], a == 1 and r.g("U.Rcp.aC[6,1]") == 70 and r.g("U.Rcp.Edited"))
    r.w("U.Rcp.OpToMst", True); r.run(0.2); a = r.g("U.Rcp.Msg")
    r.w("U.Rcp.UserLevel", 2); r.w("U.Rcp.OpToMst", True); r.run(0.2)
    r.check("into the master", "level 1 refused with 5, level 2 taken, version 2", [a, r.g("U.Rcp.Msg"), r.g("U.Rcp.aVer[1]"), r.g("U.Rcp.aM[1,6,1]")], [a, r.g("U.Rcp.Msg"), r.g("U.Rcp.aVer[1]"), r.g("U.Rcp.aM[1,6,1]")] == [5, 1, 2, 70])
    r.w("U.Rcp.OpDeliv", True); r.run(0.5)
    r.check("masters as delivered", "version 1, 75 degC", [r.g("U.Rcp.aVer[1]"), r.g("U.Rcp.aM[1,6,1]")], [r.g("U.Rcp.aVer[1]"), r.g("U.Rcp.aM[1,6,1]")] == [1, 75])
    load(r, 1)
    miss = {}
    r.w("Pl.aStock[1]", 500.0); r.run(10); miss["500 kg of A"] = checks(r); r.w("Pl.aStock[1]", 4000.0)
    r.w("Pl.Tank1", 2300.0); r.run(30); miss["700 kg room"] = checks(r); r.w("Pl.Tank1", 0.0)
    r.w("U.Trf.Pmp.OpMode", 1); r.run(1); miss["pump by hand"] = checks(r); r.w("U.Trf.Pmp.OpMode", 2)
    r.w("U.Clean", False); r.run(1); miss["not clean"] = checks(r)
    pcmd(r, START); n = [ps(r), r.g("U.Proc.Ph.Refused")]
    r.w("U.Clean", True); r.w("U.CleanAt", r.t); r.run(30)
    r.check("each check by itself", "Stock, Dest, Auto, Clean; START refused 114", [miss, n], miss == {"500 kg of A": ["Stock"], "700 kg room": ["Dest"], "pump by hand": ["Auto"], "not clean": ["Clean"]} and n == [0, 114])
    r.check("all put right", "all ticked", checks(r), not checks(r))
    pcmd(r, START); r.run(20)
    a = edit(6, 60, 1, 5)
    r.check("an edit while the batch runs", "refused, message 4", a, a == 4)
    r.until(lambda: r.g("U.Proc.iS") == 3, 400)
    r.w("Pl.aStock[2]", 100.0)
    r.until(lambda: r.g("U.Proc.iS") == 4 or ps(r) != RUNNING, 400)
    r.run(8)
    r.check("tank B runs dry", "the batch HELD behind the dose", [ps(r), r.state("DoseB"), r.g("U.DoseB.Ph.HoldCause")], [ps(r), r.state("DoseB"), r.g("U.DoseB.Ph.HoldCause")] == [3, 3, 2])
    r.w("Pl.aStock[2]", 3000.0); r.run(10)
    pcmd(r, RESTART); r.until(lambda: r.g("U.Proc.iS") >= 5, 600)
    r.check("filled up, RESTART", "goes on; B in tolerance", [ps(r), r.g("U.Proc.Rep.aS[3].Actual")], ps(r) == RUNNING and abs(r.g("U.Proc.Rep.aS[3].Actual") - 260) <= 1.4)
    r.done()


def test_L4_A4c3(p):
    r = Rig(p, 4, "A4c3", "no number in a parameter of recipes and procedure")
    load(r, 1)
    pins = [f"U.Rcp.{x}" for x in ("OpSize", "aM[1,1,1]", "aM[1,6,2]", "aM[3,3,3]")] + [f"U.Proc.Ph.P{i}" for i in (1, 2, 3)]
    bad_numbers(r, pins, "U.nCall")
    left = []
    for pin in ("U.Rcp.EdP1", "U.Rcp.EdP2", "U.Rcp.EdP3", "U.Rcp.aC[1,1]", "U.Rcp.aC[6,2]", "U.Rcp.CtlSize"):
        for v in (float("nan"), float("inf"), 3e38):
            load(r, 1); r.w("U.Rcp.EdStep", 6); r.run(0.2)
            r.w(pin, v); r.w("U.Rcp.EdSave", ".Ed" in pin); r.run(0.3)
            pcmd(r, START); r.run(1)
            ok = r.g("U.Rcp.Msg") == 2 if ".Ed" in pin else ps(r) == IDLE
            if not ok:
                left.append([pin, str(v), r.g("U.Rcp.Msg"), ps(r)])
            if ps(r) != IDLE:
                pcmd(r, ABORT); r.run(12); pcmd(r, ACK); pcmd(r, RESET); r.run(3); r.w("Pl.Mass", 0.0); r.run(8)
    r.check("in the editor and in the control recipe", "refused, or no START", left, not left)
    load(r, 1); pcmd(r, START); r.run(5)
    n = r.g("U.nCall")
    for v in (float("nan"), 3e38):
        for x in ("aP[1,1]", "aP[4,1]", "aP[5,2]"):
            r.w("U.Proc." + x, v); r.run(0.5)
    r.check("the parameters given to the phases", "the controller runs", r.g("U.nCall") > n, r.g("U.nCall") > n)
    r.done()


def test_L3_X7(p):
    r = Rig(p, 3, "X7", "batch: recipes that a phase would refuse, holds at awkward moments, what the report says of doses not run or accepted")
    bad = {}
    for what, vals in {"B 3 kg, below 5 x the least tolerance": {"1,1": 594, "3,1": 3}, "tolerance of C above its target": {"4,1": 1, "4,2": 2}, "100 kg at AGITATE": {"1,1": 100, "3,1": 497}}.items():
        load(r, 2)
        for k, v in vals.items():
            r.w(f"U.Rcp.aC[{k}]", float(v))
        r.run(0.5)
        bad[what] = checks(r)
    r.check("start checks", "Rcp missing each time", bad, all("Rcp" in v for v in bad.values()))
    load(r, 2); pcmd(r, START); r.run(10)
    r.w("U.DoseB.XvC.OpMode", 1); r.run(0.5)
    r.check("an idle line to Man during the batch", "back in Auto", r.g("U.DoseB.XvC.OpMode"), r.g("U.DoseB.XvC.OpMode") == 2)
    r.until(lambda: r.g("U.DoseA.Net") > 100, 100)
    r.w("U.Proc.Ph.State", HELD); r.run(15)                      # as after a RESTART that ran into its 10 s
    r.check("batch HELD while a phase still runs", "the dose HELD, valves shut", [r.state("DoseA"), r.g("U.Cmd.C[1]"), r.g("U.Cmd.F[1]")], [r.state("DoseA"), r.g("U.Cmd.C[1]"), r.g("U.Cmd.F[1]")] == [3, False, False])
    pcmd(r, RESTART)
    r.until(lambda: r.g("U.DoseA.Seq.nStep") == 4, 300)
    r.until(lambda: r.g("U.DoseA.Seq.nStep") == 5, 30, 0.1)       # it lasts 0.2 s
    r.until(lambda: r.g("U.Proc.nAt") == 4 or r.g("U.Proc.iS") > 1, 60, 0.1)
    n = r.g("U.Proc.iS")
    while r.g("U.Proc.iS") == 1 and r.state("DoseA") != IDLE:
        r.run(0.1)
    m = [n, r.g("U.Proc.iS"), r.g("U.Proc.nAt"), r.state("DoseA")]
    r.cmd("Proc", HOLD); r.run(12)
    pcmd(r, RESTART); r.run(20)
    r.check("HOLD in the pass in which the finished dose became IDLE", "A is not dosed a second time", [m, r.g("U.Proc.iS"), r.state("DoseA"), r.g("Pl.Mass")], m == [1, 1, 4, 0] and r.g("U.Proc.iS") >= 2 and r.state("DoseA") == IDLE and r.g("Pl.Mass") < 600)
    r.until(lambda: r.g("U.DoseB.Net") > 20, 100)
    r.w("Pl.aStock[2]", 49.0)
    r.until(lambda: r.state("DoseB") == HELD, 60); r.run(15)
    r.w("U.DoseB.Ph.Reason", 2); r.cmd("DoseB", ACCEPT); r.run(5)
    r.w("Pl.aStock[2]", 3000.0); r.run(5)
    pcmd(r, RESTART)
    r.until(lambda: r.g("U.Proc.iS") == 4 or ps(r) == HELD, 60)
    a = [r.g("U.Proc.Rep.aS[1].Acc"), r.g("U.Proc.Rep.aS[3].Acc"), r.g("U.Proc.Rep.aS[3].Actual")]
    r.check("B accepted short with reason 2", "marked in the report, A not", a, a[:2] == [0, 2] and 20 < a[2] < 56)
    pcmd(r, ABORT); r.run(12); a = r.g("U.Proc.Rep.Id"); pcmd(r, ACK); pcmd(r, RESET); r.run(3)
    r.w("Pl.Mass", 0.0); r.run(20)
    r.w("U.Proc.sDay", "20200101")                               # the clock was wrong meanwhile
    load(r, 2); pcmd(r, START); b = r.g("U.Proc.Rep.Id")
    r.check("batch number after the clock was set back", "not the same again", [a, b], a != b and len(b) == 13)
    r.run(30)
    r.w("Pl.aStock[2]", 60.0)                                    # too little for 57 kg of B: its START is refused
    r.until(lambda: ps(r) == HELD, 400)
    s = [r.g("U.Proc.iS"), r.g("U.DoseB.Ph.Refused"), r.state("DoseB")]
    pcmd(r, ABORT); r.run(12)
    q = report(r)["steps"][2]
    r.check("ABORT while B is refused its START", "0 kg of B in the report, not the dose of the last batch", [s, q["Actual"], r.g("U.Proc.Rep.aCons[2]"), r.g("U.DoseB.KgEnd")],
            s == [3, 102, IDLE] and q["Actual"] == 0 and r.g("U.Proc.Rep.aCons[2]") == 0 and r.g("U.DoseB.KgEnd") > 20)
    r.done()


def test_L3_X11(p):
    r = Rig(p, 3, "X11", "batch: every device belongs to it, other recipes downloaded meanwhile, the clock set back while off, batch numbers when the clock jumps")
    load(r, 2); pcmd(r, START); r.run(10)
    devs = ("Agi.Ag.M", "Temp.TcvC", "Temp.TcvH", "Temp.XvSt", "Trf.XvP1", "Trf.XvP2", "Trf.Pmp", "XvOut", "Cip.XvS", "Cip.XvR", "Cip.PmpS", "Cip.PmpR")
    for d in devs:
        r.w(f"U.{d}.OpMode", 1)
    r.run(0.5)
    a = {d: r.g(f"U.{d}.OpMode") for d in devs}
    r.check("every device to Man while the batch doses", "all back in Auto", a, all(v == 2 for v in a.values()))
    pcmd(r, HOLD); r.run(12)
    for d in ("Trf.XvP1", "DoseB.XvC", "XvOut", "DoseA.XvF"):
        r.w(f"U.{d}.OpMode", 1)
    r.run(0.5)
    a = [ps(r)] + [r.g(f"U.{d}.OpMode") for d in ("Trf.XvP1", "DoseB.XvC", "XvOut", "DoseA.XvF")]
    pcmd(r, RESTART); r.run(5)
    r.check("the same in HELD, then RESTART", "only the device of the HELD phase to Man, then Auto again", [a, r.g("U.DoseA.XvF.OpMode")], a == [3, 2, 2, 2, 1] and r.g("U.DoseA.XvF.OpMode") == 2)
    r.w("U.Rcp.nSum", 1); r.run(12)
    a = [ps(r), r.g("U.Proc.Ph.HoldCause")]
    pcmd(r, ACK); pcmd(r, RESTART); r.run(12)
    r.check("other recipes under a batch", "HELD, cause 13, RESTART brings it back there", [a, ps(r), r.g("U.Proc.Ph.HoldCause")], a == [3, 13] and [ps(r), r.g("U.Proc.Ph.HoldCause")] == [3, 13])
    pcmd(r, ABORT); r.run(12); b = ps(r); ids = [r.g("U.Proc.Rep.Id")]; pcmd(r, ACK); pcmd(r, RESET); r.run(3)
    r.check("ABORT, RESET", "ABORTED, IDLE", [b, ps(r)], [b, ps(r)] == [ABORTED, IDLE])
    for day in ("20200101", "20990101", "20990101", "20200101"):   # yesterday it was wrong; it had been years ahead, twice; right again
        r.w("Pl.Mass", 0.0); r.run(20)
        r.w("U.Proc.sDay", day)
        load(r, 2); pcmd(r, START); ids.append(r.g("U.Proc.Rep.Id")); r.run(2)
        pcmd(r, ABORT); r.run(12); pcmd(r, ACK); pcmd(r, RESET); r.run(3)
    r.check("batch numbers", "five different ones", ids, len(set(ids)) == 5)
    r.w("U.Clean", True); r.w("U.CleanAt", r.t); r.run(1)
    a = r.g("U.Clean")
    r.w("U.nWallOld", 4294967000); r.w("U.xWall", False); r.run(1)  # as a start with a clock behind the time of the switch-off
    r.check("clock set back while the controller was off", "nobody knows how long: not clean", [a, r.g("U.Clean")], [a, r.g("U.Clean")] == [True, False])
    r.done()


def test_L3_X15(p):
    r = Rig(p, 3, "X15", "batch: aborted under other recipes, outlet by hand behind a CIP that was not reset, batch number after a clock years ahead")
    load(r, 2); pcmd(r, START)
    r.until(lambda: r.state("DoseA") == RUNNING and r.g("U.DoseA.Net") > 100, 400)
    r.w("U.Rcp.nCtl", 3); r.w("U.Rcp.nSum", 1); r.run(15)         # as after the download of recipes in which this step is another phase
    a = [ps(r), r.g("U.Proc.Ph.HoldCause"), r.g("U.Proc.kNow")]
    pcmd(r, ABORT); r.run(12)
    r.check("ABORT", "HELD 13, phase DOSE A; its kg in the report", [a, ps(r), r.g("U.Proc.Rep.aCons[1]"), r.g("Pl.Mass")], a == [3, 13, 1] and ps(r) == ABORTED and abs(r.g("U.Proc.Rep.aCons[1]") - r.g("Pl.Mass")) < 2)
    pcmd(r, ACK); pcmd(r, RESET); r.run(3)
    r.w("Pl.Mass", 0.0); r.run(20)
    r.w("U.Proc.nHist", 20); r.w("U.Proc.nNo", 20); r.w("U.Proc.sDay", "20990101")
    load(r, 2); pcmd(r, START); a = r.g("U.Proc.Rep.Id")
    r.check("20 batches so far, the last with a clock years ahead", "number 021", a, a.endswith("-021"))
    r.w("U.Cip.Ph.State", COMPLETE)                               # a CIP that was not reset; allowed at the START of a batch
    r.until(lambda: r.state("Trf") == RUNNING, 4000, 5); r.run(10)
    pcmd(r, HOLD); r.run(12); r.w("U.XvOut.OpMode", 1); r.run(0.5)
    r.check("TRANSFER HELD, outlet to Man", "Man", [ps(r), r.state("Trf"), r.state("Cip"), r.g("U.XvOut.OpMode")], [ps(r), r.state("Trf"), r.state("Cip"), r.g("U.XvOut.OpMode")] == [3, 3, 5, 1])
    r.done()


# ------------------------------------------------------------------------------------------- what a second reader found (Q5 to Q8: phase_tests.py)
def soak(r):
    load(r, 1); pcmd(r, START)
    r.until(lambda: r.g("U.Temp.rSoak") > 60 and r.g("U.Proc.iS") == 6, 9000, 5)


def power(r, *phases):
    """as after a start of the controller, for one copy: the first passes of the state models again"""
    for x in phases:
        r.w(f"U.{x}.Ph.xInit", False)


def test_L1_Q12(p):
    r = Rig(p, 1, "Q12", "a batch HELD by the operator in the soak: power loss, and an overload of the agitator that is reset")
    soak(r)
    pcmd(r, HOLD); r.run(12)
    r.same("a hold keeps the agitator", [ps(r), r.g("U.Cmd.Ag")], [HELD, True])
    r.w("Pl.AgTrip", True); r.run(3); r.w("Pl.AgTrip", False); r.w("U.Agi.Ag.M.OpReset", True); r.run(15)
    r.same("overload in the hold, reset: it stays off", [r.g("U.Agi.Ph.HoldCause"), r.g("U.Cmd.Ag"), r.g("U.Cmd.Steam"), r.g("U.Cmd.Heat")], [4, False, False, 0.0])
    pcmd(r, ACK); pcmd(r, RESTART); r.run(20)
    r.same("RESTART", ps(r), RUNNING)
    pcmd(r, HOLD); r.run(12)
    t0 = r.t
    power(r, "Proc", "Agi", "Temp"); r.run(60)
    r.same("power loss in HELD: agitator, steam, heating, cooling off", [r.g("U.Cmd." + x) for x in ("Ag", "Steam", "Heat", "Cool")], [False, False, 0.0, 0.0])
    r.check("and it is in the log", "at least the batch", len(r.events(t0 - 0.05, None, 16)), len(r.events(t0 - 0.05, None, 16)) >= 1)
    pcmd(r, RESTART); r.run(20)
    r.same("RESTART: all of it again", [ps(r), r.state("Temp"), r.g("U.Cmd.Ag")], [RUNNING, RUNNING, True])
    r.done()


def test_L2_Q13(p):
    r = Rig(p, 2, "Q13", "a batch HELD in TEMP: valves of the other phases by hand")
    soak(r)
    pcmd(r, HOLD); r.run(12)
    m, a = r.g("Pl.Mass"), {}
    for d in ("DoseB.XvC", "XvOut", "Trf.XvP1", "Cip.XvR"):
        r.w(f"U.{d}.OpMode", 1); r.run(0.3); r.w(f"U.{d}.OpOpen", True); r.run(10)
        a[d] = r.g(f"U.{d}.OpMode")
    r.check("back in Auto, nothing in or out", "2, the same weight", [a, r.g("Pl.Mass") - m], all(v == 2 for v in a.values()) and abs(r.g("Pl.Mass") - m) < 0.1)
    r.w("U.Temp.TcvC.OpMode", 1); r.run(0.5)
    r.same("a device of the HELD phase", r.g("U.Temp.TcvC.OpMode"), 1)
    r.done()


def test_L3_Q14(p):
    r = Rig(p, 3, "Q14", "COOKED-MIX: over-temperature trip while DOSE A runs; it is in the report")
    load(r, 3); pcmd(r, START)
    r.until(lambda: r.g("U.Proc.iS") == 4 and r.g("U.DoseA.Net") > 50, 12000, 5)
    r.w("Pl.Tv", 97.0); r.w("Pl.TSens", 97.0); r.run(12)
    r.same("batch HELD by the trip", [ps(r), r.g("U.Temp.Ph.HoldCause")], [HELD, 10])
    r.w("Pl.Tv", 80.0); r.w("Pl.TSens", 80.0); r.run(20)
    pcmd(r, ACK); r.run(1); pcmd(r, RESTART)
    r.until(lambda: r.g("U.Proc.iS") == 5, 600)
    r.check("step 4 of the report", "a hold and an alarm", [r.g("U.Proc.Rep.aS[4].Holds"), r.g("U.Proc.Rep.aS[4].Alarms")], r.g("U.Proc.Rep.aS[4].Holds") == 1 and r.g("U.Proc.Rep.aS[4].Alarms") >= 1)
    pcmd(r, ABORT); r.run(12)
    r.done()


def test_L4_Q15(p):
    r = Rig(p, 4, "Q15", "the wall clock is not known after a start of the controller: clean is not believed")
    load(r, 2); r.run(1)
    a = checks(r)
    r.w("U.xWall", False); r.w("U.xCleaned", False); r.w("NoClock", True)
    r.run(1)
    r.check("start check Clean", "met, then not", [a, checks(r), r.g("U.xWall")], "Clean" not in a and "Clean" in checks(r))
    r.done()
