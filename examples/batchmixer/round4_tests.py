"""opcua.py <host> --bench test round4_tests.py : protections that must work without a phase, and what must be said: a leak under the dose of another line, a valve that is not shut,
a vessel that gets too full, pumps that run dry by hand, an old answer that belongs into no later report."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from rig import *  # noqa: E402,F403
from close_tests import clear, field, raw  # noqa: E402
from dose_tests import finish, true  # noqa: E402
from phase_tests import filled  # noqa: E402
import batch_tests as b  # noqa: E402

for _n in [n for n in globals() if n.startswith("test_")]:
    del globals()[_n]
LATE, FULL, OPEN = 26, 28, 29


def mine(lane, text):
    def wrap(f):
        def test(p):
            r = Rig(p, lane, f.__name__, text)
            f(r)
            r.done()
        globals()[f"test_L{lane}_{f.__name__}"] = test
        return test
    return wrap


def cold(r):
    r.w("Cold", True); r.p.wait(r.b + ".Cold", False, 10); r.run(3)


def put(r, name, value):
    """an operator pin that the blocks before did not have"""
    if field(r, name) != "no such value":
        r.w(name, value)


def ticks(r, base, state, secs):
    """a pump by hand: Man, start"""
    r.w(base + ".OpMode", 1); r.run(0.3); r.w(base + ".OpStart", True); r.run(secs)
    return r.g(state)


@mine(1, "coarse valve of A shows shut and lets 0.06 and 0.15 kg/s through while B doses 57 kg: B is short, and the alarm and the report say that kg came which nobody ordered")
def V1(r):
    for pos in (0.021, 0.049):
        cold(r); b.load(r, 2); b.pcmd(r, START)
        r.until(lambda: r.state("DoseB") == RUNNING, 600); s0 = raw(r); t0 = r.t
        r.w("Pl.VC[1].StuckPos", pos); r.w("Pl.VC[1].Stuck", 3); r.w("Pl.VC[1].LostZsc", False)
        r.until(lambda: r.state("DoseB") != RUNNING, 600); lost = s0 - raw(r)
        r.until(lambda: r.events(t0, None, LATE), 1500, 5); r.run(30)
        kg = field(r, "U.Proc.Rep.LateKg")
        r.check(f"{3 * pos:.2f} kg/s, {lost:.1f} kg of A came during B: alarm", "one entry", [len(r.events(t0, None, LATE)), r.state("DoseB")], len(r.events(t0, None, LATE)) == 1)
        r.check(f"{3 * pos:.2f} kg/s: the report says so", "more than 2 kg", kg, isinstance(kg, float) and kg > 2)
        r.w("Pl.VC[1].Stuck", 0)


@mine(2, "an ACCEPT, and a dose that was broken off with an open question, both without a batch, then RESET; the next batch has none of it in its report")
def V2(r):
    for how in ("ACCEPT", "broken off"):
        cold(r); r.start("DoseA", 300, 0); r.until(lambda: r.g("U.DoseA.Net") > 80, 60)
        r.cmd("DoseA", HOLD); r.run(15); r.w("Pl.Mass", true(r) + 20.0); r.run(15); r.cmd("DoseA", RESTART); r.run(1)
        r.same(how + ": question", r.g("U.DoseA.nHold"), 3)
        if how == "ACCEPT":
            r.w("Pl.VC[1].Block", 0.0); r.w("Pl.VF[1].Block", 0.0) if field(r, "Pl.VF[1].Block") != "no such value" else None
            r.cmd("DoseA", INVESSEL); r.cmd("DoseA", RESTART); r.run(30)
            r.w("U.DoseA.Ph.Reason", 1); r.cmd("DoseA", ACCEPT); r.run(1); r.w("Pl.VC[1].Block", 1.0); r.w("Pl.VF[1].Block", 1.0)
        else:
            r.cmd("DoseA", STOP); r.run(20)
        r.check(how + ": over", "COMPLETE or STOPPED", r.state("DoseA"), r.state("DoseA") in (COMPLETE, STOPPED))
        r.to_idle("DoseA"); r.run(1); r.same(how + ": IDLE", r.state("DoseA"), IDLE)
        r.same(how + ": nothing is left for a later batch", r.g("U.DoseA.Ph.DecOpen"), 0)
        r.w("Pl.Mass", 0.0); r.run(20); b.load(r, 2); b.pcmd(r, START); r.run(20)
        r.same(how + ": the batch runs, answers in its report", [b.ps(r), r.g("U.Proc.Rep.nDec")], [RUNNING, 0])


@mine(3, "the scale fails: the agitator and the supply pump of the cleaning, both by hand, work on no old weight")
def V3(r):
    cold(r); r.w("Pl.Mass", 400.0); r.run(20)
    r.same("agitator by hand, 400 kg: runs", ticks(r, "U.Agi.Ag.M", "U.Agi.Ag.M.RunCmd", 5), True)
    r.w("Pl.WtBreak", True); r.run(3)
    r.same("scale broken: the agitator stops", r.g("U.Agi.Ag.M.RunCmd"), False)
    r.w("U.Agi.Ag.M.OpStart", True); r.run(2); r.same("and does not start", r.g("U.Agi.Ag.M.RunCmd"), False)
    r.w("Pl.WtBreak", False); r.run(10); r.w("U.Agi.Ag.M.OpStart", True); r.run(3)
    r.same("scale good again: it starts by hand", r.g("U.Agi.Ag.M.RunCmd"), True)
    cold(r); r.w("U.Cip.XvS.OpMode", 1); r.run(0.3); r.w("U.Cip.XvS.OpOpen", True); r.run(8)
    r.same("cleaning supply pump by hand, empty vessel: runs", ticks(r, "U.Cip.PmpS", "U.Cip.PmpS.RunCmd", 3), True)
    r.w("Pl.WtBreak", True); r.run(3); r.same("scale broken: it stops, or the vessel could fill unseen", r.g("U.Cip.PmpS.RunCmd"), False)


@mine(4, "by hand, no phase: the pump of line C at an empty raw tank")
def V4(r):
    cold(r); r.w("Pl.aStock[3]", 6.0); r.run(15)
    r.same("6 kg, heel 5: runs", ticks(r, "U.DoseC.Pmp.M", "U.DoseC.Pmp.M.RunCmd", 2), True)
    t = r.until(lambda: not r.g("U.DoseC.Pmp.M.RunCmd"), 120)
    r.check("stops when the tank is empty", "within 120 s", t, t is not None)
    r.w("U.DoseC.Pmp.M.OpStart", True); r.run(2); r.same("and does not start", r.g("U.DoseC.Pmp.M.RunCmd"), False)
    r.w("Pl.aStock[3]", 100.0); r.run(15); r.w("U.DoseC.Pmp.M.OpStart", True); r.run(2); r.same("filled: it starts", r.g("U.DoseC.Pmp.M.RunCmd"), True)


@mine(4, "by hand, no phase: the transfer pump on an empty vessel and on a scale that stands still, and the return pump of the cleaning on an empty vessel")
def V5(r):
    for kg in (0.0, 300.0):
        cold(r); r.w("Pl.Mass", kg); r.run(15)
        r.w("U.Reject", False); r.w("U.XvOut.OpMode", 1); r.w("U.Trf.XvP1.OpMode", 1); r.run(0.3)
        r.w("U.XvOut.OpOpen", True); r.w("U.Trf.XvP1.OpOpen", True); r.run(12)
        r.same(f"{kg:g} kg: the pump runs", ticks(r, "U.Trf.Pmp", "U.Trf.Pmp.RunCmd", 2), True)
        if kg:
            r.run(20); r.same("it empties the vessel: no dry run", r.g("U.Trf.Pmp.RunCmd"), True)
            r.w("Pl.WtBreak", True)
        t = r.until(lambda: not r.g("U.Trf.Pmp.RunCmd"), 60)
        r.check(f"{kg:g} kg: " + ("scale broken" if kg else "dry") + ": it stops", "within 32 s", t, t is not None and t <= 32)
    cold(r); r.w("U.XvOut.OpMode", 1); r.w("U.Cip.XvR.OpMode", 1); r.run(0.3); r.w("U.XvOut.OpOpen", True); r.w("U.Cip.XvR.OpOpen", True); r.run(12)
    r.same("return pump by hand, empty vessel: does not run", ticks(r, "U.Cip.PmpR", "U.Cip.PmpR.RunCmd", 3), False)


@mine(2, "a valve that is not shown shut has its alarm 10 s after the command, in HELD, in STOPPING and in IDLE; STOPPED only when it is shut, or when the operator has seen just that alarm")
def V6(r):
    for c, name in ((HOLD, "HOLD"), (STOP, "STOP"), (ABORT, "ABORT")):
        cold(r); r.start("DoseA", 300, 0); r.until(lambda: r.g("U.DoseA.Net") > 80, 60)
        r.w("Pl.VC[1].StuckPos", 0.06); r.w("Pl.VC[1].Stuck", 3); t0 = r.t; r.cmd("DoseA", c); r.run(14)
        e = [round(x[0] - t0, 1) for x in r.events(t0, 1, OPEN)]
        r.check(name + ": alarm, s after the command", "one entry, 9 to 13", e, len(e) == 1 and 9 <= e[0] <= 13)
        if c == HOLD:
            continue
        r.w("Pl.Mass", 80.0); r.w("Pl.VC[1].StuckPos", 0.0); r.w("Pl.VC[1].LostZsc", True); r.run(120)
        r.same(name + ": nothing flows, no switch: no final state by itself", r.state("DoseA"), STOPPING if c == STOP else ABORTING)
        r.w("U.Proc.Ph.OpCmd", ACK); r.cmd("DoseA", ACK); r.run(20)
        r.same(name + ": an ACK of the phase and the batch does not say it", r.state("DoseA"), STOPPING if c == STOP else ABORTING)
        put(r, "U.OpAlmAck", True); r.run(20)
        r.same(name + ": seen: over; the alarm stays", [r.state("DoseA"), field(r, "U.DoseA.AlmOpen")], [STOPPED if c == STOP else ABORTED, True])
        r.w("Pl.VC[1].LostZsc", False); r.w("Pl.VC[1].Stuck", 0); r.run(10); r.same(name + ": shut: the alarm goes", field(r, "U.DoseA.AlmOpen"), False)
    cold(r); t0 = r.t; r.w("Pl.VC[1].LostZsc", True); r.run(15)
    r.same("IDLE, the switch is lost: alarm", len(r.events(t0, 1, OPEN)), 1); r.w("Pl.VC[1].LostZsc", False)


@mine(1, "the vessel fills: a message at 950 and at 1000 kg, once each; the alarm stays until it is acknowledged and the weight is below again")
def V7(r):
    cold(r); r.w("Pl.Mass", 940.0); r.run(20); t0 = r.t
    r.same("940 kg: nothing", [field(r, "U.Full.Alarm"), len(r.events(t0 - 20, None, FULL))], [False, 0])
    for kg, n in ((960.0, 1), (1010.0, 2)):
        r.w("Pl.Mass", kg); r.run(20); r.same(f"{kg:g} kg: alarm, entries", [field(r, "U.Full.Alarm"), field(r, "U.Full.Lvl"), len(r.events(t0, None, FULL))], [True, n, n])
    put(r, "U.Full.OpAck", True); r.run(1); r.same("acknowledged, still too full: it stays", [field(r, "U.Full.Alarm"), field(r, "U.Full.Unack")], [True, False])
    r.w("Pl.Mass", 500.0); r.run(20); r.same("500 kg: gone", field(r, "U.Full.Alarm"), False)
    r.w("Pl.Mass", 960.0); r.run(20); r.w("Pl.Mass", 500.0); r.run(20); r.same("up and down again, not seen by anybody: it stays", field(r, "U.Full.Alarm"), True)


@mine(3, "two wrong readings of the scale in a row, 45 kg up and down, are no material that nobody has ordered; a spike of the raw tank level is no filling")
def V8(r):
    for kg in (45.0, -45.0):
        cold(r); r.w("Pl.Mass", 200.0); r.run(30); put(r, "U.Late.OpAck", True); r.run(30); t0 = r.t
        r.w("Pl.WJump", kg); r.run(0.2); r.w("Pl.WJump", 0.0); r.run(30)
        r.same(f"{kg:+g} kg for 0.2 s: no alarm", len(r.events(t0, None, LATE)), 0)
    t0 = r.t; r.w("Pl.Mass", true(r) + 20.0); r.run(15); r.same("20 kg poured in at once: alarm", len(r.events(t0, None, LATE)), 1)
    clear(r); r.start("DoseA", 300, 0); r.until(lambda: r.g("U.DoseA.Net") > 40, 60); s = raw(r)
    r.until(lambda: r.g("U.DoseA.tFall") > 3.9, 10, 0.1); r.w("Pl.aStock[1]", s + 150.0); r.run(0.6); r.w("Pl.aStock[1]", raw(r) - 150.0); r.run(12)
    r.same("level 150 kg up for 0.6 s: not filled", r.g("U.DoseA.xFill"), False)
    r.w("Pl.aStock[1]", raw(r) + 100.0); r.run(15); r.same("100 kg up for good: filled", r.g("U.DoseA.xFill"), True)


@mine(4, "the scale never comes to rest before a dose, 3 kg up and down: held with a cause of its own after a minute, and not a wait without an end; it rests again: RESTART, and the dose ends")
def V9(r):
    cold(r); t0 = r.t; r.start("DoseB", 100, 0); up = False
    while r.t - t0 < 100 and r.state("DoseB") not in (HOLDING, HELD):
        up = not up; r.w("Pl.WJump", 3.0 * up); r.run(1.0)
    r.check("held", "after 58 to 70 s", r.t - t0, 58 <= r.t - t0 <= 70); r.w("Pl.WJump", 0.0); r.run(12)
    r.same("cause, nothing was dosed", [r.state("DoseB"), r.g("U.DoseB.Ph.HoldCause"), round(true(r))], [HELD, 16, 0])
    r.cmd("DoseB", ACK); r.cmd("DoseB", RESTART)
    r.until(lambda: r.state("DoseB") in (COMPLETE, HELD), 300); r.same("goes on to its end", r.state("DoseB"), COMPLETE)
