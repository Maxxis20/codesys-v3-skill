"""opcua.py <host> --bench test phase_tests.py [_L1_ ...] : AGITATE, TEMP, TRANSFER, CIP and the interlocks between them. tests.sh runs the lanes side by side."""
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


def filled(r, kg, temp, speed=None):
    """content set directly, agitator running"""
    r.w("Pl.Mass", float(kg)); r.w("Pl.Tv", float(temp)); r.w("Pl.TSens", float(temp))
    r.run(8)
    if speed:
        r.start("Agi", speed, 0)
        r.until(lambda: r.g("U.Agi.Spd") > speed - 1, 30)
    r.until(lambda: r.g("U.Temp.nT") >= 16, 20)               # TEMP takes no START before that


def watch(r, secs, step=10):
    """(time, vessel, set value in use, step, soak) every step seconds"""
    out = []
    for _ in range(int(secs / step)):
        r.run(step)
        out.append((r.t, r.g("U.Temp.T0"), r.g("U.Temp.SpU"), r.g("U.Temp.Seq.nStep"), r.g("U.Temp.rSoak")))
    return out


def test_L1_T9(p):
    r = Rig(p, 1, "T9", "600 kg from 25 to 75 degC at 1 K/min, soak 10 min, a disturbance in it")
    filled(r, 600, 25, 60)
    t0 = r.t
    r.start("Temp", 75, 1, 10)
    r.run(1)
    log = []
    while r.g("U.Temp.Seq.nStep") == 1 and r.t - t0 < 5000:
        log += watch(r, 10)
    lag = [abs(x[1] - x[2]) for x in log if x[0] - t0 > 300 and x[3] == 1]
    r.check("the ramp took", "50 min +- 3 min", (r.t - t0) / 60, abs((r.t - t0) / 60 - 50) <= 3)
    r.check("largest distance to the ramp after 5 min", "<= 2 K", max(lag), max(lag) <= 2)
    r.until(lambda: r.g("U.Temp.rSoak") > 120, 1500, 5)
    r.w("Pl.Disturb", 150.0)
    out = r.until(lambda: abs(r.g("U.Temp.T0") - 75) > 1.0, 400, 1)
    r.run(1)
    a = r.g("U.Temp.rSoak"); r.run(20); b = r.g("U.Temp.rSoak")
    r.check("out of the band by 150 kW", "the soak time stands", [out, a, b], out is not None and a == b)
    r.w("Pl.Disturb", 0.0)
    r.until(lambda: r.g("U.Temp.rSoak") > b + 5, 3000, 1)
    r.check("back in the band", "it goes on from there", r.g("U.Temp.rSoak") - b, 0 < r.g("U.Temp.rSoak") - b < 10)
    r.until(lambda: r.state("Temp") == COMPLETE, 3000, 5)
    r.check("end", "COMPLETE, soak 600 s", [r.state("Temp"), r.g("U.Temp.rSoak")], r.state("Temp") == COMPLETE and abs(r.g("U.Temp.rSoak") - 600) < 1)
    r.check("passes with steam and cooling water together", "0", r.g("Pl.nBoth"), r.g("Pl.nBoth") == 0)
    r.notes.append(f"highest temperature {max(x[1] for x in log):.2f}")
    r.done()


def test_L2_T10(p):
    r = Rig(p, 2, "T10", "HOLD in minute 4 of the soak, 2 min, RESTART")
    filled(r, 600, 73, 60)
    r.start("Temp", 75, 1, 10)
    r.until(lambda: r.g("U.Temp.rSoak") >= 240, 3000, 1)
    r.cmd("Temp", HOLD); r.run(1)
    a, sp = r.g("U.Temp.rSoak"), r.g("U.Temp.SpU")
    r.run(119)
    r.check("HELD for 2 min", "soak and set value stand", [r.state("Temp"), r.g("U.Temp.rSoak") - a, r.g("U.Temp.SpU") - sp], r.state("Temp") == HELD and r.g("U.Temp.rSoak") == a and r.g("U.Temp.SpU") == sp)
    r.check("the controller keeps the temperature", "75 +- 1 degC", r.g("U.Temp.T0"), abs(r.g("U.Temp.T0") - 75) <= 1)
    t0 = r.t
    r.cmd("Temp", RESTART)
    r.until(lambda: r.state("Temp") == COMPLETE, 1500, 1)
    r.check("soak ends after RESTART", "360 +- 10 s", r.entered(5, COMPLETE, t0) - t0, abs(r.entered(5, COMPLETE, t0) - t0 - 360) <= 10)
    r.done()


def test_L3_T11(p):
    r = Rig(p, 3, "T11", "agitator: 150 and 130 kg; its trip while heating")
    filled(r, 100, 20)
    r.start("Agi", 60, 0)
    r.check("START at 100 kg", "refused 105", [r.state("Agi"), r.g("U.Agi.Ph.Refused")], [r.state("Agi"), r.g("U.Agi.Ph.Refused")] == [0, 105])
    r.w("Pl.Mass", 400.0); r.run(8)
    r.start("Agi", 60, 0); r.run(10)
    a = r.g("U.Agi.Spd")
    r.w("U.Agi.Ph.P1", 30.0); r.run(5)
    r.check("new speed while it runs", "60, then 30 %", [a, r.g("U.Agi.Spd")], abs(a - 60) < 1 and abs(r.g("U.Agi.Spd") - 30) < 1)
    r.w("U.Agi.Ph.P1", 60.0); r.run(5)
    r.start("Temp", 60, 2, 0)
    r.until(lambda: r.g("Pl.HeatV") > 0.3, 120)
    t0 = r.t
    r.w("Pl.AgTrip", True)
    r.run(1)
    h = [r.g("U.Cmd.Steam"), r.g("U.Cmd.Heat")]
    r.run(12)
    r.check("agitator trip: heating", "shut within 1 s", h, h == [False, 0.0])
    r.check("AGITATE and TEMP", "both HELD, causes 4 and 8", [r.state("Agi"), r.g("U.Agi.Ph.HoldCause"), r.state("Temp"), r.g("U.Temp.Ph.HoldCause")],
            [r.state("Agi"), r.g("U.Agi.Ph.HoldCause"), r.state("Temp"), r.g("U.Temp.Ph.HoldCause")] == [3, 4, 3, 8])
    r.w("Pl.AgTrip", False); r.w("U.Agi.Ag.M.OpReset", True); r.run(1)
    r.cmd("Agi", RESTART); r.cmd("Temp", RESTART); r.run(9)
    r.check("trip gone, reset, RESTART of both", "both RUNNING", [r.state("Agi"), r.state("Temp")], [r.state("Agi"), r.state("Temp")] == [1, 1])
    r.cmd("Temp", ABORT); r.run(12); r.to_idle("Temp")
    for kg in range(400, 120, -5):
        r.w("Pl.Mass", float(kg)); r.run(2)
        if r.state("Agi") != RUNNING:
            break
    r.run(10)
    r.check("weight falls", "stops between 131 and 120 kg", [kg, r.state("Agi"), r.g("U.Agi.Spd")], 120 <= kg <= 131 and r.state("Agi") == STOPPED and r.g("U.Agi.Spd") == 0)
    r.done()


