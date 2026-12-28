"""opcua.py <host> --bench test late_tests.py : what comes late, or in the one pass that nobody looks at: a leak after a dose has ended, a valve that shuts late,
a power loss in the pass behind an answer, a tank that is filled during a dose, a temperature that never stands."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from rig import *  # noqa: E402,F403
from close_tests import LEVEL, clear, field, raw, used  # noqa: E402
from dose_tests import feed_to, finish, true  # noqa: E402
from phase_tests import filled  # noqa: E402
import batch_tests as b  # noqa: E402

for _n in [n for n in globals() if n.startswith("test_")]:
    del globals()[_n]
LATE = 26                                                     # event: material comes, and nobody has ordered it


def mine(lane, text):
    def wrap(f):
        def test(p):
            r = Rig(p, lane, f.__name__, text)
            f(r)
            r.done()
        globals()[f"test_L{lane}_{f.__name__}"] = test
        return test
    return wrap


def down(r, *phases):
    """the controller goes off behind this pass and comes back: the first pass of the blocks again, and what is not kept is gone"""
    for x in phases:
        r.w(f"U.{x}.Ph.WeightDec", 0); r.w(f"U.{x}.Ph.Undecided", False)
        r.w(f"U.{x}.Ph.xInit", False)
        if x.startswith("Dose"):
            r.w(f"U.{x}.xInit", False)
            for n in ("tPend", "tFall", "rFall", "tShut", "tLeak"):
                r.w(f"U.{x}.{n}", 0.0)
            r.w(f"U.{x}.xFall", False)


def ack(r):
    if field(r, "U.Late.Alarm") != "no such value":
        r.w("U.Late.OpAck", True)


def seen(r):
    """the valve is not shown shut: only the operator's answer to just that alarm lets the state end"""
    r.run(14)
    if field(r, "U.DoseA.AlmOpen") != "no such value":
        r.same("a valve that is not shown shut: the state waits", [r.g("U.DoseA.AlmOpen"), r.state("DoseA") in (STOPPING, ABORTING)], [True, True])
        r.w("U.OpAlmAck", True); r.run(0.2)


def late(r, what, m0, since, most, tol, flow=0.0):
    """the unit says that something comes, how much, and it says so once; m0: what was in the vessel when the dose ended. By the scale the amount is the smallest
    weight of the last 10 s: while it flows it is behind by what comes in 10 s, flow in kg/s"""
    r.until(lambda: r.events(since, None, LATE), most, 2)
    e = r.events(since, None, LATE)
    r.check(what + ": it says so", f"one entry, before {most:g} s are over", [len(e)] + [round(x[0] - since) for x in e], len(e) == 1)
    kg, came = field(r, "U.Late.Kg"), true(r) - m0
    r.check(what + f": kg at the alarm, {came:.1f} came", f"{came - tol - 10 * flow:.2f} to {came + tol:.2f}", kg, isinstance(kg, float) and came - tol - 10 * flow <= kg <= came + tol)


@mine(1, "power loss in the pass in which a RESTART turns into RUNNING, after a weight question was answered: not asked again, booked once")
def Z1(r):
    for answer, what in ((INVESSEL, "in the vessel"), (SCALEWRONG, "the scale is wrong")):
        clear(r); feed_to(r, 80); m0 = true(r)
        if answer == INVESSEL:
            r.w("Pl.Mass", m0 + 20.0)
        else:
            r.w("Pl.WJump", 20.0)
        r.run(15); r.cmd("DoseA", RESTART); r.run(1); r.same(what + ": question", r.g("U.DoseA.nHold"), 3)
        r.cmd("DoseA", answer); r.w("U.DoseA.Ph.OpCmd", RESTART)
        r.until(lambda: r.state("DoseA") == RUNNING, 10, 0.1)
        r.same(what + ": the pass is met", [r.state("DoseA"), r.g("U.DoseA.nHold")], [RUNNING, 0])
        down(r, "DoseA"); r.run(20)
        r.same(what + ": HELD, power loss, no question", [r.state("DoseA"), r.g("U.DoseA.Ph.HoldCause"), r.g("U.DoseA.nHold")], [HELD, 7, 2])
        r.cmd("DoseA", RESTART); r.run(1)
        if r.g("U.DoseA.nHold") == 3:
            r.cmd("DoseA", answer); r.cmd("DoseA", RESTART)
        r.same(what + ": end", finish(r), COMPLETE)
        r.near(what + ": booked once", r.g("U.DoseA.Ph.WgAdd" if answer == INVESSEL else "U.DoseA.Ph.WgOff"), 20, 1.5)
        r.near(what + ": in the vessel", true(r), 300, 2.5)


