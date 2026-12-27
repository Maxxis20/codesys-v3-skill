"""opcua.py <host> --bench test chart_tests.py : a client writes the flags of the steps of the five charts (OPC UA serves them with the rest of the
unit). The active step cleared, then a second one set, while the phase works: it must be HELD with cause 15 and everything off, and come to its right
end after a RESTART. At rest: a flag that is set must move nothing."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from rig import *  # noqa: E402,F403
from dose_tests import finish, true  # noqa: E402
from phase_tests import filled  # noqa: E402
import batch_tests as b  # noqa: E402

for _n in [n for n in globals() if n.startswith("test_")]:
    del globals()[_n]
CHART = 15


def flag(r, ph, step, on):
    r.w(f"U.{ph}.Seq.{step}._x", on)


def spoilt(r, ph, what, step, on, bits):
    """write one flag; the phase must be held for it with the outputs off, and run again after RESTART"""
    t0 = r.t
    flag(r, ph, step, on); r.run(15)
    r.same(f"{what}: HELD, cause 15, acknowledgement wanted", r.ph(ph, "State", "HoldCause", "AckNeeded"), [HELD, CHART, True])
    last = r.rec()[-1][1] & set(bits)
    r.same(f"{what}: outputs", sorted(last), [])
    r.check(f"{what}: off after", "at most 12 s", r.off_after(bits, t0), r.off_after(bits, t0) <= 12)
    r.cmd(ph, RESTART); r.run(12)
    r.same(f"{what}: RESTART, it works on", r.state(ph), RUNNING)


def test_L1_C1(p):
    r = Rig(p, 1, "C1", "chart of a dose: the coarse feed cleared, then the tare set beside it; at rest the coarse feed set")
    r.start("DoseA", 300, 0); r.until(lambda: r.g("U.DoseA.Net") > 60, 60)
    spoilt(r, "DoseA", "active step cleared", "Coarse", False, {"CA", "FA"})
    r.until(lambda: r.g("U.DoseA.Net") > 150, 60)
    spoilt(r, "DoseA", "second step set", "Tare", True, {"CA", "FA"})
    r.same("end", finish(r), COMPLETE)
    r.near("true content", true(r), 300, 1.8); r.near("kg by the block", r.g("U.DoseA.KgEnd"), true(r), 0.6)
    r.to_idle("DoseA"); r.run(2); m, t0 = true(r), r.t
    flag(r, "DoseA", "Coarse", True); r.run(20)
    r.same("at rest: no valve opened, IDLE", [any(x[0] > t0 and x[1] & {"CA", "FA"} for x in r.rec()), r.state("DoseA")], [False, IDLE])
    r.near("at rest: content", true(r), m, 0.01)
    r.w("Pl.Mass", 0.0); r.run(10); r.start("DoseA", 100, 0)
    r.same("the next dose", finish(r), COMPLETE); r.near("its content", true(r), 100, 1.3)
    r.done()


def test_L2_C2(p):
    r = Rig(p, 2, "C2", "chart of the temperature control: the ramp cleared, then the end set beside the soak; the soak time is not cut short")
    filled(r, 400, 40, 60)
    r.start("Temp", 45, 2, 5); r.run(60)
    r.same("ramp", r.g("U.Temp.Seq.nStep"), 1)
    t0 = r.t; flag(r, "Temp", "Ramp", False); r.run(15)
    r.same("active step cleared: HELD, cause 15", r.ph("Temp", "State", "HoldCause", "AckNeeded"), [HELD, CHART, True])
    r.cmd("Temp", RESTART); r.run(12); r.same("RESTART", r.state("Temp"), RUNNING)
    r.until(lambda: r.g("U.Temp.rSoak") > 60, 1500, 2)
    flag(r, "Temp", "Finished", True); r.run(15)
    r.same("second step set in the soak: HELD, cause 15", r.ph("Temp", "State", "HoldCause", "AckNeeded"), [HELD, CHART, True])
    r.cmd("Temp", RESTART)
    r.until(lambda: r.state("Temp") not in (RUNNING, RESTARTING), 1500, 2)
    r.check("end", "COMPLETE after the whole soak of 300 s", [r.state("Temp"), r.g("U.Temp.rSoak")], r.state("Temp") == COMPLETE and abs(r.g("U.Temp.rSoak") - 300) < 2)
    r.to_idle("Temp"); t0 = r.t; flag(r, "Temp", "Ramp", True); r.run(20)
    r.same("at rest: no steam, IDLE", [any(x[0] > t0 and x[1] & {"Steam", "Heat"} for x in r.rec()), r.state("Temp")], [False, IDLE])
    r.done()


def test_L3_C3(p):
    r = Rig(p, 3, "C3", "chart of the transfer: pumping cleared, then the opening set beside it; at rest pumping set")
    r.w("Pl.Mass", 400.0); r.run(15); r.start("Trf", 1); r.until(lambda: r.g("U.Trf.Seq.nStep") == 4, 60); r.run(10)
    spoilt(r, "Trf", "active step cleared", "Pumping", False, {"Pump", "Out", "R1", "R2"})
    r.until(lambda: r.g("U.Trf.Seq.nStep") == 4, 60); r.run(10)
    spoilt(r, "Trf", "second step set", "Open", True, {"Pump", "Out", "R1", "R2"})
    r.until(lambda: r.state("Trf") not in (RUNNING, RESTARTING), 400)
    r.check("end", "COMPLETE, < 5 kg left", [r.state("Trf"), true(r)], r.state("Trf") == COMPLETE and true(r) < 5)
    r.to_idle("Trf"); r.w("Pl.Mass", 100.0); r.run(10); t0 = r.t
    flag(r, "Trf", "Pumping", True); r.run(20)
    r.same("at rest: nothing opened, IDLE", [any(x[0] > t0 and x[1] & {"Pump", "Out", "R1", "R2"} for x in r.rec()), r.state("Trf")], [False, IDLE])
    r.done()


def test_L4_C4(p):
    r = Rig(p, 4, "C4", "chart of the cleaning: the caustic step cleared, then the drain set beside it: no step may be skipped, the vessel is clean only after all of them")
    r.w("U.Clean", False); r.run(1); r.start("Cip", 0)
    r.until(lambda: r.g("U.Cip.Seq.nStep") == 3, 2000, 2); r.run(20)
    spoilt(r, "Cip", "active step cleared", "Caustic", False, {"Sup", "SupPump"})
    r.same("still not clean, in the caustic step", [r.g("U.Clean"), r.g("U.Cip.nAt")], [False, 2])
    flag(r, "Cip", "Drain", True); r.run(15)
    r.same("second step set: HELD, cause 15, in the caustic step", r.ph("Cip", "State", "HoldCause") + [r.g("U.Cip.nAt")], [HELD, CHART, 2])
    r.cmd("Cip", RESTART); seen = set()
    while r.state("Cip") in (RUNNING, RESTARTING) and r.t < 9000:
        seen.add(r.g("U.Cip.Seq.nStep")); r.run(5)
    r.check("end", "COMPLETE through 3, 4, 6, 7; clean", [r.state("Cip"), sorted(seen), r.g("U.Clean")], r.state("Cip") == COMPLETE and {3, 4, 6, 7} <= seen and r.g("U.Clean"))
    r.to_idle("Cip"); t0 = r.t; flag(r, "Cip", "Caustic", True); r.run(20)
    r.same("at rest: nothing opened, IDLE", [any(x[0] > t0 and x[1] & {"Sup", "SupPump", "Ret"} for x in r.rec()), r.state("Cip")], [False, IDLE])
    r.done()


def test_L1_C5(p):
    r = Rig(p, 1, "C5", "chart of the recipe procedure: work cleared, then the end set beside it, in a batch LIGHT-BLEND that is then run to its end")
    b.load(r, 2); b.pcmd(r, START); r.until(lambda: r.g("U.DoseA.Net") > 60, 100)
    for what, step, on in (("active step cleared", "Work", False), ("second step set", "Finished", True)):
        flag(r, "Proc", step, on); r.run(15)
        r.same(f"{what}: batch HELD, cause 15; its dose is held too", [b.ps(r), r.g("U.Proc.Ph.HoldCause"), r.state("DoseA")], [HELD, CHART, HELD])
        r.same(f"{what}: outputs", sorted(r.rec()[-1][1] & {"CA", "FA"}), [])
        b.pcmd(r, ACK); b.pcmd(r, RESTART); r.run(20)
        r.same(f"{what}: RESTART", [b.ps(r), r.state("DoseA"), r.g("U.Proc.iS")], [RUNNING, RUNNING, 1])
    while b.ps(r) == RUNNING and r.t < 6000:
        r.run(20)
    q = b.report(r)
    r.check("end", "COMPLETE, every step done once, 600 kg", [b.ps(r), [s["Done"] for s in q["steps"]], q["Mass"]], b.ps(r) == COMPLETE and all(s["Done"] for s in q["steps"]) and abs(q["Mass"] - 600) < 5)
    b.pcmd(r, RESET); r.run(5); t0 = r.t; flag(r, "Proc", "Starting", True); r.run(20)
    r.same("at rest: no phase starts", [b.ps(r)] + [r.state(x) for x in ("DoseA", "DoseB", "DoseC", "Agi", "Temp", "Trf")], [IDLE] * 7)
    r.done()


# --------------------------------------------------------- HOLD and RESTART, STOP, ABORT from every step of a chart
def dose_step(r, n):
    r.w("Cold", True); r.p.wait(r.b + ".Cold", False, 10); r.run(3)
    if n == 6:
        r.w("U.DoseA.InFl", 3.0)
    r.start("DoseA", 60, 0)
    if n == 9:
        r.until(lambda: r.g("U.DoseA.Seq.nStep") == 2, 60, 0.1); r.run(3); r.cmd("DoseA", HOLD); r.run(15); r.cmd("DoseA", RESTART)
    if n == 7:
        r.until(lambda: r.g("U.DoseA.Seq.nStep") == 4, 200, 0.1); r.w("Pl.Mass", r.g("Pl.Mass") + 4.0)
    return r.until(lambda: r.g("U.DoseA.Seq.nStep") == n, 200, 0.1) is not None


def trf_step(r, n):
    r.w("Cold", True); r.p.wait(r.b + ".Cold", False, 10); r.run(3)
    r.w("Pl.Mass", 90.0); r.run(15); r.start("Trf", 1)
    return r.until(lambda: r.g("U.Trf.Seq.nStep") == n, 200, 0.1) is not None


def each(r, ph, steps, make, bits, end):
    for n in steps:
        for c in (HOLD, STOP, ABORT):
            if not make(r, n):
                r.check(f"step {n}", "reached", "not reached", False); continue
            t0 = r.t; r.cmd(ph, c); r.run(25)
            want = {HOLD: HELD, STOP: STOPPED, ABORT: ABORTED}[c]
            on = r.off_after(bits, t0)
            r.check(f"step {n}, command {c}: state {want}, all shut", "within 12 s", [r.state(ph), on, sorted(r.rec()[-1][1] & bits)], r.state(ph) == want and on <= 12 and not r.rec()[-1][1] & bits)
            if c == HOLD:
                r.cmd(ph, RESTART)
                r.until(lambda: r.state(ph) not in (RUNNING, RESTARTING) or r.g(f"U.{ph}.Ph.Decision") > 0, 400)
                if r.g(f"U.{ph}.Ph.Decision") > 0:
                    r.cmd(ph, ACCEPT); r.run(1)
            end(r, n, c)


def test_L2_C6(p):
    r = Rig(p, 2, "C6", "a dose of 60 kg: HOLD and RESTART, STOP, ABORT from each of its steps")

    def end(r, n, c):
        r.near(f"step {n}, command {c}: booked, against the vessel", r.g("U.DoseA.KgEnd"), true(r), 0.6 if n != 1 or c == HOLD else 0.3)
        if c == HOLD:
            r.check(f"step {n}: RESTART to its end", "COMPLETE", r.state("DoseA"), r.state("DoseA") == COMPLETE and (n == 7 or abs(true(r) - 60) <= 1.3))
    each(r, "DoseA", (1, 2, 3, 4, 5, 6, 7, 9), dose_step, {"CA", "FA"}, end)
    r.done()


def test_L3_C7(p):
    r = Rig(p, 3, "C7", "a transfer of 90 kg: HOLD and RESTART, STOP, ABORT from each of its steps")

    def end(r, n, c):
        if c == HOLD:
            r.check(f"step {n}: RESTART to its end", "COMPLETE, less than 5 kg left", [r.state("Trf"), true(r)], r.state("Trf") == COMPLETE and true(r) < 5)
        r.near(f"step {n}, command {c}: vessel and tank together", true(r) + r.g("Pl.Tank1"), 90, 0.5)
    each(r, "Trf", (2, 3, 4, 5, 6), trf_step, {"Pump", "Out", "R1", "R2"}, end)
    r.done()


def test_L4_C8(p):
    r = Rig(p, 4, "C8", "a cleaning with acid: HOLD and RESTART in each of its steps on the way to the end")
    r.w("U.Clean", False); r.start("Cip", 1); seen = []
    while r.state("Cip") in (RUNNING, RESTARTING) and r.t < 12000:
        n = r.g("U.Cip.Seq.nStep")
        if 2 <= n <= 7 and n not in seen:
            seen.append(n); r.run(20 if n < 7 else 1); a, cnt, t0 = r.g("U.Cip.nAt"), r.g("U.Cip.rCnt"), r.t
            r.cmd("Cip", HOLD); r.run(30)
            r.same(f"step {n}: HELD, supply shut", [r.state("Cip"), sorted(r.rec()[-1][1] & {"Sup", "SupPump"})], [HELD, []])
            r.cmd("Cip", RESTART); r.run(3)
            r.check(f"step {n}: RESTART goes on in it", f"step {a}, its time kept", [r.g("U.Cip.nAt"), cnt, r.g("U.Cip.rCnt")], r.g("U.Cip.nAt") == a and r.g("U.Cip.rCnt") >= cnt - 0.2)
        r.run(2)
    r.same("every step seen; COMPLETE and clean", [seen, r.state("Cip"), r.g("U.Clean")], [[2, 3, 4, 5, 6, 7], COMPLETE, True])
    r.done()


def broken(p, lane, name, *steps):
    r = Rig(p, lane, name, f"a cleaning with acid: STOP and ABORT in step {' and '.join(map(str, steps))}: ended, all shut, not clean")
    for n in steps:
        for c, want in ((STOP, STOPPED), (ABORT, ABORTED)):
            r.w("Cold", True); p.wait(r.b + ".Cold", False, 10); r.run(3); r.w("U.Clean", False); r.start("Cip", 1)
            r.until(lambda: r.g("U.Cip.Seq.nStep") == n, 12000, 2); r.cmd("Cip", c); r.run(25)
            r.same(f"step {n}, command {c}", [r.state("Cip"), sorted(r.rec()[-1][1] & {"Sup", "SupPump", "Ret", "RetPump", "Out"}), r.g("U.Clean"), r.g("U.Soiled")], [want, [], False, n > 2])   # step 2 opens the way, liquid comes from 3 on
    r.done()


def test_L1_C9(p):
    broken(p, 1, "C9", 2, 7)


def test_L2_C10(p):
    broken(p, 2, "C10", 3, 6)


def test_L3_C11(p):
    broken(p, 3, "C11", 4, 5)