def test_L4_T12(p):
    r = Rig(p, 4, "T12", "steam shut-off and control valve both stuck open")
    filled(r, 300, 68, 60)
    r.start("Temp", 70, 1, 60)
    r.until(lambda: r.g("U.Temp.Seq.nStep") == 2, 900, 5)
    r.w("Pl.VSt.Stuck", 2); r.w("Pl.HeatStuck", 2)
    t0 = r.t
    sp = r.g("U.Temp.SpU")
    a = r.until(lambda: r.g("U.Temp.Hot"), 3000, 1)
    r.check("alarm", "at set value + 5 K", [sp, r.g("U.Temp.T0")], a is not None and abs(r.g("U.Temp.T0") - sp - 5) < 0.3)
    b = r.until(lambda: r.g("U.Temp.Trip"), 6000, 1)
    r.check("trip", "at 95 degC", r.g("U.Temp.T0"), b is not None and 94.9 <= r.g("U.Temp.T0") <= 95.5)
    r.run(3)
    r.check("commands", "steam shut; cooling waits, heating is not proven closed", [r.g("U.Cmd.Steam"), r.g("U.Cmd.Heat"), r.g("U.Cmd.Cool")], [r.g("U.Cmd.Steam"), r.g("U.Cmd.Heat"), r.g("U.Cmd.Cool")] == [False, 0.0, 0.0])
    r.w("Pl.VSt.Stuck", 0)
    r.run(8)
    r.check("shut-off comes free", "cooling opens", [r.g("U.Cmd.Cool"), r.g("Pl.CoolV")], r.g("U.Cmd.Cool") == 100 and r.g("Pl.CoolV") > 0.9)
    r.check("TEMP", "HELD, the trip is logged", [r.state("Temp"), len([e for e in r.events(t0, 5, 9) if e[3] == 10])], r.state("Temp") == HELD and len([e for e in r.events(t0, 5, 9) if e[3] == 10]) == 1)
    r.cmd("Temp", RESTART); r.run(12)
    r.check("RESTART while tripped", "HELD again, cause 10", [r.state("Temp"), r.g("U.Temp.Ph.HoldCause")], [r.state("Temp"), r.g("U.Temp.Ph.HoldCause")] == [3, 10])
    r.check("passes with steam and cooling water together", "0", r.g("Pl.nBoth"), r.g("Pl.nBoth") == 0)
    r.done()


def test_L4_T20(p):
    r = Rig(p, 4, "T20", "heating and cooling by hand at the same time")
    filled(r, 400, 50, 60)
    for d in ("TcvC", "TcvH", "XvSt"):
        r.w(f"U.Temp.{d}.OpMode", 1)
    r.run(1)
    r.w("U.Temp.TcvH.OpPos", 50.0); r.w("U.Temp.XvSt.OpOpen", True); r.w("U.Temp.TcvC.OpPos", 50.0)
    r.run(15)
    a = [r.g("U.Temp.TcvC.Pos"), r.g("U.Temp.TcvH.Pos"), r.g("U.Temp.XvSt.OpenCmd")]
    r.check("all three opened in one pass", "one side only", a, not (a[0] > 0 and a[1] > 0 and a[2]))
    for _ in range(6):
        r.w("U.Temp.TcvC.OpPos", 60.0); r.run(0.3); r.w("U.Temp.TcvH.OpPos", 60.0); r.w("U.Temp.XvSt.OpOpen", True); r.run(0.7)
        r.w("U.Temp.TcvC.OpPos", 0.0); r.run(2); r.w("U.Temp.TcvH.OpPos", 60.0); r.w("U.Temp.XvSt.OpOpen", True); r.run(4)
    r.check("passes with steam and cooling water together", "0", r.g("Pl.nBoth"), r.g("Pl.nBoth") == 0)
    r.check("refusals are logged", ">= 1", len([e for e in r.events(0, None, 7)]), len(r.events(0, None, 7)) >= 1)
    r.done()


