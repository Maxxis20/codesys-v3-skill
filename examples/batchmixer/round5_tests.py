"""opcua.py <host> --bench test round5_tests.py : a full product tank, by hand and in a TRANSFER; the pump of C with a broken level; the key "Seen" while the weight moves;
pushes and wrong readings of the scale that are no material."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from rig import *  # noqa: E402,F403
from close_tests import clear, field, raw  # noqa: E402
from dose_tests import true  # noqa: E402
from round4_tests import cold, put, ticks  # noqa: E402

for _n in [n for n in globals() if n.startswith("test_")]:
    del globals()[_n]
LATE = 26


def mine(lane, text):
    def wrap(f):
        def test(p):
            r = Rig(p, lane, f.__name__, text)
            f(r)
            r.done()
        globals()[f"test_L{lane}_{f.__name__}"] = test
        return test
    return wrap


def way(r, no):
    """outlet and one route open by hand, 600 kg in the vessel; no phase"""
    cold(r); r.w("Pl.Mass", 600.0); r.run(15)
    r.w("U.XvOut.OpMode", 1); r.w(f"U.Trf.XvP{no}.OpMode", 1); r.run(0.3)
    r.w("U.XvOut.OpOpen", True); r.w(f"U.Trf.XvP{no}.OpOpen", True)


@mine(1, "by hand, no phase: the transfer pump fills product tank 1, then 2, from 2800 kg on; at its high-high level pump and route valve stop, the other tank can still be used; the same with a broken level")
def Y1(r):
    for no in (1, 2):
        way(r, no); r.w(f"Pl.Tank{no}", 2800.0); r.run(12)
        r.same(f"tank {no}: the pump runs", ticks(r, "U.Trf.Pmp", "U.Trf.Pmp.RunCmd", 2), True)
        t = r.until(lambda: not r.g("U.Trf.Pmp.RunCmd"), 200)
        r.run(12); kg = r.g(f"Pl.Tank{no}")
        r.check(f"tank {no}: the pump stops, kg in the tank", "2940 to 2990 of 3000", [kg, t], t is not None and 2940 <= kg <= 2990)
        r.same(f"tank {no}: its route valve is shut, kg left in the vessel", [r.g(f"U.Trf.XvP{no}.OpenCmd"), true(r) > 300], [False, True])
        r.w(f"U.Trf.XvP{no}.OpOpen", True); r.w("U.Trf.Pmp.OpStart", True); r.run(15)
        r.same(f"tank {no}: neither starts again", [r.g(f"U.Trf.XvP{no}.OpenCmd"), r.g("U.Trf.Pmp.RunCmd")], [False, False])
        o = 3 - no
        r.w(f"U.Trf.XvP{o}.OpMode", 1); r.run(0.3); r.w(f"U.Trf.XvP{o}.OpOpen", True); r.run(12); r.w("U.Trf.Pmp.OpStart", True); r.run(3)
        r.same(f"tank {no} full: the way to tank {o} works", [r.g(f"U.Trf.XvP{o}.OpenCmd"), r.g("U.Trf.Pmp.RunCmd")], [True, True])
        way(r, no); r.w(f"Pl.Tank{no}", 100.0); r.run(12)
        r.same(f"tank {no} at 100 kg: the pump runs", ticks(r, "U.Trf.Pmp", "U.Trf.Pmp.RunCmd", 2), True)
        r.w("Pl.LpBreak", True); r.run(3)
        r.same(f"tank {no}: its level is broken: pump off, route valve shut", [r.g("U.Trf.Pmp.RunCmd"), r.g(f"U.Trf.XvP{no}.OpenCmd")], [False, False])


@mine(2, "a TRANSFER fills a tank that somebody else fills too: held at its high-high level, and it goes on when there is room; the other route opened by hand in the hold, to a full tank")
def Y2(r):
    cold(r); r.w("Pl.Mass", 600.0); r.w("Pl.Tank1", 1000.0); r.w("Pl.Tank2", 2990.0); r.run(20)
    r.w("U.Reject", False); r.start("Trf", 1)
    r.until(lambda: true(r) < 500, 100); r.same("it pumps", [r.state("Trf"), r.g("U.Trf.Pmp.RunCmd")], [RUNNING, True])
    r.w("Pl.Tank1", 2945.0); r.until(lambda: r.state("Trf") == HELD, 60); r.run(12)
    r.same("held, pump off, route shut", [r.state("Trf"), r.g("U.Trf.Pmp.RunCmd"), r.g("U.Trf.XvP1.OpenCmd")], [HELD, False, False])
    r.check("kg in the tank", "at most 2990 of 3000", r.g("Pl.Tank1"), r.g("Pl.Tank1") <= 2990)
    m = true(r)
    r.w("U.Trf.XvP2.OpMode", 1); r.run(0.3); r.w("U.Trf.XvP2.OpOpen", True); r.run(12)
    r.same("in the hold: the route to the other tank, 2990 kg, does not open by hand", r.g("U.Trf.XvP2.OpenCmd"), False)
    r.w("U.Trf.XvP2.OpMode", 2); r.w("Pl.Tank1", 1000.0); r.run(20); r.cmd("Trf", ACK); r.cmd("Trf", RESTART)
    r.until(lambda: r.state("Trf") not in (RESTARTING, RUNNING), 300)
    r.check("room again: RESTART, the vessel is emptied", "COMPLETE, below 5 kg", [r.state("Trf"), true(r), m], r.state("Trf") == COMPLETE and true(r) < 5)


@mine(3, "by hand: the pump of C while the level of its raw tank is broken: it stops, for nobody knows whether the tank is empty; the level is good again: it starts")
def Y3(r):
    cold(r); r.w("Pl.aStock[3]", 100.0); r.run(15)
    r.same("level good: it runs", ticks(r, "U.DoseC.Pmp.M", "U.DoseC.Pmp.M.RunCmd", 2), True)
    r.w("Pl.LtBreak", True); r.run(5); r.same("level broken: it stops", r.g("U.DoseC.Pmp.M.RunCmd"), False)
    r.w("U.DoseC.Pmp.M.OpStart", True); r.run(2); r.same("and does not start", r.g("U.DoseC.Pmp.M.RunCmd"), False)
    r.w("Pl.LtBreak", False); r.run(10); r.w("U.DoseC.Pmp.M.OpStart", True); r.run(2); r.same("level good again: it starts", r.g("U.DoseC.Pmp.M.RunCmd"), True)


@mine(3, "STOP and ABORT with a coarse valve that hangs open: the key 'Seen: valve is not shut' while 3 and 0.5 kg/s still come does not end the state; it is pressed again when nothing comes: it does")
def Y4(r):
    for c, name, wait, end in ((STOP, "STOP", STOPPING, STOPPED), (ABORT, "ABORT", ABORTING, ABORTED)):
        for pos in (1.0, 0.17):
            cold(r); r.start("DoseA", 300, 0); r.until(lambda: r.g("U.DoseA.Net") > 80, 60)
            r.w("Pl.VC[1].StuckPos", pos); r.w("Pl.VC[1].Stuck", 3); r.w("Pl.VC[1].LostZsc", True); r.cmd("DoseA", c); r.run(14)
            r.same(f"{name}, {3 * pos:.1f} kg/s: the alarm is there", field(r, "U.DoseA.AlmOpen"), True)
            m = true(r); put(r, "U.OpAlmAck", True); r.run(30)
            r.check(f"{name}, {3 * pos:.1f} kg/s: 30 s after the key it still waits, kg that came meanwhile", f"state {wait}", [r.state("DoseA"), true(r) - m], r.state("DoseA") == wait and true(r) - m > 10)
            r.w("Pl.VC[1].StuckPos", 0.0); r.run(15); put(r, "U.OpAlmAck", True); r.run(15)
            r.same(f"{name}, {3 * pos:.1f} kg/s: nothing comes any more, the key again: over", r.state("DoseA"), end)
            r.w("Pl.VC[1].LostZsc", False); r.w("Pl.VC[1].Stuck", 0)


@mine(4, "no material: the scale is wrong by 9 and 6 kg up and down for 1 to 5 s, and a push of 30 kg that builds up over 2 s and stays for 1 and 3 s; then 5 kg that do come, slowly and at once")
def Y5(r):
    def quiet():
        cold(r); r.w("Pl.Mass", 200.0); r.run(30); put(r, "U.Late.OpAck", True); r.run(30)
        return r.t
    for kg, secs in ((9.0, 1.0), (9.0, 2.0), (-9.0, 1.2), (6.0, 2.0), (-6.0, 5.0), (9.0, 5.0)):
        t0 = quiet(); r.w("Pl.WJump", kg); r.run(secs); r.w("Pl.WJump", 0.0); r.run(60)
        r.same(f"{kg:+g} kg for {secs:g} s: entries, the most for the report", [len(r.events(t0, None, LATE)), round(r.g("U.Late.Sum"), 1)], [0, 0.0])
    for stay in (1.0, 3.0):
        t0 = quiet()
        for i in range(1, 21):
            r.w("Pl.WJump", 1.5 * i); r.run(0.1)
        r.run(stay); r.w("Pl.WJump", 0.0); r.run(60)
        r.same(f"a push of 30 kg over 2 s, {stay:g} s long: entries, the most for the report", [len(r.events(t0, None, LATE)), round(r.g("U.Late.Sum"), 1)], [0, 0.0])
    t0 = quiet()
    for i in range(50):
        r.w("Pl.Mass", true(r) + 0.1); r.run(1.0)
    r.run(30); e = r.events(t0, None, LATE)
    r.check("5 kg at 0.1 kg/s: one entry, s after the beginning, kg", "one entry within 65 s, 4 to 5.2 kg", [[round(x[0] - t0, 1) for x in e], r.g("U.Late.Kg")], len(e) == 1 and e[0][0] - t0 < 65 and 4 <= r.g("U.Late.Kg") <= 5.2)
    t0 = quiet(); r.w("Pl.Mass", true(r) + 5.0); r.run(40); e = r.events(t0, None, LATE)
    r.check("5 kg at once: one entry, s after it, kg", "one entry within 30 s, 4.5 to 5.2 kg", [[round(x[0] - t0, 1) for x in e], r.g("U.Late.Kg")], len(e) == 1 and e[0][0] - t0 < 30 and 4.5 <= r.g("U.Late.Kg") <= 5.2)
