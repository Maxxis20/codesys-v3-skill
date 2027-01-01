"""opcua.py <host> --bench test tune_tests.py [_1_ ...] : the tests of the tuner. All times are model time, in passes of 0.1 s.
A lane (_1_ to _8_) has its own copy of a loop (Rigs.X[1..6]) or of the district heating (Rigs.D[1..2], lanes 7 and 8), each with its own clock, so
tests.sh runs all lanes at the same time. A copy runs until RunTo and stands still: what a test reads or writes there does not move.
The PLC records every pass, so no edge can be missed."""
import json
import math
import re
import sys
import time
from pathlib import Path

Fail = getattr(sys.modules["__main__"], "Failed", AssertionError)   # opcua.py calls that a failed test
A, B, C = 1, 2, 3
NAN, INF = float("nan"), float("inf")
BENCH = "CODESYS 3.5.22.10, Control Win V3 x64, plant model, passes of 0.1 s"


def rnd(v):
    if isinstance(v, float):
        return float(f"{v:.5g}") if math.isfinite(v) else str(v)
    if isinstance(v, (list, tuple)):
        return [rnd(x) for x in v]
    return v


class Bench:
    def __init__(self, p, lane, name, what, loop=None):
        self.p, self.name, self.what, self.loop = p, name, what, loop
        self.checks, self.notes, self.data = [], {}, {}
        self.base = f"Rigs.X[{lane}]." if loop else f"Rigs.D[{lane - 6}]."
        self.pid = f"Rigs.Pid[{lane}]."
        self.tr = f"Rigs.Tr[{lane}]." if loop else f"Rigs.TrD1[{lane - 6}]."
        self.lane, self.H, self.Q, self.K, self.P = lane, "H.", "A.Tune.Core.", "Keep.", "Par.Tune."
        self.cold()
        if not loop:
            self.use(1)

    def cold(self):
        if self.loop:
            self.put("nLoop", self.loop)
        self.put("Cold", True)
        self.p.wait(self.base + "Cold", False, 10)

    def use(self, k):
        """district heating: loop 1 hot water, 2 heating"""
        self.k, self.H, self.Q, self.K, self.P, self.tr = k, f"H[{k}].", f"Dh.T{k}.Core.", f"Keep[{k}].", f"Par[{k}].", f"Rigs.TrD{k}[{self.lane - 6}]."

    def get(self, n):
        return self.p.get(self.base + n)

    def put(self, n, v):
        self.p.write(self.base + n, v)

    def h(self, n):
        return self.get(self.H + n)

    def q(self, n):
        return self.get(self.Q + n)

    def c(self, n):
        return self.p.get(self.pid + n)

    def setc(self, n, v):
        self.p.write(self.pid + n, v)

    def tuning(self):
        return [self.c(k) for k in ("Kp", "Ti", "Td")]

    def run(self, secs):
        to = self.get("MT") + secs
        self.put("RunTo", to)
        last, t0 = -1.0, time.monotonic()
        while (t := self.get("MT")) < to - 0.05:
            if t > last:
                last, t0 = t, time.monotonic()
            elif time.monotonic() - t0 > 10:
                raise Fail(f"the copy stands still at {t:.1f} s")
            time.sleep(0.02)

    def halt(self, cycle, most):
        """runs until the PLC finds this cycle of the relay, or the end of the test"""
        if not self.loop:
            self.put("nHalt", self.k)
        self.put("Halt", cycle)
        self.put("RunTo", self.get("MT") + most)
        t0 = time.monotonic()
        while self.get("Halt"):
            if time.monotonic() - t0 > 60:
                raise Fail(f"no end after {most} s: step {self.h('nStep')}")
            time.sleep(0.02)

    def until(self, cond, most, step=5.0):
        t = 0.0
        while not cond():
            if t >= most:
                return None
            self.run(step)
            t += step
        return t

    def press(self, what):
        self.put(f"{self.H}Op{what}", True)

    def test(self, most=2000):
        """start, wait for the end; the last step"""
        self.press("Start")
        self.run(0.5)
        if self.h("Live"):
            self.halt(99, most)
        return self.h("nStep")

    def relay(self, cycles=1):
        self.press("Start")
        self.run(0.5)
        if self.h("Live"):
            self.halt(cycles, 600)
        if self.h("nStep") != 3:
            raise Fail(f"no swing: step {self.h('nStep')}, {self.h('Info')}")

    # ---- the record of the PLC
    def clear(self):
        self.p.write(self.tr + "N", 0)

    def trace(self):
        """[(pv, sp, out, step, driven)] for every 0.1 s since clear()"""
        n = self.p.get(self.tr + "N")
        pv, sp, out, st = (self.p.get(f"{self.tr}a{x}")[:n] for x in ("Pv", "Sp", "Out", "Step"))
        return [(a, b, c, s % 100, s >= 100) for a, b, c, s in zip(pv, sp, out, st)]

    def step(self, move, size, secs, keep=None, wide=0.5):
        """a set value step: overshoot in % of the step, s until inside +-wide for good, peak to peak in the last third"""
        self.clear()
        self.run(2)
        move()
        self.run(secs)
        t = self.trace()[20:]
        sp = t[-1][1]
        over = max(0.0, max(x[0] for x in t) - sp) / size * 100
        out = [i for i, x in enumerate(t) if abs(x[0] - sp) > wide]
        tail = [x[0] for x in t[-len(t) // 3:]]
        if keep:
            self.data[keep] = [[round(i / 10, 1), round(t[i][0], 3), round(t[i][1], 3), round(t[i][2], 3)] for i in range(0, len(t), 10)]
        return over, (out[-1] + 1) / 10 if out else 0.0, max(tail) - min(tail)

    def spstep(self, size, secs, keep=None):
        old = self.c("OpSp")
        return self.step(lambda: self.setc("OpSp", old + size), size, secs, keep)

    # ---- verdict
    def check(self, what, got, lo, hi=None):
        """got == lo, or lo <= got <= hi"""
        ok = got == lo if hi is None else not (isinstance(got, float) and math.isnan(got)) and lo <= got <= hi
        self.checks.append({"check": what, "expected": rnd(lo) if hi is None else f"{rnd(lo)} to {rnd(hi)}", "got": rnd(got), "ok": bool(ok)})

    def done(self):
        bad = [c for c in self.checks if not c["ok"]]
        r = {"test": self.name, "what": self.what, "bench": BENCH, "pass": not bad, "checks": self.checks}
        if self.notes:
            r["notes"] = {k: rnd(v) for k, v in self.notes.items()}
        if self.data:
            r["data"] = self.data
        print("@" + self.name + " " + json.dumps(r))
        if bad:
            raise Fail("; ".join(f"{c['check']}: {c['got']}, expected {c['expected']}" for c in bad))


def result(b, ku, tu):
    b.check("Ku", b.h("Ku"), *ku)
    b.check("Tu, s", b.h("Tu"), *tu)
    b.notes.update(a=b.h("Amp"), h=b.h("Hz"), d=b.h("Dz"), Kp=b.h("PKp"), Ti=b.h("PTi"))


def ended(b, reason, out=None):
    """the test ended for this reason; the output of the pass of the end; tuning untouched"""
    b.check("step", b.h("nStep"), 9)
    b.check("reason", b.q("Reason"), reason)
    b.check("group lock free", b.get("Grp"), 0)
    b.check("Kp, Ti, Td", b.tuning(), [2.0, 120.0, 0.0])
    t = b.trace()
    e = max(k for k, x in enumerate(t) if x[4])              # the last pass that the tuner drove
    if out is not None:
        b.check("last output that the tuner gave, %", t[e][2], out - 0.01, out + 0.01)
    return t, e


def full(b):
    """the relay test of model A, as T1 wants it"""
    b.run(60)
    b.clear()
    b.check("last step", b.test(), 4)
    t = b.trace()
    steps = [t[0][3]] + [y[3] for x, y in zip(t, t[1:]) if x[3] != y[3]]
    b.check("steps in order", steps, [0, 1, 2, 3, 4])
    result(b, (5.5, 11), (36, 56))
    b.check("lowest PV, %", min(x[0] for x in t), 45, 55)
    b.check("highest PV, %", max(x[0] for x in t), 45, 55)
    b.check("duration, s", b.q("RunT"), 0, 600)
    b.done()


# ------------------------------------------------------------------------------------------------------------- lane 1: the measurement
def test_1_T1(p):
    full(Bench(p, 1, "T1", "model A: relay test", A))


def test_1_T2(p):
    b = Bench(p, 1, "T2", "model B: relay test", B)
    b.run(60)
    b.check("last step", b.test(), 4)
    result(b, (1.9, 3.8), (17, 27))
    b.done()


def test_1_T3(p):
    b = Bench(p, 1, "T3", "no jump at the start and at the end, tuning untouched", A)
    b.run(60)
    old = b.tuning()
    b.clear()
    b.check("last step", b.test(), 4)
    b.run(30)
    t, out0 = b.trace(), b.q("Settle.Out0")
    i = next(k for k, x in enumerate(t) if x[4])
    e = max(k for k, x in enumerate(t) if x[4])
    first = t[i][2] - t[i - 1][2]                            # the relay begins up or down
    b.notes["first move of the output, %"] = first
    b.check("size of the first move of the output, %", abs(first), 9.9, 10.1)
    b.check("last driven output minus the output before the test, %", t[e][2] - out0, -0.001, 0.001)
    b.check("first output of the PID minus the same, %", t[e + 1][2] - out0, -1, 1)
    moved(b, "largest move from pass to pass in the 30 s after it, %", [y[2] - x[2] for x, y in zip(t[e + 1:], t[e + 2:])], 1)
    b.check("Kp, Ti, Td", b.tuning(), old)
    b.check("PID in Auto", b.c("OpMode"), 2)
    b.done()


def test_1_T11(p):
    b = Bench(p, 1, "T11", "noise of +-0.3 % on the PV", A)
    b.put("A.Plant.Noise", 0.3)
    b.run(120)
    b.check("last step", b.test(), 4)
    n = b.q("Settle.Noise")
    b.check("noise measured, %", n, 0.2, 0.4)
    b.check("hysteresis / noise", b.h("Hz") / n, 2.99, 3.01)
    b.check("shortest half cycle, s (dead time 10 s)", b.q("Relay.HalfMin"), 10, 100)
    result(b, (5.5 * 0.75, 11 * 1.25), (36 * 0.75, 56 * 1.25))
    b.done()


# ------------------------------------------------------------------------------------------------------- lane 2: what the proposals do
def tuned(p, name, rule, what):
    b = Bench(p, 2, name, what, A)
    b.run(60)
    b.put("H.Rule", rule)
    b.check("last step", b.test(), 4)
    want = [b.h("PKp"), b.h("PTi"), b.h("PTd")]
    b.press("Apply")
    b.run(0.5)
    b.check("Kp, Ti, Td in the PID", rnd(b.tuning()), rnd(want))
    b.run(600)
    return b, b.h("Tu")


def after(b, tu, over, tus):
    o, ins, tail = b.spstep(10, 700, "after")
    b.check("overshoot, % of the step", o, 0, over)
    b.check("s until inside +-0.5 %", ins, 0, tus * tu)
    b.check("peak to peak in the last third, %", tail, 0, 0.5)
    b.done()


def test_2_T4(p):
    after(*tuned(p, "T4", 1, "calm PI on model A, set value step of 10 %"), 5, 6)


def test_2_T5(p):
    after(*tuned(p, "T5", 2, "fast PI on model A, set value step of 10 %"), 25, 3)


def test_2_X9(p):
    b, tu = tuned(p, "X9", 3, "PID rule on model A, set value step of 10 %")
    b.check("Td = Tu / 6.3, s", b.c("Td"), tu / 6.3 - 0.01, tu / 6.3 + 0.01)
    after(b, tu, 25, 6)


# -------------------------------------------------------------------------------------------------------- lane 3: before and after, limits
def test_3_T6(p):
    b = Bench(p, 3, "T6", "model B, set value step of 10 % with Kp 2.0 / Ti 120 s, and after tuning with calm PI", B)
    b.run(60)
    over, ins, _ = b.spstep(10, 400, "before")
    b.check("overshoot before, % of the step", over, 15, 35)
    b.notes["inside before, s"] = ins
    b.setc("OpSp", 50.0)
    b.run(600)
    b.check("last step", b.test(), 4)
    b.press("Apply")
    b.run(600)
    b.notes.update(Kp=b.c("Kp"), Ti=b.c("Ti"))
    over, ins, tail = b.spstep(10, 400, "after")
    b.check("overshoot after, % of the step", over, 0, 5)
    b.check("peak to peak in the last third, %", tail, 0, 0.5)
    b.notes["inside after, s"] = ins
    b.done()


def test_3_T12a(p):
    b = Bench(p, 3, "T12a", "output at 95 %: d is cut to 5 %; at 99 %: refused", A)
    b.run(1)
    b.setc("OpSp", 95.0)
    b.run(1500)
    b.check("last step", b.test(), 4)
    b.check("d, %", b.h("Dz"), 4.8, 5.2)
    b.press("Abort")                                         # closes the result
    b.setc("OpSp", 99.0)
    b.run(1500)
    b.press("Start")
    b.run(2)
    b.check("step", b.h("nStep"), 0)
    b.check("refused with reason", b.q("Refused"), 14)
    b.check("group lock free", b.get("Grp"), 0)
    b.done()


def test_3_T12b(p):
    full(Bench(p, 3, "T12b", "model A as cooling: direct acting controller, plant gain -1", C))


# --------------------------------------------------------------------------------------------------- lane 4: the guards
def test_4_T7(p):
    b = Bench(p, 4, "T7", "plant gain x5: a result; x8: PV guard", A)
    b.run(60)
    b.press("Start")
    b.run(5)
    b.put("A.Plant.GF", 5.0)                                 # while the loop rests: the gain counts from the present output on
    b.halt(99, 1000)
    b.check("x5: last step", b.h("nStep"), 4)
    b.notes.update({"x5: Ku": b.h("Ku"), "x5: a": b.h("Amp")})
    b.cold()
    b.run(60)
    b.clear()
    b.relay()
    b.put("A.Plant.GF", 8.0)
    b.halt(99, 1000)
    out0 = b.q("Settle.Out0")
    b.run(1)
    t, e = ended(b, 3, out0)
    x = next(k for k, v in enumerate(t) if abs(v[0] - v[1]) > 10)
    b.check("s from the crossing to the hand-back", (e - x) / 10, 0, 1)
    b.done()


def test_4_T8(p):
    b = Bench(p, 4, "T8", "stuck valve (gain 0): time-out, TMax set to 240 s for the test", A)
    b.put("Par.Tune.TMax", 240.0)
    b.run(60)
    b.clear()
    b.put("A.Plant.GF", 0.0)
    b.test()
    out0 = b.q("Settle.Out0")
    b.run(1)
    ended(b, 4, out0)
    b.check("s to the time-out", b.q("RunT"), 239, 241)
    b.done()


def test_4_T9(p):
    b = Bench(p, 4, "T9", "Abort; then Man with a manual output of 40 % in the test", A)
    b.run(60)
    b.clear()
    b.relay()
    b.press("Abort")
    b.run(1)
    ended(b, 1, b.q("Settle.Out0"))
    b.cold()
    b.run(60)
    b.clear()
    b.relay()
    b.setc("OpMode", 1)
    b.setc("OpOut", 40.0)
    b.run(5)
    ended(b, 5)
    b.check("output, %", b.c("Out"), 40.0)
    b.check("mode", b.c("OpMode"), 1)
    b.done()


def test_4_T10(p):
    b = Bench(p, 4, "T10", "PV bad in the test: the PID's own action, output to its safe value 0", A)
    b.run(60)
    b.clear()
    b.relay()
    b.put("A.BadOn", True)
    b.run(1)
    ended(b, 2)
    b.check("output, %", b.c("Out"), 0.0)
    b.check("PID says forced", b.c("Forced"), True)
    b.done()


# ----------------------------------------------------------------------------------------------- G1 to G12: faults known from another build
def test_2_G1(p):
    b = Bench(p, 2, "G1", "output limit narrowed in the relay test: no result from a relay that was cut", B)
    b.run(60)
    b.clear()
    b.relay()
    b.setc("OutHi", 27.0)
    b.run(0.1)
    b.check("output in the same pass, %", b.c("Out"), 0, 27.0)
    b.halt(99, 1000)
    ended(b, 9)
    b.check("no result", b.h("Valid"), False)
    b.done()


def test_2_G2(p):
    b = Bench(p, 2, "G2", "PV bad in the test, the PID set to hold its output: it holds the one from before the test", A)
    b.run(60)
    b.setc("BadAct", 0)
    b.relay()
    b.put("A.BadOn", True)
    b.run(5)
    b.check("reason", b.q("Reason"), 2)
    b.check("output held, %", b.c("Out"), 49.9, 50.1)
    b.check("PID says forced", b.c("Forced"), True)
    b.done()


def test_3_G3(p):
    b = Bench(p, 3, "G3", "start refused while a result waits for Apply: the result stays", A)
    b.run(60)
    b.check("last step", b.test(), 4)
    b.setc("OpMode", 1)
    b.press("Start")
    b.run(1)
    b.check("refused: not in Auto", b.q("Refused"), 11)
    b.check("the result is still there: step", b.h("nStep"), 4)
    b.setc("OpMode", 2)
    b.put("Grp", 9)
    b.press("Start")
    b.run(1)
    b.check("refused: group", b.q("Refused"), 16)
    b.put("Grp", 0)
    b.press("Apply")
    b.press("Start")
    b.run(0.1)
    b.check("Apply and Start in one pass: Apply counts, Kp", b.c("Kp"), 2.05, 2.13)
    b.run(1)
    b.check("and closes: step", b.h("nStep"), 0)
    b.done()


def test_3_G4(p):
    b = Bench(p, 3, "G4", "a second start while a test runs: its message goes at the end of the test", A)
    b.run(60)
    b.relay()
    b.press("Start")
    b.run(1)
    b.check("refused", b.q("Refused"), 17)
    b.check("shown", b.h("Info"), "not started: a test is running")
    b.halt(99, 1000)
    b.check("last step", b.h("nStep"), 4)
    b.check("no old message at the result", [b.h("Fault"), b.h("Info")], [False, ""])
    b.done()


def test_3_G5(p):
    b = Bench(p, 3, "G5", "Abort, Man and a manual output in the same pass; PV bad and Man in the same pass", A)
    b.run(60)
    b.relay()
    b.press("Abort")
    b.setc("OpMode", 1)
    b.setc("OpOut", 40.0)
    b.run(5)
    b.check("the manual output stands, %", b.c("Out"), 40.0)
    b.cold()
    b.run(60)
    b.relay()
    b.press("Abort")                                         # the same through the pop-up
    b.put("H.OpMode", 1)
    b.put("H.OpOut", 41.0)
    b.run(5)
    b.check("typed in the pop-up: it stands, %", b.c("Out"), 41.0)
    b.cold()
    b.run(60)
    b.relay()
    b.put("A.BadOn", True)
    b.setc("OpMode", 1)
    b.run(5)
    b.check("PV bad and Man: the output from before the test, %", b.c("Out"), 49.9, 50.1)
    b.done()


def test_4_G6(p):
    b = Bench(p, 4, "G6", "Abort in each of the passes round a refused start does not stop the next test", A)
    b.run(60)
    for wait in range(5):
        b.put("Grp", 9)
        b.press("Start")
        if wait:
            b.run(wait / 10)
        b.press("Abort")
        b.run(0.1)
        b.put("Grp", 0)
        b.run(1)
        b.press("Start")
        b.run(5)
        b.check(f"Abort {wait} passes after it: step of the next test", b.h("nStep"), 2)
        b.press("Abort")
        b.run(1)
        b.press("Abort")
        b.run(1)
    b.done()


def test_8_G7(p):
    b = Bench(p, 8, "G7", "heating switched off in its test: the valve closes at once")
    b.run(900)
    b.use(2)
    b.relay()
    b.clear()
    b.put("Dh.HEAT_ENABLE", False)
    b.run(2)
    b.check("reason", b.q("Reason"), 5)
    b.check("highest valve position after it, %", max(x[2] for x in b.trace()), 0.0)
    b.done()


def test_4_G9(p):
    b = Bench(p, 4, "G9", "noise of +-2.4 %, the band made wider: refused before the valve moves", A)
    b.put("Par.Tune.Band", 6.0)
    b.put("A.Plant.Noise", 2.4)
    b.run(60)
    b.clear()
    b.check("last step", b.test(), 9)
    b.check("reason", b.q("Reason"), 19)
    b.check("never driven", any(x[4] for x in b.trace()), False)
    b.done()


def wobble(b):
    """the plant gain changes with every cycle; the most cycles shown as alike"""
    g, n, most = 2.5, b.h("Cycle"), 0
    while b.h("nStep") == 3:
        b.halt(n + 1, 300)
        n, most = b.h("Cycle"), max(most, b.h("Good"))
        b.put("A.Plant.GF", g)
        g = 3.5 - g
    return most


def test_6_G10(p):
    b = Bench(p, 6, "G10", "cycles that differ are not counted as alike, and end the test after ten", A)
    b.run(60)
    b.relay()
    b.check("most cycles shown as alike", wobble(b), 0, 2)
    b.check("reason", b.q("Reason"), 7)
    b.check("cycles", b.h("Cycle"), 10)
    b.done()


def test_6_G11(p):
    b = Bench(p, 6, "G11", "typed values outside their limits are refused, the old ones stay", A)
    b.run(60)
    for k, v in (("Ti", -5.0), ("Ti", 0.0), ("Ti", 4000.0), ("Kp", 0.0), ("Kp", -1.0), ("Kp", 99.0), ("Td", -1.0)):
        b.put("H." + k, v)
        b.run(0.2)
        b.check(f"{k} typed {v}", b.tuning(), [2.0, 120.0, 0.0])
        b.check("shown as refused, the field is back", [b.h("Refused"), b.h(k)], [True, {"Kp": 2.0, "Ti": 120.0, "Td": 0.0}[k]])
    b.put("H.Kp", 3.0)
    b.run(0.2)
    b.check("Kp typed 3: only Kp changes", b.tuning(), [3.0, 120.0, 0.0])
    b.check("no longer refused: Kp", b.h("Kp"), 3.0)
    b.put("H.Rule", 7)
    b.run(0.2)
    b.check("a rule that does not exist: the old one", b.h("Rule"), 1)
    b.done()


def test_8_G11b(p):
    b = Bench(p, 8, "G11b", "a PI without a D part: no PID rule, no Ti of 0, no Td; NaN and infinity to its band and Ti")
    b.run(300)
    b.put("H[1].Rule", 3)
    for k, v in (("Ti", 0.0), ("Ti", -5.0), ("Td", 4.0), ("Kp", NAN), ("Ti", INF)):
        b.put("H[1]." + k, v)
        b.run(0.2)
        b.check(f"{k} typed {v}: band and Ti", [b.get("Dh.DHW_PID_P"), b.get("Dh.DHW_PID_I")], [60.0, 15.0])
    b.check("rule 3 is not taken", b.h("Rule"), 1)
    for v in (NAN, INF, -INF, 0.0, -5.0, 1e-38):
        b.put("Dh.DHW_PID_P", v)
        b.put("Dh.DHW_PID_I", v)
        b.run(1)
        b.check(f"{v} written past the pop-up: the last good ones", [b.get("Dh.DHW_PID_P"), b.get("Dh.DHW_PID_I")], [60.0, 15.0])
    b.done()


def test_6_G12(p):
    b = Bench(p, 6, "G12", "NaN as PV in the test, NaN and infinity typed and written straight to the pins of the controller, at rest and in the test", A)
    b.run(60)
    for k in ("Kp", "Ti", "Td", "OpOut"):
        for v in (NAN, INF, -INF):
            b.put("H." + k, v)
            b.run(0.2)
    b.check("typed: tuning", b.tuning(), [2.0, 120.0, 0.0])
    good = {"Kp": 2.0, "Ti": 120.0, "Td": 0.0, "PvLo": 0.0, "PvHi": 100.0, "OutLo": 0.0, "OutHi": 100.0, "OpSp": 50.0}
    for when in ("at rest", "in the relay"):
        for k in good:
            for v in (NAN, INF, -INF):
                b.setc(k, v)
                b.run(0.2)
        b.check(f"{when}: the last good ones", [b.c(k) for k in good], list(good.values()))
        b.check(f"{when}: step", b.h("nStep"), 0 if when == "at rest" else 3)
        if when == "at rest":
            b.check("output, %", b.c("Out"), 49.9, 50.1)
            b.relay()
    b.halt(99, 1000)
    b.check("Ku as ever", b.h("Ku"), 6.6, 6.8)
    b.press("Abort")
    b.run(300)
    b.relay()
    for n in reals("ST_TuneHmi"):                              # what the page only shows is written anew in every pass
        b.put("H." + n, NAN)
    b.run(1)
    b.check("NaN into every value of the pop-up: step", b.h("nStep"), 3)
    b.check("middle of the trend, %", b.h("Ctr"), 49.9, 50.1)
    b.check("all of them are numbers again", [n for n in reals("ST_TuneHmi") if not math.isfinite(b.h(n))], [])
    b.put("A.NanOn", True)
    b.run(1)
    b.check("NaN as PV: reason", b.q("Reason"), 2)
    b.run(5)
    b.check("the PID's safe value, %", b.c("Out"), 0.0)
    b.done()


# --------------------------------------------------------------- A4c of the device library: no number into every new parameter, in turn
def reals(name):
    """the REAL members of a structure or the REAL inputs of a block, read from the sources"""
    text = "\n".join(f.read_text() for f in sorted((Path(__file__).parent / "src").glob("*.st")))
    m = re.search(rf"^TYPE {name} :$(.*?)^END_TYPE$", text, re.S | re.M)
    body = m.group(1) if m else "".join(re.findall(r"^VAR_INPUT\b.*?$(.*?)^END_VAR$", re.search(rf"^FUNCTION_BLOCK {name}$(.*?)^END_FUNCTION_BLOCK$", text, re.S | re.M).group(1), re.S | re.M))
    return re.findall(r"^    (\w+) : REAL\b", body, re.M)


def nonumbers(b, names, where, get, put):
    """each goes back to its last good number in the next pass; one good value of its own first, so a default would be seen"""
    bad = []
    for n in names:
        was = get(n)
        good = was * 0.9 if was else 0.01
        put(n, good)
        b.run(0.1)
        good = get(n)
        for v in (NAN, INF, -INF, 3e38):
            put(n, v)
            b.run(0.1)
            if get(n) != good:
                bad.append(f"{n} {v}: {get(n)}")
        put(n, was)
        b.run(0.1)
    b.check(f"{where}: {len(names)} values, four each: {', '.join(names)}", bad, [])


def test_5_A4c(p):
    b = Bench(p, 5, "A4c", "NaN, both infinities and 3E38 into every parameter of the tuner, at rest and in the test", A)
    b.run(60)
    for when in ("at rest", "in the relay"):
        nonumbers(b, reals("ST_TunePar"), f"{when}, tuner", lambda n: b.get("Par.Tune." + n), lambda n, v: b.put("Par.Tune." + n, v))
        if when == "at rest":
            b.check("output, %", b.c("Out"), 49.9, 50.1)
            b.relay()
    b.check("the test goes on: step", b.h("nStep"), 3)
    b.halt(99, 1000)
    b.check("Ku as ever", b.h("Ku"), 6.6, 6.8)
    b.cold()
    for n in reals("ST_TunePar"):                            # from the very first call on: the defaults
        b.put("Par.Tune." + n, NAN)
    b.run(60)
    b.check("no number from the first call on: last step", b.test(), 4)
    b.check("Ku with the defaults", b.h("Ku"), 6.6, 6.8)
    b.done()


def test_5_A4cb(p):
    b = Bench(p, 5, "A4cb", "the same into the data of the loop and the plant model", A)
    b.run(60)
    nonumbers(b, reals("ST_LoopPar"), "data of the loop", lambda n: b.get("Par." + n), lambda n, v: b.put("Par." + n, v))
    b.run(600)
    kept = [n for n in reals("FB_Fopdt") if n in ("GF", "Noise", "Load")]       # the others are given by the loop in every call
    nonumbers(b, kept, "plant model", lambda n: b.get("A.Plant." + n), lambda n, v: b.put("A.Plant." + n, v))
    b.run(600)
    b.check("the loop controls, PV, %", b.p.get(b.pid + "Pv"), 49.5, 50.5)
    b.done()


def test_8_A4cd(p):
    b = Bench(p, 8, "A4cd", "no number into every input of the district heating and every parameter of its tuner")
    b.run(900)
    was = [b.get("Dh." + n) for n in ("TE1", "TE2A", "TE2B_F", "HEAT_SP")]
    nonumbers(b, [n for n in reals("FB_DhTuned") if n != "TS" and "_PID_" not in n], "inputs of the substation", lambda n: b.get("Dh." + n), lambda n, v: b.put("Dh." + n, v))
    b.run(900)
    for n, v in zip(("TE1", "TE2A", "TE2B_F", "HEAT_SP"), was):
        b.check(f"{n} as before, degC", b.get("Dh." + n), v - 1, v + 1)
    nonumbers(b, reals("ST_TunePar"), "tuner of TC1", lambda n: b.get("Par[1]." + n), lambda n, v: b.put("Par[1]." + n, v))
    b.check("hot water after it, degC", b.get("Dh.TE1"), 57.0, 59.0)
    inner = ("fbOutFilt.rY", "fbPI1.rI", "fbPI2.rI", "fbPlant.fbTe1.rY", "fbPlant.fbTe2.rY")     # a client can write the memory of the blocks too
    for n in inner:
        b.put("Dh." + n, NAN)
    b.run(900)
    b.check("NaN written into the memory of filter, PI and plant model: numbers again", [n for n in inner if not math.isfinite(b.get("Dh." + n))], [])
    for n, v in zip(("TE1", "TE2A", "TE2B_F", "HEAT_SP"), was):
        b.check(f"{n} as before after that, degC", b.get("Dh." + n), v - 1, v + 1)
    b.done()


# ------------------------------------------------------------------------------------------------- more aborts and refusals
def test_5_X2(p):
    b = Bench(p, 5, "X2", "Man pressed in the test, no manual output given: not the last level of the relay", A)
    b.run(60)
    b.clear()
    b.relay()
    b.put("H.OpMode", 1)
    b.run(5)
    ended(b, 5, b.q("Settle.Out0"))
    b.check("output, %", b.c("Out"), 49.9, 50.1)
    b.done()


def test_5_X3(p):
    b = Bench(p, 5, "X3", "interlock in the test; the output driven by something else", A)
    b.run(60)
    b.clear()
    b.relay()
    b.put("A.Ilk", True)
    b.run(0.1)
    b.check("output in the same pass, %", b.c("Out"), 0.0)
    b.run(1)
    ended(b, 6)
    b.press("Start")
    b.run(1)
    b.check("a start is refused with reason", b.q("Refused"), 15)
    b.check("output, %", b.c("Out"), 0.0)
    b.done()


def test_5_X4(p):
    b = Bench(p, 5, "X4", "set value, span, direction, group lock changed in the test", A)
    for what, reason, do in (("set value + 3 %", 18, lambda: b.setc("OpSp", 53.0)), ("span 0 to 101", 20, lambda: b.setc("PvHi", 101.0)),
                             ("direction", 20, lambda: b.setc("Dir", True)), ("lock taken", 16, lambda: b.put("Grp", 9))):
        b.cold()
        b.run(60)
        b.clear()
        b.relay()
        do()
        b.run(1)
        b.check(f"{what}: reason", b.q("Reason"), reason)
        b.check(f"{what}: the lock of the other stays", b.get("Grp"), 9 if reason == 16 else 0)
        t = b.trace()
        e = max(k for k, x in enumerate(t) if x[4])
        b.check(f"{what}: output handed back, %", t[e][2], 49.9, 50.1)
    b.done()


def test_5_X6(p):
    b = Bench(p, 5, "X6", "a loop that never becomes steady; no room for the relay after settling", A)
    b.put("Par.Tune.TMax", 200.0)
    b.put("A.Plant.Noise", 4.0)
    b.run(60)
    b.clear()
    b.check("last step", b.test(), 9)
    b.check("never steady: reason", b.q("Reason"), 8)
    b.check("never driven", any(x[4] for x in b.trace()), False)
    b.cold()
    b.run(60)
    b.press("Start")
    b.run(10)
    b.setc("OutHi", 51.0)
    b.halt(99, 300)
    b.check("no room: reason", b.q("Reason"), 9)
    b.done()


def test_6_X7(p):
    b = Bench(p, 6, "X7", "d 2.5 %: swing below twice the hysteresis", A)
    b.put("Par.Tune.D0", 2.5)
    b.run(60)
    b.check("last step", b.test(), 9)
    b.check("reason", b.q("Reason"), 10)
    b.check("swing / hysteresis", b.q("Relay.Amp") / b.q("Settle.Hz"), 1.0, 2.0)
    b.check("no result", b.h("Valid"), False)
    b.done()


def moved(b, what, d, lim):
    """the largest move up and the largest move down from pass to pass, each with its limit"""
    b.check(f"{what}: up", max(0.0, *d), 0, lim)
    b.check(f"{what}: down", min(0.0, *d), -lim, 0)


def moves(b):
    t = b.trace()
    return [y[2] - x[2] for x, y in zip(t, t[1:])]


def test_6_X1(p):
    b = Bench(p, 6, "X1", "Apply only from a new result and only once, without a jump; Undo; who applied", B)
    b.run(60)
    b.press("Apply")
    b.run(1)
    b.check("Apply without a result", b.tuning(), [2.0, 120.0, 0.0])
    b.check("last step", b.test(), 4)
    b.run(4)
    b.clear()
    b.run(0.2)
    b.put("H.Who", "somebody")
    b.press("Apply")
    b.run(1)
    new = b.tuning()
    b.notes["error at Apply, %"] = (lambda t: t[1][1] - t[1][0])(b.trace())
    b.check("Kp was changed", abs(new[0] - 2.0) > 0.5, True)
    moved(b, "largest move of the output in a pass, %", moves(b), 0.5)
    b.check("closed after Apply: step", b.h("nStep"), 0)
    b.check("who", b.h("sBy"), "somebody")
    b.press("Apply")
    b.run(1)
    b.check("second Apply", b.tuning(), new)
    b.clear()
    b.press("Undo")
    b.run(1)
    b.check("Undo", b.tuning(), [2.0, 120.0, 0.0])
    moved(b, "largest move of the output in a pass at Undo, %", moves(b), 0.5)
    b.setc("Kp", 1.5)
    b.press("Undo")
    b.run(1)
    b.check("second Undo does nothing", b.tuning(), [1.5, 120.0, 0.0])
    b.relay()
    b.press("Abort")
    b.run(1)
    b.press("Apply")
    b.run(1)
    b.check("Apply after an abort", b.tuning(), [1.5, 120.0, 0.0])
    b.check("log, newest first", [b.get(f"Evt.aLine[{i}].sWhat") for i in range(1, 6)], ["aborted", "started", "undone", "applied", "result"])
    b.done()


def test_6_X5(p):
    b = Bench(p, 6, "X5", "starts that are refused; Start and Abort together; typed while a test runs", A)
    b.run(60)

    def start():
        b.press("Start")
        b.run(1)
        return b.q("Refused")
    b.setc("OpMode", 1)
    b.check("Man", start(), 11)
    b.setc("OpMode", 2)
    b.put("A.BadOn", True)
    b.check("PV bad", start(), 12)
    b.put("A.BadOn", False)
    b.run(600)
    b.put("Grp", 9)
    b.check("another tuner of the group", start(), 16)
    b.check("its lock stays", b.get("Grp"), 9)
    b.put("Grp", 0)
    b.press("Start")
    b.press("Abort")
    b.run(5)
    b.check("Start and Abort in one pass: step", b.h("nStep"), 0)
    b.put("H.Ask", True)
    b.check("accepted, with the question still open", start(), 0)
    b.check("the question is gone", b.h("Ask"), False)
    b.check("step", b.h("nStep"), 2)
    b.put("H.Kp", 5.0)
    b.run(0.2)
    b.check("typed while the test runs", [b.c("Kp"), b.h("Refused")], [2.0, True])
    b.clear()
    b.press("Abort")
    b.run(1)
    b.check("Abort while settling: reason", b.q("Reason"), 1)
    b.check("never driven", any(x[4] for x in b.trace()), False)
    b.done()


def test_2_Y1(p):
    b = Bench(p, 2, "Y1", "span or direction changed while a result waits, and before Undo: neither is taken", B)
    for what, pin, new, old in (("span 0 to 50", "PvHi", 50.0, 100.0), ("direction", "Dir", True, False)):
        b.cold()
        b.run(60)
        b.check("last step", b.test(), 4)
        b.setc(pin, new)
        b.press("Apply")
        b.run(1)
        b.check(f"{what}, Apply: tuning, reason, step", [b.tuning(), b.q("Refused"), b.h("nStep")], [[2.0, 120.0, 0.0], 21, 0])
        b.setc(pin, old)
        b.run(900)
        b.check("last step", b.test(), 4)
        b.press("Apply")
        b.run(1)
        mine = b.tuning()
        b.setc(pin, new)
        b.press("Undo")
        b.run(0.5)
        b.check(f"{what}, Undo: tuning, reason", [b.tuning(), b.q("Refused")], [mine, 21])
        b.setc(pin, old)
        b.press("Undo")
        b.run(0.5)
        b.check("the old span again, Undo", [b.tuning(), b.q("Refused")], [[2.0, 120.0, 0.0], 0])
    b.done()


def test_7_Y2(p):
    b = Bench(p, 7, "Y2", "no number or nonsense in the kept values, then Undo and Apply: nothing of it reaches the controller")
    pid = lambda: [b.get("Dh.DHW_PID_P"), b.get("Dh.DHW_PID_I")]
    for k in ("rOldKp", "rOldTi"):
        for v in (NAN, INF, -5.0) + ((0.0,) if k == "rOldTi" else (1e-38,)):
            for n, x in (("rOldKp", 2.0), ("rOldTi", 20.0), ("rOldTd", 0.0), ("rOldSpan", 100.0), (k, v), ("xOld", True)):
                b.put(b.K + n, x)
            b.press("Undo")
            b.run(0.5)
            b.check(f"{k} {v}, Undo", [pid(), b.q("Refused"), b.h("CanUndo")], [[60.0, 15.0], 22, False])
    for n, x in (("rOldKp", 2.0), ("rOldTi", 20.0), ("rOldSpan", NAN), ("xOld", True)):
        b.put(b.K + n, x)
    b.press("Undo")
    b.run(0.5)
    b.check("old span NaN, Undo", [pid(), b.q("Refused"), b.h("CanUndo")], [[60.0, 15.0], 22, False])
    b.put(b.K + "rSpan", 100.0)
    b.put(b.K + "xFresh", True)                              # a waiting result that never was
    b.press("Apply")
    b.run(0.5)
    b.check("Apply without a valid result", pid(), [60.0, 15.0])
    b.run(900)
    b.check("last step", b.test(), 4)
    b.put(b.K + "xValid", False)
    b.run(1)
    b.check("result declared invalid while it waits: step, reason", [b.h("nStep"), b.q("Refused")], [0, 22])
    b.run(200)
    b.check("last step", b.test(), 4)
    b.put(b.K + "rSpan", NAN)
    b.press("Apply")
    b.run(1)
    b.check("span NaN, Apply", [pid(), b.q("Refused")], [[60.0, 15.0], 21])
    b.run(200)
    for k in ("rKu", "rTu"):
        for v in (NAN, INF, -5.0):
            b.check("last step", b.test(), 4)
            b.put(b.K + k, v)
            b.press("Apply")
            b.run(1)
            b.check(f"{k} {v}, Apply", [pid(), b.q("Refused"), b.h("Valid"), b.h("nStep")], [[60.0, 15.0], 22, False, 0])
            b.run(200)
    b.done()


def test_7_Y3(p):
    b = Bench(p, 7, "Y3", "band and Ti of the district heating PI changed at an error of 5 K: the valve does not jump")
    b.run(900)
    b.check("last step", b.test(), 4)
    b.run(300)
    for what, do in (("Apply", lambda: b.press("Apply")), ("Undo", lambda: b.press("Undo")), ("Kp typed 1.67 to 4", lambda: b.put("H[1].Kp", 4.0)),
                     ("band written 25 to 60", lambda: b.put("Dh.DHW_PID_P", 60.0)), ("Ti typed 15 to 60", lambda: b.put("H[1].Ti", 60.0))):
        b.put("Dh.DHW_SP", 63.0 if b.get("Dh.DHW_SP") < 60 else 58.0)
        b.run(1)
        b.clear()
        b.run(0.5)
        err = b.trace()[-1]
        do()
        b.run(1)
        t = [x[2] for x in b.trace()]
        d = [y - x for x, y in zip(t, t[1:])]
        moved(b, f"{what} at {err[1] - err[0]:.1f} K: move of the valve beyond that of the pass before, %", [x - d[2] for x in d[3:]], 0.6)
        b.run(600)
        b.check("the loop controls: hot water minus set value, K", b.get("Dh.TE1") - b.get("Dh.DHW_SP"), -1, 1)
    b.put("Dh.DHW_SP", 58.0)
    b.run(600)
    b.put("Dh.DHW_SP", 63.0)
    b.run(0.1)
    b.clear()
    for i in range(50):                                      # a band that never stands still must not hold the valve
        b.put("Dh.DHW_PID_P", 60.0 + i % 2 * 0.01)
        b.run(0.1)
    t = [x[2] for x in b.trace()]
    b.check("band changed in every pass for 5 s at 5 K: passes in which the valve moves", sum(x != y for x, y in zip(t, t[1:])), 6, 49)
    b.put("Dh.DHW_PID_P", 25.0)                              # two values one after the other, as a client writes them
    b.put("Dh.DHW_PID_I", 15.0)
    b.put("Dh.DHW_SP", 58.0)
    b.run(600)
    b.put("Dh.DHW_SP", 63.0)
    b.run(1)
    b.clear()
    b.run(0.3)
    b.put("Dh.DHW_PID_I", 60.0)
    b.run(0.1)
    b.put("Dh.DHW_PID_P", 60.0)
    b.run(0.5)
    moved(b, "Ti 15 to 60, band 25 to 60 in the next pass, at 5 K: largest move of the valve in a pass, %", moves(b), 0.6)
    b.cold()                                                 # no number from the first call on
    for v in (NAN, 1e-38):
        b.cold()
        b.put("Dh.DHW_PID_P", v)
        b.put("Dh.DHW_PID_I", v)
        b.run(1)
        b.check(f"{v} before the first call: band and Ti at their calm ends", rnd([b.get("Dh.DHW_PID_P"), b.get("Dh.DHW_PID_I")]), [1000.0, 3600.0])
    b.done()


def test_1_W1(p):
    b = Bench(p, 1, "W1", "a client writes Kp straight into the controller, past the pop-up, in Auto with an error of 5 %: the output does not step", A)
    for loop, name in (A, "heating"), (C, "cooling"):
        b.loop = loop
        b.cold()
        b.run(60)
        for old, new in (2.0, 4.0), (4.0, 2.0):
            b.setc("Kp", old)
            b.run(400)
            sp = b.c("OpSp")
            b.setc("OpSp", sp + 5.0)
            b.run(0.1)
            out = b.c("Out")
            b.setc("Kp", new)
            b.run(0.1)
            b.check(f"{name}, Kp {old:g} to {new:g}: step of the output in that pass, from the output of the pass before, %", b.c("Out") - out, -0.5, 0.5)
            b.check("Kp in the controller", b.c("Kp"), new)
            b.run(400)
            b.check("400 s later: PV beside the new set value, %", b.c("PvUsed") - sp - 5.0, -0.5, 0.5)
            b.setc("OpSp", sp)
    b.done()


def test_1_Y7(p):
    b = Bench(p, 1, "Y7", "span changed in the pass after Start while a result waits: the new result still stands", B)
    b.run(60)
    b.check("last step", b.test(), 4)
    b.run(900)                                               # the result waits; the loop comes to rest
    b.press("Start")
    b.run(0.1)
    b.setc("PvHi", 101.0)
    b.run(0.5)
    b.halt(99, 1000)
    b.run(5)
    b.notes["reason"] = b.q("Reason")
    b.notes["info"] = b.h("Info")
    b.check("step", b.h("nStep"), 4)
    b.cold()                                                 # no result yet, and a client says there is a fresh one, during the test
    b.run(60)
    b.relay()
    b.put(b.K + "xFresh", True)
    b.run(1)
    b.check("fresh result declared during the test: step, reason, flag", [b.h("nStep"), b.q("Refused"), b.get(b.K + "xFresh")], [3, 0, False])
    b.halt(99, 1000)
    b.run(5)
    b.check("the result of this test stays", b.h("nStep"), 4)
    b.done()


def test_4_Y4(p):
    b = Bench(p, 4, "Y4", "the Id of the tuner changed in the test, an Id of 0: the lock is still given back", A)
    b.run(60)
    b.relay()
    b.put("Par.Tune.Id", 6)
    b.run(1)
    b.check("the test goes on: step, lock", [b.h("nStep"), b.get("Grp")], [3, 1])
    b.press("Abort")
    b.run(1)
    b.check("lock after the end", b.get("Grp"), 0)
    b.press("Abort")
    b.put("Par.Tune.Id", 0)
    b.run(300)
    b.relay()
    b.check("Id 0 locks all the same", b.get("Grp") > 0, True)
    b.done()


def test_1_Y5(p):
    b = Bench(p, 1, "Y5", "a lock that nobody holds in the main program is freed", A)
    b.p.write("G.aGrp[4]", 9)
    time.sleep(0.5)
    b.check("group of the district heating", b.p.get("G.aGrp[4]"), 0)
    b.done()


def test_4_Y6(p):
    b = Bench(p, 4, "Y6", "Man with a manual output that is no number, in the pass after the relay switched: the output from before the test", A)
    b.run(60)
    b.relay()
    old = b.c("Out")
    for _ in range(600):
        b.run(0.1)
        if b.c("Out") != old:
            break
    b.setc("OpMode", 1)
    b.setc("OpOut", NAN)
    b.run(3)
    b.check("output, %", b.c("Out"), 49.9, 50.1)
    b.done()


def test_6_X10(p):
    b = Bench(p, 6, "X10", "proposal outside its limits", A)
    b.put("Par.Tune.KpMax", 1.0)
    b.run(60)
    b.check("last step", b.test(), 4)
    b.check("Kp cut to", b.h("PKp"), 1.0)
    b.check("shown", b.h("Clamp"), True)
    b.done()


# ------------------------------------------------------------------------------------------------- lanes 7 and 8: the district heating loops
LOOP = {1: ("DHW_PID_P", "DHW_PID_I"), 2: ("HEAT_PID_P", "HEAT_PID_I")}


def dhstep(b, k, keep):
    """5 K more; the hot water by its set value, the heating by its curve"""
    b.use(k)
    if k == 1:
        res = b.step(lambda: b.put("Dh.DHW_SP", 63.0), 5.0, 400, keep, 1.0)
        b.put("Dh.DHW_SP", 58.0)
    else:
        def up():
            b.put("Dh.CRV_N20", 63.0)
            b.put("Dh.CRV_0", 46.0)
        res = b.step(up, 5.0, 700, keep, 1.0)
        b.put("Dh.CRV_N20", 58.0)
        b.put("Dh.CRV_0", 41.0)
    b.run(900)
    return res


def test_7_T13a(p):
    b = Bench(p, 7, "T13a", "district heating as it is, without dead time: nothing to measure")
    b.put("Dh.DEAD1", 0.0)
    b.put("Dh.DEAD2", 0.0)
    b.run(900)
    for k in (1, 2):
        b.use(k)
        b.check(f"TC{k}: last step", b.test(), 9)
        b.check(f"TC{k}: reason", b.q("Reason"), 10)
        b.notes[f"TC{k}: swing, %"] = b.q("Relay.Amp")
        b.run(300)
    b.done()


def test_7_T13(p):
    b = Bench(p, 7, "T13", "district heating with 3 s and 10 s of dead time: both loops tuned, 5 K steps before and after")
    b.run(900)
    tu = {}
    for k in (1, 2):
        before = dhstep(b, k, f"TC{k} before")
        b.clear()
        b.check(f"TC{k}: last step", b.test(), 4)
        b.run(10)
        t = b.trace()
        e = max(i for i, x in enumerate(t) if x[4])
        tu[k] = b.h("Tu")
        b.notes[f"TC{k}"] = {x: rnd(b.h(x)) for x in ("Ku", "Tu", "Amp", "Kp", "Ti", "PBand", "PKp", "PTi", "PPBand")}
        jump, err = t[e + 1][2] - t[e][2], t[e + 1][1] - t[e + 1][0]
        b.notes[f"TC{k}: move of the output at the hand-back, %, error in K"] = [jump, err]
        share = 100 / b.h("PBand") * (err if abs(err) >= 0.5 else 0)     # the I part stood still: what is left is the P part of the error
        b.check(f"TC{k}: move of the output at the hand-back minus the P part of the PI, %", jump - share, -0.3, 0.3)
        b.check(f"TC{k}: tuning before Apply", [b.get("Dh." + x) for x in LOOP[k]], [60.0, 15.0] if k == 1 else [40.0, 60.0])
        b.press("Apply")
        b.run(900)
        b.check(f"TC{k}: band x Kp = span, K", b.get("Dh." + LOOP[k][0]) * b.h("PKp"), 99.9, 100.1)
        after = dhstep(b, k, f"TC{k} after")
        b.notes[f"TC{k}: s inside before, after"] = [before[1], after[1]]
        b.notes[f"TC{k}: overshoot before, %"] = before[0]
        b.check(f"TC{k}: overshoot after, % of the step", after[0], 0, 10)
        b.check(f"TC{k}: peak to peak in the last third, K", after[2], 0, 1.0)
    b.check("Tu of the hot water / Tu of the heating", tu[1] / tu[2], 0, 0.7)
    b.done()


def test_8_T14(p):
    b = Bench(p, 8, "T14", "two loops of one plant: one tuner at a time, the other loop is left alone")
    b.run(900)
    b.relay()
    before = [b.get("Dh." + x) for x in ("TV2", "HEAT_PID_P", "HEAT_PID_I")]
    b.press("Start")
    b.run(1)
    b.check("second start of TC1", b.get("Dh.T1.Core.Refused"), 17)
    b.put("H[2].OpStart", True)
    b.run(10)
    b.check("start of TC2", b.get("Dh.T2.Core.Refused"), 16)
    b.check("TC1 goes on: step", b.h("nStep"), 3)
    b.check("valve of TC2, change in %", b.get("Dh.TV2") - before[0], -0.1, 0.1)
    b.check("tuning of TC2", [b.get("Dh." + x) for x in ("HEAT_PID_P", "HEAT_PID_I")], before[1:])
    b.press("Abort")
    b.run(1)
    b.put("H[2].OpStart", True)
    b.run(2)
    b.check("after the end of TC1 TC2 may: step", b.get("H[2].nStep"), 2)
    b.put("Dh.SIM_P2_TRIP", True)
    b.run(0.1)
    b.check("pump trip of one call: valve of TC2 in it, %", b.get("Dh.TV2"), 0.0)
    b.put("Dh.SIM_P2_TRIP", False)
    b.run(2)
    b.check("pump trip of one call: the test of TC2 goes on, step", b.get("H[2].nStep"), 2)
    b.put("Dh.SIM_P2_TRIP", True)
    b.run(1.5)
    b.check("pump trip in the test of TC2: reason", b.get("Dh.T2.Core.Reason"), 6)
    b.check("valve of TC2, %", b.get("Dh.TV2"), 0.0)
    b.done()


def test_8_X13(p):
    b = Bench(p, 8, "X13", "sensor of the hot water fails in the test: 1 s does nothing, after 2 s the valve closes")
    b.run(900)
    b.relay()
    step = b.get("H[1].nStep")
    b.put("Dh.BRK1", True)
    b.run(1)
    b.check("1 s: no fault, the test goes on", [b.get("Dh.TE1_FAULT"), b.get("H[1].nStep")], [False, step])
    b.put("Dh.BRK1", False)
    b.run(5)
    b.check("healed: the test goes on", b.get("H[1].nStep"), step)
    b.put("Dh.BRK1", True)
    b.run(3)
    b.check("reason", b.q("Reason"), 2)
    b.check("valve, %", b.get("Dh.TV1"), 0.0)
    b.cold()                                                 # the alarm without the stop: one good call every 2 s
    b.run(900)
    b.relay()
    for _ in range(3):
        b.put("Dh.BRK1", True)
        b.run(1.9)
        b.put("Dh.BRK1", False)
        b.run(0.1)
    b.check("three times 1.9 s dead: the alarm, and the reason of the end of the test", [b.get("Dh.TE1_FAULT"), b.q("Reason")], [True, 2])
    b.check("the controller goes on: valve, %", b.get("Dh.TV1"), 5, 100)
    b.put("Dh.DHW_SP", 52.0)
    b.run(0.1)
    before = b.get("Dh.TV1")
    b.put("Dh.DHW_PID_P", 30.0)
    b.run(0.1)
    b.check("a new band during the alarm: the valve moves by, %", b.get("Dh.TV1") - before, -2, 2)
    b.put("Dh.DHW_PID_P", 60.0)
    b.put("Dh.DHW_SP", 58.0)
    got = {}
    for hold in False, True:                                 # the result of a test with and without a hold of 1 s in it
        b.cold()
        b.run(900)
        b.relay()
        if hold:
            b.put("Dh.BRK1", True)
            b.run(1)
            b.put("Dh.BRK1", False)
        b.halt(99, 2000)
        b.check(f"{'1 s without the sensor' if hold else 'undisturbed'}: last step", b.h("nStep"), 4)
        got[hold] = b.h("Ku"), b.h("Tu")
    for k, n in enumerate(("Ku", "Tu")):
        b.check(f"{n} with the hold / {n} without", got[True][k] / got[False][k], 0.95, 1.05)
    b.done()


def test_8_X14(p):
    b = Bench(p, 8, "X14", "a new band given to the PI of dh-ex2 in the call in which the hot water sensor reads one wrong value")
    def move(off, late):
        """the output from the wrong call on, minus that of a run without it. late: the wrong value comes one call after the new band, so no I part is made from it"""
        out = []
        for x in 0.0, off:
            b.cold()
            b.run(900)
            b.put("Dh.DHW_PID_P", 50.0)
            if late:
                b.run(0.1)
            b.clear()
            b.put("Dh.ONE1", x)
            b.run(0.1)
            b.put("Dh.ONE1", 0.0)
            b.run(120)
            out.append([t[2] for t in b.trace()])
        return [y - x for x, y in zip(*out)]
    for off in 30.0, -30.0:
        ref, d = move(off, True), move(off, False)           # the call itself moves the valve, and the hot water answers: that is in both
        b.notes[f"{off:+.0f} K: the call itself, %, and one call later"] = [d[0], ref[0]]
        b.notes[f"{off:+.0f} K: after it, least and greatest, %, and one call later"] = [min(d[1:]), max(d[1:]), min(ref[1:]), max(ref[1:])]
        b.check(f"{off:+.0f} K in that call: valve 1 from the next call on, least, beside the same value one call later, %", min(d[1:]) - min(ref[1:]), -0.5, 0.5)
        b.check(f"{off:+.0f} K: greatest, %", max(d[1:]) - max(ref[1:]), -0.5, 0.5)
    b.done()


def test_8_X15(p):
    b = Bench(p, 8, "X15", "the heating pump trips for less than 1 s: valve 2 is shut in every call of it, a tuning test goes on; 1 s in all in one test ends it")
    b.use(2)

    def trip(secs, what):
        """valve 2 in the calls of the trip, and before and after it"""
        b.clear()
        b.run(1)
        b.put("Dh.SIM_P2_TRIP", True)
        b.run(secs)
        shown = b.h("Out")
        b.put("Dh.SIM_P2_TRIP", False)
        b.run(1)
        out = [x[2] for x in b.trace()]
        n = round(secs * 10)
        b.check(f"{what}: highest valve 2 in the {n} calls of the trip, %", max(out[10:10 + n]), 0.0)
        b.check(f"{what}: the valve on the page, %", shown, 0.0)
        b.check(f"{what}: valve 2 open again in the call after it, %", out[10 + n], 5, 100)
        return out[10 + n] - out[9]
    b.run(900)
    b.check("controller, 0.5 s: valve after it minus before, %", trip(0.5, "controller, 0.5 s"), -0.5, 3)
    b.cold()
    b.run(900)
    before = b.get("Dh.TV2")
    b.put("Dh.SIM_P2_TRIP", True)
    b.run(0.3)
    b.put("Dh.HEAT_PID_P", 20.0)
    b.run(0.2)
    b.put("Dh.SIM_P2_TRIP", False)
    b.run(0.1)
    b.check("a new band during a trip of 0.5 s: valve in the call after it minus before the trip, %", b.get("Dh.TV2") - before, -2, 2)
    b.check("and it was open before, %", before, 5, 100)
    b.run(1)
    got = {}
    for name, step, secs in ("undisturbed", 0, 0), ("0.5 s while it settles", 2, 0.5), ("0.5 s in the relay", 3, 0.5), ("0.9 s in the relay", 3, 0.9):
        b.cold()
        b.run(900)
        if step == 2:
            b.press("Start")
            b.run(5)
        else:
            b.relay(2)
        if step:
            trip(secs, name)
            b.check(f"{name}: the test goes on, step", b.h("nStep"), step)
        b.halt(99, 2000)
        b.check(f"{name}: last step", b.h("nStep"), 4)
        got[name] = b.h("Ku"), b.h("Tu")
        b.notes[f"{name}: Ku, Tu in s, hysteresis in %"] = [*got[name], b.h("Hz")]
    ref = got.pop("undisturbed")
    for name, x in got.items():
        for k, n in enumerate(("Ku", "Tu")):
            b.check(f"{name}: {n} / {n} undisturbed", x[k] / ref[k], 0.9, 1.1)
    b.cold()
    b.run(900)
    b.relay(1)
    trip(0.5, "first 0.5 s")
    b.check("after 0.5 s: reason", b.q("Reason"), 0)
    b.run(5)
    b.put("Dh.SIM_P2_TRIP", True)
    b.run(0.4)
    b.check("after 0.9 s in all: reason", b.q("Reason"), 0)
    b.run(0.1)
    b.check("after 1.0 s in all in one test: reason", b.q("Reason"), 6)
    b.check("the valve in that call, %", b.get("Dh.TV2"), 0.0)
    b.put("Dh.SIM_P2_TRIP", False)
    b.run(0.1)
    b.check("the controller goes on in the next call: valve, %", b.get("Dh.TV2"), 5, 100)
    b.done()


def test_8_X16(p):
    b = Bench(p, 8, "X16", "a trip of the heating pump shorter than 1 s shortly before the start, while it settles, at the hand-over and in the relay: the places that a model found worst; the mark")
    b.use(2)

    def mark():
        try:
            return b.h("Upset")
        except Exception:                                    # the version before has no mark
            return None

    def one(trips, start=True, fresh=True, most=2000):
        """trips: (s after the start, may be before it; length in s). Runs to the end of the test; without a start for as long as the settling can last"""
        if fresh:
            b.cold()
        b.run(870)
        now = -30.0
        todo = sorted([(t, 1, True) for t, _ in trips] + [(round(t + n, 1), 0, False) for t, n in trips] + [(0.0, 2, None)], key=lambda x: (x[0], x[1]))
        for t, _, what in todo:
            if t - now > 0.05:
                b.run(round(t - now, 1))
                now = t
            if what is None:
                b.clear()
                if start:
                    b.press("Start")
            else:
                b.put("Dh.SIM_P2_TRIP", what)
        if not start:
            b.run(100 - now)
            return [x[2] for x in b.trace()]
        b.run(0.5)
        b.halt(99, most)
        return [x[2] for x in b.trace() if x[3] < 3 and not x[4]]
    one([])
    ref = b.h("Ku"), b.h("Tu")
    b.notes["undisturbed: Ku, Tu in s, hysteresis in %"] = [*ref, b.h("Hz")]
    b.check("undisturbed: last step, mark", [b.h("nStep"), mark()], [4, False])
    for name, trips, hit in (("0.9 s, 12 s before the start", [(-12.0, 0.9)], False), ("0.7 s, 2 s before the start", [(-2.0, 0.7)], False), ("0.9 s, 6 s after it", [(6.0, 0.9)], False),
                             ("0.5 s, 18 s after it", [(18.0, 0.5)], False), ("0.9 s in the last second of the settling", [(29.0, 0.9)], False), ("0.4 and 0.5 s, 0 and 4 s after it", [(0.0, 0.4), (4.0, 0.5)], False),
                             ("0.9 s, 1 s after the hand-over", [(31.0, 0.9)], True), ("0.5 s, 126 s after the start", [(126.0, 0.5)], True), ("0.9 s, 198 s after it", [(198.0, 0.9)], True),
                             ("0.4 and 0.5 s, 132 and 168 s after it", [(132.0, 0.4), (168.0, 0.5)], True)):
        valve = one(trips)
        ku, tu, h, lo, hi = b.h("Ku"), b.h("Tu"), b.h("Hz"), *((0.92, 1.08) if hit else (0.95, 1.05))
        b.notes[f"{name}: Ku, Tu in s, hysteresis in %"] = [ku, tu, h]
        b.check(f"{name}: last step, mark", [b.h("nStep"), mark()], [4, hit])
        b.check(f"{name}: Ku / Ku undisturbed", ku / ref[0], lo, hi)
        b.check(f"{name}: Tu / Tu undisturbed", tu / ref[1], lo, hi)
        b.check(f"{name}: hysteresis, %", h, 0.5, 0.55)
        if not hit:
            alone = one(trips, start=False)[:len(valve)]
            b.check(f"{name}: valve 2 until the relay begins, greatest difference to the same trip without a test, %", max((abs(x - y) for x, y in zip(valve, alone)), default=99.0), 0, 0.01)
    one([(126.0, 0.5)])
    b.check("a marked result: it waits for Apply, the mark", [b.h("Fresh"), mark()], [True, True])
    b.press("Abort")
    b.run(1)
    one([], fresh=False)
    b.check("the next test, undisturbed: last step, mark", [b.h("nStep"), mark()], [4, False])
    b.done()


# ------------------------------------------------------------------------------------ the memory of the tuner, which a client can write too
CORE = ("RunT", "Val", "rSpan0", "rCtr", "Settle.Out0", "Settle.Dz", "Settle.Hz", "Settle.Sp0")
RELAY = ("Relay.rT", "Relay.rTSw", "Relay.rTUp", "Relay.rHi", "Relay.rLo", "Relay.aP[1]", "Relay.aA[1]", "Relay.Amp", "Relay.HalfMin", "Relay.rExt", "Relay.rLagH", "Relay.rLagC", "Relay.aL[1]")
SETTLE = ("RunT", "rSpan0", "rCalm", "Settle.rSum", "Settle.rT", "Settle.rSlow", "Settle.rHi", "Settle.rLo", "Settle.Out0", "Settle.Hz", "Settle.Dz", "Settle.Sp0")


def spoil(b, names, bring, values=(NAN, 1e11, -1e11)):
    """each value alone, in a test of its own: the output stays between the two levels of the relay, the test ends with a reason or with the right result"""
    bad, ends = [], {}
    for n in names:
        for v in values:
            b.cold()
            b.put("Par.Tune.TSet", 10.0)
            b.run(5)
            bring()
            b.clear()
            b.put(b.Q + n, v)
            b.halt(99, 700)
            b.run(1)
            out, step, why = [x[2] for x in b.trace()], b.h("nStep"), b.q("Reason")
            end = f"reason {why}" if step == 9 else f"Ku {b.h('Ku'):.2f}"
            ends[f"{n} {v}"] = end
            if not all(math.isfinite(x) and 39.8 <= x <= 60.2 for x in out):
                bad.append(f"{n} {v}: output {rnd(min(out))} to {rnd(max(out))}")
            if not (step == 9 and why in (6, 20, 24) or step == 4 and 6.5 <= b.h("Ku") <= 6.9) or b.get("Grp") or b.tuning() != [2.0, 120.0, 0.0]:
                bad.append(f"{n} {v}: step {step}, {end}")
    b.notes["ends"] = ends
    b.check(f"{len(names)} values, {len(values)} each: {', '.join(names)}", bad, [])
    b.done()


def test_5_M1(p):
    b = Bench(p, 5, "M1", "NaN, 1E11 and -1E11 into the memory of the tuner while the relay works", A)
    spoil(b, CORE, b.relay)


def test_3_M1b(p):
    b = Bench(p, 3, "M1b", "the same into the memory of the relay", A)
    spoil(b, RELAY, lambda: b.relay(2))


def settling(b):
    b.press("Start")
    b.run(7)
    if b.h("nStep") != 2:
        raise Fail(f"not settling: step {b.h('nStep')}")


def test_2_M2(p):
    b = Bench(p, 2, "M2", "the same while the loop settles", A)
    spoil(b, SETTLE, lambda: settling(b))


def test_4_M2b(p):
    b = Bench(p, 4, "M2b", "the flags 'settled' and 'has a result' and the test itself declared by a client", A)
    bad = []
    for what, bring, n in (("settled", lambda: settling(b), "Settle.Done"), ("a result while settling", lambda: settling(b), "Relay.Done"),
                           ("a result in the relay", b.relay, "Relay.Done"), ("a test at rest", lambda: None, "Live")):
        b.cold()
        b.run(20)
        bring()
        b.clear()
        b.put(b.Q + n, True)
        b.halt(99, 700)
        b.run(1)
        out = [x[2] for x in b.trace()]
        if not all(math.isfinite(x) and 39.8 <= x <= 60.2 for x in out) or b.h("Live") or b.get("Grp") or b.h("nStep") == 4 and not 6.5 <= b.h("Ku") <= 6.9:
            bad.append(f"{what}: step {b.h('nStep')}, reason {b.q('Reason')}, Ku {rnd(b.h('Ku'))}, output {rnd(min(out))} to {rnd(max(out))}")
    b.check("four flags: output, test, result", bad, [])
    b.done()


def test_6_M3(p):
    b = Bench(p, 6, "M3", "what is kept: the good set of parameters spoiled together with the parameters; an old tuning and a result that no loop can have", A)
    names = reals("ST_TunePar")
    was = [b.get("Par.Tune." + n) for n in names]
    for n in names:
        b.put("Keep.Good." + n, NAN)
        b.put("Par.Tune." + n, NAN)
    b.run(1)
    b.check("parameters are numbers again", [n for n in names if not math.isfinite(b.get("Par.Tune." + n)) or not math.isfinite(b.get("Keep.Good." + n))], [])
    b.run(60)
    b.check("last step with them", b.test(), 4)
    b.check("Ku", b.h("Ku"), 6.5, 6.9)
    b.press("Apply")
    b.run(1)
    mine = b.tuning()
    for k, v in (("rOldKp", 1e11), ("rOldTi", 1e11), ("rOldTd", 1e11), ("rOldKp", 1e-9)):
        b.put("Keep." + k, v)
        b.press("Undo")
        b.run(1)
        b.check(f"{k} {v}, Undo: tuning, reason", [b.tuning(), b.q("Refused")], [mine, 22])
        b.put("Keep." + k, {"rOldKp": 2.0, "rOldTi": 120.0, "rOldTd": 0.0}[k])
        b.put("Keep.xOld", True)
    for k, v in (("rKu", 1e11), ("rTu", 1e11), ("rKu", -1e11)):
        was = b.get("Keep." + k)
        b.put("Keep." + k, v)
        b.run(1)
        b.check(f"{k} {v}: a result", b.h("Valid"), False)
        b.put("Keep." + k, was)
        b.put("Keep.xValid", True)
        b.run(1)
    b.done()


def test_4_M4(p):
    b = Bench(p, 4, "M4", "the counters of the dead time and of the trend are indexes into arrays: -30000, -5, 601, 32767", A)
    b.run(20)
    for v in (-30000, -5, 601, 32767):
        b.put("A.Plant.fbDead.n", v)
        b.run(0.1)
        b.check(f"dead time, {v}: counter", b.get("A.Plant.fbDead.n"), 0, 600)
        for k in ("n", "nTest"):
            p.write(f"G.Trend[3].{k}", v)
        time.sleep(0.5)
        b.check(f"trend, {v}: counter", p.get("G.Trend[3].n"), 0, 239)
    b.run(300)
    b.check("PV, %", b.c("Pv"), 49.5, 50.5)
    b.done()


def test_4_M5(p):
    b = Bench(p, 4, "M5", "no number and +-1E11 into the memory of the plant model: a bench that stays broken judges nothing", A)
    for n in ("rTrue", "rUEff", "rUOld", "fbDead.Y", "fbDead.aX[5]"):
        for v in (NAN, 1e11, -1e11):
            b.cold()
            b.run(20)
            b.put("A.Plant." + n, v)
            b.run(1500)
            b.check(f"{n} {v}: PV, %", b.c("Pv"), 49.0, 51.0)
    b.done()


def test_8_M6(p):
    b = Bench(p, 8, "M6", "the proportional band tuner: its memory and an input that nobody passes, at rest and in the relay; the valve gets a number inside 0 to 100 %")
    b.run(300)
    b.put("Dh.T1.Span", 1e9)
    b.run(1)
    b.check("span", b.get("Dh.T1.Span"), 100.0)
    bad = []
    for n in ("Core.Settle.Out0", "Core.Settle.Dz", "Core.rCtr", "Core.Val", "rBandNow", "rTiNow", "gPv", "gSp"):
        for v in (NAN, 1e11, -1e11):
            b.cold()
            b.put("Par[1].TSet", 10.0)
            b.run(300)
            b.relay()
            b.clear()
            b.put("Dh.T1." + n, v)
            b.run(30)
            t = b.trace()
            if not all(math.isfinite(x[2]) and 0 <= x[2] <= 100 for x in t) or not all(math.isfinite(x[0]) and 40 < x[0] < 75 for x in t):
                bad.append(f"{n} {v}: valve {rnd(min(x[2] for x in t))} to {rnd(max(x[2] for x in t))}, hot water {rnd(min(x[0] for x in t))} to {rnd(max(x[0] for x in t))}")
            if [b.get("Dh.DHW_PID_P"), b.get("Dh.DHW_PID_I")] != [60.0, 15.0]:
                bad.append(f"{n} {v}: band and Ti {b.get('Dh.DHW_PID_P')}, {b.get('Dh.DHW_PID_I')}")
    b.check("valve, hot water, tuning", bad, [])
    b.done()


def test_6_M7(p):
    b = Bench(p, 6, "M7", "a client that writes no numbers and +-1E9 into the pins of the tuner all the time, 12 s, through test after test", A)
    b.put("Par.Tune.TSet", 10.0)
    b.run(60)
    pins = ("A.Tune.Core.TS", "A.Tune.Core.Val", "A.Tune.Core.WKp", "A.Tune.Core.WTi", "A.Tune.Core.WTd", "A.Tune.Core.Settle.Out0", "A.Tune.Core.Settle.Dz", "A.Tune.Core.Relay.E",
            "A.Tune.Core.Relay.Ku", "A.Tune.Core.Relay.Tu", "A.Tune.TS", "A.Tune.HeldVal", "A.TS", "A.Plant.Y", "Par.Tune.D0", "Par.Tune.KpMax", "H.PKp")
    n, tests, bad, end = 0, 0, [], time.monotonic() + 12
    b.put("RunTo", b.get("MT") + 1e7)
    while time.monotonic() < end:
        if b.h("nStep") == 4:
            b.press("Apply")
            tests += 1
        elif not b.h("Live"):
            b.press("Start")
        for k in pins:
            b.put(k, (NAN, 1e9, -1e9)[n % 3])
            n += 1
        now = [b.c("Out"), *b.tuning(), b.c("Pv")]
        if not all(math.isfinite(x) for x in now) or not 0 <= now[0] <= 100 or not 0.001 <= now[1] <= 20 or not 0 <= now[2] <= 3600 or not 0 <= now[3] <= 3600:
            bad.append(str(rnd(now)))
    b.put("RunTo", b.get("MT"))
    b.notes.update(writes=n, results_applied=tests, tests=b.h("nTest"))
    b.check("output and tuning at every look", bad[:5], [])
    b.check("writes", n, 300, 1e9)
    b.put("Par.Tune.D0", 10.0)                               # a finite number in a set value is the client's own
    b.put("Par.Tune.KpMax", 20.0)
    b.press("Abort")
    b.run(1500)
    b.check("afterwards the loop controls, PV, %", b.c("Pv"), 49.0, 51.0)
    b.check("and a test gives a result", b.test(), 4)
    b.check("Ku", b.h("Ku"), 6.3, 7.1)
    b.done()


def test_4_M8(p):
    b = Bench(p, 4, "M8", "the step number, the time in the step and the flag 'a test runs', written once by a client: the chart must not wait for ever, a step that is not there must not show, the next test works", A)
    bad, seen = [], {}
    b.put("Par.Tune.TSet", 10.0)
    cases = [("at rest", lambda: None, "Seq.nStep", v) for v in (1, 2, 3, 4, 9)] + [("at rest", lambda: None, "Seq.rTime", 1e9)]
    cases += [("settling", lambda: settling(b), n, v) for n, v in (("Seq.nStep", 0), ("Seq.nStep", 4), ("Live", False), ("nStepOld", 1))]
    cases += [("in the relay", b.relay, n, v) for n, v in (("Seq.nStep", 0), ("Seq.nStep", 2), ("Seq.nStep", 9), ("Live", False), ("nStepOld", 1))]
    for what, bring, n, v in cases:
        b.cold()
        b.put("Par.Tune.TSet", 10.0)
        b.run(20)
        bring()
        b.clear()
        b.put(b.Q + n, v)
        b.run(2)
        soon = (b.h("nStep"), b.h("Live"), b.h("StepT"))
        b.run(700)
        end = (b.h("nStep"), b.q("Reason"), b.h("Live"), b.get("Grp"))
        out = [x[2] for x in b.trace()]
        name = f"{what}, {n} = {v}"
        seen[name] = str((soon, end))
        if what == "at rest" and soon != (0, False, 0.0):
            bad.append(f"{name}: shows step, test, time {soon}")
        if end[0] not in ((0,) if what == "at rest" else (4, 9)) or end[2] or end[3] or end[0] == 9 and end[1] != 24:
            bad.append(f"{name}: at the end step, reason, test, lock {end}")
        if not all(math.isfinite(x) and 39.8 <= x <= 60.2 for x in out):
            bad.append(f"{name}: output {rnd(min(out))} to {rnd(max(out))}")
        b.press("Abort")
        b.run(100)
        b.press("Start")
        b.run(700)
        if b.h("nStep") != 4 or not 6.5 <= b.h("Ku") <= 6.9:
            bad.append(f"{name}: the next test ends in step {b.h('nStep')}, Ku {rnd(b.h('Ku'))}")
    b.notes["seen"] = seen
    b.check(f"{len(cases)} writes", bad, [])
    b.done()


def test_4_M9(p):
    b = Bench(p, 4, "M9", "the flags of the chart's steps, which OPC UA serves, written by a client: no step active, two active, and the active step moved by two writes", A)
    bad, seen = [], {}
    rest, relay, settle = lambda: None, b.relay, lambda: settling(b)
    result = lambda: (b.press("Start"), b.run(700))
    cases = [("at rest", rest, [("Idle", False)]), ("at rest", rest, [("Swinging", True)]), ("settling", settle, [("Settling", False)]), ("settling", settle, [("Swinging", True)]),
             ("in the relay", relay, [("Swinging", False)]), ("in the relay", relay, [("Idle", True)]), ("with a result", result, [("HasResult", False)]),
             ("at rest", rest, [("Idle", False), ("Swinging", True)]), ("settling", settle, [("Settling", False), ("Swinging", True)]), ("in the relay", relay, [("Swinging", False), ("Idle", True)])]
    cases += [("in the relay", relay, [("Swinging", False), (n, True)]) for n in ("CheckIt", "Settling", "HasResult", "Aborted")]
    for what, bring, writes in cases:
        b.cold()
        b.put("Par.Tune.TSet", 10.0)
        b.run(20)
        bring()
        n0 = b.q("nChart")
        b.clear()
        for n, v in writes:
            for flag in ("_x", "x"):
                b.put(f"{b.Q}Seq.{n}.{flag}", v)
        b.run(100)
        end, back = (b.h("nStep"), b.q("Reason"), b.h("Live"), b.get("Grp")), b.q("nChart") - n0
        out = [x[2] for x in b.trace()]
        name = f"{what}, " + ", ".join(f"{n} {v}" for n, v in writes)
        seen[name] = str((back, end))
        if (back != 1 or end != (0, 24 if what in ("settling", "in the relay") else 0, False, 0)):
            bad.append(f"{name}: put back {back} times; step, reason, test, lock {end}")
        if not all(math.isfinite(x) and 39.8 <= x <= 60.2 for x in out):
            bad.append(f"{name}: output {rnd(min(out))} to {rnd(max(out))}")
        b.press("Abort")
        b.run(100)
        b.press("Start")
        b.run(700)
        if b.h("nStep") != 4 or not 6.5 <= b.h("Ku") <= 6.9:
            bad.append(f"{name}: the next test ends in step {b.h('nStep')}, Ku {rnd(b.h('Ku'))}")
    b.notes["seen"] = seen
    b.check(f"{len(cases)} cases", bad, [])
    b.done()


# ------------------------------------------------------------------------------------ after the independent read: long dead time, values of the test before, lock, buttons
def long_dead(p, lane, ratio):
    """the dead time is `ratio` times the lag: each rule's proposal applied, the loop closed in the PLC"""
    b = Bench(p, lane, f"D{ratio}", f"dead time {ratio} times the lag (lag 5 s, gain 0.8): each rule applied, then a set value step of 5 %", A)
    for rule, name in ((1, "calm PI"), (2, "fast PI"), (3, "PID")):
        b.cold()
        for n, v in (("K", 0.8), ("Tau", 5.0), ("Dead", 5.0 * ratio), ("Bias", 10.0), ("Kp", 0.3), ("Ti", 40.0)):
            b.put("Par." + n, v)
        b.run(60)
        b.put("H.Rule", rule)
        b.check(f"{name}: last step", b.test(), 4)
        ku, tu, want = b.h("Ku"), b.h("Tu"), [b.h("PKp"), b.h("PTi"), b.h("PTd")]
        b.press("Apply")
        b.run(0.5)
        b.check(f"{name}: Kp, Ti, Td in the PID", rnd(b.tuning()), rnd(want))
        b.run(600)
        over, ins, tail = b.spstep(5, 790, name)
        b.notes[name] = {"Ku": rnd(ku), "Tu": rnd(tu), "Kp Ti Td": rnd(want), "overshoot, %": rnd(over), "inside +-0.5 % after, s": ins, "peak to peak in the last third, %": rnd(tail)}
        b.check(f"{name}: peak to peak in the last third, % (a slow creep, no swing)", tail, 0, 0.8)
        b.check(f"{name}: overshoot, % of the step", over, 0, 30)
    b.done()


def test_1_D1(p):
    long_dead(p, 1, 1)


def test_6_D4(p):
    long_dead(p, 6, 4)


def test_5_D6(p):
    long_dead(p, 5, 6)


def test_2_D10(p):
    long_dead(p, 2, 10)


def test_1_DN(p):
    b = Bench(p, 1, "DN", "the measured dead time against the known one of the model: 1, 2, 3 and 10 times the lag of 5 s, noise of 0, +-0.6 and +-1.2 % on the PV; Td of the PID rule", A)
    for ratio in (1, 2, 3, 10):
        for noise in (0.0, 0.6, 1.2):
            b.cold()
            for n, v in (("K", 0.8), ("Tau", 5.0), ("Dead", 5.0 * ratio), ("Bias", 10.0), ("Kp", 0.3), ("Ti", 40.0)):
                b.put("Par." + n, v)
            b.put("A.Plant.Noise", noise)
            b.run(60)
            b.put("H.Rule", 3)
            name, end = f"dead time {5 * ratio} s, noise {noise}", b.test()
            if (ratio, noise) == (1, 1.2) and (end, b.q("Reason")) == (9, 10):
                b.notes[name] = "no result: swing no wider than the hysteresis"      # in a calculation 5 of 12 random sequences end so
                continue
            b.check(f"{name}: last step", end, 4)
            lag, tu = b.q("Relay.Lag"), b.h("Tu")
            b.notes[name] = {"measured, s": rnd(lag), "/ Tu": rnd(lag / tu), "Td": rnd(b.h("PTd")), "h": rnd(b.h("Hz"))}
            b.check(f"{name}: measured, s", lag, 5.0 * ratio - 0.05, 5.0 * ratio + 1.5)
            if (ratio, noise) != (2, 1.2):                   # that one lies at the bound: 0.343 to 0.359 in a calculation, either way is safe there
                b.check(f"{name}: Td left out", [b.h("NoD"), b.h("PTd") == 0.0], [ratio > 1, ratio > 1])
    b.done()


def test_3_M10(p):
    b = Bench(p, 3, "M10", "the second test of a loop, at another output: a client declares 'settled' or 'has a result'. Nothing of the first test may come back", A)
    bad = []
    for what in ("settled", "result"):
        b.cold()
        b.run(60)
        b.check(f"{what}: first test, last step", b.test(), 4)
        b.press("Abort")
        b.setc("OpSp", 70.0)
        b.run(1500)
        b.clear()
        if what == "settled":
            settling(b)
            b.put(b.Q + "Settle.Done", True)
            b.put(b.Q + "Settle.SetT", 30.0)
            lo, hi = 69.0, 71.0
        else:
            b.relay()
            b.put(b.Q + "Relay.Good", 3)
            b.put(b.Q + "Relay.Done", True)
            lo, hi = 59.0, 81.0
        b.run(60)
        out, end = [x[2] for x in b.trace()], (b.h("nStep"), b.q("Reason"), b.get("Grp"))
        b.notes[what] = str((rnd(min(out)), rnd(max(out)), end, b.h("Fresh")))
        if not all(math.isfinite(x) and lo <= x <= hi for x in out) or end != (9, 24, 0) or b.h("Fresh"):
            bad.append(f"{what}: output {rnd(min(out))} to {rnd(max(out))}, step, reason, lock {end}, result {b.h('Fresh')}")
    b.check("output, end, result", bad, [])
    b.done()


def test_3_M11(p):
    b = Bench(p, 3, "M11", "the Id of the loop changed in the test, then a step flag, or the flag 'a test runs', written: the group lock is free afterwards", A)
    bad = []
    for n, v in (("Seq.Swinging", False), ("Live", False)):
        b.cold()
        b.run(20)
        b.relay()
        b.put("Par.Tune.Id", 77)
        for x in (("._x", ".x") if n != "Live" else ("",)):
            b.put(b.Q + n + x, v)
        b.run(5)
        if b.get("Grp") or b.h("Live") or b.q("Reason") != 24:
            bad.append(f"{n}: lock {b.get('Grp')}, test {b.h('Live')}, reason {b.q('Reason')}")
    b.check("lock, test, reason", bad, [])
    b.done()


LATE = 1.0    # s behind the write until the value must be in force, as the reading computer sees it, its own waiting for an answer included; fixed before the first run


def test_6_M12(p):
    b = Bench(p, 6, "M12", "mode button and typed values, written while the block works all the time: each one must count, within 1 s", A)
    b.run(20)
    b.put("RunTo", b.get("MT") + 1e7)                        # the copy runs 8 ms of every cycle: many writes fall into a call
    lost, late, n, end, keys = {}, [], 0, time.monotonic() + 40, ("OpMode", "Kp", "Ti")
    while time.monotonic() < end:
        n += 1
        want = {"OpMode": 1 + n % 2, "Kp": 2.0 + n % 2, "Ti": 100.0 + n % 2}
        wrote, came, wait = {}, {}, 0.0
        for k in keys:
            b.put("H." + k, want[k])
            wrote[k] = time.monotonic()
        # nothing is written again before it is known what became of it: in force in time, in force later, or not at all
        while (miss := [k for k in keys if k not in came]) and time.monotonic() - wrote["Ti"] < 3.0:
            for k in miss:
                t = time.monotonic()
                got = b.c(k)
                wait = max(wait, time.monotonic() - t)
                if got == want[k]:
                    came[k] = time.monotonic() - wrote[k]
        for k in keys:
            if k not in came:
                what = "LOST: not in force after 3 s"
            elif came[k] > LATE:
                what = f"LOST: in force after {came[k]:.2f} s, over the limit of {LATE:g} s"
            elif came[k] > 0.3:
                what = f"late: in force after {came[k]:.2f} s"
            else:
                continue
            late.append(f"round {n}, {k}, {what}; longest wait for one answer {wait:.2f} s")
            if what[0] == "L":
                lost[k] = lost.get(k, 0) + 1
                b.put("H." + k, want[k])
    b.put("RunTo", b.get("MT"))
    b.notes.update({"rounds": n, "lost": lost or "none", "later than 0.3 s": late or "none"})
    print("".join(f"   {x}\n" for x in late), end="")
    b.check("rounds", n, 100, 1e9)
    b.check("lost", lost, {})
    b.done()


# W2: a client's write at a chosen line inside of the call in which the operator applies, undoes or types. The blocks are the copies in src/75_act.st
PINS = {1: "Pid.Kp", 2: "Pid.Ti", 3: "Pid.Td", 4: "PBand", 5: "BTi"}
FIELD = {1: "Kp", 2: "Ti", 3: "Td", 4: "Kp", 5: "Ti"}
START = {1: 2.0, 2: 100.0, 3: 1.0, 4: 40.0, 5: 100.0}
CLIENT = {1: 7.0, 2: 700.0, 3: 7.0, 4: 70.0, 5: 700.0}
TYPED = {1: 3.0, 2: 200.0, 3: 2.0, 4: 100.0 / 3.0, 5: 200.0}      # the band is typed as a gain of 3
RESULT = dict(rKu=2.63, rTu=19.8, rAmp=4.86, rHz=0.5, rDz=0.0, rLag=3.0, rSpan=100.0, xDir=False, xValid=True, xFresh=True)
OLD = dict(rOldKp=4.0, rOldTi=250.0, rOldTd=3.0, rOldSpan=100.0, xOldDir=False, xOld=True)


def act(p, do, block, typ=0, at=0, pin=0, same=False):
    """one act; gives what stands in the pins of that block when the tuner returns, and what the operator meant"""
    mine, h, k = (4, 5) if block == 2 else (1, 2, 3), f"Act.H[{block}].", f"Act.Keep[{block}]."

    def go():
        p.write("Act.Go", True)
        p.wait("Act.Go", False, 5)
    p.write("Act.nAt", 0)
    for q, v in START.items():
        p.write("Act." + PINS[q], v)
    p.write(k + "xFresh", False)
    p.write(k + "xOld", False)
    p.write(h + "Rule", 4 - block)
    go()
    go()
    for n, v in {"Apply": RESULT, "Undo": OLD}.get(do, {}).items():
        p.write(k + n, v)
    if same:                                                  # the proposed gain is in force already
        go()
        p.write("Act." + PINS[mine[0]], p.get(h + ("PKp" if block == 1 else "PPBand")))
        go()
    if do:
        p.write(h + "Op" + do, True)
    if typ:
        p.write(h + FIELD[typ], 3.0 if typ == 4 else TYPED[typ])
    held, hits = {q: p.get("Act." + PINS[q]) for q in mine}, p.get("Act.nHit")
    if pin:
        p.write("Act.nPin", pin)
        p.write("Act.rVal", CLIENT[pin])
        p.write("Act.nAt", at)
    go()
    p.write("Act.nAt", 0)
    see, wrote = {q: p.get(f"Act.See[{q}]") for q in mine}, p.get(f"Act.Wr[{block}]")
    if p.get("Act.nHit") - hits != bool(pin) or wrote != bool(do):
        raise Fail(f"{do or 'no act'}, pin {pin}: the hook or the tuner did not write: this row judges nothing")
    want = {q: p.get(f"Act.W[{q}]") for q in mine} if wrote else {**held, **({typ: TYPED[typ]} if typ else {})}
    if wrote and not same and any(abs(want[q] - held[q]) <= 1e-3 * abs(held[q]) for q in mine):
        raise Fail(f"{do}: nothing to see")
    return see, want


def test_9_W2(p):
    def blk(q):
        return 1 + (q > 3)
    rows, five = [], range(1, 6)                              # letter, what, pins that must hold the client's number, the act
    rows += [("A", f"{d}, client writes {PINS[q]} before the tuner does", (), dict(do=d, block=blk(q), at=2, pin=q)) for d in ("Apply", "Undo") for q in five]
    rows += [("A", f"{PINS[q]} typed, client writes it before the tuner does", (), dict(do="", block=blk(q), typ=q, at=1, pin=q)) for q in five]
    rows += [("B", f"Apply of the {PINS[q]} in force, client writes it", (), dict(do="Apply", block=blk(q), at=2, pin=q, same=True)) for q in (1, 4)]
    rows += [("C", f"{d}, no client, {('LibTune', 'FB_TuneBand')[b - 1]}", (), dict(do=d, block=b)) for d in ("Apply", "Undo") for b in (1, 2)]
    rows += [("C", f"{PINS[q]} typed, no client", (), dict(do="", block=blk(q), typ=q)) for q in five]
    rows += [("D", f"Apply, client writes {PINS[q]} after the tuner", (q,), dict(do="Apply", block=blk(q), at=3, pin=q)) for q in five]
    rows += [("E", f"{PINS[t]} typed, client writes {PINS[q]}", (q,), dict(do="", block=blk(q), typ=t, at=1, pin=q)) for t, q in ((1, 2), (2, 1), (4, 5), (5, 4))]
    rows += [("F", f"no act, client writes {PINS[q]}", (q,), dict(do="", block=blk(q), at=2, pin=q)) for q in five]
    checks = []
    for g, name, client, how in rows:
        see, want = act(p, **how)
        want.update({q: CLIENT[q] for q in client})
        ok = all(abs(see[q] - want[q]) <= 1e-5 * max(abs(want[q]), 1.0) for q in want)
        checks.append({"check": f"{g}: {name}", "got": {PINS[q]: rnd(v) for q, v in see.items()}, "expected": {PINS[q]: rnd(v) for q, v in want.items()}, "ok": ok})
    bad = [c["check"] for c in checks if not c["ok"]]
    print("@W2 " + json.dumps({"test": "W2", "what": "a client's write placed inside of the call in which the operator applies, undoes or types: the operator's number stands in every pin that the act writes", "bench": BENCH, "pass": not bad, "checks": checks}))
    if bad:
        raise Fail(f"{len(bad)} of {len(rows)} rows wrong: " + "; ".join(bad))