def test_L3_X3(p):
    r = Rig(p, 3, "X3", "transfer: whole, with a hold, dry run, no room")
    filled(r, 300, 20)
    r.start("Trf", 1)
    r.until(lambda: r.g("U.Trf.Seq.nStep") == 4, 60)
    r.run(20)
    t0 = r.t
    r.cmd("Trf", HOLD); r.run(12)
    m = r.rec()
    pump = next(e[0] for e in m if e[0] >= t0 and "Pump" not in e[1])
    out = next(e[0] for e in m if e[0] >= t0 and "Out" not in e[1])
    r.check("HOLD", "pump off first, then the outlet; HELD", [pump - t0, out - t0, r.state("Trf")], pump < out and r.state("Trf") == HELD)
    r.cmd("Trf", RESTART)
    r.until(lambda: r.state("Trf") == COMPLETE, 400)
    r.check("end", "COMPLETE, < 5 kg left, all in P1", [r.state("Trf"), r.g("Pl.Mass"), r.g("Pl.Tank1")], r.state("Trf") == COMPLETE and r.g("Pl.Mass") < 5 and r.g("Pl.Tank1") > 295)
    r.to_idle("Trf"); r.w("Pl.Mass", 300.0); r.run(8)
    r.w("Pl.PmpDry", True)
    r.start("Trf", 2)
    r.until(lambda: r.state("Trf") == HELD, 120)
    r.run(3)
    r.check("nothing flows", "HELD, cause 9, pump off", [r.state("Trf"), r.g("U.Trf.Ph.HoldCause"), r.g("U.Cmd.Pump")], [r.state("Trf"), r.g("U.Trf.Ph.HoldCause"), r.g("U.Cmd.Pump")] == [3, 9, False])
    r.cmd("Trf", ABORT); r.run(12); r.to_idle("Trf")
    r.w("Pl.Tank2", 2800.0); r.run(30)
    r.start("Trf", 2)
    r.check("no room", "refused 106", [r.state("Trf"), r.g("U.Trf.Ph.Refused")], [r.state("Trf"), r.g("U.Trf.Ph.Refused")] == [0, 106])
    r.done()


def test_L2_T21(p):
    r = Rig(p, 2, "T21", "cleaning of the empty vessel; the clean flag runs out")
    r.start("Cip", 0)
    s = {}
    t0 = r.t
    while r.state("Cip") == RUNNING and r.t - t0 < 9000:
        r.run(10); s.setdefault(r.g("U.Cip.nAt"), round(r.t - t0))
    r.check("steps", "1 2 3 5 6, no acid", s, [k for k in s if k] == [1, 2, 3, 5, 6])
    r.check("end", "COMPLETE and clean", [r.state("Cip"), r.g("U.Clean")], r.state("Cip") == COMPLETE and r.g("U.Clean"))
    r.check("conductivity and rest", "< 0.2 mS/cm, < 5 kg", [r.g("U.Cip.Ct.Pv"), r.g("Pl.Mass")], r.g("U.Cip.Ct.Pv") < 0.2 and r.g("Pl.Mass") < 5)
    r.to_idle("Cip")
    r.w("U.CleanHrs", 0.05); r.run(10)
    a = r.g("U.Clean"); r.run(180)
    r.check("clean for 0.05 h", "still, then expired", [a, r.g("U.Clean")], a and not r.g("U.Clean"))
    r.done()


def test_L2_T22(p):
    r = Rig(p, 2, "T22", "CIP with 20 kg in the vessel; TRANSFER while CIP owns the outlet")
    filled(r, 20, 20)
    r.start("Cip", 0)
    r.check("CIP at 20 kg", "refused 107", [r.state("Cip"), r.g("U.Cip.Ph.Refused")], [r.state("Cip"), r.g("U.Cip.Ph.Refused")] == [0, 107])
    r.w("Pl.Mass", 0.0); r.run(10)
    r.start("Cip", 0); r.run(30)
    r.start("Trf", 1); r.run(20)
    r.check("TRANSFER", "RUNNING, waits, route is CIP's, its valves shut", [r.state("Trf"), r.g("U.Trf.Waiting"), r.g("U.Route"), r.g("U.Cmd.P1")], [r.state("Trf"), r.g("U.Trf.Waiting"), r.g("U.Route"), r.g("U.Cmd.P1")] == [1, True, 2, False])
    r.start("DoseA", 300, 0)
    r.check("a dose during CIP", "refused 108", [r.state("DoseA"), r.g("U.DoseA.Ph.Refused")], [r.state("DoseA"), r.g("U.DoseA.Ph.Refused")] == [0, 108])
    r.cmd("Cip", ABORT); r.run(120)
    r.check("CIP aborted, its liquid still inside", "TRANSFER goes on waiting, no way to a product tank", [r.state("Cip"), r.state("Trf"), r.g("U.Trf.Waiting"), r.g("U.Route"), r.g("Pl.Tank2")],
            [r.state("Cip"), r.state("Trf"), r.g("U.Trf.Waiting"), r.g("U.Route")] == [9, 1, True, 0])
    r.w("U.Trf.XvP1.OpMode", 1); r.w("Pl.Mass", 30.0); r.run(10)
    r.to_idle("Cip"); r.start("Cip", 0); r.run(5)
    r.check("CIP again with the rest inside", "RUNNING", r.state("Cip"), r.state("Cip") == RUNNING)
    r.until(lambda: r.state("Cip") != RUNNING, 6000, 10)
    r.until(lambda: r.state("Trf") == COMPLETE, 120)
    r.check("CIP at its end", "COMPLETE, clean; the route goes to TRANSFER, which finishes", [r.state("Cip"), r.g("U.Soiled"), r.state("Trf")], [r.state("Cip"), r.g("U.Soiled"), r.state("Trf")] == [5, False, 5])
    r.to_idle("Trf"); r.to_idle("Cip")
    r.start("Cip", 0); r.run(60); r.cmd("Cip", ABORT); r.run(15); r.to_idle("Cip"); r.run(1)
    r.start("Trf", 1)
    r.check("TRANSFER after an aborted CIP", "refused 108", [r.state("Trf"), r.g("U.Trf.Ph.Refused")], [r.state("Trf"), r.g("U.Trf.Ph.Refused")] == [0, 108])
    r.w("U.Trf.XvP1.OpMode", 1); r.run(0.5); r.w("U.Trf.XvP1.OpOpen", True); r.run(5)
    r.check("route valve by hand", "stays shut", r.g("U.Cmd.P1"), not r.g("U.Cmd.P1"))
    r.done()


