"""opcua.py <host> --bench test close_tests.py : the additions to the first task: what the raw tank gave when the weight is in doubt, a spoilt weighing by hand,
a dosing valve that does not shut, STOP and ABORT with a bad scale, the product of an aborted batch. The power losses of the same points: restart_tests.py, round C."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from rig import *  # noqa: E402,F403
from dose_tests import by_hand, feed_to, finish, held, true  # noqa: E402
import batch_tests as b  # noqa: E402

for _n in [n for n in globals() if n.startswith("test_")]:
    del globals()[_n]
BYSCALE, BYTANK, BYTIME = 0, 1, 2
LEVEL = 6.0                                                   # kg: how well the level of the tank of A tells a difference


def mine(lane, text):
    def wrap(f):
        def test(p):
            r = Rig(p, lane, f.__name__, text)
            f(r)
            r.done()
        globals()[f"test_L{lane}_{f.__name__}"] = test
        return test
    return wrap


def field(r, name):
    try:
        return r.g(name)
    except Exception:
        return "no such value"


def raw(r):
    return r.g("Pl.aStock[1]")


def used(r, what, s0, t0, by, tol=LEVEL):
    """what the block says of the raw tank against what has left it since s0; by: where the number comes from"""
    r.near(f"{what}: used by the total, {s0 - raw(r):.1f} kg have left the tank", r.g("U.DoseA.Tot") - t0, s0 - raw(r), tol)
    r.same(f"{what}: the number says where it comes from", field(r, "U.DoseA.Ph.UsedBy"), by)


def clear(r):
    r.w("Pl.WJump", 0.0); r.w("Pl.WtBreak", False); r.w("Pl.WtNaN", False)
    r.w("Pl.VC[1].Block", 1.0); r.w("Pl.VC[1].Stuck", 0); r.w("Pl.VF[1].Stuck", 0); r.run(15)
    for v in ("XvC", "XvF"):
        r.w(f"U.DoseA.{v}.OpReset", True)
    r.run(1); r.to_idle("DoseA"); r.w("U.DoseA.XvC.OpMode", 2); r.w("U.DoseA.XvF.OpMode", 2)
    r.w("Pl.Mass", 0.0); r.w("Pl.aStock[1]", 4000.0); r.run(20)


@mine(1, "by hand 30 s from a line that gives nothing: the dose follows the operator's answer, the raw tank its own level; the same with STOP")
def N1(r):
    for what, last in (("the scale is wrong", SCALEWRONG), ("STOP", STOP)):
        clear(r)
        s0, t0 = raw(r), r.g("U.DoseA.Tot")
        feed_to(r, 80)
        r.w("Pl.VC[1].Block", 0.0); by_hand(r, 30); r.run(10)
        r.same(what + ": question", r.g("U.DoseA.nHold"), 3)
        r.w("Pl.VC[1].Block", 1.0); r.cmd("DoseA", last)
        if last == SCALEWRONG:
            r.w("U.DoseA.XvC.OpMode", 2); r.cmd("DoseA", RESTART)
        finish(r); r.run(12)
        r.same(what + ": state", r.state("DoseA"), COMPLETE if last == SCALEWRONG else STOPPED)
        used(r, what, s0, t0, BYTANK)


@mine(2, "the same in doubt, and the level of the raw tank is bad, or the tank was filled meanwhile: the time of the valves")
def N2(r):
    for what in ("level bad", "filled"):
        clear(r)
        s0, t0 = raw(r), r.g("U.DoseA.Tot")
        feed_to(r, 80)
        r.w("Pl.WtBreak", True)
        if what == "filled":
            r.w("Pl.aStock[1]", raw(r) + 500.0); s0 += 500.0
        else:
            r.w("Pl.LtBreak", True)
        r.run(1); r.cmd("DoseA", STOP); r.run(15)
        r.same(what + ": STOPPED", r.state("DoseA"), STOPPED)
        used(r, what, s0, t0, BYTIME)
        r.w("Pl.LtBreak", False); r.run(5)


@mine(2, "15 kg by hand, meanwhile a step of the scale by -14, -9 or +9 kg: always the question")
def N3(r):
    for step in (-14.0, -9.0, 9.0):
        clear(r)
        feed_to(r, 80)
        r.w("U.DoseA.XvC.OpMode", 1); r.run(0.5); r.w("U.DoseA.XvC.OpOpen", True); r.run(3)
        r.w("Pl.WJump", step); r.run(2); r.w("U.DoseA.XvC.OpClose", True); r.run(15)
        r.w("U.DoseA.XvC.OpMode", 2); r.cmd("DoseA", RESTART)
        r.same(f"{step:g} kg: question, nothing booked by hand", held(r)[2:] + [r.g("U.DoseA.Ph.WgHand")], [3, 317, 0.0])
        r.cmd("DoseA", SCALEWRONG); r.cmd("DoseA", RESTART)
        r.same(f"{step:g} kg: end", finish(r), COMPLETE)
        r.near(f"{step:g} kg: true content", true(r), 300, 2.5)


@mine(3, "a dosing valve does not shut: after a HOLD, a STOP, at the end of a dose; nothing is final while the weight moves")
def N4(r):
    for what, valve, pos, c in (("coarse, STOP", "VC", 0.3, STOP), ("coarse, ABORT", "VC", 0.3, ABORT), ("fine, HOLD then STOP", "VF", 1.0, HOLD)):
        clear(r)
        s0, t0 = raw(r), r.g("U.DoseA.Tot")
        r.start("DoseA", 300, 0); r.until(lambda: r.g("U.DoseA.Net") > 80, 60)
        r.w(f"Pl.{valve}[1].StuckPos", pos); r.w(f"Pl.{valve}[1].Stuck", 3)
        r.cmd("DoseA", c)
        if c == HOLD:
            r.run(15); r.same(what + ": HELD, RESTART refused", [r.state("DoseA")] + (r.cmd("DoseA", RESTART) or [r.state("DoseA")]), [HELD, HELD]); r.cmd("DoseA", STOP)
        r.run(25)
        end = r.state("DoseA")
        r.check(what + ": after 25 s it still runs, nothing is final", "STOPPING or ABORTING", end, end in (STOPPING, ABORTING))
        r.w(f"Pl.{valve}[1].Stuck", 0); r.run(20)
        r.same(what + ": ended when the weight stands", r.state("DoseA"), ABORTED if c == ABORT else STOPPED)
        used(r, what, s0, t0, BYTANK)
        r.same(what + ": the valve is in the record", field(r, "U.DoseA.Ph.NoShut"), True)
    clear(r)
    s0, t0 = raw(r), r.g("U.DoseA.Tot")
    r.start("DoseA", 300, 0); r.until(lambda: r.g("U.DoseA.Seq.nStep") == 3, 200, 0.2)
    r.w("Pl.VF[1].StuckPos", 0.1); r.w("Pl.VF[1].Stuck", 3)
    r.run(100)
    r.same("fine at the end of a dose: HELD by the device, never COMPLETE", [r.state("DoseA"), r.g("U.DoseA.Ph.HoldCause"), r.entered(1, COMPLETE, r.t - 200)], [HELD, 4, None])
    r.w("Pl.VF[1].Stuck", 0); r.run(20); r.w("U.DoseA.XvF.OpReset", True); r.run(1); r.cmd("DoseA", ACK)
    r.cmd("DoseA", STOP); r.run(15)
    used(r, "fine at the end", s0, t0, BYTANK)


@mine(4, "STOP and ABORT in the coarse feed in the moment the scale fails, and 1 s later: broken wire, no number, restless")
def N5(r):
    for fault in ("WtBreak", "WtNaN", "restless"):
        for c in (STOP, ABORT):
            for wait in (0.0, 1.0):
                clear(r)
                s0, t0 = raw(r), r.g("U.DoseA.Tot")
                r.start("DoseA", 300, 0); r.until(lambda: r.g("U.DoseA.Net") > 80, 60)
                if fault != "restless":
                    r.w("Pl." + fault, True)
                if wait:
                    r.run(wait)
                r.cmd("DoseA", c)
                for i in range(24):
                    if fault == "restless":
                        r.w("Pl.WJump", (-6.0, 6.0)[i % 2])
                    r.run(0.6)
                what = f"{fault}, command {c}, {wait:g} s"
                r.same(what + ": ended", r.state("DoseA"), STOPPED if c == STOP else ABORTED)
                r.near(what + ": booked", r.g("U.DoseA.KgEnd"), true(r), 3.0)
                r.same(what + ": the log says that nobody has seen that weight", len(r.events(r.t - 20, 1, 22)), 1)
                used(r, what, s0, t0, BYTANK)


@mine(1, "a batch aborted in the coarse feed: the report is closed after the dose has stopped and has its weight; TRANSFER of the rest needs a release of its own")
def N6(r):
    s0 = raw(r)
    b.load(r, 2); b.pcmd(r, START); r.run(1)
    r.until(lambda: r.g("U.DoseA.Net") > 200, 200)
    t0 = r.t
    b.pcmd(r, ABORT); r.run(20)
    td, tb = r.entered(1, ABORTED, t0 - 0.05), r.entered(8, ABORTED, t0 - 0.05)
    r.check("closed after the dose", "dose first, then the batch", [td, tb], td is not None and tb is not None and tb > td)
    r.near("Actual in the report", r.g("U.Proc.Rep.aS[1].Actual"), true(r), 1.5)
    r.near("used in the report", r.g("U.Proc.Rep.aCons[1]"), s0 - raw(r), LEVEL)
    b.pcmd(r, ACK); b.pcmd(r, RESET); r.run(5)
    r.cmd("Trf", ACK); r.cmd("Trf", RESET)
    r.start("Trf", 1)
    r.same("TRANSFER refused without a release", r.ph("Trf", "State", "Refused"), [IDLE, 120])
    for v in ("XvP1", "Pmp"):
        r.w(f"U.Trf.{v}.OpMode", 1)
    r.run(0.5); r.w("U.Trf.XvP1.OpOpen", True); r.run(3)
    r.same("nor by hand", r.g("U.Cmd.P1"), False)
    for v in ("XvP1", "Pmp"):
        r.w(f"U.Trf.{v}.OpMode", 2)
    r.w("U.Trf.OpRelease", True); r.run(0.5)
    r.same("released, in the log", [r.g("U.Trf.Released"), len(r.events(t0, 6, 23))], [True, 1])
    r.start("Trf", 1)
    r.until(lambda: r.state("Trf") != RUNNING, 400)
    r.check("TRANSFER", "COMPLETE, < 5 kg left, lock and release gone", [r.state("Trf"), true(r), r.g("U.Reject"), r.g("U.Trf.Released")],
            r.state("Trf") == COMPLETE and true(r) < 5 and not r.g("U.Reject") and not r.g("U.Trf.Released"))


@mine(2, "a closed limit lost on a shut valve in a hold, for 100 s: nothing has flowed, so nothing is booked for it; with the level of the raw tank good and bad, and with the scale bad too")
def N7(r):
    for valve, level, scale in (("VC", True, True), ("VC", False, True), ("VF", False, True), ("VC", False, False)):
        what = {"VC": "coarse", "VF": "fine"}[valve] + (", level good" if level else ", level bad") + ("" if scale else ", scale bad")
        clear(r)
        s0, t0 = raw(r), r.g("U.DoseA.Tot")
        feed_to(r, 80)
        r.w("Pl.LtBreak", not level); r.w("Pl.WtBreak", not scale)
        r.w(f"Pl.{valve}[1].LostZsc", True); r.run(100)
        r.same(what + ": HELD, the valve has its alarm and is in the record", [r.state("DoseA"), r.g(f"U.DoseA.Xv{valve[1]}.Fault"), r.g("U.DoseA.Ph.NoShut")], [HELD, True, True])
        r.w(f"Pl.{valve}[1].LostZsc", False); r.run(2); r.cmd("DoseA", STOP); r.run(20)
        r.same(what + ": STOPPED", r.state("DoseA"), STOPPED)
        r.near(f"{what}: used by the total, {s0 - raw(r):.1f} kg have left the tank", r.g("U.DoseA.Tot") - t0, s0 - raw(r), LEVEL)
        r.near(what + ": kg of the dose", r.g("U.DoseA.KgEnd"), true(r), 1.5)
        r.w("Pl.LtBreak", False); r.w("Pl.WtBreak", False); r.run(5)


@mine(3, "the level of the raw tank is bad and a valve really does not shut: the leak is booked from the weight")
def N8(r):
    clear(r)
    s0, t0 = raw(r), r.g("U.DoseA.Tot")
    r.start("DoseA", 300, 0); r.until(lambda: r.g("U.DoseA.Net") > 80, 60)
    r.w("Pl.LtBreak", True); r.w("Pl.VC[1].StuckPos", 0.3); r.w("Pl.VC[1].Stuck", 3)
    r.cmd("DoseA", STOP); r.run(25)
    r.w("Pl.VC[1].Stuck", 0); r.run(25)
    r.same("STOPPED", r.state("DoseA"), STOPPED)
    r.near(f"used by the total, {s0 - raw(r):.1f} kg have left the tank", r.g("U.DoseA.Tot") - t0, s0 - raw(r), LEVEL)
    r.w("Pl.LtBreak", False); r.run(5)


def ask(r, infl):
    """a dose of 100 kg +- 0.5 kg until the block asks for a decision: InFl 0 gives too much, 3 too little"""
    r.w("U.DoseA.InFl", infl); r.run(0.2)
    r.start("DoseA", 100, 0.2)
    r.until(lambda: r.g("U.DoseA.Ph.Decision") > 0 or r.state("DoseA") != RUNNING, 300, 0.1)


@mine(4, "HOLD while the tolerance question waits, then RESTART: the question is dropped, the dose is weighed again and the question comes again; ACCEPT ends it. A phase alone, then in a batch")
def N9(r):
    for infl, why in ((0.0, 2), (3.0, 1)):
        clear(r); ask(r, infl)
        what = {1: "too little", 2: "too much"}[why]
        r.same(what + ": asked", r.ph("DoseA", "State", "Decision"), [RUNNING, why])
        r.run(3); r.cmd("DoseA", HOLD); r.run(12)
        r.same(what + ": HELD, no tolerance question any more", [r.state("DoseA"), r.g("U.DoseA.Seq.nStep")], [HELD, 8])
        r.cmd("DoseA", RESTART); r.run(60)
        r.same(what + ": a minute after RESTART it asks again, held once only", r.ph("DoseA", "State", "Decision", "Holds"), [RUNNING, why, 1])
        r.cmd("DoseA", ACCEPT); r.run(5)
        r.same(what + ": ACCEPT", r.state("DoseA"), COMPLETE)
        r.near(what + ": kg of the record", r.g("U.DoseA.KgEnd"), true(r), 0.6)
    clear(r); b.load(r, 2); b.pcmd(r, START)
    r.until(lambda: r.g("U.DoseA.Seq.nStep") == 4, 400, 0.2)
    for _ in range(10):                                      # 5 kg more, slowly: no jump of the scale
        r.w("Pl.Mass", true(r) + 0.5); r.run(0.2)
    r.until(lambda: r.g("U.DoseA.Ph.Decision") > 0 or r.state("DoseA") != RUNNING, 60, 0.2)
    r.same("batch: too much, asked", r.ph("DoseA", "State", "Decision"), [RUNNING, 2])
    b.pcmd(r, HOLD); r.run(15)
    r.same("batch: HELD", [b.ps(r), r.state("DoseA")], [HELD, HELD])
    b.pcmd(r, RESTART); r.run(60)
    r.same("batch: a minute after RESTART it runs and asks again", [b.ps(r)] + r.ph("DoseA", "State", "Decision"), [RUNNING, RUNNING, 2])
    r.cmd("DoseA", ACCEPT); r.run(10)
    r.same("batch: ACCEPT, it goes on", [b.ps(r), r.state("DoseB")], [RUNNING, RUNNING])
    b.pcmd(r, ABORT); r.run(20)


@mine(1, "ACCEPT written in each pass around the one in which the weight is decided: accepted or refused, never both; after an ACCEPT that was taken nothing is dosed")
def N10(r):
    for infl, step, what in ((0.0, 7, "too much"), (3.0, 7, "too little after three pulses"), (3.0, 6, "too little, a pulse is next")):
        for k in range(-3, 4):
            r.w("Cold", True); r.p.wait(r.b + ".Cold", False, 10); r.run(3)
            r.w("U.DoseA.InFl", infl); r.run(0.2); r.start("DoseA", 100, 0.2)
            if k == -3:                                      # the copy starts cold each time, with the same noise: the pass is the same
                r.until(lambda: r.g("U.DoseA.Seq.nStep") == step, 300, 0.1); at = r.t
                r.w("Cold", True); r.p.wait(r.b + ".Cold", False, 10); r.run(3)
                r.w("U.DoseA.InFl", infl); r.run(0.2); r.start("DoseA", 100, 0.2)
            r.run(at + 0.1 * k - 0.1 - r.t)
            s = r.g("U.DoseA.Seq.nStep")
            t0 = r.t; r.cmd("DoseA", ACCEPT)
            taken, no, now = r.state("DoseA") == COMPLETE, r.g("U.DoseA.Ph.Refused"), r.g("U.DoseA.Seq.nStep")
            r.run(8); m = true(r); r.run(30)
            n = f"{what}, pass {k:+d} (step {s} to {now})"
            if k == 0:
                r.same(n + ": the pass is met", [s != step, now == step or taken], [True, True])
            if taken:
                r.same(n + ": taken; COMPLETE, no valve opened after it", [r.state("DoseA"), any(x[0] > t0 + 0.15 and x[1] & {"CA", "FA"} for x in r.rec())], [COMPLETE, False])
                r.near(n + ": kg of the record", r.g("U.DoseA.KgEnd"), m, 0.6)
            else:
                r.check(n + ": refused, in the log", "801 no question, or 818 the weight has not settled", [no, len(r.events(t0, 1, 2))], no in (801, 818) and len(r.events(t0, 1, 2)) == 1)
                r.until(lambda: r.g("U.DoseA.Ph.Decision") > 0, 60)
                r.cmd("DoseA", ACCEPT); r.same(n + ": a second one ends it", r.state("DoseA"), COMPLETE)