@mine(2, "a slow leak after STOP: the coarse valve shows shut (0.12 and 0.07 kg/s), and does not (0.07 kg/s); then the same with nothing ordered since long, and none without a leak")
def Z2(r):
    for pos, lost in ((0.04, False), (0.024, False), (0.024, True)):
        clear(r); r.start("DoseA", 300, 0); r.until(lambda: r.g("U.DoseA.Net") > 80, 60)
        r.w("Pl.VC[1].StuckPos", pos); r.w("Pl.VC[1].Stuck", 3); r.w("Pl.VC[1].LostZsc", lost)
        r.cmd("DoseA", STOP)
        if lost:
            seen(r)
        r.until(lambda: r.state("DoseA") == STOPPED, 60); m0, t0 = true(r), r.t
        late(r, f"{3 * pos:.2f} kg/s, {'not ' if lost else ''}shown shut", m0, t0, 200, 2.0, 3 * pos)
        r.w("Pl.VC[1].Stuck", 0); r.run(20)
        r.near(f"{3 * pos:.2f} kg/s: the valve shuts, 20 s later: kg, {true(r) - m0:.1f} came", field(r, "U.Late.Kg"), true(r) - m0, 2.0)
        r.w("Pl.VC[1].LostZsc", False); r.w("Pl.VC[1].Stuck", 0); ack(r); r.run(30)
        r.same("shut and acknowledged: gone", [field(r, "U.Late.Alarm"), len(r.events(t0, None, LATE))], [False, 1])
    clear(r); ack(r); r.run(300); t0 = r.t; r.run(1200)
    r.same("20 min without a leak: nothing", len(r.events(t0, None, LATE)), 0)


@mine(3, "the scale is broken and the coarse valve hangs open at a third: STOPPING goes on through a power loss; then a slow leak behind STOPPED, which only the level of the raw tank can tell")
def Z3(r):
    clear(r); s0, tot = raw(r), r.g("U.DoseA.Tot")
    r.start("DoseA", 300, 0); r.until(lambda: r.g("U.DoseA.Net") > 80, 60)
    r.w("Pl.WtBreak", True); r.w("Pl.VC[1].StuckPos", 0.3); r.w("Pl.VC[1].Stuck", 3)
    r.cmd("DoseA", STOP); r.run(15); down(r, "DoseA"); r.run(60)
    r.same("0.9 kg/s, a minute after the power loss: nothing is final", r.state("DoseA"), STOPPING)
    r.w("Pl.VC[1].Stuck", 0); r.run(25); r.same("the valve shuts: STOPPED", r.state("DoseA"), STOPPED)
    used(r, "0.9 kg/s", s0, tot, 1)
    clear(r); r.start("DoseA", 300, 0); r.until(lambda: r.g("U.DoseA.Net") > 80, 60)
    r.w("Pl.WtBreak", True); r.w("Pl.VC[1].StuckPos", 0.06); r.w("Pl.VC[1].Stuck", 3)
    r.cmd("DoseA", STOP); seen(r); r.until(lambda: r.state("DoseA") == STOPPED, 60)
    m0, t0 = true(r), r.t
    late(r, "0.18 kg/s, scale broken", m0, t0, 200, 6.0)
    r.same("whose tank says so", field(r, "U.Late.Line"), 1)
    r.w("Pl.VC[1].Stuck", 0); r.w("Pl.WtBreak", False); r.run(20)