def test_L2_X6(p):
    r = Rig(p, 2, "X6", "TEMP: a trip while HELD, set value typed while it works, never warm; AGITATE never at its speed")
    filled(r, 400, 40, 60)
    r.start("Temp", 60, 1, 10); r.run(60)
    r.cmd("Temp", HOLD); r.run(2)
    r.w("Pl.Tv", 97.0); r.w("Pl.TSens", 97.0); r.run(10)
    r.check("97 degC while HELD by the operator", "trip, cause 10, to be acknowledged", [r.g("U.Temp.Trip"), r.g("U.Temp.Ph.HoldCause"), r.g("U.Temp.Ph.AckNeeded")], [r.g("U.Temp.Trip"), r.g("U.Temp.Ph.HoldCause"), r.g("U.Temp.Ph.AckNeeded")] == [True, 10, True])
    r.w("Pl.Tv", 50.0); r.w("Pl.TSens", 50.0); r.run(120)
    r.check("cold again", "the trip stays, no steam, HELD", [r.g("U.Temp.Trip"), r.g("U.Cmd.Steam"), r.state("Temp")], [r.g("U.Temp.Trip"), r.g("U.Cmd.Steam"), r.state("Temp")] == [True, False, 3])
    r.cmd("Temp", ACK); r.run(1); r.cmd("Temp", RESTART); r.run(12)
    r.check("ACK, RESTART", "RUNNING", [r.g("U.Temp.Trip"), r.state("Temp")], [r.g("U.Temp.Trip"), r.state("Temp")] == [False, 1])
    r.w("U.Temp.Ph.P1", 99.0); r.run(1)
    r.check("99 degC typed", "85", r.g("U.Temp.Ph.P1"), r.g("U.Temp.Ph.P1") == 85)
    r.w("U.Temp.Ph.P1", 60.0)
    r.until(lambda: r.g("U.Temp.rSoak") > 60, 4000, 10)
    r.w("U.Temp.Ph.P1", 65.0); r.run(1)
    a = [r.g("U.Temp.Seq.nStep"), r.g("U.Temp.rSoak")]
    s = r.until(lambda: r.state("Temp") == COMPLETE, 5000, 10)
    r.check("65 instead of 60 degC typed in the soak", "a new ramp, the soak from 0, COMPLETE at 65", [a, s, r.g("U.Temp.T0")], a == [1, 0] and s is not None and abs(r.g("U.Temp.T0") - 65) <= 1.05)
    r.to_idle("Temp")
    r.w("Pl.Tv", 40.0); r.w("Pl.TSens", 40.0); r.run(5)

    def cold():
        r.w("Pl.Tv", 40.0)
        return r.state("Temp") != RUNNING
    r.start("Temp", 60, 2, 0)
    s = r.until(cold, 6000, 20)
    r.check("it never gets warm", "HELD, cause 1, after 1800 s + twice the ramp", [s, r.state("Temp"), r.g("U.Temp.Ph.HoldCause")], s is not None and 2900 < s < 3150 and [r.state("Temp"), r.g("U.Temp.Ph.HoldCause")] == [3, 1])

    r.w("Pl.AgShare", 0.5)
    s = r.until(lambda: r.state("Agi") != RUNNING, 200)
    r.run(2)
    r.check("agitator at 30 instead of 60 %", "HELD, cause 1 or 3", [s, r.state("Agi"), r.g("U.Agi.Ph.HoldCause")], s is not None and r.state("Agi") == HELD and r.g("U.Agi.Ph.HoldCause") in (1, 3))
    r.done()


def test_L4_X8(p):
    r = Rig(p, 4, "X8", "HOLD in the pass after the last step of TRANSFER and CIP; other recipes downloaded; the clock goes on while the controller is off")
    filled(r, 60, 20)
    r.start("Trf", 1)
    r.until(lambda: r.g("U.Trf.Seq.nStep") == 6, 200, 1)
    r.until(lambda: r.g("U.Trf.Seq.nStep") == 9, 30, 0.1)
    a = r.state("Trf")
    r.cmd("Trf", HOLD); r.run(12); b = r.state("Trf")
    r.cmd("Trf", RESTART); r.run(12)
    r.check("TRANSFER", "RUNNING, HELD, after RESTART COMPLETE", [a, b, r.state("Trf")], [a, b, r.state("Trf")] == [1, 3, 5])
    r.to_idle("Trf"); r.w("Pl.Mass", 0.0); r.run(10)
    r.start("Cip", 0)
    r.until(lambda: r.g("U.Cip.nAt") == 6, 6000, 10)
    r.until(lambda: r.g("U.Cip.rCnt") > 118, 200, 0.5)
    r.until(lambda: r.g("U.Cip.Seq.nStep") == 8, 30, 0.1)
    a = r.state("Cip")
    r.cmd("Cip", HOLD); r.run(12); b = r.state("Cip")
    r.cmd("Cip", RESTART); r.run(12)
    r.check("CIP", "RUNNING, HELD, after RESTART COMPLETE and clean", [a, b, r.state("Cip"), r.g("U.Clean")], [a, b, r.state("Cip"), r.g("U.Clean")] == [1, 3, 5, True])
    load(r, 1)
    r.w("U.Rcp.aM[1,6,1]", 70.0); r.w("U.Rcp.aVer[1]", 2); r.run(1)
    a = [r.g("U.Rcp.aM[1,6,1]"), r.g("U.Rcp.aVer[1]")]
    r.w("U.Rcp.nSum", 1); r.run(1)
    r.check("another recipes.json", "a changed master stays until then; then as delivered, nothing loaded", [a, r.g("U.Rcp.aM[1,6,1]"), r.g("U.Rcp.aVer[1]"), r.g("U.Rcp.nCtl")], a == [70, 2] and [r.g("U.Rcp.aM[1,6,1]"), r.g("U.Rcp.aVer[1]"), r.g("U.Rcp.nCtl")] == [75, 1, 0])
    r.w("U.Clean", True); r.w("U.CleanAt", r.t); r.run(1)
    a = r.g("U.Clean")
    r.w("WallAdd", 25 * 3600); r.w("U.xWall", False); r.w("U.xCleaned", False); r.run(1)   # as a start after 25 h without power
    r.check("25 h off, a cleaning is good for 24 h", "not clean any more", [a, r.g("U.Clean")], [a, r.g("U.Clean")] == [True, False])
    r.done()


