"""opcua.py <host> --bench test once_tests.py [_L1_ ...] : what one wrong reading, one write from outside and one press at the wrong moment may do. S1 to S3 a wrong
temperature where a ramp begins, S4 to S7 inputs that the program does not use, S8 a wrong weight, S9 limit switches and running feedbacks, S10 commands, S11 the
number of the recipe, S12 what a hold with the heating off costs, S13 a dosing valve that hangs, S14 a wrong reading in the call in which the controller is let go, S15 where its output starts. tests.sh runs the lanes side by side."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from rig import *  # noqa: E402,F403
from phase_tests import filled  # noqa: E402
import batch_tests as b  # noqa: E402
import check  # noqa: E402

for _n in [n for n in globals() if n.startswith("test_")]:
    del globals()[_n]
FAR = 10.0


def cold(r):
    r.w("Cold", True); r.p.wait(r.b + ".Cold", False, 10); r.run(3)


# ------------------------------------------------------------------------------------------- where a ramp begins
def begin(r, where, kg, temp, p1, p2, wrong=None, secs=0.1, target=False):
    """one ramp that begins while the sensor is wrong by so many K (target: shows the set value) for secs around that pass; [(set value in use, vessel)] every 10 s for 10 min"""
    cold(r); filled(r, kg, temp, 60); r.run(35)
    if where != "start":
        r.start("Temp", temp if where == "new set value" else p1, 2, 60); r.run(120)
    if where == "restart":
        r.cmd("Temp", HOLD); r.run(20)
    add = 0.0 if wrong is None else p1 - r.g("U.Temp.T0") if target else wrong
    r.w("Pl.TtAdd", add)
    if secs > 0.1:
        r.run(secs / 2)
    if where == "new set value":
        r.w("U.Temp.Ph.P2", float(p2)); r.w("U.Temp.Ph.P1", float(p1)); r.run(0.1)
    elif where == "start":
        r.start("Temp", p1, p2, 60)
    else:
        r.cmd("Temp", RESTART)
    if secs > 0.1:
        r.run(secs / 2)
    r.w("Pl.TtAdd", 0.0)
    out = []
    for _ in range(60):
        r.run(10); out.append((r.g("U.Temp.SpU"), r.g("Pl.Tv")))
    return out, r.state("Temp")


def ramps(r, where, *what):
    for secs in (0.1, 2.0, FAR):
        twin, _ = begin(r, where, *what, secs=secs)
        for wrong, at in ((3.0, 0), (-3.0, 0), (10.0, 0), (-10.0, 0)) + (((0.0, 1),) if where == "restart" else ()):
            got, st = begin(r, where, *what, wrong, secs, bool(at))
            t = f"{'shows the set value' if at else f'{wrong:+g} K'} for {'one call' if secs < 1 else f'{secs:g} s'}"
            sp, tv = (beside([x[i] for x in got], [y[i] for y in twin]) for i in (0, 1))
            # after a hold the controller is at work all the time, so it answers a wrong reading for as long as it stands; and the middle one of 30 s is up to 0.5 K behind a ramp
            a, z = (1.0, 1.5) if where == "restart" and secs > 0.1 else (0.5, 0.5)
            r.check(t + ": set value in use, above and below the twin", f"<= {a:g} K", sp, max(sp[0], -sp[1]) <= a)
            r.check(t + ": vessel above and below the twin, 10 min", f"<= {z:g} K", tv, max(tv[0], -tv[1]) <= z)
            r.same(t + ": it works on", st, RUNNING)


def test_L1_S1(p):
    r = Rig(p, 1, "S1", "TEMP: the sensor is wrong when a heating ramp starts, 800 kg from 45 to 75 degC at 2 K/min, beside a twin")
    ramps(r, "start", 800, 45, 75, 2); r.done()


def test_L2_S2(p):
    r = Rig(p, 2, "S2", "TEMP: the sensor is wrong when a new set value comes, 800 kg from 75 to 35 degC at 0.5 K/min, beside a twin")
    ramps(r, "new set value", 800, 75, 35, 0.5); r.done()


def test_L3_S3(p):
    r = Rig(p, 3, "S3", "TEMP: the sensor is wrong when a ramp goes on after a hold, 300 kg from 45 to 75 degC at 2 K/min, beside a twin")
    ramps(r, "restart", 300, 45, 75, 2); r.done()


# --------------------------------------------------------------------------------------- inputs that nobody uses
def test_L1_S4(p):
    r = Rig(p, 1, "S4", "LocRem of the four motors written FALSE while they run: interlock and ABORT still stop them")
    filled(r, 400, 30, 40); r.start("Trf", 1); r.until(lambda: r.g("U.Trf.Seq.nStep") == 4, 60); r.run(5)
    r.w("U.Agi.Ag.M.LocRem", False); r.w("U.Trf.Pmp.LocRem", False)
    r.until(lambda: r.state("Trf") not in (RUNNING, RESTARTING), 400)
    low = [x for x in r.rec() if "Ag" in x[1] and x[2] < 128]
    r.same("transfer done; the agitator in the empty vessel", [r.state("Trf"), len(low), r.g("U.Cmd.Ag")], [COMPLETE, 0, False])
    for ph, bit, more in (("Agi", "Ag", ()), ("Trf", "Pump", ())):
        cold(r); filled(r, 400, 30, 40)
        if ph == "Trf":
            r.start("Trf", 1); r.until(lambda: r.g("U.Trf.Seq.nStep") == 4, 60); r.run(5)
        r.w("U.Agi.Ag.M.LocRem" if ph == "Agi" else "U.Trf.Pmp.LocRem", False); r.run(2)
        t0 = r.t; r.cmd(ph, ABORT); r.run(20)
        s = r.off_after([bit], t0)
        r.check(f"ABORT of {ph}: off after", "at most 1 s", s, s <= 1.0)
    cold(r); r.w("U.Clean", False); r.start("Cip", 0); r.until(lambda: r.g("U.Cip.Seq.nStep") == 3, 2000, 2); r.run(20)
    r.w("U.Cip.PmpS.LocRem", False); r.w("U.Cip.PmpR.LocRem", False); r.run(2)
    t0 = r.t; r.cmd("Cip", ABORT); r.run(20)
    s = r.off_after(["SupPump", "RetPump"], t0)
    r.check("ABORT of Cip: both pumps off after", "at most 1 s", s, s <= 1.0)
    r.done()


def test_L2_S5(p):
    r = Rig(p, 2, "S5", "Tt.Sim written TRUE in the middle of a ramp, 800 kg to 75 degC: the controller and the trip go on with the real temperature")
    for sim in (0.0, 50.0):
        cold(r); filled(r, 800, 50, 60); r.start("Temp", 75, 1, 60); r.run(300)
        r.w("U.Temp.Tt.SimVal", sim); r.w("U.Temp.Tt.Sim", True)
        top = 0.0
        for _ in range(200):
            r.run(20); top = max(top, r.g("Pl.Tv"))
            if top > 97:
                break
        r.check(f"SimVal {sim:g}: hottest in 67 min", "< 76.5 degC", top, top < 76.5)
        r.near(f"SimVal {sim:g}: the block sees", r.g("U.Temp.T0"), r.g("Pl.Tv"), 1.0)
    r.done()


def test_L3_S6(p):
    r = Rig(p, 3, "S6", "Ct.Sim and Tr.Sim written TRUE in a cleaning: the steps take as long as without")

    def cip(write):
        cold(r); r.w("U.Clean", False); r.start("Cip", 0)
        when, last = {}, None
        while r.state("Cip") in (RUNNING, RESTARTING) and r.t < 9000:
            r.run(2); n = r.g("U.Cip.nAt")
            if n != last:
                last = n; when[n] = r.t
                if write and n in (2, 3):
                    r.w("U.Cip.Tr.SimVal", 74.0); r.w("U.Cip.Tr.Sim", True); r.w("U.Cip.Ct.SimVal", 0.0); r.w("U.Cip.Ct.Sim", True)
        when["end"] = r.t
        return when, r.state("Cip"), r.g("Pl.Cond")
    (a, _, _), (z, st, cond) = cip(False), cip(True)
    r.same("COMPLETE", st, COMPLETE)
    r.same("the same steps", list(z), list(a))
    for k in a:
        r.near(f"step {k}: begins at", z.get(k, 0), a[k], 10)
    r.check("conductivity in the return at the end", "< 1 mS/cm", cond, cond < 1.0)
    r.done()


def unused():
    """every input of a block of the library, and of a phase, that no operator may set: names below the unit"""
    fb = check.blocks(check.LIB + check.OWN)
    names = []

    def walk(at, typ):
        for name, t in fb[typ][2].items():
            if t in ("LibMotor", "LibValve", "LibAnalog", "LibPid", "FB_PHASE", "FB_CTLVALVE", "FB_VSD"):
                names.extend(f"{at}.{name}.{x}" for x in dict.fromkeys(fb[t][1]) if x not in check.OPER[t].split() + ["TS", "Tm", "Evt"])
            if t in fb and t != "FB_PHASE" and not t.startswith("Lib"):
                walk(f"{at}.{name}", t)
    walk("U", "FB_UNIT")
    never = (".DoseB", ".DoseA.Pmp", ".DoseC.XvC", ".DoseC.XvF")   # B is built as A is; a line with valves never calls its pump block, one with a pump never its valve blocks
    return [n for n in names if not any(x in n for x in never) and not n.endswith(".Unit")]


def test_L4_S7(p):
    r = Rig(p, 4, "S7", "every input of the devices, phases and the controller that is no operator's, written once: after a pass it is what it was")
    filled(r, 400, 40, 60); r.start("Temp", 45, 1, 60); r.run(30)
    names, kept, gone, n = unused(), [], [], 0
    for x in names:
        try:
            was = r.g(x)
        except Exception:                                      # an input of a type that is not served
            gone.append(x); continue
        new = (not was) if isinstance(was, bool) else was + 17
        r.w(x, new); r.run(0.2); n += 1
        got = r.g(x)
        if got == new or (isinstance(new, float) and abs(got - new) < 0.01):
            kept.append(f"{x}: {was} -> {got}")
            r.w(x, was)
    r.check("inputs written", "more than 500", n, n > 500)
    r.same("not served", gone, [])
    r.same("inputs that kept what was written", kept, [])
    r.done()


# ---------------------------------------------------------------------------------------------------- one reading
def test_L1_S8(p):
    r = Rig(p, 1, "S8", "one wrong reading of the scale: while a dose settles, in the feed, and while the agitator works at 140 kg")
    for line, kg, tol, wrong in (("DoseA", 100, 0.45, 9.0), ("DoseA", 100, 0.45, -9.0), ("DoseC", 5, 0.12, 9.0), ("DoseC", 5, 0.12, -9.0)):
        for at in ((1.8, 2.4, 2.8) if line == "DoseA" else (3.5, 4.5, 5.5)):
            cold(r); r.start(line, kg, 0)
            r.until(lambda: r.g(f"U.{line}.Seq.nStep") == 4, 300, 0.1); r.run(at)
            r.w("Pl.WJump", wrong); r.run(0.1); r.w("Pl.WJump", 0.0)
            r.until(lambda: r.state(line) not in (RUNNING, RESTARTING) or r.g(f"U.{line}.Ph.Decision") > 0, 200)
            r.run(5)
            r.near(f"{line}, {wrong:+g} kg, {at:g} s into the settling: booked", r.g(f"U.{line}.KgEnd"), r.g("Pl.Mass"), tol)
    for wrong in (50.0, -50.0, 600.0):
        cold(r); r.start("DoseA", 300, 0); r.until(lambda: r.g("U.DoseA.Net") > 100, 100)
        r.w("Pl.WJump", wrong); r.run(0.1); r.w("Pl.WJump", 0.0)
        r.until(lambda: r.state("DoseA") not in (RUNNING, RESTARTING), 300)
        r.same(f"in the coarse feed {wrong:+g} kg: COMPLETE, never held", r.ph("DoseA", "State", "Holds"), [COMPLETE, 0])
        r.near(f"in the coarse feed {wrong:+g} kg: true content", r.g("Pl.Mass"), 300, 1.8)
    cold(r); filled(r, 160, 30, 40); r.w("Pl.Mass", 134.0); r.run(20)
    r.w("Pl.WJump", -134.0); r.run(0.1); r.w("Pl.WJump", 0.0); r.run(5)
    r.same("the agitator at 134 kg, one reading of 0: it works on", r.state("Agi"), RUNNING)
    r.done()


BLIP = dict(OutZso=0, OutZsc=1, AcZsc=2, AfZsc=3, R1Zso=4, R1Zsc=5, R2Zsc=6, RetZso=7, RetZsc=8, SupZso=9, SupZsc=10, RetRun=11, SupRun=12, PmpRun=13, CoolPos=14, SteamZsc=15, HeatPos=16, BcZsc=17)


def test_L2_S9(p):
    r = Rig(p, 2, "S9", "one limit switch or running feedback shows the opposite for one call and for 0.5 s: no hold, no pump off and on; an interlock for 3 s holds")

    def dose():
        cold(r); r.start("DoseA", 300, 0); r.until(lambda: r.g("U.DoseA.Net") > 60, 100)

    def trf():
        cold(r); r.w("Pl.Mass", 500.0); r.run(15); r.start("Trf", 1); r.until(lambda: r.g("U.Trf.Seq.nStep") == 4, 60); r.run(10)

    def cip():
        cold(r); r.w("U.Clean", False); r.start("Cip", 0); r.until(lambda: r.g("U.Cip.Seq.nStep") == 3, 2000, 2); r.run(20)

    def temp():
        cold(r); filled(r, 400, 40, 60); r.start("Temp", 60, 2, 10); r.run(120)
    plan = ((dose, "DoseA", ("OutZsc", "BcZsc", "SupZsc", "RetZsc"), {"CA", "FA"}), (trf, "Trf", ("OutZso", "R1Zso", "RetZsc"), {"Pump"}),
            (cip, "Cip", ("OutZso", "RetZso", "SupZso", "RetRun"), {"SupPump", "RetPump", "Sup", "Ret"}), (temp, "Temp", ("CoolPos",), {"Steam"}))
    for make, ph, signals, bits in plan:
        for s in signals:
            make()
            for secs in (0.1, 0.5):
                t0 = r.t; r.w("Pl.Blip", 1 << BLIP[s]); r.run(secs); r.w("Pl.Blip", 0); r.run(12)
                lost = [x[1] & bits for x in r.rec() if x[0] >= t0 and not bits <= x[1]]
                r.same(f"{ph}: {s} for {secs:g} s: state, outputs that went off", [r.state(ph), sorted(set().union(*({"any"} for _ in lost)))], [RUNNING, []])
    for make, ph, s in ((dose, "DoseA", "OutZsc"), (trf, "Trf", "RetZsc")):
        make(); r.w("Pl.Blip", 1 << BLIP[s]); r.run(3); r.w("Pl.Blip", 0); r.run(12)
        r.same(f"{ph}: {s} for 3 s: HELD, interlock", r.ph(ph, "State", "HoldCause"), [HELD, 8])
    dose(); r.cmd("DoseA", HOLD); r.run(20)
    r.w("Pl.Blip", 1 << BLIP["AcZsc"]); r.run(0.1); r.w("Pl.Blip", 0); r.run(0.2); r.cmd("DoseA", RESTART); r.run(1)
    r.same("a closed limit missing for one call in a hold: RESTART is not refused, nothing is booked by hand", [r.state("DoseA"), r.g("U.DoseA.Ph.WgHand")], [RESTARTING, 0.0])
    cold(r); r.w("U.Clean", True); r.w("U.CleanAt", r.t); r.run(1)
    for s in ("AcZsc", "SupRun"):
        r.w("Pl.Blip", 1 << BLIP[s]); r.run(0.1); r.w("Pl.Blip", 0); r.run(1)
        r.same(f"an empty clean vessel, {s} for one call: clean, not soiled", [r.g("U.Clean"), r.g("U.Soiled")], [True, False])
    r.done()


# ------------------------------------------------------------------------------------------------------- one press
def test_L3_S10(p):
    """The unit of the pages: its clock stands, the pages work on, so two presses surely fall between two passes of the unit"""
    r = Rig(p, 3, "S10", "pages: ABORT and at once another key, HOLD and at once ACK, between two passes of the unit: the ABORT and the HOLD come through")
    g, w = p.get, p.write

    def go(secs):
        to = g("G.Clock.Tm.MT") + secs; w("G.Clock.RunTo", to)
        while g("G.Clock.Tm.MT") < to - 0.05:
            time.sleep(0.02)
    try:
        w("G.Clock.Step", True)
        for first, then, want in ((ABORT, ACK, (ABORTING, ABORTED)), (ABORT, HOLD, (ABORTING, ABORTED)), (HOLD, ACK, (HOLDING, HELD)), (STOP, ACCEPT, (STOPPING, STOPPED))):
            w("G.Cold", True); p.wait("G.Cold", False, 10); w("G.Clock.Step", True); w("G.Clock.RunTo", 0.0); go(3)
            w("G.U.DoseA.Ph.P1", 300.0); w("G.U.DoseA.Ph.P2", 0.0); w("G.U.DoseA.Ph.OpCmd", START); go(30)
            r.same("the dose runs", g("G.U.DoseA.Ph.State"), RUNNING)
            if first in (ABORT, STOP):
                w("G.V.OpEnd", 1 + (100 if first == STOP else 0))
            else:
                w("G.V.AskPh", 1); w("G.U.DoseA.Ph.OpCmd", HOLD)
            time.sleep(0.1)
            for _ in range(20):                                # AskPh is worked out five times a second: some of these hit it
                w("G.V.AskPh", 1); w("G.V.PhCmd", then)
            time.sleep(0.1); go(1)
            r.check(f"command {first}, then {then}", f"state in {want}", g("G.U.DoseA.Ph.State"), g("G.U.DoseA.Ph.State") in want)
        n = g("G.nCycle")
        for v in (32000, -32000, 8, 0):                        # a number that ends in an array index
            for _ in range(20):
                w("G.V.AskPh", v); w("G.V.PhCmd", ACK)
            for x in (32000, -32000, 120):
                w("G.V.OpEnd", x)
        time.sleep(0.3)
        r.check("32000 and -32000 into AskPh and OpEnd: the PLC runs", "more cycles", g("G.nCycle") - n, g("G.nCycle") > n)
    finally:
        w("G.Cold", True); p.wait("G.Cold", False, 10); w("G.Clock.Step", False)
    r.done()


def test_L4_S11(p):
    r = Rig(p, 4, "S11", "the number of the control recipe written 0, 3 and 32000 in a batch LIGHT-BLEND: the batch goes on with its own; its own number spoilt: held")
    b.load(r, 2); b.pcmd(r, START); r.until(lambda: r.g("U.DoseA.Net") > 60, 100)
    seen, todo = [], [0, 3, 32000]
    while b.ps(r) in (RUNNING, RESTARTING) and r.t < 6000:
        i = r.g("U.Proc.iS")
        if i not in seen:
            seen.append(i)
            if todo:
                r.w("U.Rcp.nCtl", todo.pop(0))
        r.run(5)
    q = b.report(r)
    r.check("COMPLETE, every step done, 600 kg", "5, all, 600 +- 5", [b.ps(r), [s["Done"] for s in q["steps"]], q["Mass"]], b.ps(r) == COMPLETE and all(s["Done"] for s in q["steps"]) and abs(q["Mass"] - 600) < 5)
    cold(r); b.load(r, 2); b.pcmd(r, START); r.until(lambda: r.g("U.DoseA.Net") > 60, 100)
    r.w("U.Proc.nRc", 32000); r.run(15)
    r.same("its own number spoilt: batch HELD, cause 13; the dose is held too", [b.ps(r), r.g("U.Proc.Ph.HoldCause"), r.state("DoseA")], [HELD, 13, HELD])
    b.pcmd(r, ABORT); r.run(30)
    r.same("it can be ended", b.ps(r), ABORTED)
    r.done()


# --------------------------------------------------------------------------------------------------- what it costs
def heat(r, event=None):
    """800 kg from 45 to 75 degC at 1 K/min; 10 min into it the event, 60 s later the operator acknowledges and restarts. [(output, vessel)] every 10 s for 40 min"""
    cold(r); filled(r, 800, 45, 60); r.run(35); r.start("Temp", 75, 1, 60); at = r.t; r.run(600)
    st = None
    if event:
        event(); st = r.ph("Temp", "State", "HoldCause")
    r.run(at + 660 - r.t)
    if event:
        for ph in ("Agi", "Temp"):
            r.cmd(ph, ACK)
        r.w("U.Agi.Ag.M.OpReset", True); r.run(1)
        if r.state("Agi") == HELD:
            r.cmd("Agi", RESTART)
        r.until(lambda: r.g("U.Agi.Ok20"), 30, 0.5); r.cmd("Temp", RESTART)
    r.run(at + 700 - r.t)                                      # the same times after the start of the ramp in every run
    out = []
    for _ in range(240):
        r.run(10); out.append((r.g("U.Temp.Tic.Out"), r.g("Pl.Tv"), r.t - at))
    return out, st, r.state("Temp")


def test_L3_S12(p):
    r = Rig(p, 3, "S12", "TEMP: what a hold with the heating off for a minute costs: the agitator's feedback missing for 0.5, 0.9, 1.5 s; one and two readings of 96 degC")

    def mute(secs):
        def f():
            r.w("Pl.AgMute", True); r.run(secs); r.w("Pl.AgMute", False); r.run(1)
        return f

    def hot(secs):
        def f():
            r.w("Pl.TtAdd", 96.0 - r.g("U.Temp.T0")); r.run(secs); r.w("Pl.TtAdd", 0.0); r.run(1)
        return f
    twin, _, _ = heat(r)
    for text, f, want in (("feedback missing 0.5 s", mute(0.5), RUNNING), ("feedback missing 0.9 s", mute(0.9), RUNNING), ("feedback missing 1.5 s", mute(1.5), HELD), ("one reading of 96 degC", hot(0.1), RUNNING), ("two readings of 96 degC", hot(0.2), HELD)):
        got, st, end = heat(r, f)
        y = [min(twin, key=lambda z: abs(z[2] - x[2])) for x in got]
        out, (hot_, cold_) = max(abs(x[0] - z[0]) for x, z in zip(got, y)), beside([x[1] for x in got], [z[1] for z in y])
        tv = max(hot_, -cold_)
        secs = 10 * sum(abs(x[0] - z[0]) > 1 for x, z in zip(got, y))
        r.same(f"{text}: state", st[0], want)
        if want == RUNNING:
            r.check(f"{text}: output, vessel above and below the twin", "<= 1 % and 0.3 K", [out, hot_, cold_], out <= 1.0 and tv <= 0.3)
        else:
            r.check(f"{text}, restarted after 60 s: output, s with more than 1 %, vessel above and below the twin", "measured; it works again, less than 6 K off", [out, secs, hot_, cold_], tv < 6.0 and end == RUNNING)
    r.done()


def test_L4_S13(p):
    r = Rig(p, 4, "S13", "the fine valve of A hangs open for 3 to 8 s at the end of a dose of 300 kg, then shuts: the weight is taken when it has come to rest, what is booked is in the vessel")
    worst = 0.0
    for secs in (3.0, 4.0, 5.0, 6.0, 8.0):
        cold(r); r.start("DoseA", 300, 0); r.until(lambda: r.g("U.DoseA.Seq.nStep") == 3, 200, 0.2); r.run(1)
        r.w("Pl.VF[1].Stuck", 2); r.until(lambda: r.g("U.DoseA.Seq.nStep") == 4, 100, 0.1); r.run(secs); r.w("Pl.VF[1].Stuck", 0)
        r.until(lambda: r.state("DoseA") not in (RUNNING, RESTARTING) or r.g("U.DoseA.Ph.Decision") > 0, 100)
        e, st = r.g("U.DoseA.KgEnd"), r.state("DoseA"); r.run(15)
        if secs == 8.0:
            r.same("8 s: the valve's own alarm holds the dose, nothing is booked yet", [st in (HOLDING, HELD), e], [True, 0.0])
        else:
            worst = max(worst, abs(r.g("Pl.Mass") - e))
        r.notes.append(f"{secs:g} s: state {st}, booked {e:.2f} kg, in the vessel {r.g('Pl.Mass'):.2f} kg")
    r.check("3 to 6 s: booked beside what is in the vessel, at most", "< 0.3 kg", worst, worst < 0.3)
    r.done()


def test_L4_S14(p):
    """LibPid starts without a bump: it works its integral out from the ONE measured value of the call in which it is let go. So the phase lets it go only when the value stands"""
    r = Rig(p, 4, "S14", "TEMP: the sensor 10 K wrong in the very call in which the controller is let go, after a hold with the heating off and at the start of the soak; 5 s later for comparison")

    def curve(make, late, wrong):
        make()
        r.run(late) if late else None
        r.w("Pl.TtAdd", wrong); r.run(0.1); r.w("Pl.TtAdd", 0.0)
        out = []
        for _ in range(120):
            r.run(10); out.append((r.g("U.Temp.Tic.Out"), r.g("Pl.Tv")))
        return out

    def hold():
        cold(r); filled(r, 800, 45, 60); r.run(35); r.start("Temp", 75, 1, 60); r.run(600)
        r.w("Pl.AgMute", True); r.run(2); r.w("Pl.AgMute", False); r.run(30)
        r.same("held, the controller is off", [r.state("Temp"), r.g("U.Temp.Ctl")], [HELD, False])
        r.w("U.Agi.Ag.M.OpReset", True); r.cmd("Agi", ACK); r.cmd("Agi", RESTART); r.until(lambda: r.g("U.Agi.Ok20"), 30, 0.1)
        r.cmd("Temp", ACK); r.run(5)
        r.w("U.Temp.Ph.OpCmd", RESTART)                       # it is let go in the next pass

    def soak():
        cold(r); filled(r, 800, 45, 60); r.run(35); r.start("Temp", 50, 2, 60); r.run(140)
        r.until(lambda: r.g("U.Temp.Seq.nStep") == 2, 2000, 0.1)   # in this pass the integral was taken away; it is let go in the next one
    for text, make in (("after a hold", hold), ("start of the soak", soak)):
        twin = curve(make, 0, 0.0)
        for late, wrong in ((0, 10.0), (0, -10.0), (5.0, 10.0)):
            got = curve(make, late, wrong)
            out = max(abs(a[0] - b[0]) for a, b in zip(got, twin)); v = beside([a[1] for a in got], [b[1] for b in twin]); tv = max(v[0], -v[1])
            secs = 10 * sum(abs(a[0] - b[0]) > 5 for a, b in zip(got, twin))
            r.check(f"{text}, {wrong:+g} K {'in that call' if not late else f'{late:g} s later'}: output, s with more than 5 %, vessel above and below the twin", "<= 60 s, 0.5 K", [out, secs] + v, secs <= 60 and tv <= 0.5)
    r.done()


def test_L2_S15(p):
    r = Rig(p, 2, "S15", "TEMP: where the output starts, 800 kg from 45 to 75 degC: first start of all, after a phase at 15 degC, after a phase at 85 degC, after a hold with the heating off")
    for text, before in (("first start of all", None), ("after a phase at 15 degC", 15), ("after a phase at 85 degC", 85), ("after a hold with the heating off", 0)):
        cold(r); filled(r, 800, 45, 60); r.run(35)
        if before:
            r.start("Temp", before, 2, 60); r.run(60); r.cmd("Temp", STOP); r.until(lambda: r.state("Temp") == STOPPED, 30); r.to_idle("Temp")
            r.w("Pl.Tv", 45.0); r.w("Pl.TSens", 45.0); r.w("Pl.JHeat", 0.0); r.w("Pl.JCool", 0.0); r.run(40)
        r.start("Temp", 75, 2, 60)
        if before == 0:
            r.run(300); r.w("Pl.AgMute", True); r.run(2); r.w("Pl.AgMute", False); r.run(120)
            r.w("U.Agi.Ag.M.OpReset", True); r.cmd("Agi", ACK); r.cmd("Agi", RESTART); r.until(lambda: r.g("U.Agi.Ok20"), 30, 0.1)
            r.cmd("Temp", ACK); r.run(1); r.cmd("Temp", RESTART)
        r.until(lambda: r.state("Temp") == RUNNING, 30, 0.1); r.run(1)
        t0, low, u = r.g("Pl.Tv"), 999.0, r.g("U.Temp.Tic.Out")
        r.check(f"{text}: output 1 s later (50 = neither heating nor cooling)", "50 +- 7 %", u, abs(u - 50) <= 7)
        for _ in range(30):
            r.run(10); low = min(low, r.g("Pl.Tv"))
        r.check(f"{text}: the vessel falls by", "< 0.3 K", t0 - low, t0 - low < 0.3)
        r.check(f"{text}: higher after 5 min by", "> 2 K", r.g("Pl.Tv") - t0, r.g("Pl.Tv") - t0 > 2)
    r.done()
