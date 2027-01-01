"""restart.sh: power loss (test 17 of the first task and the weight question over a restart). Two rounds of four lanes: round A in whole batches and a cleaning, round
B in single doses, round C while something is being broken off, rounds D and E in each step of a dose, round F in the one pass behind an answer or a command (the copies stand still between two
steps of a test, so the PLC stops in just that pass). test_<round>_before_L<lane> brings a copy of the unit into the middle of something, then the soft PLC is stopped and started, then
test_<round>_after_L<lane> judges what is left and lets the operator go on."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from rig import *  # noqa: E402,F403
import batch_tests as b  # noqa: E402
from close_tests import field  # noqa: E402

OUTS = ("C[1]", "F[1]", "C[2]", "F[2]", "F[3]", "Outlet", "Pump", "Steam", "CPmp", "CSup", "Ag", "CRet", "CRPmp")


def pair(rnd, lane, name, text):
    """a class with before(r) -> dict of what to remember, and after(r, d)"""
    def wrap(c):
        f = HERE / "results" / f"{name}.before.json"

        def before(p):
            r = Rig(p, lane, name, text)
            d = c.before(r) or {}
            d["nCycle"] = p.get("G.nCycle")
            f.write_text(json.dumps(d))

        def after(p):
            d = json.loads(f.read_text())
            if (n := p.get("G.nCycle")) >= d["nCycle"]:
                raise Fail("the PLC was not restarted in between")
            r = Rig(p, lane, name, text, cold=False)
            r.check("the PLC was restarted: its cycle counter, which is not kept, began again", f"< {d['nCycle']}", n, n < d["nCycle"])
            if hasattr(c, "first"):                          # faults of the model that a restart forgets: back before its first pass
                c.first(r)
            r.run(0.2)
            r.same("outputs after the restart", [x for x in OUTS if r.g("U.Cmd." + x)], [])
            c.after(r, d)
            f.unlink()
            r.done()
        globals()[f"test_{rnd}_before_L{lane}_{name}"], globals()[f"test_{rnd}_after_L{lane}_{name}"] = before, after
        return c
    return wrap


def batch(r, rcp):
    r.run(3)
    b.load(r, rcp)
    b.pcmd(r, START)
    r.run(1)


@pair("A", 1, "P1", "power loss in the coarse feed of a batch")
class P1:
    def before(r):
        batch(r, 2)
        r.until(lambda: r.g("U.DoseA.Net") > 200, 300)
        return {"tare": r.g("U.DoseA.rTare"), "id": r.g("U.Proc.Rep.Id")}

    def after(r, d):
        r.same("batch and dose HELD, cause power loss", [b.ps(r), r.state("DoseA"), r.g("U.Proc.Ph.HoldCause"), r.g("U.DoseA.Ph.HoldCause")], [HELD, HELD, 7, 7])
        r.near("tare kept", r.g("U.DoseA.rTare"), d["tare"], 0.001)
        r.run(20)
        r.near("weight that the dose has = what is in the vessel", r.g("U.DoseA.WHold"), r.g("Pl.Mass"), 1.0)
        b.pcmd(r, RESTART); r.run(1)
        r.until(lambda: b.ps(r) not in (RUNNING, RESTARTING) or r.g("U.DoseC.Ph.Decision") > 0, 3000, 5)
        n = 0
        if r.g("U.DoseC.Ph.Decision") > 0:                    # 3 kg +- 0.1 with the agitator at work: the noise of the scale alone can ask (README, "Known and open")
            r.near("asked about C: what has really come", r.g("Pl.aDosed[3]"), 3.0, 0.1)
            no = []
            for _ in range(20):                               # refused while the scale is not steady: the operator presses again
                r.cmd("DoseC", ACCEPT)
                if r.g("U.DoseC.Ph.Decision") == 0:
                    break
                no.append(r.g("U.DoseC.Ph.Refused")); r.run(3)
            r.notes.append(f"ACCEPT refused before it was taken: {no}"); n = 1
            r.until(lambda: b.ps(r) not in (RUNNING, RESTARTING), 3000, 5)
        a = r.g("U.Proc.Rep.aS[1].Actual")
        r.same("batch COMPLETE, the same number, one hold in step 1", [b.ps(r), r.g("U.Proc.Rep.Id"), r.g("U.Proc.Rep.aS[1].Holds"), r.g("U.Proc.Rep.nDec")], [COMPLETE, d["id"], 1, n])
        r.near("A in tolerance", a, 540, 2.7)


@pair("A", 2, "P2", "power loss in the soak of a batch")
class P2:
    def before(r):
        batch(r, 1)
        r.until(lambda: r.g("U.Temp.rSoak") > 240 and r.g("U.Proc.iS") == 6, 9000, 5)
        return {"soak": r.g("U.Temp.rSoak")}

    def after(r, d):
        r.same("batch, TEMP, AGITATE", [b.ps(r), r.state("Temp"), r.state("Agi")], [HELD] * 3)
        r.near("soak kept", r.g("U.Temp.rSoak"), d["soak"], 1)
        a = r.g("U.Temp.rSoak")
        r.run(90)
        r.same("the time stands while HELD", r.g("U.Temp.rSoak"), a)
        b.pcmd(r, RESTART); r.run(20)
        r.same("RESTART", [b.ps(r), r.state("Temp"), r.state("Agi")], [RUNNING] * 3)
        r.until(lambda: r.g("U.Proc.iS") == 7, 3000, 5)
        r.near("temperature at the end of the step", r.g("U.Proc.Rep.aS[6].Actual"), 75, 1.05)
        r.until(lambda: b.ps(r) != RUNNING, 9000, 10)
        r.same("batch", b.ps(r), COMPLETE)


@pair("A", 3, "P3", "power loss in the transfer of a batch")
class P3:
    def before(r):
        batch(r, 2)
        r.until(lambda: r.g("U.Proc.iS") == 6 and r.g("Pl.Mass") < 400, 3000)

    def after(r, d):
        r.same("batch and TRANSFER", [b.ps(r), r.state("Trf")], [HELD, HELD])
        r.run(20)
        b.pcmd(r, RESTART); r.run(1)
        r.until(lambda: b.ps(r) not in (RUNNING, RESTARTING), 600)
        r.check("COMPLETE, vessel empty", "5, < 5 kg", [b.ps(r), r.g("Pl.Mass")], b.ps(r) == COMPLETE and r.g("Pl.Mass") < 5)


@pair("A", 4, "P4", "power loss in the caustic step of a cleaning; the clock of the rig is moved as if the controller had been off 700 s longer; set values")
class P4:
    def before(r):
        r.w("U.Rcp.OpSize", 512.0); r.w("U.CleanHrs", 7.5); r.w("U.Proc.OpName", "Test"); r.w("U.Agi.Ph.P1", 44.0); r.w("U.Temp.Tic.Kp", 12.5); r.w("U.DoseA.InFl", 0.77)
        r.w("U.Trf.Pmp.OpMode", 1)
        r.cmd("Cip", START)
        r.until(lambda: r.g("U.Cip.nAt") == 2 and r.g("U.Cip.rCnt") > 200, 3000, 5)
        r.w("WallAdd", -700); r.run(1)                       # gone after the restart: as if the controller had been off 700 s longer
        return {"cnt": r.g("U.Cip.rCnt")}

    def after(r, d):
        r.same("CIP HELD in its step", [r.state("Cip"), r.g("U.Cip.nAt")], [HELD, 2])
        r.near("its time kept", r.g("U.Cip.rCnt"), d["cnt"], 1)
        r.same("set values and modes", [round(r.g("U." + x), 2) if x[-1] != "e" or x.endswith("Mode") else r.g("U." + x) for x in ("Rcp.OpSize", "CleanHrs", "Proc.OpName", "Agi.Ph.P1", "Temp.Tic.Kp", "DoseA.InFl", "Trf.Pmp.OpMode")], [512.0, 7.5, "Test", 44.0, 12.5, 0.77, 1])
        r.check("time without the controller counts for the cleaning and for the contact", "> 700 s", [r.g("U.CleanAt"), r.g("U.Cip.rHeldS")], r.g("U.CleanAt") < -700 and r.g("U.Cip.rHeldS") > 700)
        r.cmd("Cip", RESTART); r.run(15)
        r.check("more than 10 min without flow: the step from its start", "< 16 s", [r.g("U.Cip.nAt"), r.g("U.Cip.rCnt")], r.g("U.Cip.nAt") == 2 and r.g("U.Cip.rCnt") < 16)
        r.until(lambda: r.state("Cip") == COMPLETE, 6000, 10)
        r.same("clean", r.g("U.Clean"), True)


def coarse(r):
    r.start("DoseA", 300, 0)
    r.until(lambda: r.g("U.DoseA.Net") > 80, 60)


def end(r):
    r.until(lambda: r.state("DoseA") not in (RUNNING, RESTARTING), 400)
    r.same("end", r.state("DoseA"), COMPLETE)
    r.near("true kg", r.g("Pl.Mass"), 300, 1.8)


@pair("B", 1, "P5", "power loss in the coarse feed; while the power is off 20 kg are poured in")
class P5:
    def before(r):
        coarse(r)

    def after(r, d):
        r.w("Pl.Mass", r.g("Pl.Mass") + 20.0)
        r.run(20)
        r.same("HELD, power loss", r.ph("DoseA", "State", "HoldCause"), [HELD, 7])
        r.cmd("DoseA", RESTART)
        r.same("question", [r.g("U.DoseA.nHold"), r.g("U.DoseA.Ph.Refused")], [3, 317])
        r.cmd("DoseA", INVESSEL); r.cmd("DoseA", RESTART)
        end(r)
        r.near("added in the hold", r.g("U.DoseA.Ph.WgAdd"), 20, 1.5)


@pair("B", 2, "P6", "power loss with the weight question open")
class P6:
    def before(r):
        coarse(r)
        r.cmd("DoseA", HOLD); r.run(15)
        r.w("Pl.Mass", r.g("Pl.Mass") + 20.0); r.run(15)
        r.cmd("DoseA", RESTART)
        r.same("question", r.g("U.DoseA.nHold"), 3)
        return {"w": r.g("U.DoseA.WHold"), "q": r.ph("DoseA", "WgHeld", "WgScale")}

    def after(r, d):
        r.run(20)
        r.same("the question is still open, with its two weights", [r.state("DoseA"), r.g("U.DoseA.nHold"), rnd(r.ph("DoseA", "WgHeld", "WgScale"))], [HELD, 3, rnd(d["q"])])
        r.near("the weight that the dose has", r.g("U.DoseA.WHold"), d["w"], 0.001)
        r.cmd("DoseA", RESTART)
        r.same("RESTART refused", r.g("U.DoseA.Ph.Refused"), 317)
        r.cmd("DoseA", INVESSEL); r.cmd("DoseA", RESTART)
        end(r)


@pair("B", 3, "P7", "power loss while material is dosed by hand in a hold")
class P7:
    def before(r):
        coarse(r)
        r.cmd("DoseA", HOLD); r.run(15)
        r.w("U.DoseA.XvC.OpMode", 1); r.run(0.5); r.w("U.DoseA.XvC.OpOpen", True); r.run(8)

    def after(r, d):
        r.run(20)
        r.same("HELD", r.state("DoseA"), HELD)
        r.near("the question shows what the scale says", r.g("U.DoseA.Ph.WgScale"), r.g("Pl.Mass"), 30)
        r.cmd("DoseA", RESTART)
        r.same("nobody has weighed it to the end: question", [r.g("U.DoseA.nHold"), r.g("U.DoseA.Ph.Refused")], [3, 317])
        r.cmd("DoseA", INVESSEL); r.cmd("DoseA", RESTART)
        end(r)


@pair("B", 4, "P8", "power loss 1 s after a HOLD, while the material still falls, after a part by hand; TEMP alone in its soak is judged in P2")
class P8:
    def before(r):
        coarse(r)
        r.cmd("DoseA", HOLD); r.run(15)
        r.w("U.DoseA.XvC.OpMode", 1); r.run(0.5); r.w("U.DoseA.XvC.OpOpen", True); r.run(6); r.w("U.DoseA.XvC.OpClose", True); r.run(15)
        r.cmd("DoseA", RESTART); r.run(12)
        r.cmd("DoseA", HOLD); r.run(1)
        return {"hand": r.g("U.DoseA.Ph.WgHand")}

    def after(r, d):
        r.run(20)
        r.check("by hand kept", "15 to 20 kg", [d["hand"], r.g("U.DoseA.Ph.WgHand")], d["hand"] == r.g("U.DoseA.Ph.WgHand") and 13 < d["hand"] < 21)
        r.near("the weight that the dose has", r.g("U.DoseA.WHold"), r.g("Pl.Mass"), 1.2)
        r.cmd("DoseA", RESTART)
        r.same("no question", r.state("DoseA"), RESTARTING)
        end(r)


def spare(r):
    """kg that have left the tank of A since the stock that before() saw"""
    return r.g("Pl.aStock[1]")


@pair("C", 1, "P9", "power loss 0.3 s after a STOP, while a dose by hand still runs")
class P9:
    def before(r):
        d = {"s": spare(r), "t": r.g("U.DoseA.Tot")}
        coarse(r)
        r.cmd("DoseA", HOLD); r.run(15)
        r.w("U.DoseA.XvC.OpMode", 1); r.run(0.5); r.w("U.DoseA.XvC.OpOpen", True); r.run(8)
        r.cmd("DoseA", STOP); r.run(0.2)
        r.same("still STOPPING", r.state("DoseA"), STOPPING)
        return d

    def after(r, d):
        r.run(20)
        r.same("STOPPED, in the record as not verified", [r.state("DoseA"), len(r.events(0, 1, 22))], [STOPPED, 1])
        r.near("used from the raw tank", r.g("U.DoseA.Tot") - d["t"], d["s"] - spare(r), 6)
        r.same("by the level of the tank", field(r, "U.DoseA.Ph.UsedBy"), 1)


@pair("C", 2, "P10", "power loss 0.3 s after the ABORT of a batch in the coarse feed")
class P10:
    def before(r):
        batch(r, 2)
        d = {"s": spare(r)}
        r.until(lambda: r.g("U.DoseA.Net") > 200, 300)
        b.pcmd(r, ABORT)
        return d

    def after(r, d):
        r.run(20)
        r.same("batch and dose", [b.ps(r), r.state("DoseA"), r.g("U.Proc.Rep.Result")], [ABORTED, ABORTED, ABORTED])
        r.near("Actual in the kept report", r.g("U.Proc.aHist[0].aS[1].Actual"), r.g("Pl.Mass"), 1.5)
        r.near("used in the kept report", r.g("U.Proc.aHist[0].aCons[1]"), d["s"] - spare(r), 6)
        td, tb = r.entered(1, ABORTED), r.entered(8, ABORTED)
        r.check("the report is closed after the dose", "dose first", [td, tb], None not in (td, tb) and tb > td)


@pair("C", 3, "P11", "power loss 0.3 s after a STOP with the weight question open, in a batch")
class P11:
    def before(r):
        batch(r, 2)
        r.until(lambda: r.g("U.DoseA.Net") > 80, 60)
        b.pcmd(r, HOLD); r.run(15)
        r.w("Pl.Mass", r.g("Pl.Mass") + 20.0); r.run(15)
        b.pcmd(r, RESTART); r.run(3)
        r.same("question", r.g("U.DoseA.nHold"), 3)
        w = r.g("U.DoseA.WHold")
        b.pcmd(r, STOP)
        return {"w": w}

    def after(r, d):
        r.run(20)
        r.same("batch and dose", [b.ps(r), r.state("DoseA")], [STOPPED, STOPPED])
        at = "U.Proc.aHist[0]."
        r.near("Actual is the weight that the dose had", r.g(at + "aS[1].Actual"), d["w"], 0.5)
        r.same("the kept report says that nobody has answered", [r.g(at + "nDec"), r.g(at + "aD[1].What")], [1, 4])
        r.near("with both weights", r.g(at + "aD[1].KgScale") - r.g(at + "aD[1].KgHeld"), 20, 1)


@pair("C", 4, "P12", "power loss while a STOP waits for a dosing valve that does not shut")
class P12:
    def before(r):
        d = {"s": spare(r), "t": r.g("U.DoseA.Tot")}
        coarse(r)
        r.w("Pl.VC[1].StuckPos", 0.3); r.w("Pl.VC[1].Stuck", 3)
        r.cmd("DoseA", STOP); r.run(15)
        return d

    def after(r, d):
        r.run(20)                                            # the model has forgotten its fault: the valve shuts now
        r.same("STOPPED", r.state("DoseA"), STOPPED)
        r.near("used from the raw tank", r.g("U.DoseA.Tot") - d["t"], d["s"] - spare(r), 6)
        r.same("by the level of the tank; the valve is in the record", [field(r, "U.DoseA.Ph.UsedBy"), field(r, "U.DoseA.Ph.NoShut")], [1, True])


def step_of(n, name, lane, rnd, text, go):
    """the PLC goes down in step n of a dose of 100 kg; afterwards HELD, RESTART, and the vessel holds what is booked"""
    @pair(rnd, lane, name, f"power loss in a dose of 100 kg: {text}")
    class _:
        def before(r):
            go(r)
            r.same("step of the chart", r.g("U.DoseA.Seq.nStep"), n)
            return {"m": r.g("Pl.Mass")}

        def after(r, d):
            r.run(20)
            r.same("HELD, power loss", r.ph("DoseA", "State", "HoldCause"), [HELD, 7])
            r.cmd("DoseA", RESTART); r.run(1)
            r.same("no question", r.g("U.DoseA.nHold") in (0, 2), True)
            r.until(lambda: r.state("DoseA") not in (RUNNING, RESTARTING) or r.g("U.DoseA.Ph.Decision") > 0, 300)
            if r.g("U.DoseA.Ph.Decision") > 0:                   # it was asking before too
                r.cmd("DoseA", ACCEPT); r.run(1)
            r.same("end", r.state("DoseA"), COMPLETE)
            r.near("booked = in the vessel", r.g("U.DoseA.KgEnd"), r.g("Pl.Mass"), 0.6)
            r.check("in the vessel", "not less than before, not more than 101.8 kg, or what was too much before", [d["m"], r.g("Pl.Mass")], d["m"] - 0.1 <= r.g("Pl.Mass") <= max(101.8, d["m"] + 0.6))


def to_step(n, more=0.0, first=None):
    def go(r):
        if first:
            first(r)
        r.start("DoseA", 100, 0)
        r.until(lambda: r.g("U.DoseA.Seq.nStep") == n, 200, 0.1)
        if more:
            r.run(more)
    return go


def leak(r):
    """half of the flow: three pulses are not enough, the operator is asked"""
    r.w("U.DoseA.InFl", 3.0)


def decide(r):
    r.start("DoseA", 100, 0)
    r.until(lambda: r.g("U.DoseA.Seq.nStep") == 4, 200, 0.1)
    r.w("Pl.Mass", r.g("Pl.Mass") + 4.0)                      # too much: a real question
    r.until(lambda: r.g("U.DoseA.Seq.nStep") == 7, 100, 0.1)


def resettle(r):
    to_step(2, 10)(r)
    r.cmd("DoseA", HOLD); r.run(15); r.cmd("DoseA", RESTART)
    r.until(lambda: r.g("U.DoseA.Seq.nStep") == 9, 10, 0.1); r.run(1)


step_of(1, "P13", 1, "D", "while it tares", to_step(1, 1))
step_of(3, "P14", 2, "D", "in the fine feed", to_step(3, 3))
step_of(4, "P15", 3, "D", "while it settles", to_step(4, 1))
step_of(5, "P16", 4, "D", "in the pass in which it judges the weight", to_step(5))
step_of(6, "P17", 1, "E", "in a pulse", to_step(6, 0.4, leak))
step_of(7, "P18", 2, "E", "while the operator is asked", decide)
step_of(9, "P19", 3, "E", "while it settles after a RESTART", resettle)
step_of(2, "P20", 4, "E", "in the coarse feed", to_step(2, 5))



def answered(answer, name, lane, text):
    """a weight question is answered, then RESTART; the power goes in the very pass in which RESTARTING turns into RUNNING"""
    @pair("F", lane, name, f"power loss in the one pass in which a RESTART turns into RUNNING, after the question was answered with '{text}'")
    class _:
        def before(r):
            coarse(r); r.cmd("DoseA", HOLD); r.run(15)
            if answer == INVESSEL:
                r.w("Pl.Mass", r.g("Pl.Mass") + 20.0)
            else:
                r.w("Pl.WJump", 20.0)
            r.run(15); r.cmd("DoseA", RESTART); r.run(1)
            asked = r.g("U.DoseA.nHold")
            r.cmd("DoseA", answer); r.w("U.DoseA.Ph.OpCmd", RESTART)
            r.until(lambda: r.state("DoseA") == RUNNING, 10, 0.1)
            return {"asked": asked, "met": [r.state("DoseA"), r.g("U.DoseA.nHold")]}

        def first(r):
            if answer == SCALEWRONG:
                r.w("Pl.WJump", 20.0)

        def after(r, d):
            r.same("before: asked, answered, and the pass is met", [d["asked"], d["met"]], [3, [RUNNING, 0]])
            r.run(20)
            r.same("HELD, power loss, no question", [r.state("DoseA"), r.g("U.DoseA.Ph.HoldCause"), r.g("U.DoseA.nHold")], [HELD, 7, 2])
            r.cmd("DoseA", RESTART); r.run(1)
            r.same("RESTART: not asked again", r.g("U.DoseA.nHold") != 3, True)
            end(r); r.same("end", r.state("DoseA"), COMPLETE)
            r.near("booked once", r.g("U.DoseA.Ph.WgAdd" if answer == INVESSEL else "U.DoseA.Ph.WgOff"), 20, 1.5)
            r.near("in the vessel", r.g("Pl.Mass"), 300, 2.5)


answered(INVESSEL, "P21", 1, "it is in the vessel")
answered(SCALEWRONG, "P22", 2, "the scale is wrong")


@pair("F", 3, "P23", "power loss while a STOP waits for a dosing valve that hangs open at a third, the scale is broken; both faults are still there afterwards")
class P23:
    def before(r):
        d = {"s": spare(r), "t": r.g("U.DoseA.Tot")}
        coarse(r)
        r.w("Pl.WtBreak", True); r.w("Pl.VC[1].StuckPos", 0.3); r.w("Pl.VC[1].Stuck", 3)
        r.cmd("DoseA", STOP); r.run(15)
        return dict(d, state=r.state("DoseA"))

    def first(r):
        r.w("Pl.WtBreak", True); r.w("Pl.VC[1].StuckPos", 0.3); r.w("Pl.VC[1].Stuck", 3)

    def after(r, d):
        r.same("before: STOPPING", d["state"], STOPPING)
        m = r.g("Pl.Mass"); r.run(60)
        r.check("a minute after the restart, 0.9 kg/s still come: nothing is final", f"state {STOPPING}, more than 40 kg came", [r.state("DoseA"), r.g("Pl.Mass") - m], r.state("DoseA") == STOPPING and r.g("Pl.Mass") - m > 40)
        r.same("the alarm of the valve is there again", field(r, "U.DoseA.AlmOpen"), True)
        r.w("Pl.VC[1].Stuck", 0); r.run(25); r.same("the valve shuts: STOPPED", r.state("DoseA"), STOPPED)
        r.near("used from the raw tank", r.g("U.DoseA.Tot") - d["t"], d["s"] - spare(r), 6)


@pair("F", 4, "P24", "a batch is stopped with an open weight question, and the power goes in the one pass before the batch report has the entry")
class P24:
    def before(r):
        batch(r, 2); r.until(lambda: r.g("U.DoseA.Net") > 80, 60)
        b.pcmd(r, HOLD); r.run(15); r.w("Pl.Mass", r.g("Pl.Mass") + 20.0); r.run(15); b.pcmd(r, RESTART); r.run(3)
        asked = r.g("U.DoseA.nHold")
        r.w("U.Proc.Ph.OpCmd", STOP); r.until(lambda: r.g("U.DoseA.Ph.Undecided"), 30, 0.1)
        return {"asked": asked, "met": [r.g("U.DoseA.Ph.Undecided"), r.g("U.Proc.Rep.nDec")]}

    def after(r, d):
        r.same("before: asked; broken off, nothing in the report yet", [d["asked"], d["met"]], [3, [True, 0]])
        r.run(20)
        r.same("the report has it, once", [r.g("U.Proc.Rep.nDec"), r.g("U.Proc.Rep.aD[1].What")], [1, 4])
        r.near("with its weights", r.g("U.Proc.Rep.aD[1].KgScale") - r.g("U.Proc.Rep.aD[1].KgHeld"), 20, 1)
