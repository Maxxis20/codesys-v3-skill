"""opcua.py <host> --bench test dose_tests.py [_L1_ ...] : one dosing phase. T1 to T8 and X1, X2: the first task; W1 to W16, R1 to R10, Q1 to Q4, Q9: the weight over a hold (section 7 of
as decided later: the operator decides, the block does not guess). tests.sh runs the lanes side by side. "True" = the content of the vessel in the plant model."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from rig import *  # noqa: E402,F403


def case(lane, text):
    """f(r) becomes test_L<lane>_<name>(p)"""
    def wrap(f):
        def test(p):
            r = Rig(p, lane, f.__name__, text)
            f(r)
            r.done()
        f.__globals__[f"test_L{lane}_{f.__name__}"] = test
        return test
    return wrap


def true(r):
    return r.g("Pl.Mass")


def dose(r, line, no, kg, most=300):
    """one dose to its end; (seconds, final weight)"""
    t0 = r.t
    r.start(line, kg, 0)
    r.until(lambda: r.state(line) not in (RUNNING, RESTARTING), most)
    e = r.entered(no, COMPLETE, t0)
    return (e - t0 if e else None), r.g(f"U.{line}.KgEnd")


def finish(r, line="DoseA", most=400):
    r.until(lambda: r.state(line) not in (RUNNING, RESTARTING), most)
    return r.state(line)


def feed_to(r, kg, line="DoseA", target=300):
    """a dose of 300 kg, held at about kg in the coarse feed, settled"""
    r.start(line, target, 0)
    r.until(lambda: r.g(f"U.{line}.Net") > kg, 200, 0.5)
    r.cmd(line, HOLD)
    r.run(15)


def held(r, line="DoseA"):
    """[state, hold cause, nHold, last refused command]"""
    return [r.state(line), r.g(f"U.{line}.Ph.HoldCause"), r.g(f"U.{line}.nHold"), r.g(f"U.{line}.Ph.Refused")]


def full(r, what="end", kg=300, tol=1.5, line="DoseA"):
    """COMPLETE, and the vessel really holds it"""
    r.same(f"{what}: state", finish(r, line), COMPLETE)
    r.near(f"{what}: kg by the block", r.g(f"U.{line}.KgEnd"), kg, tol)
    r.near(f"{what}: true kg", true(r), kg, tol + 0.3)


# ------------------------------------------------------------------------------------------------------------ the first task
@case(1, "dose 300 kg of A")
def T1(r):
    s, kg = dose(r, "DoseA", 1, 300)
    r.near("final weight", kg, 300, 1.5)
    r.near("true content", true(r), 300, 1.7)
    r.check("COMPLETE", "within 150 s", s, s is not None and s <= 150)
    r.same("alarms, holds", r.ph("DoseA", "Alarms", "Holds"), [0, 0])
    f = [e[0] for e in r.rec() if "FA" in e[1] and "CA" not in e[1]]
    r.check("fine feed alone", "10 to 30 s", f and r.off_after(["FA"], f[0]), f and 10 <= r.off_after(["FA"], f[0]) <= 30)


@case(1, "three doses of 300 kg of A, learning from in-flight 0")
def T2(r):
    err, infl = [], []
    for _ in range(3):
        _, kg = dose(r, "DoseA", 1, 300)
        err.append(kg - 300)
        infl.append(r.g("U.DoseA.InFl"))
        r.to_idle("DoseA")
    r.check("error of the three doses", "|3rd| < |1st| and <= 0.5 kg", err, abs(err[2]) < abs(err[0]) and abs(err[2]) <= 0.5)
    r.check("learned in-flight after each", "last 0.4 to 1.0 kg", infl, 0.4 <= infl[2] <= 1.0)


@case(1, "HOLD in the coarse feed, 60 s, RESTART")
def T3(r):
    r.start("DoseA", 300, 0)
    r.until(lambda: r.g("U.DoseA.Net") > 80, 60)
    t0, m0 = r.t, true(r)
    r.cmd("DoseA", HOLD)
    r.run(4.9)
    m5 = true(r)
    r.run(55)
    r.check("valves commanded shut", "within 1 s", r.off_after(["CA", "FA"], t0), r.off_after(["CA", "FA"], t0) <= 1)
    r.check("landed after HOLD in 5 s, 60 s", "only what was falling: <= 12 kg, still from 5 s on", [m5 - m0, true(r) - m0], true(r) - m0 <= 12 and true(r) - m5 <= 0.3)
    r.same("HELD by the operator, weight fixed", held(r)[:3], [HELD, 5, 2])
    r.near("weight that the dose has", r.g("U.DoseA.WHold"), true(r), 0.5)
    r.cmd("DoseA", RESTART)
    r.same("no question", r.state("DoseA"), RESTARTING)
    full(r)
    r.near("hold recorded, s", r.g("U.DoseA.Ph.HoldSec"), 60, 1)
    r.same("number of holds", r.g("U.DoseA.Ph.Holds"), 1)
    r.same("nothing learned from a held dose", r.g("U.DoseA.InFl"), 0.0)


@case(1, "ABORT in the coarse feed")
def T4(r):
    r.start("DoseA", 300, 0)
    r.until(lambda: r.g("U.DoseA.Net") > 80, 60)
    t0 = r.t
    r.cmd("DoseA", ABORT)
    r.run(12)
    r.check("outputs safe", "within 1 s", r.off_after(["CA", "FA"], t0), r.off_after(["CA", "FA"], t0) <= 1)
    r.same("state", r.state("DoseA"), ABORTED)
    r.near("booked amount with what was still falling, against the true one", r.g("U.DoseA.KgEnd"), true(r), 1.0)
    r.cmd("DoseA", START)
    r.same("START refused", r.ph("DoseA", "State", "Refused"), [ABORTED, 101])
    r.cmd("DoseA", RESET)
    r.same("RESET before the acknowledgement refused", r.ph("DoseA", "State", "Refused"), [ABORTED, 611])
    r.to_idle("DoseA")
    r.same("RESET after it", r.state("DoseA"), IDLE)
    r.cmd("DoseA", START)
    r.same("START then", r.state("DoseA"), RUNNING)


@case(2, "coarse valve of A stuck closed; partly blocked; stuck at 30 %")
def T5(r):
    r.w("Pl.VC[1].Stuck", 1)
    r.start("DoseA", 300, 0)
    f = r.until(lambda: r.g("U.DoseA.Seq.nStep") == 2, 20, 0.1)
    s = r.until(lambda: r.state("DoseA") != RUNNING, 30, 0.1)
    c = r.g("U.DoseA.Ph.HoldCause")
    r.run(12)
    r.check("stuck closed", "cause 2 no flow within 10 s, then HELD", [c, s, r.state("DoseA")], f is not None and c == 2 and s is not None and s <= 10 and r.state("DoseA") == HELD)
    r.cmd("DoseA", ABORT); r.run(12); r.to_idle("DoseA")
    r.w("Pl.VC[1].Stuck", 0); r.w("Pl.VC[1].Block", 0.3)
    r.w("U.DoseA.XvC.OpReset", True); r.run(10)
    r.w("Pl.Mass", 0.0); r.run(20)
    r.start("DoseA", 300, 0)
    r.until(lambda: r.state("DoseA") == HELD, 400)
    c, fed, lim = r.g("U.DoseA.Ph.HoldCause"), r.g("U.DoseA.rFeed"), 1.5 * (288 / 3 + 12 / 0.4) + 30
    r.check("partly blocked, limit switch says open", f"cause 1 time-out at {lim:.0f} +- 2 s of feeding", [c, fed], c == 1 and abs(fed - lim) <= 2)
    r.run(12)
    r.near("weight that the dose has: the flow was a third, so less was falling", r.g("U.DoseA.WHold"), true(r), 0.5)
    r.w("Pl.VC[1].Block", 1.0)
    r.cmd("DoseA", RESTART)
    r.same("RESTART asks nothing", r.state("DoseA"), RESTARTING)
    full(r, "after the repair")
    r.to_idle("DoseA"); r.w("Pl.Mass", 0.0); r.run(20)
    r.w("Pl.VC[1].StuckPos", 0.3)
    r.start("DoseA", 300, 0)
    r.until(lambda: r.g("U.DoseA.Net") > 20, 60)
    r.w("Pl.VC[1].Stuck", 3)
    r.until(lambda: r.state("DoseA") in (HOLDING, HELD), 60)
    r.same("stuck at 30 %, no limit switch: device", r.g("U.DoseA.Ph.HoldCause"), 4)


@case(2, "raw tank A empty in the middle of a dose")
def T6(r):
    r.w("Pl.aStock[1]", 380.0); r.run(20)
    r.start("DoseA", 300, 0)
    r.until(lambda: r.g("U.DoseA.Net") > 100, 60)
    r.w("Pl.aStock[1]", 49.0)
    t0 = r.t
    r.until(lambda: r.state("DoseA") == HELD, 40)
    t = r.entered(1, HOLDING, t0)
    r.run(12)
    r.check("found", "within 10 s", t - t0 if t else None, t is not None and t - t0 <= 10)
    r.same("no flow: HELD, cause 2, ACCEPT offered", r.ph("DoseA", "State", "HoldCause", "Decision"), [HELD, 2, 3])
    r.cmd("DoseA", ACCEPT)
    r.same("ACCEPT", r.state("DoseA"), COMPLETE)
    r.near("with what is there", r.g("U.DoseA.KgEnd"), true(r), 1.0)
    r.same("logged with the reason", [e[3] for e in r.events(t0, 1, 8)], [11.0])
    r.to_idle("DoseA")
    r.start("DoseA", 300, 0)
    r.same("START with too little stock refused", r.ph("DoseA", "State", "Refused"), [IDLE, 102])


@case(2, "load cells jump by +50 kg in the fine feed; the jump goes away again")
def T7(r):
    r.start("DoseA", 300, 0)
    r.until(lambda: r.g("U.DoseA.Seq.nStep") == 3, 200)
    r.run(5)
    r.w("Pl.WJump", 50.0)
    t0 = r.t
    r.run(15)
    r.same("weighing fault, no ACCEPT", r.ph("DoseA", "State", "HoldCause", "Decision"), [HELD, 3, 0])
    r.check("valves commanded shut", "within 1 s", r.off_after(["CA", "FA"], t0), r.off_after(["CA", "FA"], t0) <= 1)
    r.near("weight that the dose has", r.g("U.DoseA.WHold"), true(r), 0.7)
    r.cmd("DoseA", RESTART)
    r.same("RESTART with the jump still there: refused, question", held(r), [HELD, 3, 3, 317])
    r.run(600)
    r.same("no time answers it", held(r)[:3], [HELD, 3, 3])
    r.w("Pl.WJump", 0.0)
    r.run(15)
    r.cmd("DoseA", RESTART)
    r.same("the scale is back at the weight: RESTART is taken", r.state("DoseA"), RESTARTING)
    full(r)


@case(3, "dose 250 kg of B, then 5 kg of C")
def T8(r):
    s, kg = dose(r, "DoseB", 2, 250)
    r.check("B", "COMPLETE within 180 s, 250 +- 1.25 kg", [s, kg], s is not None and s <= 180 and abs(kg - 250) <= 1.25)
    s, kg = dose(r, "DoseC", 3, 5)
    r.check("C", "COMPLETE within 60 s, 5 +- 0.1 kg", [s, kg], s is not None and s <= 60 and abs(kg - 5) <= 0.1)
    r.notes.append(f"fine pulses of C: {r.g('U.DoseC.nPulse')}")


@case(3, "one scale, one dose; outlet shut while a dose runs, an open outlet blocks a dose")
def X1(r):
    r.start("DoseA", 300, 0)
    r.start("DoseB", 100, 0)
    r.same("a second dose refused", r.ph("DoseB", "State", "Refused"), [IDLE, 104])
    r.w("U.XvOut.OpMode", 1); r.run(1)
    t0 = r.t
    r.w("U.XvOut.OpOpen", True); r.run(5)
    r.same("outlet by hand: stays shut, logged", [r.g("U.XvOut.OpenCmd"), len(r.events(t0, 111, 7))], [False, 1])
    r.w("U.DoseA.XvF.OpMode", 1); r.run(0.2)
    r.same("valve of a running dose to Man: back in Auto, logged", [r.g("U.DoseA.XvF.OpMode"), len(r.events(t0, 102, 6))], [2, 1])
    r.cmd("DoseA", ABORT); r.run(12); r.to_idle("DoseA")
    r.w("U.XvOut.OpOpen", True); r.run(5)
    r.same("outlet opens without a dose", r.g("U.XvOut.Opened"), True)
    r.start("DoseA", 300, 0)
    r.same("outlet open: the dose is refused", r.ph("DoseA", "State", "Refused"), [IDLE, 103])
    r.w("U.DoseA.XvF.OpMode", 1); r.run(0.5); r.w("U.DoseA.XvF.OpOpen", True); r.run(3)
    r.same("dosing valve by hand with the outlet open: stays shut", r.g("U.DoseA.XvF.OpenCmd"), False)


@case(3, "too much in-flight learned: three pulses, then the operator decides; 5 kg too much: the operator decides")
def X2(r):
    r.w("U.DoseA.InFl", 3.0); r.run(0.2)
    r.start("DoseA", 300, 0.2)
    r.until(lambda: r.g("U.DoseA.Seq.nStep") == 7 or r.state("DoseA") != RUNNING, 300)
    r.run(0.3)
    r.same("3 pulses, still under: step, decision, pulses", [r.g("U.DoseA.Seq.nStep"), r.g("U.DoseA.Ph.Decision"), r.g("U.DoseA.nPulse")], [7, 1, 3])
    r.run(60)
    r.same("it waits", r.state("DoseA"), RUNNING)
    r.cmd("DoseA", ACCEPT)
    r.same("ACCEPT", r.state("DoseA"), COMPLETE)
    r.to_idle("DoseA")
    r.start("DoseA", 100, 0)
    r.until(lambda: r.g("U.DoseA.Seq.nStep") == 4, 200, 0.1)
    r.w("Pl.Mass", true(r) + 5.0)
    r.until(lambda: r.g("U.DoseA.Seq.nStep") == 7 or r.state("DoseA") != RUNNING, 30)
    r.same("5 kg too much: decision", r.g("U.DoseA.Ph.Decision"), 2)
    r.cmd("DoseA", ABORT)
    r.run(12)
    r.same("the other choice", r.state("DoseA"), ABORTED)


# ------------------------------------------------------------------------------------------- the weight over a hold (section 7)
@case(4, "the scale makes a step during the hold, up and down, inside and outside the band of 0.5 kg; it goes back, RESTART")
def W1(r):
    for step, asks in ((0.25, False), (-0.25, False), (1.2, True), (-1.2, True), (14.0, True), (-14.0, True), (60.0, True)):
        r.w("Pl.Mass", 0.0); r.run(15)
        feed_to(r, 80)
        r.w("Pl.WJump", step); r.run(15)
        r.cmd("DoseA", RESTART)
        got = held(r)
        if asks:
            r.same(f"step {step:+g} kg: refused, question", got, [HELD, 5, 3, 317])
            hold, scale = r.ph("DoseA", "WgHeld", "WgScale")
            r.near(f"step {step:+g} kg: the difference of the two weights shown", scale - hold, step, 0.4)
            r.near(f"step {step:+g} kg: weight of the hold", hold, true(r), 0.6)
            r.w("Pl.WJump", 0.0); r.run(15)
            r.cmd("DoseA", RESTART)
        else:
            r.same(f"step {step:+g} kg: taken", got[0], RESTARTING)
        full(r, f"step {step:+g} kg", tol=1.5 + (0 if asks else 0.3))
        r.w("Pl.WJump", 0.0); r.to_idle("DoseA")


@case(4, "20 kg poured in during the hold: 'the material is in the vessel'")
def W2(r):
    feed_to(r, 80)
    s0 = r.g("Pl.aStock[1]") + true(r)
    r.w("Pl.Mass", true(r) + 20.0); r.run(15)
    r.cmd("DoseA", INVESSEL)
    r.same("the answer before the question: refused", r.g("U.DoseA.Ph.Refused"), 1001)
    r.cmd("DoseA", RESTART)
    r.same("question", held(r), [HELD, 5, 3, 317])
    r.cmd("DoseA", ACCEPT)
    r.same("ACCEPT is not offered", r.ph("DoseA", "State", "Refused", "Decision"), [HELD, 801, 0])
    t0, w = r.t, r.ph("DoseA", "WgHeld", "WgScale")
    r.cmd("DoseA", INVESSEL)
    r.same("answered: still HELD, no question", held(r)[:3], [HELD, 5, 2])
    e = r.events(t0 - 0.05, 1, 20)
    r.check("logged once with both weights", "scale - held = 20 +- 0.5", e, len(e) == 1 and abs(e[0][4] - e[0][3] - 20) < 0.5 and abs(e[0][3] - w[0]) < 0.5)
    r.near("booked as added in the hold", r.g("U.DoseA.Ph.WgAdd"), 20, 0.5)
    r.cmd("DoseA", RESTART)
    full(r)
    r.near("the valve gave", r.g("U.DoseA.KgEnd") - r.g("U.DoseA.Ph.WgAdd"), 280, 2)
    r.near("total of the raw material = drop of the raw tank", r.g("U.DoseA.Tot"), s0 - r.g("Pl.aStock[1]") - 0.0, 1.0)


@case(4, "the scale is off by +14, -14 and +60 kg from the hold on: 'the scale is wrong'")
def W3(r):
    for step in (14.0, -14.0, 60.0):
        r.w("Pl.Mass", 0.0); r.run(15)
        feed_to(r, 80)
        r.w("Pl.WJump", step); r.run(15)
        r.cmd("DoseA", RESTART)
        r.same(f"{step:+g} kg: question", held(r)[:3], [HELD, 5, 3])
        r.cmd("DoseA", SCALEWRONG)
        r.same(f"{step:+g} kg: answered", held(r)[:3], [HELD, 5, 2])
        r.cmd("DoseA", RESTART)
        full(r, f"{step:+g} kg")
        r.near(f"{step:+g} kg: in the record, not in the dose", r.g("U.DoseA.Ph.WgOff"), step, 0.4)
        r.same(f"{step:+g} kg: nothing added", r.g("U.DoseA.Ph.WgAdd"), 0.0)
        r.to_idle("DoseA"); r.w("Pl.WJump", 0.0)


@case(1, "a step of the scale while the material is still falling, 0.1 to 4 s after the HOLD in the coarse feed")
def W4(r):
    for late, step in ((0.1, -8.0), (0.1, 8.0), (1.0, -12.0), (1.0, 12.0), (2.0, -5.0), (2.0, 5.0), (4.0, -2.5), (4.0, 2.5)):
        r.w("Pl.Mass", 0.0); r.run(15)
        r.start("DoseA", 300, 0)
        r.until(lambda: r.g("U.DoseA.Net") > 80, 60, 0.5)
        r.cmd("DoseA", HOLD)
        r.run(late)
        r.w("Pl.WJump", step); r.run(20)
        r.cmd("DoseA", RESTART)
        what = f"{step:+g} kg after {late:g} s"
        r.same(what + ": question", held(r)[2:], [3, 317])
        r.near(what + ": weight that the dose has", r.g("U.DoseA.WHold"), true(r), 1.0)
        r.cmd("DoseA", SCALEWRONG); r.cmd("DoseA", RESTART)
        full(r, what, tol=2.0)
        r.to_idle("DoseA"); r.w("Pl.WJump", 0.0)


@case(2, "HOLD at any moment of the coarse feed of A, nothing disturbs it: never a question")
def W5a(r):
    any_moment(r, ((2, 0.2), (2, 0.8), (2, 1.5), (2, 2.5), (2, 4.0), (2, 30.0)))


@case(1, "the same in the fine feed and while it settles")
def W5b(r):
    any_moment(r, ((3, 0.3), (3, 1.0), (3, 2.0), (3, 4.0), (3, 12.0), (4, 0.5), (4, 2.0)))


def any_moment(r, at):
    for step, secs in at:
        r.w("Pl.Mass", 0.0); r.run(15)
        r.start("DoseA", 200, 0)
        r.until(lambda: r.g("U.DoseA.Seq.nStep") == step, 300, 0.1)
        r.run(secs)
        r.cmd("DoseA", HOLD)
        r.run(20)
        r.near(f"step {step} + {secs:g} s: weight of the hold", r.g("U.DoseA.WHold"), true(r), 0.4)
        exp, ref = r.g("U.DoseA.rExp"), r.g("U.DoseA.rRef")
        r.near(f"step {step} + {secs:g} s: expected {exp:.1f} kg more, came", true(r) - ref, exp, 0.8)
        r.cmd("DoseA", RESTART)
        r.same(f"step {step} + {secs:g} s: RESTART taken", r.state("DoseA"), RESTARTING)
        full(r, f"step {step} + {secs:g} s", kg=200)
        r.to_idle("DoseA")


@case(3, "HOLD at some moments of a dose of B, noise of the agitator at 30 %: a question without a reason?")
def W5E(r):
    noisy(r, (("DoseB", 2, 60, 1.0, ((2, 1.0), (2, 12.0), (3, 0.5), (3, 8.0))),), "none", 0)


@case(1, "the same for 20 kg of C with its pump")
def W5C(r):
    noisy(r, (("DoseC", 3, 20, 0.4, ((2, 1.0), (2, 30.0), (3, 1.0), (3, 8.0), (4, 1.0))),), "at most 1 of 5", 1)


@case(4, "the same for 3 kg of C: its tolerance of 0.1 kg is as large as the noise of the scale")
def W5D(r):
    noisy(r, (("DoseC", 3, 3, 0.1, ((2, 3.0), (3, 1.0), (3, 8.0))),), "at most 1 of 3", 1)


def noisy(r, plan, want, most):
    r.w("Pl.Mass", 300.0); r.run(15)
    r.start("Agi", 30, 0); r.run(20)
    asked = {}
    for line, no, kg, tol, at in plan:
        for step, secs in at:
            r.w("Pl.Mass", 300.0); r.run(20)
            r.start(line, kg, 0)
            r.until(lambda: r.g(f"U.{line}.Seq.nStep") == step, 300, 0.1)
            r.run(secs); r.cmd(line, HOLD); r.run(25)
            r.cmd(line, RESTART)
            if r.g(f"U.{line}.nHold") == 3:
                asked[line] = asked.get(line, 0) + 1
                r.cmd(line, INVESSEL); r.cmd(line, RESTART)
            finish(r, line)
            if r.state(line) == RUNNING or r.g(f"U.{line}.Seq.nStep") == 7:
                r.cmd(line, ACCEPT)
            r.check(f"{line} {kg} kg, step {step} + {secs:g} s", f"COMPLETE, true {kg} +- {tol + 0.15:g}", [r.state(line), true(r) - 300], r.state(line) == COMPLETE and abs(true(r) - 300 - kg) <= tol + 0.15)
            r.to_idle(line)
    n = sum(asked.values())
    r.check("questions without a reason", want, n, n <= most)


@case(4, "own material by hand in the hold: weighed, counts to the target")
def W6(r):
    feed_to(r, 80)
    m0 = true(r)
    r.w("U.DoseA.XvC.OpMode", 1); r.run(0.5); r.w("U.DoseA.XvC.OpOpen", True); r.run(10)
    r.cmd("DoseA", RESTART)
    r.same("RESTART with the valve open by hand: refused", held(r)[2:], [2, 318])
    r.cmd("DoseA", ACCEPT)
    r.same("ACCEPT then: refused too", r.g("U.DoseA.Ph.Refused"), 801)
    r.w("U.DoseA.XvC.OpClose", True); r.run(1)
    r.cmd("DoseA", RESTART)
    r.same("just shut, still falling: refused", held(r)[2:], [2, 318])
    r.run(15)
    r.near("booked as by hand", r.g("U.DoseA.Ph.WgHand"), true(r) - m0, 0.5)
    r.near("the weight of the hold moves with it", r.g("U.DoseA.WHold"), true(r), 0.5)
    r.same("logged", len(r.events(0, 1, 17)), 1)
    r.cmd("DoseA", RESTART)
    r.same("RESTART asks nothing", r.state("DoseA"), RESTARTING)
    full(r)
    r.same("nothing added from elsewhere", r.g("U.DoseA.Ph.WgAdd"), 0.0)


@case(4, "HOLD 0.5 and 2 s after START, before the tare; then by hand, or poured in")
def W7(r):
    for secs, how in ((0.5, "hand"), (2.0, "hand"), (0.5, "pour"), (2.0, "pour")):
        r.w("Pl.Mass", 200.0); r.run(15)
        r.start("DoseA", 300, 0); r.run(secs); r.cmd("DoseA", HOLD)
        what = f"{secs:g} s, {how}"
        if how == "hand":
            r.w("U.DoseA.XvC.OpMode", 1); r.run(0.2); r.w("U.DoseA.XvC.OpOpen", True); r.run(8); r.w("U.DoseA.XvC.OpClose", True); r.run(15)
            r.near(what + ": booked", r.g("U.DoseA.Ph.WgHand"), true(r) - 200, 0.6)
            r.cmd("DoseA", RESTART)
        else:
            r.w("Pl.Mass", 230.0); r.run(20)                 # while the block is still looking for its tare
            r.cmd("DoseA", RESTART)
            r.same(what + ": question", held(r)[2:], [3, 317])
            r.cmd("DoseA", INVESSEL)
            r.near(what + ": booked as added", r.g("U.DoseA.Ph.WgAdd"), 30, 0.6)
            r.cmd("DoseA", RESTART)
        r.same(what + ": end", finish(r), COMPLETE)
        r.near(what + ": true kg of the dose", true(r) - 200, 300, 1.8)
        r.to_idle("DoseA")


@case(4, "the scale makes a step while material is dosed by hand; and one that hides under it")
def W8(r):
    for k, (step, back) in enumerate(((30.0, True), (-30.0, True), (6.0, True), (-6.0, True), (-30.0, False), (14.0, False)), 1):
        r.w("Pl.Mass", 0.0); r.run(15)
        feed_to(r, 80)
        w0 = r.g("U.DoseA.WHold")
        r.w("U.DoseA.XvC.OpMode", 1); r.run(0.5); r.w("U.DoseA.XvC.OpOpen", True); r.run(5)
        r.w("Pl.WJump", step); r.run(5)
        r.w("U.DoseA.XvC.OpClose", True); r.run(20)
        r.same(f"{step:+g} kg: nothing booked, logged", [r.g("U.DoseA.Ph.WgHand"), len(r.events(0, 1, 18))], [0.0, k])
        r.near(f"{step:+g} kg: the weight of the hold stays", r.g("U.DoseA.WHold"), w0, 0.001)
        r.cmd("DoseA", RESTART)
        r.same(f"{step:+g} kg: question", held(r)[2:], [3, 317])
        if back:                                              # the scale is right again: now the material is in the vessel
            r.w("Pl.WJump", 0.0); r.run(15)
            r.cmd("DoseA", INVESSEL)
        else:                                                 # it stays wrong: by hand counts what the valve must have given
            r.cmd("DoseA", SCALEWRONG)
            r.near(f"{step:+g} kg stays: scale error in the record", r.g("U.DoseA.Ph.WgOff"), step, 1.5)
        r.near(f"{step:+g} kg: by hand", r.g("U.DoseA.Ph.WgHand"), 29, 2.5)
        r.cmd("DoseA", RESTART)
        full(r, f"{step:+g} kg", tol=1.5 if back else 3.0)
        r.w("Pl.WJump", 0.0)
        r.to_idle("DoseA")


@case(1, "the valve of another material in the hold: by hand it stays shut; opened on the spot, its flow brings the question")
def W9(r):
    feed_to(r, 80)
    m0 = true(r)
    r.w("U.DoseB.XvC.OpMode", 1); r.run(0.5); r.w("U.DoseB.XvC.OpOpen", True); r.run(5)
    r.same("by hand: shut", [r.g("U.DoseB.XvC.OpenCmd"), round(true(r) - m0, 1)], [False, 0.0])
    r.w("Pl.VC[2].Stuck", 2); r.run(10)
    r.cmd("DoseA", RESTART)
    r.same("RESTART while it flows: refused", held(r)[2:], [2, 318])
    r.w("Pl.VC[2].Stuck", 0); r.run(15)
    b = true(r) - m0
    r.cmd("DoseA", RESTART)
    r.same("then: question", held(r)[2:], [3, 317])
    r.cmd("DoseA", INVESSEL)
    r.near("booked as added, not as dosed", r.g("U.DoseA.Ph.WgAdd"), b, 0.5)
    r.cmd("DoseA", RESTART)
    full(r)
    r.to_idle("DoseA"); r.w("Pl.Mass", 0.0); r.w("U.DoseB.XvC.OpReset", True); r.w("U.DoseB.XvC.OpMode", 2); r.run(15)
    r.start("DoseA", 300, 0)
    r.until(lambda: r.g("U.DoseA.Net") > 80, 60)
    r.w("Pl.VC[2].Stuck", 2); r.run(15)
    r.same("opened on the spot while the dose runs: HELD, cause 8", held(r)[:2], [HELD, 8])
    r.w("Pl.VC[2].Stuck", 0); r.run(20)
    r.cmd("DoseA", RESTART)
    r.same("and the question", held(r)[2:], [3, 317])
    hold, scale = r.ph("DoseA", "WgHeld", "WgScale")
    r.near("the scale shown is what is in the vessel", scale, true(r), 0.6)
    b = scale - hold
    r.check("part of B came after the hold", "> 1 kg", round(b, 2), b > 1)
    r.cmd("DoseA", INVESSEL)
    r.near("booked as added", r.g("U.DoseA.Ph.WgAdd"), b, 0.5)
    r.cmd("DoseA", RESTART)
    r.same("end", finish(r), COMPLETE)
    r.near("the vessel holds the target", true(r), 300, 1.8)


@case(1, "ACK pressed late never accepts a dose; ACCEPT is a command of its own")
def W10(r):
    r.w("Pl.VC[1].Block", 0.0); r.w("Pl.VF[1].Block", 0.0)
    r.start("DoseA", 300, 0)
    r.until(lambda: r.state("DoseA") == HELD, 60)
    r.run(30)
    r.same("no flow, ACCEPT offered", r.ph("DoseA", "HoldCause", "Decision", "AckNeeded"), [2, 3, True])
    for _ in range(3):
        r.cmd("DoseA", ACK); r.run(5)
    r.same("ACK, 3 times: HELD, only acknowledged", r.ph("DoseA", "State", "Decision", "AckNeeded"), [HELD, 3, False])
    r.w("Pl.VC[1].Block", 1.0); r.w("Pl.VF[1].Block", 1.0)
    r.cmd("DoseA", RESTART)
    full(r)


@case(2, "the scale fails while the question is open: broken wire, no number")
def W11(r):
    feed_to(r, 80)
    r.w("Pl.Mass", true(r) + 20.0); r.run(15)
    r.cmd("DoseA", RESTART)
    r.same("question", held(r)[2:], [3, 317])
    for fault in ("WtBreak", "WtNaN"):
        r.w("Pl." + fault, True); r.run(5)
        for c, no in ((INVESSEL, 1019), (SCALEWRONG, 1119), (RESTART, 319)):
            r.cmd("DoseA", c)
            r.same(f"{fault}: command {c} refused, the question stays", held(r)[2:], [3, no])
        r.w("Pl." + fault, False); r.run(1)
        r.cmd("DoseA", INVESSEL)
        r.same(f"{fault}: just back, not settled", held(r)[2:], [3, 1019])
        r.run(15)
    r.cmd("DoseA", INVESSEL)
    r.near("then it is taken", r.g("U.DoseA.Ph.WgAdd"), 20, 0.5)
    r.cmd("DoseA", RESTART)
    full(r)


@case(2, "the wire of the scale breaks in the coarse feed and is repaired")
def W12(r):
    r.start("DoseA", 300, 0)
    r.until(lambda: r.g("U.DoseA.Net") > 80, 60)
    r.w("Pl.WtBreak", True); r.run(15)
    r.same("weighing fault; the weight cannot settle", held(r)[:3], [HELD, 3, 1])
    r.cmd("DoseA", RESTART)
    r.same("RESTART refused: scale bad", r.g("U.DoseA.Ph.Refused"), 319)
    r.w("Pl.WtBreak", False); r.run(15)
    r.near("repaired: the weight that the dose has", r.g("U.DoseA.WHold"), true(r), 0.8)
    r.cmd("DoseA", RESTART)
    r.same("no question", r.state("DoseA"), RESTARTING)
    full(r)


@case(3, "the operator is asked for a decision; meanwhile something is poured in; ACCEPT")
def W13(r):
    r.w("U.DoseA.InFl", 3.0); r.run(0.2)
    r.start("DoseA", 300, 0.2)
    r.until(lambda: r.g("U.DoseA.Seq.nStep") == 7 or r.state("DoseA") != RUNNING, 300)
    r.run(5)
    k0 = r.g("U.DoseA.KgEnd")
    r.w("Pl.Mass", true(r) + 5.0); r.run(15)
    r.cmd("DoseA", ACCEPT); r.run(20)
    r.same("ACCEPT refused, HELD: the weight changed", held(r), [HELD, 14, 3, 817])
    r.near("the dose keeps its weight", r.g("U.DoseA.WHold") - r.g("U.DoseA.rTare"), k0, 0.01)
    r.cmd("DoseA", RESTART)
    r.same("question", held(r)[2:], [3, 317])
    r.cmd("DoseA", INVESSEL); r.cmd("DoseA", RESTART); r.run(20)
    r.same("5 kg more than before: too much, asked again", r.ph("DoseA", "State", "Decision"), [RUNNING, 2])
    r.cmd("DoseA", ACCEPT)
    r.near("accepted with what is there", r.g("U.DoseA.KgEnd"), true(r), 0.6)


@case(3, "poured in between START and the tare, and between RESTART and the feed")
def W14(r):
    r.w("Pl.Mass", 100.0); r.run(15)
    r.start("DoseA", 300, 0); r.run(1)
    r.w("Pl.Mass", 108.0); r.run(25)
    r.same("before the tare: HELD, cause 14, question", held(r)[:3], [HELD, 14, 3])
    r.cmd("DoseA", RESTART)
    r.same("question", held(r)[2:], [3, 317])
    r.cmd("DoseA", INVESSEL); r.cmd("DoseA", RESTART)
    r.until(lambda: r.g("U.DoseA.Net") > 80, 60)
    r.cmd("DoseA", HOLD); r.run(15); r.cmd("DoseA", RESTART); r.run(1)
    r.w("Pl.Mass", true(r) + 6.0); r.run(15)
    r.same("between RESTART and feed: HELD again, question", held(r)[:3], [HELD, 14, 3])
    m, t = true(r), r.events(0, 1, 19)[-1]
    r.near("the two weights in the log", t[4] - t[3], 6, 1.0)
    r.cmd("DoseA", INVESSEL); r.cmd("DoseA", RESTART)
    r.same("end", finish(r), COMPLETE)
    r.near("true kg of the dose", true(r) - 100, 300, 1.8)


@case(3, "RESTART, HOLD at once, several times; a step of the scale in one of them; STOP and ABORT with the question open")
def W15(r):
    feed_to(r, 80)
    for secs in (1, 1, 5, 7):                                # RESTART settles for 3 s: the last two are holds of a dose that feeds again
        a = true(r)
        r.cmd("DoseA", RESTART); r.run(secs); r.cmd("DoseA", HOLD); r.run(15)
        r.check(f"RESTART + {secs} s: it had fed", secs > 3, round(true(r) - a, 2), (true(r) - a > 0.5) == (secs > 3))
        r.near(f"RESTART + {secs} s, HOLD: the weight is still right", r.g("U.DoseA.WHold"), true(r), 0.6)
    r.cmd("DoseA", RESTART); r.run(1); r.cmd("DoseA", HOLD); r.run(0.5)
    r.w("Pl.WJump", 8.0); r.run(15)
    r.cmd("DoseA", RESTART)
    r.same("step of 8 kg after it: question", held(r)[2:], [3, 317])
    r.cmd("DoseA", STOP); r.run(3)
    r.same("STOP is possible", r.state("DoseA"), STOPPED)
    r.near("booked is what the dose had, not what the scale says", r.g("U.DoseA.KgEnd"), true(r), 0.8)
    r.to_idle("DoseA"); r.w("Pl.WJump", 0.0); r.w("Pl.Mass", 0.0); r.run(15)
    feed_to(r, 80)
    r.w("Pl.WJump", -20.0); r.run(15); r.cmd("DoseA", RESTART); r.cmd("DoseA", ABORT); r.run(3)
    r.same("ABORT is possible", r.state("DoseA"), ABORTED)
    r.near("booked", r.g("U.DoseA.KgEnd"), true(r), 0.8)


@case(4, "weighing faults of +-50 and +-12 kg in the coarse feed, both answers")
def W16(r):
    for step, ans in ((50.0, SCALEWRONG), (-50.0, SCALEWRONG), (12.0, SCALEWRONG), (-14.0, SCALEWRONG), (30.0, INVESSEL)):
        r.w("Pl.Mass", 0.0); r.run(15)
        r.start("DoseA", 300, 0)
        r.until(lambda: r.g("U.DoseA.Net") > 80, 60)
        if ans == INVESSEL:
            r.w("Pl.Mass", true(r) + step)
        else:
            r.w("Pl.WJump", step)
        r.run(20)
        what = f"{step:+g} kg, {'it is in the vessel' if ans == INVESSEL else 'the scale is wrong'}"
        r.same(what + ": HELD, cause 3", held(r)[:3], [HELD, 3, 2])
        r.near(what + ": weight that the dose has", r.g("U.DoseA.WHold"), true(r) - (step if ans == INVESSEL else 0), 1.0)
        r.cmd("DoseA", RESTART)
        r.same(what + ": question", held(r)[2:], [3, 317])
        r.cmd("DoseA", ans); r.cmd("DoseA", RESTART)
        full(r, what, tol=2.0)
        r.to_idle("DoseA"); r.w("Pl.WJump", 0.0)


# ------------------------------------------------------------------------------------------- what a fresh reader of the block found
def by_hand(r, secs, line="DoseA", valve="XvC", shut=True):
    r.w(f"U.{line}.{valve}.OpMode", 1); r.run(0.5); r.w(f"U.{line}.{valve}.OpOpen", True); r.run(secs)
    if shut:
        r.w(f"U.{line}.{valve}.OpClose", True); r.run(20)


@case(1, "the scale fails while a dosing valve is open by hand, in a hold and in IDLE: the valve shuts")
def R1(r):
    for fault in ("WtBreak", "WtNaN"):
        for where in ("hold", "IDLE"):
            r.w("Pl.Mass", 0.0); r.run(15)
            if where == "hold":
                feed_to(r, 80)
                base = r.g("U.DoseA.WHold")
            by_hand(r, 5, shut=False)
            r.same(f"{fault}, {where}: open", r.g("U.DoseA.XvC.OpenCmd"), True)
            r.w("Pl." + fault, True); r.run(1)
            r.same(f"{fault}, {where}: shut within 1 s", r.g("U.DoseA.XvC.OpenCmd"), False)
            r.w("U.DoseA.XvC.OpClose", True); r.w("Pl." + fault, False); r.run(20)
            if where == "hold":
                r.cmd("DoseA", RESTART)
                r.same(f"{fault}: a question, for nobody has weighed it", r.g("U.DoseA.nHold"), 3)
                r.cmd("DoseA", INVESSEL)
                r.near(f"{fault}: by hand + added = what came", r.g("U.DoseA.Ph.WgHand") + r.g("U.DoseA.Ph.WgAdd") + base, true(r), 1.0)
                r.near(f"{fault}: weight that the dose has", r.g("U.DoseA.WHold"), true(r), 0.5)
                r.cmd("DoseA", RESTART); full(r, fault); r.to_idle("DoseA")
            r.w("U.DoseA.XvC.OpMode", 2); r.run(1)


@case(2, "100 kg by hand and a step of the scale of 6 kg, up and down: it does not hide under the large amount")
def R2(r):
    for step in (6.0, -6.0):
        r.w("Pl.Mass", 0.0); r.run(15)
        feed_to(r, 80)
        by_hand(r, 20, shut=False)
        r.w("Pl.WJump", step); r.run(13); r.w("U.DoseA.XvC.OpClose", True); r.run(20)
        r.same(f"{step:+g} kg: nothing booked, question", [r.g("U.DoseA.Ph.WgHand"), r.g("U.DoseA.nHold")], [0.0, 3])
        r.near(f"{step:+g} kg: shown for the question", r.g("U.DoseA.Ph.WgOpen"), 99, 5)
        r.cmd("DoseA", SCALEWRONG)
        r.near(f"{step:+g} kg: scale error", r.g("U.DoseA.Ph.WgOff"), step, 1.5)
        r.cmd("DoseA", RESTART)
        full(r, f"{step:+g} kg", tol=2.5)
        r.to_idle("DoseA"); r.w("Pl.WJump", 0.0)


@case(3, "STOP and ABORT after a dose by hand that never came: nothing is booked, both weights in the record")
def R3(r):
    for c, shut in ((STOP, True), (ABORT, True), (STOP, False)):
        r.w("Pl.Mass", 0.0); r.w("Pl.aStock[1]", 2000.0); r.run(20)
        feed_to(r, 80)
        r.w("Pl.VC[1].Block", 0.0); by_hand(r, 10, shut=shut)
        t0 = r.t
        r.cmd("DoseA", c); r.run(12)
        what = f"command {c}, valve {'shut' if shut else 'open'}"
        r.near(what + ": booked = in the vessel", r.g("U.DoseA.KgEnd"), true(r), 1.0)
        r.same(what + ": by hand 0, logged as not answered", [r.g("U.DoseA.Ph.WgHand"), len(r.events(t0 - 0.05, 1, 22))], [0.0, 1])
        r.w("Pl.VC[1].Block", 1.0); r.to_idle("DoseA"); r.w("U.DoseA.XvC.OpReset", True); r.w("U.DoseA.XvC.OpMode", 2); r.run(1)


@case(3, "STOP while a good dose by hand still runs: booked with its tail; STOP with 20 kg poured in and nobody asked: in the record")
def R4(r):
    feed_to(r, 80)
    by_hand(r, 10, shut=False)
    r.cmd("DoseA", STOP); r.run(12)
    r.near("booked with what was still falling", r.g("U.DoseA.KgEnd"), true(r), 1.0)
    r.near("by hand", r.g("U.DoseA.Ph.WgHand"), 30, 3)
    r.to_idle("DoseA"); r.w("Pl.Mass", 0.0); r.run(15)
    feed_to(r, 80)
    r.w("Pl.Mass", true(r) + 20.0); r.run(15)
    t0 = r.t
    r.cmd("DoseA", STOP); r.run(3)
    e = r.events(t0 - 0.05, 1, 22)
    r.check("both weights in the log", "scale - held = 20 +- 0.5", e, len(e) == 1 and abs(e[0][4] - e[0][3] - 20) < 0.5)
    r.near("booked is what the dose had", r.g("U.DoseA.KgEnd"), true(r) - 20, 0.8)
    r.to_idle("DoseA"); r.w("Pl.Mass", 0.0); r.run(15)
    _, kg = dose(r, "DoseA", 1, 300)
    r.near("the next dose knows nothing of it", kg, true(r), 0.5)
    r.same("its record", r.ph("DoseA", "State", "WgHand", "WgAdd", "WgOff"), [COMPLETE, 0.0, 0.0, 0.0])


@case(1, "HOLD in the one pass between the good weight and COMPLETE, 20 kg poured in, 'it is in the vessel'")
def R5(r):
    r.start("DoseA", 100, 0)
    r.until(lambda: r.g("U.DoseA.Seq.nStep") == 4, 200)
    r.until(lambda: r.g("U.DoseA.Seq.nStep") in (5, 6, 7), 20, 0.1)
    r.until(lambda: r.g("U.DoseA.Seq.nStep") == 10 or r.state("DoseA") != RUNNING, 60, 0.1)
    r.same("the pass is met", [r.g("U.DoseA.Seq.nStep"), r.state("DoseA")], [10, RUNNING])
    r.cmd("DoseA", HOLD); r.run(15)
    r.same("HELD, and the sequence knows it", [r.state("DoseA"), r.g("U.DoseA.Seq.nStep")], [HELD, 8])
    r.w("Pl.Mass", true(r) + 20.0); r.run(15)
    r.cmd("DoseA", RESTART); r.cmd("DoseA", INVESSEL); r.cmd("DoseA", RESTART); r.run(20)
    r.same("weighed again: 20 kg too much, the operator decides", r.ph("DoseA", "State", "Decision"), [RUNNING, 2])
    r.cmd("DoseA", ACCEPT)
    r.near("the record has what is there", r.g("U.DoseA.KgEnd"), true(r), 0.6)


@case(4, "1 kg poured in while the operator thinks about a dose out of tolerance: outside the band, a question")
def R6(r):
    r.w("U.DoseA.InFl", 3.0); r.run(0.2)
    r.start("DoseA", 300, 0.2)
    r.until(lambda: r.g("U.DoseA.Seq.nStep") == 7 or r.state("DoseA") != RUNNING, 300)
    r.run(5)
    r.w("Pl.Mass", true(r) + 1.2); r.run(15)
    r.cmd("DoseA", ACCEPT); r.run(20)
    r.same("HELD, question", [r.state("DoseA"), r.g("U.DoseA.Ph.HoldCause"), r.g("U.DoseA.nHold")], [HELD, 14, 3])
    r.cmd("DoseA", INVESSEL)
    r.near("added", r.g("U.DoseA.Ph.WgAdd"), 1.2, 0.4)


@case(2, "coarse valve stuck, the fine one gives a little: no flow, but something still lands; no question for it")
def R7(r):
    r.w("Pl.VC[1].Stuck", 1)
    r.start("DoseA", 195, 0)
    r.until(lambda: r.state("DoseA") == HELD, 40)
    r.run(15)
    r.same("no flow", r.g("U.DoseA.Ph.HoldCause"), 2)
    r.near("weight that the dose has", r.g("U.DoseA.WHold"), true(r), 0.5)
    r.w("Pl.VC[1].Stuck", 0); r.w("U.DoseA.XvC.OpReset", True); r.run(3)
    r.cmd("DoseA", RESTART)
    r.same("no question", r.state("DoseA"), RESTARTING)
    full(r, kg=195)


@case(4, "a RESTART of the operator and the answer from the page in the same pass: the answer counts")
def R8(r):
    feed_to(r, 80)
    r.w("Pl.Mass", true(r) + 20.0); r.run(15)
    r.cmd("DoseA", RESTART)
    r.w("U.DoseA.Ph.PrCmd", INVESSEL); r.cmd("DoseA", RESTART)
    r.same("answered", r.g("U.DoseA.nHold"), 2)
    r.near("added once", r.g("U.DoseA.Ph.WgAdd"), 20, 0.5)
    r.cmd("DoseA", RESTART)
    full(r)


@case(4, "opened by hand three times in one hold, and not again while the question is open")
def R9(r):
    feed_to(r, 80)
    m0 = true(r)
    r.w("U.DoseA.XvC.OpMode", 1); r.run(0.5)
    for secs in (3, 12, 3):
        r.w("U.DoseA.XvC.OpOpen", True); r.run(4); r.w("U.DoseA.XvC.OpClose", True); r.run(secs)
    r.run(15)
    r.near("all of it by hand", r.g("U.DoseA.Ph.WgHand"), true(r) - m0, 1.0)
    r.near("weight that the dose has", r.g("U.DoseA.WHold"), true(r), 0.5)
    r.w("Pl.Mass", true(r) + 20.0); r.run(15); r.cmd("DoseA", RESTART)
    m1 = true(r)
    r.w("U.DoseA.XvC.OpMode", 1); r.run(0.5); r.w("U.DoseA.XvC.OpOpen", True); r.run(5)
    r.near("question open: the valve stays shut", true(r), m1, 0.1)
    r.w("U.DoseA.XvC.OpClose", True); r.run(15)
    r.cmd("DoseA", INVESSEL); r.cmd("DoseA", RESTART)
    full(r)


@case(2, "four holds with feeding between them; and another change between the answer and the RESTART")
def R10(r):
    s0 = r.g("Pl.aStock[1]")
    r.start("DoseA", 300, 0)
    for kg in (40, 90, 140, 190):
        r.until(lambda: r.g("U.DoseA.Net") > kg, 100, 0.5)
        r.cmd("DoseA", HOLD); r.run(15)
        r.near(f"hold at {kg} kg: weight", r.g("U.DoseA.WHold"), true(r), 0.5)
        r.cmd("DoseA", RESTART)
        r.same(f"hold at {kg} kg: no question", r.state("DoseA"), RESTARTING)
    r.until(lambda: r.g("U.DoseA.Net") > 230, 100, 0.5)
    r.cmd("DoseA", HOLD); r.run(15)
    r.w("Pl.Mass", true(r) + 20.0); r.run(15); r.cmd("DoseA", RESTART); r.cmd("DoseA", INVESSEL)
    r.w("Pl.Mass", true(r) + 10.0); r.run(15); r.cmd("DoseA", RESTART)
    r.same("changed again after the answer: asked again", held(r)[2:], [3, 317])
    r.cmd("DoseA", INVESSEL); r.cmd("DoseA", RESTART)
    full(r)
    r.near("added twice", r.g("U.DoseA.Ph.WgAdd"), 30, 0.8)
    r.near("total = drop of the raw tank", r.g("U.DoseA.Tot"), s0 - r.g("Pl.aStock[1]"), 1.2)


# ------------------------------------------------------------------------------------------- the second read: what the repairs had left open
def unanswered(r, what, t0, scale_minus_held=None):
    e = r.events(t0 - 0.05, r.g("U.DoseA.No"), 22)
    r.same(what + ": recorded once as not answered", len(e), 1)
    if e and scale_minus_held is not None:
        r.near(what + ": the two weights", e[0][4] - e[0][3], scale_minus_held, 1.5)
    r.same(what + ": no question any more", r.g("U.DoseA.Ph.AskWeight"), False)


@case(2, "STOP 3 s after a blocked valve was opened by hand; STOP while a good dose by hand runs on top of 20 kg poured in")
def Q1(r):
    feed_to(r, 80)
    r.w("Pl.VC[1].Block", 0.0); by_hand(r, 3, shut=False)
    t0 = r.t
    r.cmd("DoseA", STOP); r.run(12)
    r.near("blocked: booked is what is there", r.g("U.DoseA.KgEnd"), true(r), 0.8)
    unanswered(r, "blocked", t0)
    r.w("Pl.VC[1].Block", 1.0); r.to_idle("DoseA"); r.w("U.DoseA.XvC.OpReset", True); r.w("U.DoseA.XvC.OpMode", 2); r.w("Pl.Mass", 0.0); r.run(15)
    feed_to(r, 80)
    r.w("Pl.Mass", true(r) + 20.0); r.run(15)
    by_hand(r, 10, shut=False)
    t0 = r.t
    r.cmd("DoseA", STOP); r.run(12)
    r.same("poured and by hand: nothing booked by hand", r.g("U.DoseA.Ph.WgHand"), 0.0)
    unanswered(r, "poured and by hand", t0)


@case(3, "minor ingredient: its line is blocked, by hand for 10 s, STOP: nothing is booked")
def Q2(r):
    r.start("DoseC", 3, 0)
    r.until(lambda: r.g("U.DoseC.Net") > 0.8, 60, 0.2)
    r.cmd("DoseC", HOLD); r.run(20)
    m = true(r)
    r.w("Pl.VC[3].Block", 0.0)
    r.w("U.DoseC.Pmp.M.OpMode", 1); r.run(0.5); r.w("U.DoseC.Pmp.M.OpStart", True); r.run(10)
    r.cmd("DoseC", STOP); r.run(12)
    r.near("by hand", r.g("U.DoseC.Ph.WgHand"), 0.0, 0.001)
    r.near("booked is what is there", r.g("U.DoseC.KgEnd"), m, 0.25)


@case(1, "20 kg that nobody asked about, then STOP: while the operator decides, while the material falls, 2 s after they came")
def Q3(r):
    r.w("U.DoseA.InFl", 3.0); r.run(0.2)
    r.start("DoseA", 300, 0.2)
    r.until(lambda: r.g("U.DoseA.Seq.nStep") == 7 or r.state("DoseA") != RUNNING, 300)
    r.same("the operator must decide", r.g("U.DoseA.Seq.nStep"), 7)
    r.w("Pl.Mass", true(r) + 20.0); r.run(15)
    t0 = r.t; r.cmd("DoseA", STOP); r.run(12)
    unanswered(r, "decision step", t0, 20)
    r.near("decision step: booked", r.g("U.DoseA.KgEnd"), true(r) - 20, 0.8)
    for what, wait1, wait2 in (("falling", 2, 4), ("2 s after", 20, 3)):
        r.to_idle("DoseA"); r.w("Pl.Mass", 0.0); r.run(15)
        r.start("DoseA", 300, 0); r.until(lambda: r.g("U.DoseA.Net") > 80, 60)
        r.cmd("DoseA", HOLD); r.run(wait1)
        r.w("Pl.Mass", true(r) + 20.0); r.run(wait2)
        t0 = r.t; r.cmd("DoseA", STOP); r.run(12)
        unanswered(r, what, t0)
        r.near(what + ": booked", r.g("U.DoseA.KgEnd"), true(r) - 20, 1.2)
    for wait in (0.5, 2, 6, 20):                             # and no false alarm
        r.to_idle("DoseA"); r.w("Pl.Mass", 0.0); r.run(15)
        r.start("DoseA", 300, 0); r.until(lambda: r.g("U.DoseA.Net") > 80, 60)
        r.cmd("DoseA", HOLD); r.run(wait)
        t0 = r.t; r.cmd("DoseA", STOP); r.run(12)
        r.same(f"HOLD, {wait} s, STOP: nothing to record", len(r.events(t0 - 0.05, 1, 22)), 0)
        r.near(f"HOLD, {wait} s, STOP: booked", r.g("U.DoseA.KgEnd"), true(r), 1.2)


@case(4, "STOP with the question open, ABORT 0.5 s later: one record; empty tank with a tight tolerance: no question without cause")
def Q4(r):
    feed_to(r, 80)
    r.w("Pl.VC[1].Block", 0.0); by_hand(r, 6, shut=False)
    t0 = r.t
    r.cmd("DoseA", STOP); r.run(0.3)
    r.same("still STOPPING", r.state("DoseA"), STOPPING)
    r.cmd("DoseA", ABORT); r.run(12)
    r.same("ABORTED", r.state("DoseA"), ABORTED)
    unanswered(r, "STOP, ABORT", t0)
    r.w("Pl.VC[1].Block", 1.0); r.to_idle("DoseA"); r.w("U.DoseA.XvC.OpReset", True); r.w("U.DoseA.XvC.OpMode", 2); r.w("Pl.Mass", 0.0); r.run(15)
    r.start("DoseA", 300, 0.4)
    r.until(lambda: r.g("U.DoseA.Net") > 100, 60)
    r.w("Pl.aStock[1]", 50.0)
    r.until(lambda: r.state("DoseA") == HELD, 60); r.run(15)
    r.same("no flow", r.g("U.DoseA.Ph.HoldCause"), 2)
    r.near("weight that the dose has", r.g("U.DoseA.WHold"), true(r), 0.4)


@case(4, "STOP 1.5 to 5 s after the valve was opened by hand: what still falls is booked too; STOP and ABORT with the scale broken")
def Q9(r):
    for secs in (1.5, 3, 5):
        r.w("Pl.Mass", 0.0); r.run(15)
        feed_to(r, 80)
        by_hand(r, secs, shut=False)
        t0 = r.t
        r.cmd("DoseA", STOP); r.run(1)
        r.same(f"{secs} s: valve told to shut", r.g("U.DoseA.XvC.OpenCmd"), False)
        s = r.until(lambda: r.state("DoseA") == STOPPED, 15, 0.1)
        r.check(f"{secs} s: STOPPED when the weight stands", "< 10 s, no alarm of the state", [s, r.g("U.DoseA.Ph.IngAlarm")], s is not None and s < 9 and not r.g("U.DoseA.Ph.IngAlarm"))
        r.run(5)
        r.near(f"{secs} s: booked = in the vessel", r.g("U.DoseA.KgEnd"), true(r), 0.6)
        r.same(f"{secs} s: nothing to ask", len(r.events(t0 - 0.05, 1, 22)), 0)
        r.to_idle("DoseA"); r.w("U.DoseA.XvC.OpMode", 2); r.run(1)
    for c in (STOP, ABORT):
        r.w("Pl.Mass", 0.0); r.run(15)
        feed_to(r, 80)
        r.w("Pl.WtBreak", True); r.run(2)
        t0 = r.t
        r.cmd("DoseA", c); r.run(12)
        r.same(f"command {c}, no scale: ended, in the record as not verified", [r.state("DoseA"), len(r.events(t0 - 0.05, 1, 22))], [STOPPED if c == STOP else ABORTED, 1])
        r.w("Pl.WtBreak", False); r.run(15); r.to_idle("DoseA")