def test_L1_X9(p):
    r = Rig(p, 1, "X9", "cleaning liquid by hand into a clean vessel; DOSE into a vessel with cleaning liquid")
    r.run(20)
    r.w("U.Clean", True); r.w("U.CleanAt", r.t); r.run(1)
    c = r.g("U.Clean")
    r.w("U.Cip.XvS.OpMode", 1); r.w("U.Cip.PmpS.OpMode", 1); r.run(0.5)
    r.w("U.Cip.XvS.OpOpen", True); r.run(4); r.w("U.Cip.PmpS.OpStart", True); r.run(2)
    r.w("U.Cip.PmpS.OpStop", True); r.w("U.Cip.XvS.OpClose", True); r.run(6)
    r.w("U.Cip.XvS.OpMode", 2); r.w("U.Cip.PmpS.OpMode", 2); r.w("Pl.Mass", 0.0); r.run(15)
    r.check("a little cleaning liquid by hand into the clean vessel", "not clean any more", [c, r.g("U.Soiled"), r.g("U.Clean")], [c, r.g("U.Soiled"), r.g("U.Clean")] == [True, True, False])
    r.w("Pl.Mass", 300.0); r.run(15)
    r.start("Cip", 0)
    r.check("CIP at 300 kg behind it", "refused 107", [r.state("Cip"), r.g("U.Cip.Ph.Refused")], [r.state("Cip"), r.g("U.Cip.Ph.Refused")] == [0, 107])
    r.w("Pl.Mass", 0.0); r.run(15); r.start("DoseA", 300, 0)
    r.same("DOSE alone into the soiled vessel", r.ph("DoseA", "State", "Refused"), [IDLE, 108])
    r.w("U.DoseA.XvC.OpMode", 1); r.run(0.5); r.w("U.DoseA.XvC.OpOpen", True); r.run(3)
    r.same("its valve by hand", r.g("U.DoseA.XvC.OpenCmd"), False)
    r.done()


def test_L2_X10(p):
    r = Rig(p, 2, "X10", "TEMP: soak and ramp changed while it works, a set value typed after a power loss, a trip while IDLE")
    filled(r, 400, 58, 60)
    r.start("Temp", 60, 2, 10)
    r.until(lambda: r.g("U.Temp.rSoak") > 200, 4000, 10)
    r.w("U.Temp.Ph.P3", 120.0); r.run(0.5)
    r.check("120 instead of 10 min typed in the soak", "allowed time 1800 + 2 x 7200 s", r.g("U.Temp.tMax"), abs(r.g("U.Temp.tMax") - 16200) < 1)
    r.w("U.Temp.Ph.P1", 80.0); r.run(30)
    r.w("U.Temp.Ph.P2", 0.2); r.run(0.5)
    a = r.g("U.Temp.SpU")
    r.check("0.2 instead of 2 K/min typed in the ramp", "allowed time for the way that is left", [r.g("U.Temp.tMax"), a], abs(r.g("U.Temp.tMax") - 1800 - (80 - a) / 0.2 * 120) < 5)
    r.w("U.Temp.Ph.P1", 60.0); r.w("U.Temp.Ph.P2", 2.0); r.w("U.Temp.Ph.P3", 10.0)
    r.run(5)
    r.until(lambda: r.g("U.Temp.rSoak") > 200, 6000, 10)
    r.w("U.Temp.Ph.xInit", False); r.run(1)                      # as a start after a power loss
    c = [r.state("Temp"), r.g("U.Temp.Ph.HoldCause"), r.g("U.Temp.rSoak") > 200]
    r.w("U.Temp.Ph.P1", 70.0); r.run(1)
    r.cmd("Temp", RESTART); r.run(3)
    r.check("70 instead of 60 degC typed after a power loss, RESTART", "HELD, cause 7, soak kept; then the soak from 0", [c, r.state("Temp"), r.g("U.Temp.rSoak")], c == [3, 7, True] and r.state("Temp") == RUNNING and r.g("U.Temp.rSoak") == 0)
    r.cmd("Temp", ABORT); r.run(12); r.to_idle("Temp")
    r.w("Pl.Tv", 97.0); r.w("Pl.TSens", 97.0); r.run(10)
    c = [r.state("Temp"), r.g("U.Temp.Trip"), r.g("U.Temp.Ph.AckNeeded")]
    r.w("Pl.Tv", 50.0); r.w("Pl.TSens", 50.0); r.run(120)
    r.check("97 degC while IDLE, cold again", "the trip stays until it is acknowledged", [c, r.g("U.Temp.Trip")], c == [0, True, True] and r.g("U.Temp.Trip"))
    r.cmd("Temp", ACK); r.run(1)
    r.check("ACK", "the trip is gone", r.g("U.Temp.Trip"), not r.g("U.Temp.Trip"))
    r.done()


def test_L2_X14(p):
    r = Rig(p, 2, "X14", "AGITATE: another speed typed is another time")
    r.w("Pl.Mass", 400.0); r.run(12)
    r.start("Agi", 60, 5)
    r.until(lambda: r.g("U.Agi.rAt") > 200, 400)
    a = r.g("U.Agi.rAt"); r.w("U.Agi.Ph.P1", 80.0); r.run(2); b = r.g("U.Agi.rAt"); t0 = r.t
    r.until(lambda: r.state("Agi") == COMPLETE, 500)
    r.check("80 instead of 60 % typed after 200 s", "5 min at 80 %", [a, b, r.t - t0], a > 200 and b < 2.5 and 298 <= r.t - t0 <= 325)
    r.done()


