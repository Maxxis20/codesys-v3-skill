"""What all tests of the batch mixer use. All times are plant time. The lanes 1 to 4 are separate copies of the unit with its plant (RIGS.X), each with its
own clock: a copy runs until RunTo and stands still, so what a test reads there does not move. What happened in between comes from the event log and the
recorder of the PLC."""
import json
import math
import sys
import time

Fail = getattr(sys.modules["__main__"], "Failed", AssertionError)
START, HOLD, RESTART, STOP, ABORT, RESET, ACK, ACCEPT, NEWSET, INVESSEL, SCALEWRONG = range(1, 12)
IDLE, RUNNING, HOLDING, HELD, RESTARTING, COMPLETE, STOPPING, STOPPED, ABORTING, ABORTED = range(10)
BIT = dict(CA=0, FA=1, CB=2, FB=3, FC=4, Out=5, Pump=6, Ag=7, Steam=8, Heat=9, Cool=10, Sup=11, SupPump=12, Ret=13, RetPump=14, R1=15, R2=16)
NAN, INF = float("nan"), float("inf")


def rnd(v):
    if isinstance(v, float):
        return round(v, 3) if math.isfinite(v) else str(v)
    return [rnd(x) for x in v] if isinstance(v, (list, tuple)) else v



def beside(got, twin):
    """[most above the twin, most below it]: a size alone does not say whether it was too hot or too cold"""
    d = [a - b for a, b in zip(got, twin)]
    return [max(0.0, *d), min(0.0, *d)]


class Rig:
    def __init__(self, p, lane, name, text, cold=True):
        self.p, self.lane, self.b, self.name, self.text = p, lane, f"RIGS.X[{lane}]", name, text
        self.checks, self.notes, self.t0 = [], [], time.monotonic()
        if cold:
            self.w("Cold", True)
            p.wait(self.b + ".Cold", False, 10)
            self.run(3)

    def w(self, name, value):
        self.p.write(f"{self.b}.{name}", value)

    def g(self, name):
        return self.p.get(f"{self.b}.{name}")

    @property
    def t(self):
        return self.g("Clock.Tm.MT")

    def run(self, secs):
        to = round(self.t + secs, 1)
        self.w("Clock.RunTo", to)
        last, seen = -1.0, time.monotonic()
        while (now := self.t) < to - 0.05:
            if now != last:
                last, seen = now, time.monotonic()
            if time.monotonic() - seen > 10:
                raise Fail(f"no pass for 10 s at {now:.1f} s, wanted {to:.1f}: is the PLC in run?")
            time.sleep(0.02)

    def until(self, cond, most, step=1.0):
        """run in steps until cond(); the plant time it took, or None"""
        t0 = self.t
        while not cond():
            if self.t - t0 >= most:
                return None
            self.run(step)
        return self.t - t0

    def cmd(self, phase, c):
        self.w(f"U.{phase}.Ph.OpCmd", c)
        self.run(0.1)

    def state(self, phase):
        return self.g(f"U.{phase}.Ph.State")

    def ph(self, phase, *names):
        return [self.g(f"U.{phase}.Ph.{n}") for n in names]

    def start(self, phase, *par):
        for i, v in enumerate(par, 1):
            self.w(f"U.{phase}.Ph.P{i}", float(v))
        self.cmd(phase, START)

    def to_idle(self, phase):
        self.cmd(phase, ACK)
        self.cmd(phase, RESET)

    def ring(self, base, n, size, *arrays):
        a = [self.g(f"{base}.{x}") for x in arrays]
        return [tuple(x[i % size] for x in a) for i in range(max(0, n - size), n)]

    def events(self, since=0.0, src=None, code=None):
        """[(time, source, code, value, second value)], the oldest first"""
        a = self.ring("U.Evt", self.g("U.Evt.N"), 200, "aMT", "aSrc", "aCode", "aVal", "aVal2")
        return [e for e in a if e[0] >= since and (src is None or e[1] == src) and (code is None or e[2] == code)]

    def entered(self, src, state, since=0.0):
        """time at which a phase entered a state for the first time since, or None"""
        return next((e[0] for e in self.events(since, src, 1) if e[3] == state), None)

    def rec(self):
        b = f"RIGS.Rec[{self.lane}]."
        n = self.p.get(b + "N")
        t, m, kg = (self.p.get(b + x) for x in ("aTime", "aM", "aKg"))
        return [(t[i % 2000], {k for k, v in BIT.items() if m[i % 2000] >> v & 1}, kg[i % 2000]) for i in range(max(0, n - 2000), n)]

    def off_after(self, bits, since):
        """time from since until none of the outputs is on, for good"""
        last, a = 0.0, self.rec()
        for x, y in zip(a, a[1:] + [(1e12, set(), 0)]):
            if x[1] & set(bits) and y[0] > since:
                last = y[0] - since
        return last

    def check(self, what, want, got, ok):
        self.checks.append({"check": what, "expected": want, "got": rnd(got), "ok": bool(ok)})

    def near(self, what, got, want, tol):
        self.check(what, f"{want:g} +- {tol:g}", got, math.isfinite(got) and abs(got - want) <= tol)

    def same(self, what, got, want):
        self.check(what, str(want), got, got == want)

    def done(self):
        r = {"test": self.name, "what": self.text, "pass": all(c["ok"] for c in self.checks), "plant_s": round(self.t), "checks": self.checks, "notes": self.notes}
        print("@" + self.name + " " + json.dumps(r), flush=True)
        bad = [c for c in self.checks if not c["ok"]]
        if bad:
            raise Fail("; ".join(f"{c['check']}: {c['got']}, expected {c['expected']}" for c in bad))