@mine(1, "the coarse valve shuts 2 and 3 s late at a HOLD, then 'the material is in the vessel': it came from the raw tank, and is not booked as added")
def Z4(r):
    for secs in (2.0, 3.0):
        clear(r); s0, t0 = raw(r), r.g("U.DoseA.Tot")
        r.start("DoseA", 300, 0); r.until(lambda: r.g("U.DoseA.Net") > 80, 60)
        r.w("Pl.VC[1].Stuck", 2); r.cmd("DoseA", HOLD); r.run(secs); r.w("Pl.VC[1].Stuck", 0); r.run(20)
        r.cmd("DoseA", RESTART); r.run(1)
        if r.g("U.DoseA.nHold") == 3:
            r.cmd("DoseA", INVESSEL); r.cmd("DoseA", RESTART)
        r.same(f"{secs:g} s: end", finish(r), COMPLETE); r.run(12)
        r.near(f"{secs:g} s: used by the total, {s0 - raw(r):.1f} kg have left the tank", r.g("U.DoseA.Tot") - t0, s0 - raw(r), 2.0)
        r.near(f"{secs:g} s: booked as added", r.g("U.DoseA.Ph.WgAdd"), 0.0, 2.0)
        r.near(f"{secs:g} s: in the vessel", true(r), 300, 2.5)


@mine(2, "a valve that does not shut, with the level and the scale bad: nobody has measured what it lets through, and the record says that its number is a lower bound")
def Z5(r):
    clear(r); r.start("DoseA", 300, 0); r.until(lambda: r.g("U.DoseA.Net") > 80, 60)
    r.w("Pl.LtBreak", True); r.w("Pl.WtBreak", True); r.w("Pl.VC[1].StuckPos", 0.3); r.w("Pl.VC[1].Stuck", 3)
    r.cmd("DoseA", STOP); seen(r); r.until(lambda: r.state("DoseA") == STOPPED, 60)
    r.same("STOPPED; the number is 'at least'", [r.state("DoseA"), r.g("U.DoseA.Ph.UsedBy"), r.g("U.DoseA.Ph.NoShut")], [STOPPED, 3, True])
    r.w("Pl.VC[1].Stuck", 0); r.w("Pl.LtBreak", False); r.w("Pl.WtBreak", False); r.run(20)


@mine(3, "60 kg are filled into the raw tank during a dose, in one go and slowly, and the weight is in doubt: the time of the valves counts, not the level")
def Z6(r):
    for step, secs in ((60.0, 0.1), (3.0, 0.5)):
        clear(r); s0, t0 = raw(r), r.g("U.DoseA.Tot")
        r.start("DoseA", 300, 0); r.until(lambda: r.g("U.DoseA.Net") > 40, 60)
        for _ in range(round(60 / step)):
            r.w("Pl.aStock[1]", raw(r) + step); r.run(secs)
        r.until(lambda: r.g("U.DoseA.Net") > 150, 100); r.w("Pl.WtBreak", True); r.run(1); r.cmd("DoseA", STOP); r.run(15)
        r.same(f"{step / secs:g} kg/s: STOPPED", r.state("DoseA"), STOPPED)
        used(r, f"{step / secs:g} kg/s", s0 + 60, t0, 2)


@mine(4, "a batch, power loss in the one pass behind an answer, and behind a dose that was broken off with an open question: the batch report has the entry, once")
def Z7(r):
    for c, want in ((INVESSEL, 1), (STOP, 4)):
        r.w("Cold", True); r.p.wait(r.b + ".Cold", False, 10); r.run(3)
        b.load(r, 2); b.pcmd(r, START); r.until(lambda: r.g("U.DoseA.Net") > 80, 60)
        b.pcmd(r, HOLD); r.run(15); r.w("Pl.Mass", true(r) + 20.0); r.run(15); b.pcmd(r, RESTART); r.run(3)
        r.same(f"command {c}: question", r.g("U.DoseA.nHold"), 3)
        if c == STOP:
            r.w("U.Proc.Ph.OpCmd", STOP); r.until(lambda: r.g("U.DoseA.Ph.Undecided"), 30, 0.1)
        else:
            r.cmd("DoseA", c)
        r.same(f"command {c}: the pass is met, nothing in the report yet", [r.g("U.DoseA.Ph.Undecided") if c == STOP else r.g("U.DoseA.Ph.WeightDec"), r.g("U.Proc.Rep.nDec")], [True if c == STOP else 1, 0])
        down(r, "DoseA", "Proc"); r.run(20)
        r.same(f"command {c}: the report", [r.g("U.Proc.Rep.nDec"), r.g("U.Proc.Rep.aD[1].What")], [1, want])
        r.near(f"command {c}: with its weights", r.g("U.Proc.Rep.aD[1].KgScale") - r.g("U.Proc.Rep.aD[1].KgHeld"), 20, 1)