def test_L1_X4(p):
    r = Rig(p, 1, "X4", "CIP: acid step, a short and a long hold, return blocked")
    r.start("Cip", 1)
    r.until(lambda: r.g("U.Cip.nAt") == 1 and r.g("U.Cip.rCnt") > 100, 400, 5)
    r.cmd("Cip", HOLD); r.run(60)
    a = [r.g("U.Cmd.CPmp"), r.g("Pl.Mass") < 5, r.g("U.Cip.rCnt")]
    r.cmd("Cip", RESTART); r.run(12)
    r.check("1 min HELD", "supply off, vessel empty, the time goes on", a + [r.g("U.Cip.rCnt")], a[:2] == [False, True] and r.g("U.Cip.nAt") == 1 and a[2] <= r.g("U.Cip.rCnt") < a[2] + 13)
    r.cmd("Cip", HOLD); r.run(620)
    r.cmd("Cip", RESTART); r.run(12)
    r.check("more than 10 min HELD", "the step starts again", [r.g("U.Cip.nAt"), r.g("U.Cip.rCnt")], r.g("U.Cip.nAt") == 1 and r.g("U.Cip.rCnt") < 13)
    r.until(lambda: r.g("U.Cip.nAt") == 2, 600, 10)
    r.run(300)
    r.w("Pl.RetBlock", True)
    r.until(lambda: r.state("Cip") == HELD, 200)
    r.check("return blocked", "HELD, cause 11, supply off", [r.state("Cip"), r.g("U.Cip.Ph.HoldCause"), r.g("U.Cmd.CPmp"), r.g("Pl.Mass")], [r.state("Cip"), r.g("U.Cip.Ph.HoldCause"), r.g("U.Cmd.CPmp")] == [3, 11, False] and r.g("Pl.Mass") < 60)
    r.w("Pl.RetBlock", False); r.run(60)
    r.cmd("Cip", RESTART)
    s = {}
    t0 = r.t
    while r.state("Cip") in (RUNNING, RESTARTING) and r.t - t0 < 9000:
        r.run(10); s.setdefault(r.g("U.Cip.nAt"), round(r.t - t0))
    r.check("the rest, with acid", "2 3 4 5 6, COMPLETE", [list(s), r.state("Cip")], list(s) == [2, 3, 4, 5, 6] and r.state("Cip") == COMPLETE)
    r.done()


def test_L4_A4c2(p):
    r = Rig(p, 4, "A4c2", "no number in a parameter of the other phases")
    pins = [f"U.{d}.Ph.P{i}" for d in ("Agi", "Temp", "Trf", "Cip") for i in (1, 2, 3)] + ["U.CleanHrs", "U.Agi.Ag.OpSpd", "U.Temp.SpU", "U.Temp.Tic.Kp"]
    pins += [f"U.Temp.{v}.{x}" for v in ("TcvC", "TcvH") for x in ("OpPos", "DevLim", "DevTime")]
    bad_numbers(r, pins, "U.nCall")
    filled(r, 400, 40, 60)
    r.start("Temp", 60, 1, 10); r.run(60)
    bad_numbers(r, pins, "U.nCall")
    r.check("TEMP and AGITATE meanwhile", "RUNNING", [r.state("Temp"), r.state("Agi")], [r.state("Temp"), r.state("Agi")] == [1, 1])
    r.done()


# ------------------------------------------------------------------------------------------- what a second reader found
def test_L1_Q5(p):
    r = Rig(p, 1, "Q5", "product in the vessel, CIP return by hand, TRANSFER; cleaning supply by hand with the product route open")
    filled(r, 300, 20)
    r.w("U.Cip.XvR.OpMode", 1); r.run(0.3); r.w("U.Cip.XvR.OpOpen", True); r.run(10)
    r.same("return by hand over product: stays shut", r.g("U.Cmd.CRet"), False)
    r.w("U.Cip.XvR.OpClose", True); r.w("Pl.Mass", 0.0); r.run(15)
    r.w("U.Cip.XvR.OpOpen", True); r.run(10)
    r.same("empty vessel: it opens", r.g("U.Cmd.CRet"), True)
    r.start("Trf", 1)
    r.same("TRANSFER with the return open", [r.state("Trf"), r.g("U.Trf.Ph.Refused")], [IDLE, 108])
    r.w("U.Cip.XvR.OpClose", True); r.run(10); r.w("U.Cip.XvR.OpMode", 2)
    r.w("U.Trf.XvP1.OpMode", 1); r.run(0.3); r.w("U.Trf.XvP1.OpOpen", True); r.run(10)
    r.w("U.Cip.XvS.OpMode", 1); r.run(0.3); r.w("U.Cip.XvS.OpOpen", True); r.run(10)
    r.same("P1 open, supply by hand: stays shut", [r.g("U.Cmd.P1"), r.g("U.Cmd.CSup")], [True, False])
    r.done()


def test_L2_Q6(p):
    r = Rig(p, 2, "Q6", "CIP: return blocked at the end of the final rinse; a step that ran into its limit starts again")
    r.start("Cip", 0)
    r.until(lambda: r.g("U.Cip.nAt") == 5 and r.g("U.Cip.rCnt") > 165, 6000, 1)
    r.w("Pl.RetBlock", True)
    r.until(lambda: r.g("U.Cip.nAt") == 6 or r.state("Cip") != RUNNING, 200)
    kg = r.g("Pl.Mass")
    r.run(200)
    r.check("liquid inside after the drain time", "not COMPLETE, not clean", [kg, r.state("Cip"), r.g("U.Clean"), r.g("U.Soiled")], kg > 5 and r.state("Cip") != COMPLETE and [r.g("U.Clean"), r.g("U.Soiled")] == [False, True])
    r.until(lambda: r.state("Cip") == HELD, 700, 5)
    r.same("the limit of the step holds it", [r.state("Cip"), r.g("U.Cip.Ph.HoldCause")], [HELD, 1])
    r.w("Pl.RetBlock", False); r.run(2); r.cmd("Cip", RESTART); r.run(20)
    r.same("RESTART after a time-out", r.state("Cip"), RUNNING)
    r.until(lambda: r.state("Cip") != RUNNING, 900, 5)
    r.check("then it ends", "COMPLETE, clean, < 5 kg", [r.state("Cip"), r.g("U.Clean"), r.g("Pl.Mass")], [r.state("Cip"), r.g("U.Clean")] == [COMPLETE, True] and r.g("Pl.Mass") < 5)
    r.done()