@mine(1, "STOPPING waits 5 min for a valve that does not shut: one alarm for it, not one every 100 s")
def Z8(r):
    clear(r); r.start("DoseA", 300, 0); r.until(lambda: r.g("U.DoseA.Net") > 40, 60)
    r.w("Pl.VC[1].StuckPos", 0.06); r.w("Pl.VC[1].Stuck", 3); t0 = r.t; r.cmd("DoseA", STOP); r.run(300)
    r.same("STOPPING still, one entry", [r.state("DoseA"), len(r.events(t0, 1, 4))], [STOPPING, 1])
    r.w("Pl.VC[1].Stuck", 0); r.run(20); r.same("STOPPED", r.state("DoseA"), STOPPED)


@mine(2, "ABORT of a batch in the pass behind its TRANSFER: the vessel is empty, there is nothing to release; ABORT in the middle of the TRANSFER: there is")
def Z9(r):
    for when, want in (("behind", False), ("in the middle", True)):
        r.w("Cold", True); r.p.wait(r.b + ".Cold", False, 10); r.run(3)
        b.load(r, 2); b.pcmd(r, START)
        r.until(lambda: r.state("Trf") == RUNNING and r.g("U.Trf.Seq.nStep") == 4, 9000, 5)
        if when == "behind":
            r.until(lambda: r.state("Trf") == COMPLETE, 600, 0.5)
        else:
            r.run(20)
        m = true(r); b.pcmd(r, ABORT); r.run(20)
        r.same(f"{when}, {m:.1f} kg in the vessel: ABORTED, a release is needed", [b.ps(r), r.g("U.Reject")], [ABORTED, want])


@mine(4, "TEMP: the reading runs away by 15 K a minute when a ramp starts, so it never stands: held with a cause of its own after about a minute, and not by a wait without an end")
def Z10(r):
    r.w("Cold", True); r.p.wait(r.b + ".Cold", False, 10); r.run(3)
    filled(r, 800, 30, 60); r.run(60); t0 = r.t; add = 0.0
    while r.t - t0 < 100 and r.state("Temp") in (IDLE, RUNNING):
        if add == 5.0:
            r.start("Temp", 75, 1, 60); t1 = r.t
        add += 0.5; r.w("Pl.TtAdd", add); r.run(2)
    r.check("held for just that", "HELD, cause 16, after 50 to 75 s", [r.state("Temp"), r.g("U.Temp.Ph.HoldCause"), r.t - t1], r.state("Temp") in (HOLDING, HELD) and r.g("U.Temp.Ph.HoldCause") == 16 and 50 <= r.t - t1 <= 75)
    r.w("Pl.TtAdd", 0.0); r.run(60); r.cmd("Temp", ACK); r.cmd("Temp", RESTART); r.run(40)
    r.same("the reading stands: RESTART goes on, the controller works", [r.state("Temp"), r.g("U.Temp.xFree")], [RUNNING, True])