def test_L3_Q7(p):
    r = Rig(p, 3, "Q7", "over-temperature trip in the same pass as HOLD, as ACK; the cooling behind it ends by itself; bad sensor")
    filled(r, 400, 40, 60)
    for c in (HOLD, ACK):
        r.w("Pl.Tv", 40.0); r.w("Pl.TSens", 40.0); r.run(20)
        r.start("Temp", 60, 1, 10); r.run(60)
        r.same(f"command {c}: running", r.state("Temp"), RUNNING)
        r.w("Pl.Tv", 97.0); r.w("Pl.TSens", 94.5)
        while not r.g("U.Temp.Trip") and r.g("U.Temp.T0") < 94.9:
            r.run(0.1)
        for _ in range(30):
            if r.g("U.Temp.Trip"):
                break
            r.w("U.Temp.Ph.OpCmd", c); r.run(0.1)
        r.w("Pl.Tv", 80.0); r.w("Pl.TSens", 80.0); r.run(30)
        r.same(f"command {c}: the trip stays, to be acknowledged, no steam", [r.g("U.Temp.Trip"), r.g("U.Temp.Ph.AckNeeded"), r.g("U.Cmd.Steam")], [True, True, False])
        r.same(f"command {c}: below 90 degC the cooling is shut", r.g("U.Cmd.Cool"), 0.0)
        r.cmd("Temp", STOP); r.run(12); r.to_idle("Temp"); r.run(1); r.cmd("Temp", RESET); r.run(1)
        r.same(f"command {c}: IDLE again", [r.state("Temp"), r.g("U.Temp.Trip")], [IDLE, False])
    r.done()


def test_L4_Q8(p):
    r = Rig(p, 4, "Q8", "CIP HELD with liquid inside: power loss; the same with a clock that is not known")
    r.start("Cip", 0)
    r.until(lambda: r.g("U.Cip.nAt") == 2 and r.g("U.Cip.rCnt") > 100, 3000, 5)
    r.w("Pl.RetBlock", True); r.run(8); r.cmd("Cip", HOLD); r.run(12)
    r.w("U.Cip.Ph.xInit", False); r.w("Pl.RetBlock", False); r.run(30)
    r.check("outlet, return valve and pump", "off, the liquid stays", [r.g("U.Cmd.Outlet"), r.g("U.Cmd.CRet"), r.g("U.Cmd.CRPmp"), r.g("Pl.Mass")], [r.g("U.Cmd.Outlet"), r.g("U.Cmd.CRet"), r.g("U.Cmd.CRPmp")] == [False] * 3 and r.g("Pl.Mass") > 3)
    a = r.g("U.Cip.rCnt")
    r.cmd("Cip", RESTART); r.run(8)
    r.check("short, clock known: the contact counts on", ">= before", [a, r.g("U.Cip.rCnt")], r.g("U.Cip.rCnt") >= a)
    r.w("NoClock", True); r.w("U.xWall", False); r.run(1)
    r.cmd("Cip", HOLD); r.run(12); r.w("U.Cip.Ph.xInit", False); r.run(1)
    r.cmd("Cip", RESTART); r.run(8)
    r.check("clock not known: the step from its start", "< 10 s", [r.g("U.xWall"), r.g("U.Cip.nAt"), r.g("U.Cip.rCnt")], r.g("U.Cip.nAt") == 2 and r.g("U.Cip.rCnt") < 10)
    r.done()


def test_L4_Q10(p):
    r = Rig(p, 4, "Q10", "device fault while HOLDING and in the pass of the HOLD, then reset: nothing starts by itself")
    r.start("Cip", 0)
    r.until(lambda: r.g("U.Cip.nAt") == 1 and r.g("U.Cip.rCnt") > 60, 1000, 2)
    r.w("Pl.RetBlock", True); r.run(8)
    t0 = r.t
    r.w("Pl.MRet.Trip", True); r.run(2)                      # the pump's block reports it after 3 s
    r.cmd("Cip", HOLD); r.run(12)
    seen, held_ = [e[0] - t0 for e in r.events(t0, None, 3) if e[3] == 4], r.entered(7, HELD, t0)
    r.same("pump fault that comes in the hold: HELD, cause 4", [r.state("Cip"), r.g("U.Cip.Ph.HoldCause")], [HELD, 4])
    r.notes.append(f"fault {seen} s after the trip, HELD at {held_}")
    r.w("Pl.MRet.Trip", False); r.w("U.Cip.PmpR.OpReset", True); r.w("Pl.RetBlock", False); r.run(30)
    r.same("reset: fault gone, the pump stays off", [r.g("U.Cip.xDev"), r.g("U.Cmd.CRPmp")], [False, False])
    r.cmd("Cip", ABORT); r.run(15); r.to_idle("Cip")
    filled(r, 400, 40, 60)
    r.w("Pl.AgTrip", True); r.w("U.Agi.Ph.OpCmd", HOLD); r.run(3)
    a = [r.state("Agi"), r.g("U.Agi.Ph.HoldCause")]
    r.w("Pl.AgTrip", False); r.w("U.Agi.Ag.M.OpReset", True); r.run(15)
    r.same("agitator: overload in the pass of the HOLD or behind it, reset", [a, r.g("U.Cmd.Ag")], [[HELD, 4], False])
    r.done()


def test_L1_Q11(p):
    r = Rig(p, 1, "Q11", "trip at 95 degC, power loss at 93: the cooling goes on, the trip can be cleared; TRANSFER whose way is lost while it pumps")
    filled(r, 400, 60, 60)
    r.start("Temp", 70, 1, 10); r.run(30)
    r.w("Pl.Tv", 97.0); r.w("Pl.TSens", 97.0); r.run(12)
    r.w("Pl.Tv", 93.0); r.w("Pl.TSens", 93.0); r.run(3)
    r.w("U.Temp.Ph.xInit", False); r.w("U.Agi.Ph.xInit", False); r.run(10)
    r.same("93 degC after a power loss: still tripped, cooling open", [r.g("U.Temp.Trip"), r.g("U.Cmd.Cool")], [True, 100.0])
    s = r.until(lambda: r.g("U.Temp.T0") < 89.5, 3000, 5)
    r.cmd("Temp", ACK); r.run(1)
    r.check("cold enough, ACK", "no trip any more", [s, r.g("U.Temp.Trip")], s is not None and not r.g("U.Temp.Trip"))
    r.cmd("Temp", ABORT); r.run(12); r.to_idle("Temp"); r.cmd("Agi", ABORT); r.run(12); r.to_idle("Agi")
    r.w("Pl.Mass", 300.0); r.run(10)
    r.start("Trf", 1)
    r.until(lambda: r.g("U.Trf.Seq.nStep") == 4, 60); r.run(5)
    r.w("Pl.VRet.Stuck", 2)
    s = r.until(lambda: r.state("Trf") == HELD, 40)
    r.check("return valve opens by itself while it pumps", "HELD within 20 s, pump off", [s, r.g("U.Trf.Ph.HoldCause"), r.g("U.Cmd.Pump")], s is not None and s <= 20 and not r.g("U.Cmd.Pump"))
    r.w("Pl.VRet.Stuck", 0); r.done()


def test_L2_Q16(p):
    r = Rig(p, 2, "Q16", "the clock: never known before; found again after a cleaning; TRANSFER behind an aborted CIP")
    r.w("U.Clean", True); r.w("U.CleanAt", r.t); r.run(1)
    a = r.g("U.Clean")
    r.w("U.nWallOld", 0); r.w("U.xWall", False); r.w("U.xCleaned", False); r.run(1)
    r.same("no clock at the cleaning, one after the start: not believed", [a, r.g("U.Clean")], [True, False])
    r.w("U.Clean", True); r.w("U.CleanAt", r.t); r.w("U.xCleaned", True); r.w("WallAdd", 60 * 3600); r.w("U.xWall", False); r.run(1)
    r.same("60 h off, cleaned since the start, then the clock comes: clean", r.g("U.Clean"), True)
    r.start("Cip", 0); r.run(60); r.cmd("Cip", ABORT); r.run(15)
    r.same("CIP ABORTED, its liquid inside", [r.state("Cip"), r.g("U.Soiled")], [ABORTED, True])
    r.start("Trf", 1)
    r.same("TRANSFER", [r.state("Trf"), r.g("U.Trf.Ph.Refused")], [IDLE, 108])
    r.done()


def ramp_end(r, wrong=None, secs=0.1, mute=False):
    """800 kg from 45 to 50 degC at 2 K/min; when the set value has arrived the sensor shows, for secs, the set value + wrong. Every run starts cold with the
    same noise, so a run without a wrong value is the twin of the others. (step after it, integral after it, [vessel temperature each 10 s], T0 before it)"""
    r.w("Cold", True); r.p.wait(r.b + ".Cold", False, 10); r.run(3)
    filled(r, 800, 45, 60)
    r.start("Temp", 50, 2, 10)
    r.until(lambda: r.g("U.Temp.SpU") >= 49.999, 1000, 1)
    t0 = r.g("U.Temp.T0")
    if wrong is not None:
        r.w("Pl.TtAdd", 50.0 + wrong - t0)
    if mute:
        r.w("Pl.AgMute", True)
    r.run(secs); r.w("Pl.TtAdd", 0.0); r.w("Pl.AgMute", False); r.run(0.2)
    if mute == "state":
        return r.state("Temp"), r.g("U.Temp.Ph.HoldCause"), r.g("U.Cmd.Steam")
    step, i, tv = r.g("U.Temp.Seq.nStep"), r.g("U.Temp.Tic.rI"), []
    for _ in range(90):
        r.run(10); tv.append(r.g("Pl.Tv"))
    return step, i, tv, t0


def test_L3_X17(p):
    r = Rig(p, 3, "X17", "TEMP: the sensor shows the set value too early, at the end of the ramp, for one call and for 2, 5 and 10 s: the integral stays, beside a twin without it")
    for secs in (0.1, 2.0, 5.0, 10.0):
        _, i0, tv0, t0 = ramp_end(r, None, secs)
        r.check(f"{secs:g} s: the vessel is still outside of the band of 1 K", "colder than 49", t0, t0 < 49.0)
        for wrong in (0.0, -0.8, 0.8):
            step, i, tv, _ = ramp_end(r, wrong, secs)
            far = beside(tv, tv0)
            what = f"{50 + wrong:g} degC shown for {secs:g} s"
            r.same(what + ": still the ramp", step, 1)
            r.near(what + ": integral beside the twin", i, i0, 1.0)
            r.check(what + ": vessel above and below the twin, 15 min", "<= 0.3 K", far, max(far[0], -far[1]) <= 0.3)
    r.done()


def test_L4_X18(p):
    r = Rig(p, 4, "X18", "TEMP: running and speed feedback of the agitator missing for one call and for 0.5 s, beside a twin; for 5 s the phase holds")
    for secs in (0.1, 0.5):
        _, i0, tv0, _ = ramp_end(r, None, secs)
        _, i, tv, _ = ramp_end(r, None, secs, True)
        far = beside(tv, tv0)
        r.near(f"missing for {secs:g} s: integral beside the twin", i, i0, 1.0)
        r.check(f"missing for {secs:g} s: vessel above and below the twin, 15 min", "<= 0.3 K", far, max(far[0], -far[1]) <= 0.3)
        r.same(f"missing for {secs:g} s: the phase went on", r.state("Temp") in (RUNNING, 5), True)
    r.same("missing for 5 s: HELD, cause 8, steam shut", list(ramp_end(r, None, 5.0, "state")), [HELD, 8, False])
    r.done()