@mine(3, "TEMP: the controller comes back, and for the first 4 s the reading is 10 K too high, RESTART at once: the set value starts from the vessel, not from the wrong reading")
def Z11(r):
    for wrong in (0.0, 10.0, -10.0):
        r.w("Cold", True); r.p.wait(r.b + ".Cold", False, 10); r.run(3)
        filled(r, 800, 45, 60); r.run(35); r.start("Temp", 75, 1, 60); r.run(300)
        r.w("Pl.TtAdd", wrong)
        for i in range(31):
            r.w(f"U.Temp.aHist[{i}]", 0.0)
        r.w("U.Temp.nT", 0); r.w("U.Temp.kT", 0); down(r, "Temp"); r.run(3.6)
        r.cmd("Temp", RESTART); r.run(0.3); r.w("Pl.TtAdd", 0.0); r.run(20)
        if r.state("Temp") == HELD:
            r.cmd("Temp", RESTART)
        r.run(2)
        r.same(f"{wrong:+g} K: RUNNING", r.state("Temp"), RUNNING)
        r.near(f"{wrong:+g} K: set value in use beside the vessel", r.g("U.Temp.SpU"), r.g("Pl.Tv"), 2.0)


@mine(4, "TEMP: another set value in the same pass as a HOLD of the batch: after the RESTART it is a new ramp, not the old soak")
def Z12(r):
    r.w("Cold", True); r.p.wait(r.b + ".Cold", False, 10); r.run(3)
    filled(r, 300, 50, 60); r.run(35); r.start("Temp", 50, 1, 60)
    r.same("in the soak", [r.until(lambda: r.g("U.Temp.Seq.nStep") == 2, 300) is not None, r.run(60) or r.g("U.Temp.rSoak") > 20], [True, True])
    r.w("U.Temp.Ph.P1", 60.0); r.w("U.Temp.Ph.PrCmd", HOLD); r.run(12)
    r.same("HELD", r.state("Temp"), HELD)
    r.cmd("Temp", RESTART); r.run(5)
    r.same("RESTART: the ramp to 60, no soak yet", [r.state("Temp"), r.g("U.Temp.Seq.nStep"), r.g("U.Temp.rSoak")], [RUNNING, 1, 0.0])


@mine(4, "KNOWN FAULT, shown and not repaired: the coarse valve of A sticks fully open at 200 kg, then ABORT, STOP or HOLD. Nothing in the program can stop the flow")
def Z13(r):
    for c, name, wait, end in ((ABORT, "ABORT", ABORTING, ABORTED), (STOP, "STOP", STOPPING, STOPPED), (HOLD, "HOLD", HELD, HELD)):
        clear(r); r.start("DoseA", 540, 0); r.until(lambda: r.g("U.DoseA.Net") > 200, 200, 0.5)
        r.w("Pl.VC[1].Stuck", 2); r.run(0.2); t0 = r.t; r.cmd("DoseA", c); r.run(12)
        e = [round(x[0] - t0, 1) for x in r.events(t0, 1, 24)]
        r.check(name + ": 'a dosing valve does not shut', s after the command", "one entry within 7 s", e, len(e) == 1 and e[0] < 7)
        r.check(name + ": fault of the valve, s after the command", "one entry within 15 s", d := [round(x[0] - t0, 1) for x in r.events(t0, 1, 4)], len(d) == 1 and d[0] < 15)
        full = r.until(lambda: true(r) >= 1000, 600, 1)
        r.check(name + ": 1000 kg in the vessel, s after the command", "a number", r.t - t0, full is not None)
        r.run(30); r.same(name + ": the vessel is too full: alarm, and entries at 950 and 1000 kg", [field(r, "U.Full.Alarm"), [e[4] for e in r.events(t0, None, 28)]], [True, [1.0, 2.0]])
        r.same(name + ": alarm that the valve is not shut", [field(r, "U.DoseA.AlmOpen"), len(r.events(t0, 1, 29))], [True, 1])
        r.run(270); r.same(name + ": still waiting, every output is off", [r.state("DoseA"), sorted(r.rec()[-1][1])], [wait, []])
        r.check(name + ": kg in the end, and s after the command", "far beyond full", [round(true(r)), round(r.t - t0)], true(r) > 1500)
        r.w("Pl.VC[1].Stuck", 0); r.run(30); r.same(name + ": the valve shuts by itself: the state ends", r.state("DoseA"), end)
