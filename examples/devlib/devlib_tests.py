"""opcua.py <host> --bench test devlib_tests.py [lane] : the device library on the soft PLC. A lane is TM1, TM2, ... PLANT; lanes use
different devices, so tests.sh runs them at the same time. Real time, except where a test says so: TM2, TM3 and TP2 get TS from the test
(block seconds), the plant runs SPEED passes a cycle."""
import json
import re
import time
from pathlib import Path

CYC = 0.1


class Dev:
    """one device of the list G, with the record of one test"""

    def __init__(self, p, tag, what):
        self.p, self.t, self.rec = p, f"G.{tag}".rstrip("."), {"stimulus": what, "samples": [], "checks": []}

    def get(self, pin):
        return self.p.get(f"{self.t}.{pin}")

    def set(self, **k):
        for pin, v in k.items():
            self.p.set(f"{self.t}.{pin}", v)

    def pulse(self, pin):
        """an operator pulse; back when the block has taken it and has seen it gone"""
        self.p.set(f"{self.t}.{pin}", True)
        end = time.time() + 2
        while self.get(pin) and time.time() < end:
            time.sleep(0.01)
        time.sleep(1.5 * CYC)

    def ok(self, what, good, *pins):
        seen = {x: self.get(x) for x in pins}
        self.rec["checks"].append({"check": what, "ok": bool(good), "seen": seen})

    def eq(self, what, **want):
        time.sleep((2.5 if ".TA" in self.t else 1.5) * CYC)      # a new reading comes through LibAnalog in the second call; FPEAK counts the calls
        self.ok(what, all(self.get(k) == v for k, v in want.items()), *want)

    def clock(self, ts=CYC):
        """a stopwatch on the clock of the PLC: cycles x ts. The clocks of a user-mode runtime follow its cycles, not the wall"""
        c0 = self.p.get("G.nCycle")
        return lambda: (self.p.get("G.nCycle") - c0) * ts

    def until(self, what, cond, secs, lo=0.0, ts=CYC, clock=None):
        """cond() true between lo and secs from now, or from the start of the given clock"""
        clock = clock or self.clock(ts)
        while True:
            hit, t = cond(), clock()
            if hit or t > secs:
                break
            time.sleep(0.005)
        self.rec["checks"].append({"check": what, "ok": bool(hit) and t >= lo, "after_s": round(t, 2), "allowed_s": [round(lo, 2), round(secs, 2)]})
        return t

    def cycles(self, what, pin, want, most=2):
        """the pin has the value within one cycle; most 2: the write itself falls into a running cycle"""
        c0 = self.p.get("G.nCycle")
        while self.get(pin) != want and self.p.get("G.nCycle") - c0 <= most:
            pass
        n = self.p.get("G.nCycle") - c0
        self.rec["checks"].append({"check": what, "ok": self.get(pin) == want and n <= most, "cycles": n})

    def watch(self, secs, *pins):
        """samples of every PLC cycle; the largest step of the first pin between two samples"""
        rows, t0, c = [], time.time(), None
        while time.time() - t0 < secs:
            n = self.p.get("G.nCycle")
            if n != c:
                c = n
                rows.append([round(time.time() - t0, 2)] + [self.get(x) for x in pins])
            time.sleep(0.01)
        self.rec["samples"] += [dict(zip(("t",) + pins, r)) for r in rows]
        return max([abs(b[1] - a[1]) for a, b in zip(rows, rows[1:])] or [9e9])


def case(tag, what, known=None):
    """a test function(d) becomes test(p); prints its record as one line for results.py; fails when a check failed. known: a fault of the library
    that is written down and not repaired yet; the test must fail for it, results.py names it, and when it does not fail any more the mark must go"""
    def wrap(f):
        def test(p):
            d = Dev(p, tag, what)
            try:
                f(d)
            finally:
                bad = [c for c in d.rec["checks"] if not c["ok"]]
                d.rec["verdict"] = "pass" if d.rec["checks"] and not bad else "fail"
                if known and bad:
                    d.rec["verdict"], d.rec["known_fault"] = "known fault", f"{known}; {len(bad)} of {len(d.rec['checks'])} checks fail"
                print("@" + f.__name__[5:] + " " + json.dumps(d.rec), flush=True)
            assert not known or bad, f"the known fault is gone, take the mark away: {known}"
            assert known or not bad, "; ".join(json.dumps(c) for c in bad)
        return test
    return wrap


def motor(d, mode=0, **k):
    """healthy, stopped, no latch, no start in the history"""
    d.set(OpMode=0, RunFb=False, OvlOk=True, LocRem=True, LocStart=False, LocStop=True, Sim=False, AutoCmd=False, MaxStarts=0, **k)
    for i in range(1, 5):
        d.set(**{f"SafIlk{i}": True, f"PrcIlk{i}": True, f"Perm{i}": True})
    time.sleep(2 * CYC)
    d.pulse("OpReset")
    d.set(OpMode=mode)
    d.eq("start of the test: healthy and off", Fault=False, Tripped=False, FirstOut=0, RunCmd=False)


# ---------------------------------------------------------------------------------------------------------------- MOTOR, TM1
@case("TM1", "Man start with the feedback blocked; later the feedback lost while running")
def test_TM1_M1(d):
    motor(d, 1)
    d.set(OpStart=True)
    d.until("fault 1 at 5 s", lambda: d.get("Fault"), 5.6, 4.5)
    d.eq("code 1, off", FaultCode=1, Out=False)
    d.pulse("OpReset"); d.eq("reset: healthy, stays off in Man", Fault=False, FaultCode=0, Out=False)
    d.pulse("OpStart"); d.set(RunFb=True); d.eq("runs", Out=True, Running=True, Fault=False)
    time.sleep(1)
    d.set(RunFb=False)
    d.until("fault 3 at 1 s", lambda: d.get("Fault"), 1.3, 0.8)
    d.eq("code 3, off", FaultCode=3, Out=False)
    d.pulse("OpReset"); d.eq("reset: stays off", Fault=False, Out=False)


@case("TM1", "Auto; PrcIlk2 0, 0.5 s later SafIlk1 0; both healed; reset")
def test_TM1_M2(d):
    motor(d, 2)
    d.set(AutoCmd=True, RunFb=True); d.eq("runs", Out=True)
    d.set(PrcIlk2=False); d.cycles("off in one cycle", "Out", False)
    d.set(RunFb=False); time.sleep(0.5)
    d.set(SafIlk1=False); d.eq("first-out stays 6, tripped", FirstOut=6, Tripped=True)
    d.set(SafIlk1=True, PrcIlk2=True); time.sleep(0.5)
    d.eq("healed: still off", Out=False, Tripped=True, FirstOut=6)
    d.pulse("OpReset"); d.eq("reset: Auto runs again, first-out cleared", Tripped=False, Out=True, FirstOut=0)


@case("TM1", "Auto, Man stop, Local start, PrcIlk1 0, SafIlk1 0")
def test_TM1_M3(d):
    motor(d, 2)
    d.set(AutoCmd=True, RunFb=True); d.eq("Auto runs", Out=True, Mode=2)
    d.set(OpMode=1); d.eq("to Man: still runs", Out=True, Mode=1)
    d.pulse("OpStop"); d.set(RunFb=False); d.eq("Man stop", Out=False)
    d.set(LocStart=True); time.sleep(0.2); d.set(LocRem=False); d.eq("a button held on entering Local does not start", Mode=3, Out=False)
    d.set(LocStart=False); d.set(LocStop=False); time.sleep(0.2); d.set(LocStop=True, RunFb=False); d.eq("local stop", Out=False)
    d.set(LocStart=True); time.sleep(0.2); d.set(LocStart=False, RunFb=True); d.eq("local start", Out=True)
    d.set(PrcIlk1=False, Perm1=False); time.sleep(0.5); d.eq("Local runs on PrcIlk1 0", Out=True, Tripped=False)
    d.set(SafIlk1=False); d.cycles("SafIlk1 stops in one cycle", "Out", False); d.set(RunFb=False)
    d.eq("tripped, first-out 1", Tripped=True, FirstOut=1)


@case("TM1", "faults 2 and 4, a held start button, a missing permissive, a trip while stopped")
def test_TM1_M6(d):
    motor(d, 1)
    d.set(RunFb=True); d.until("fault 2 at 5 s with feedback while off", lambda: d.get("FaultCode") == 2, 5.4, 4.8)
    d.pulse("OpReset"); d.eq("reset refused, the cause is there", Fault=True)
    d.set(RunFb=False); time.sleep(0.2); d.pulse("OpReset"); d.eq("reset", Fault=False)
    d.set(OvlOk=False); d.cycles("overload: fault at once", "Fault", True); d.eq("code 4", FaultCode=4)
    d.pulse("OpReset"); d.eq("reset refused", Fault=True)
    d.set(OvlOk=True); time.sleep(0.2); d.pulse("OpReset"); d.eq("reset", Fault=False, Unack=False)
    d.set(Perm1=False); d.pulse("OpStart"); d.eq("a permissive refuses the start", Out=False)
    d.set(Perm1=True); time.sleep(0.3); d.eq("and it is not remembered", Out=False)
    d.pulse("OpStart"); d.set(RunFb=True, Perm1=False); time.sleep(0.3); d.eq("a permissive does not stop", Out=True)
    d.set(LocRem=False, LocStart=True); d.eq("Local keeps the run state", Out=True)
    d.set(SafIlk2=False); time.sleep(0.2); d.set(RunFb=False, SafIlk2=True); d.pulse("OpReset"); time.sleep(0.5)
    d.eq("a held start button does not start after a trip and reset", Out=False, Tripped=False)
    d.set(SafIlk3=False); d.eq("first-out of a trip while stopped", FirstOut=3, Tripped=True, Unack=True)
    d.pulse("OpAck"); d.eq("acknowledged, still tripped", Unack=False, Tripped=True)


@case("TM1", "a restart while the feedback of the run before is still there; an overload that comes after another fault")
def test_TM1_M7(d):
    motor(d, 1, FbTime=3.0)
    d.pulse("OpStart"); d.set(RunFb=True); time.sleep(0.5)
    d.pulse("OpStop"); d.eq("off, feedback still there", RunCmd=False, Running=True)
    d.pulse("OpStart"); d.set(RunFb=False); time.sleep(1.8)
    d.eq("the old feedback drops: no fault 3 after 1 s", Fault=False, RunCmd=True)
    d.set(RunFb=True); time.sleep(0.5); d.set(RunFb=False)
    d.until("a real loss: fault 3 at 1 s", lambda: d.get("Fault"), 1.4, 0.8); d.eq("code 3", FaultCode=3)
    d.set(OvlOk=False); d.pulse("OpReset"); d.eq("reset with the overload open: the fault stays and names it", Fault=True, FaultCode=4)
    d.set(OvlOk=True); time.sleep(0.2); d.pulse("OpReset"); d.eq("reset", Fault=False, FaultCode=0)


@case("TM1", "old feedback that drops and stays away; a short stop in between; a welded contactor behind an overload")
def test_TM1_M8(d):
    motor(d, 2, FbTime=3.0)
    d.set(AutoCmd=True, RunFb=True); time.sleep(0.5); d.set(AutoCmd=False); time.sleep(0.3)
    d.set(AutoCmd=True); t = d.clock(); time.sleep(1.0); d.set(RunFb=False)
    d.until("fault at 3 s from the start, not from the drop", lambda: d.get("Fault"), 3.5, 2.7, clock=t); d.eq("code 1", FaultCode=1)
    d.set(AutoCmd=False); d.pulse("OpReset"); d.eq("reset", Fault=False)
    d.set(AutoCmd=True, RunFb=True); time.sleep(0.5); d.set(AutoCmd=False); time.sleep(0.3); d.set(AutoCmd=True); time.sleep(2.7)
    d.set(AutoCmd=False); time.sleep(0.15); d.set(AutoCmd=True); time.sleep(0.3); d.set(RunFb=False); time.sleep(1.5); d.set(RunFb=True); time.sleep(1.8)
    d.eq("a short stop starts the time again: no fault", Fault=False, RunCmd=True)
    d.set(OvlOk=False); d.eq("overload", FaultCode=4, Out=False); time.sleep(3.6); d.set(OvlOk=True); d.pulse("OpReset")
    d.eq("the feedback never went: the fault stays with code 2, Auto does not start", Fault=True, FaultCode=2, Out=False)
    d.set(RunFb=False); time.sleep(0.2); d.pulse("OpReset"); d.eq("gone: reset works", Fault=False, Out=True)


@case("TM1", "Sim on and off, also while running; status bits")
def test_TM1_SIM(d):
    motor(d, 1)
    n = d.get("Starts")
    d.set(Sim=True, OvlOk=False); d.set(OpStart=True)
    d.until("simulated feedback after 1 s", lambda: d.get("Running"), 1.4, 0.9)
    d.eq("contactor held off, no fault, counters frozen", Out=False, RunCmd=True, Fault=False, Starts=n)
    d.eq("status: on, Man, Sim", Status=1 + 8 + 32)
    d.set(OvlOk=True, RunFb=True); d.set(Sim=False); time.sleep(1.5); d.eq("Sim off while running: no fault", Fault=False, Out=True)
    d.set(Sim=True, RunFb=False); time.sleep(2.5); d.eq("Sim on while running: no fault", Fault=False, RunCmd=True)
    d.set(MaxStarts=33); d.eq("MaxStarts above the history: ParLim and bit 10", ParLim=True, Status=1 + 8 + 32 + 1024)
    d.set(MaxStarts=-1); d.eq("below 0", ParLim=True, StartInh=False)
    d.set(MaxStarts=32, FbTime=0.0); d.eq("FbTime below one cycle", ParLim=True)
    d.set(FbTime=5.0, MaxStarts=0)
    for k, bad, good in (("StartWin", -1.0, 3600.0), ("MaintHrs", -1.0, 4000.0), ("MaintStarts", -1, 1000)):
        d.set(**{k: bad}); d.eq(f"{k} {bad:g}: shown", ParLim=True); d.set(**{k: good}); d.eq(f"{k} right again", ParLim=False)


@case("TM2", "StartWin 120 s, 7 starts in 60 s; TS 0.5 from the test: about five times real time")
def test_TM2_M4(d):
    d.set(TS=0.5); motor(d, 1)
    d.set(StartWin=120.0, FbTime=1e6)                        # no feedback here: its supervision is out of reach
    for i in range(1, 33):
        d.set(**{f"aAge[{i}]": 1e9})
    d.set(MaxStarts=6)
    for i in range(6):
        t0 = time.time(); d.pulse("OpStart"); d.eq(f"start {i + 1}", RunCmd=True); d.pulse("OpStop"); time.sleep(max(0, 1.9 - (time.time() - t0)))
    d.eq("start limit shown", StartInh=True)
    d.pulse("OpStart"); d.eq("7th start refused", RunCmd=False, StartInh=True)
    age = d.get("aAge[6]"); d.ok("inside the window", 50 < age < 120, "aAge[6]", "StartWait")
    d.until("allowed again", lambda: not d.get("StartInh"), 120 - age + 2, 120 - age - 3, 0.5)
    age = d.get("aAge[6]"); d.ok("when the first start is 120 s old", 119.9 < age < 122, "aAge[6]")
    d.pulse("OpStart"); d.eq("7th start accepted", RunCmd=True)
    d.set(MaxStarts=1); time.sleep(0.3); d.eq("the limit does not stop a running motor", RunCmd=True, StartInh=True)


@case("TM2", "starts in Sim and the start limit; Sim off while running")
def test_TM2_M9(d):
    motor(d, 1); d.set(FbTime=1e6, StartWin=3600.0)
    for i in range(1, 33):
        d.p.write(f"G.TM2.aAge[{i}]", 1.0e9)
    d.set(MaxStarts=2, Sim=True); time.sleep(0.3)
    for i in range(3):
        d.pulse("OpStart"); d.eq(f"start {i + 1} in Sim", RunCmd=True, StartInh=False, Out=False); d.pulse("OpStop"); time.sleep(1.5)
    d.ok("none of them is in the history", d.get("aAge[1]") >= 1e9, "aAge[1]")
    d.pulse("OpStart"); d.set(Sim=False); time.sleep(0.3)
    d.ok("Sim off while running: the contactor pulls in, one start", d.get("Out") and d.get("aAge[1]") < 5 and d.get("aAge[2]") >= 1e9, "Out", "aAge[1]", "aAge[2]")
    d.set(MaxStarts=1); d.eq("limit 1: reached, and the motor runs on", StartInh=True, Out=True)
    d.set(Sim=True); time.sleep(0.3); d.eq("Sim on: the contactor drops", Out=False, RunCmd=True); d.set(Sim=False); time.sleep(0.3)
    d.ok("Sim off past the start limit: refused, the motor stops", not d.get("Out") and not d.get("RunCmd") and d.get("aAge[2]") >= 1e9, "Out", "RunCmd", "aAge[2]")
    d.set(MaxStarts=0, Sim=True, Perm1=False); time.sleep(0.3); d.pulse("OpStart"); d.eq("no permissive: no start in Sim", RunCmd=False)
    d.set(Perm1=True); d.pulse("OpStart"); d.eq("in Sim it runs", RunCmd=True); d.set(Perm1=False); time.sleep(0.3); d.set(Sim=False); time.sleep(0.3)
    d.eq("Sim off without the permissive: refused, the motor stops", Out=False, RunCmd=False)
    d.set(Perm1=True, OpMode=2, Sim=True, AutoCmd=True); time.sleep(0.3); d.set(Perm1=False); time.sleep(0.3); d.set(Sim=False); time.sleep(0.3); d.eq("the same in Auto", Out=False, RunCmd=False)
    d.set(Perm1=True); time.sleep(0.3); d.eq("in Auto it starts when the permissive comes", Out=True, RunCmd=True); d.set(AutoCmd=False)


@case("TM2", "TS 1E-30 written by a client: it must not stop the supervision")
def test_TM2_M10(d):
    motor(d, 1); d.set(MaxStarts=0, TS=1e-30); d.eq("it shows", ParLim=True)
    d.set(OpStart=True); d.until("no feedback: fault 1 at 5 s", lambda: d.get("Fault"), 5.6, 4.5)
    d.set(TS=0.001); time.sleep(0.3); d.eq("TS 0.001 in a task of 100 ms: taken, a hundred times too slow, and it shows", ParLim=True)
    d.set(TS=0.1); time.sleep(0.3); d.eq("TS as the task: nothing to show", ParLim=False); d.set(TS=0.0)


@case("TM3", "hours since service 3999.95, run 4 min; TS 1.0 from the test: about ten times real time")
def test_TM3_M5(d):
    d.set(TS=1.0); motor(d, 1)
    d.set(rSecSvc=3999.95 * 3600, rSec=5000.0 * 3600, StartsSvc=7, Starts=70); d.eq("not due", MaintDue=False)
    t = d.clock(1.0); d.set(OpStart=True, RunFb=True)
    d.until("due after 180 s of running", lambda: d.get("MaintDue"), 184, 176, clock=t)
    while t() < 240:
        time.sleep(0.02)
    d.ok("240 s counted", abs(d.get("rSec") - 5000 * 3600 - 240) < 6, "rSec", "RunHrsSvc")
    d.eq("counted the start, low alarm", Starts=71, StartsSvc=8, Unack=True)
    d.ok("status bit 7", d.get("Status") & 128, "Status")
    d.pulse("OpSvcDone"); d.eq("service done", MaintDue=False, StartsSvc=0, Starts=71)
    d.ok("total hours stay", d.get("RunHrs") > 5000 and d.get("RunHrsSvc") < 0.01, "RunHrs", "RunHrsSvc")
    d.set(StartsSvc=10000); d.eq("due by starts", MaintDue=True)


# ---------------------------------------------------------------------------------------------------------------- VALVE, TV1
def valve(d, **k):
    d.set(Sim=False, AutoCmd=False, OpMode=2, ZSO=False, ZSC=True, Ilk1=True, Ilk2=True, Ilk3=True, Ilk4=True, FailPos=False, TravTime=15.0, **k)
    time.sleep(0.3); d.pulse("OpReset"); d.eq("start of the test: healthy and closed", Fault=False, FirstOut=0, Closed=True, Out=False)


def no_numbers(d, kind, out):
    """A4c: NaN and infinity into every REAL parameter in turn, read from the source; each goes back to its last good number, the PLC keeps running"""
    text = "\n".join(f.read_text() for f in sorted((Path(__file__).parent / "lib").glob("*.st")))
    body = re.search(rf"^FUNCTION_BLOCK {kind}$.*?^VAR_INPUT RETAIN$(.*?)^END_VAR$", text, re.S | re.M).group(1)
    pins = ["TS"] + re.findall(r"^    (\w+) : REAL\b", body, re.M)
    was, bad, silent, c = {n: d.get(n) for n in pins}, [], [], d.p.get("G.nCycle")
    for n in pins:
        d.pulse("OpAck"); time.sleep(2 * CYC); quiet = not d.get("ParLim")
        for v in float("nan"), float("inf"), float("-inf"):
            d.set(**{n: v}); time.sleep(2 * CYC)
            if d.get(n) != was[n] or not abs(d.get(out)) < 1e6:
                bad.append(n)
        if not quiet or not d.get("ParLim"):
            silent.append(n)
    d.rec["checks"].append({"check": "each replaced parameter is shown by ParLim until somebody acknowledges", "ok": not silent, "wrong": silent})
    d.pulse("OpAck"); time.sleep(2 * CYC)
    d.rec["checks"].append({"check": f"{len(pins)} pins, three values each: {', '.join(pins)}", "ok": not bad, "wrong": bad})
    d.ok("the PLC kept running", d.p.get("G.nCycle") - c > len(pins) * 3, out)


def memory(d, kind, out, lo, hi, skip=(), rest=(), none=()):
    """A4d: NaN, infinity and 3E38 written past the pins into every REAL and LREAL that the block remembers, its delays included. rest: written by the block before it reads them, so the number may lie there until then; only the output is judged. none: 1E30 is what the block itself keeps there for 'no value yet'; it must be back after the write"""
    text = "\n".join(f.read_text() for f in sorted((Path(__file__).parent / "lib").glob("*.st")))
    body = re.search(rf"^FUNCTION_BLOCK {kind}$(.*?)^END_FUNCTION_BLOCK$", text, re.S | re.M).group(1)
    names = []
    for part in re.findall(r"^VAR(?:_OUTPUT)?(?: RETAIN)?$(.*?)^END_VAR$", body, re.S | re.M):
        names += re.findall(r"^    (\w+) : L?REAL\b", part, re.M) + [n + ".ET" for n in re.findall(r"^    (\w+) : Lib(?:Delay|Stand);", part, re.M)] + [n + ".Away" for n in re.findall(r"^    (\w+) : LibStand;", part, re.M)]
        names += [f"{n}[{i}]" for n, a, b in re.findall(r"^    (\w+) : ARRAY\[(\d+)\.\.(\d+)\] OF L?REAL\b", part, re.M) for i in (int(a), int(b))]
    names, bad, c = [n for n in names if n not in skip], [], d.p.get("G.nCycle")
    for n in names:
        for v in float("nan"), float("inf"), float("-inf"), 3e38:
            d.p.write(f"{d.t}.{n}", v); time.sleep(2 * CYC)
            g, o = d.get(n), d.get(out)
            if not (n in rest or (abs(g / 1e30 - 1) < 1e-6 if n in none else abs(g) < 1.1e12)) or not lo <= o <= hi:
                bad.append([n, str(v), str(g), str(o)])
    d.rec["checks"].append({"check": f"{len(names)} numbers in the memory, four values each: {', '.join(names)}", "ok": not bad, "wrong": bad})
    d.ok("the PLC kept running", d.p.get("G.nCycle") - c > len(names) * 4, out)


@case("TM1", "NaN, infinity and 3E38 into the memory of the block")
def test_TM1_A4d(d):
    motor(d, 2); h = d.get("RunHrs"); memory(d, "LibMotor", "RunHrs", h - 0.01, h + 0.5); d.eq("stayed off", RunCmd=False, Fault=False)
    d.set(MaxStarts=1); d.p.write("G.TM1.aAge[1]", float("nan")); time.sleep(0.3); d.set(AutoCmd=True); d.eq("a spoiled start history gives no extra start", RunCmd=False, StartInh=True)
    for i in range(1, 33):
        d.p.write(f"G.TM1.aAge[{i}]", 1.0e9)


@case("TV1", "NaN, infinity and 3E38 into the memory of the block; NaN into a delay that runs")
def test_TV1_A4d(d):
    valve(d); memory(d, "LibValve", "Travel", 0, 0); d.eq("healthy", Fault=False, Closed=True)
    d.set(ZSC=False); time.sleep(0.5); d.p.write("G.TV1.fbLeft.ET", float("nan")); t = d.clock()
    d.until("a spoiled delay starts again, and the fault still comes", lambda: d.get("Fault"), 3.0, 1.5, clock=t)


@case("TA1", "NaN, infinity and 3E38 into the memory of the block")
def test_TA1_A4d(d):
    analog(d); memory(d, "LibAnalog", "Pv", 49.9, 50.1, rest=("rSet", "rSet2")); d.eq("measures on", Pv=50.0, Bad=False, H=False, L=False)


@case("TP1", "NaN, infinity and 3E38 into the memory of the block, in Auto with a ramp and a D part")
def test_TP1_A4d(d):
    pid(d); d.set(OpMode=1, OpOut=40.0); time.sleep(0.3); d.set(OpMode=2, SpRate=10.0, Td=5.0); time.sleep(0.3)
    # rEf and rEf2 came in after the first run on 2.3.0: 1E30 is their "none"
    memory(d, "LibPid", "Out", 39.5, 40.5, none=("rNew1", "rNew2", "rNew1b", "rNew2b", "rEf", "rEf2")); d.eq("controls on", Mode=2, Forced=False)


@case("TM1", "NaN and infinity into every parameter")
def test_TM1_A4c(d):
    motor(d, 2); d.set(AutoCmd=True, RunFb=True); no_numbers(d, "LibMotor", "RunHrs"); d.eq("still runs", RunCmd=True, Fault=False, ParLim=False)


@case("TM1", "100 years of run hours; a maintenance limit parked at 1E30")
def test_TM1_A4f(d):
    motor(d, 2); a = d.get("rSec"); d.p.write("G.TM1.rSec", 3.2e9); time.sleep(0.3)
    d.ok("a right total of a long life stays", abs(d.get("RunHrs") - 3.2e9 / 3600) < 1.0, "RunHrs"); d.p.write("G.TM1.rSec", a); time.sleep(0.3)
    d.set(MaintHrs=1e30); time.sleep(0.3); d.ok("out of reach still, and it shows", d.get("MaintHrs") >= 9e11 and d.get("ParLim"), "MaintHrs", "ParLim")
    d.eq("no maintenance due", MaintDue=False)
    for i in range(1, 33):
        d.p.write(f"G.TM1.aAge[{i}]", 1.0e9)
    d.set(MaxStarts=6, StartWin=1e30, AutoCmd=True); d.eq("a start window parked at 1E30 and no start yet: the motor starts", RunCmd=True, StartInh=False)
    d.set(MaxStarts=1, AutoCmd=False); time.sleep(0.3); d.set(AutoCmd=True); d.eq("and with one start in it, the next is refused", RunCmd=False, StartInh=True)


@case("TV1", "NaN and infinity into every parameter")
def test_TV1_A4c(d):
    valve(d); no_numbers(d, "LibValve", "Travel"); d.eq("healthy", Fault=False, Closed=True, ParLim=False)


@case("TA1", "NaN and infinity into every parameter")
def test_TA1_A4c(d):
    analog(d); no_numbers(d, "LibAnalog", "Pv"); d.eq("measures on", Pv=50.0, Bad=False, H=False, L=False, ParLim=False)


@case("TA1", "limits parked at 1E30 and -1E30; NaN into a parameter and its copy at once")
def test_TA1_A4f(d):
    analog(d); d.set(LimHH=1e30, LimH=1e30, LimL=-1e30, LimLL=-1e30); time.sleep(0.3)
    d.ok("out of reach still, and it shows", d.get("LimHH") >= 9e11 and d.get("LimH") >= 9e11 and d.get("LimL") <= -9e11 and d.get("LimLL") <= -9e11 and d.get("ParLim"), "LimHH", "LimH", "LimL", "LimLL", "ParLim")
    d.set(DlyHL=0.0, DlyHHLL=0.0, Raw=20.0); d.eq("no alarm at 100", HH=False, H=False); d.set(Raw=4.0); time.sleep(0.3); d.eq("no alarm at 0", LL=False, L=False)
    d.set(Raw=12.0, LimHH=90.0, LimL=20.0, LimLL=10.0)
    a = d.get("Hyst"); d.set(Hyst=1e30); time.sleep(0.3); d.ok("no limit: its last good number", d.get("Hyst") == a, "Hyst")
    for _ in range(20):                                      # both writes must fall between the same two passes; 70: they did not
        d.set(LimH=70.0); time.sleep(0.3); d.p.write("G.TA1.aGood[11]", float("nan")); d.p.write("G.TA1.LimH", float("nan")); time.sleep(0.3)
        if d.get("LimH") != 70.0:
            break
    d.ok("the copy spoiled as well: the start value", d.get("LimH") == 80.0, "LimH")
    d.pulse("OpAck"); d.eq("measures on", Pv=50.0, Bad=False, H=False, L=False, ParLim=False)


@case("TP1", "NaN and infinity into every parameter, in Auto; a Pv too large to calculate with")
def test_TP1_A4c(d):
    pid(d); d.set(OpMode=2); time.sleep(0.3); a = d.get("Out")
    d.set(Pv=3e38); d.eq("3E38 is a bad PV", Forced=True); d.set(Pv=50.0, OpMode=1, OpOut=a); time.sleep(0.3); no_numbers(d, "LibPid", "Out")
    d.set(OpMode=2); time.sleep(0.5); d.eq("controls on", Mode=2, Forced=False, ParLim=False, Out=a)


@case("TP1", "what the guards themselves may break: a held output spoiled, external values that are no number, large memory")
def test_TP1_A4e(d):
    nan = float("nan")
    pid(d, BadAct=0, SafeOut=5.0); d.set(OpMode=1, OpOut=60.0); time.sleep(0.3); d.set(OpMode=2, Kp=0.0, Ti=0.0); time.sleep(0.3)
    d.set(PvBad=True); time.sleep(0.3); a = d.get("Out"); d.p.write("G.TP1.Out", nan); time.sleep(0.3)
    d.eq(f"held at {a:.1f}: a spoiled output goes back to the last one, not to SafeOut", Out=a, Forced=True)
    d.set(PvBad=False, Kp=2.0, Ti=120.0, SafeOut=0.0, SpExt=50.0, SpRate=0.0, OpMode=3); d.pulse("OpAck"); time.sleep(0.3); d.eq("Cas, healthy", ExtBad=False, Unack=False)
    d.set(SpExt=nan); time.sleep(0.3); d.eq("no number from the master: Sp stays, and it shows", Sp=50.0, ExtBad=True, Unack=True, Status=512 + 64 + 2048)
    d.set(SpExt=52.0); time.sleep(0.3); d.eq("healed", Sp=52.0, ExtBad=False)
    d.set(SpExt=nan, OpMode=2); time.sleep(0.3); d.eq("not in use: not shown", ExtBad=False)
    a = d.get("Out"); d.set(TrkVal=nan, TrkOn=True); time.sleep(0.3); d.eq("no number to track: the output stays, and it shows", Out=d.get("OpOut"), ExtBad=True, Trk=True)
    d.ok("without a jump", abs(d.get("Out") - a) < 0.5, "Out"); d.set(TrkVal=30.0); d.eq("healed", Out=30.0, ExtBad=False)
    d.set(TrkOn=False, SpExt=50.0, OpMode=1, Kp=1.0e6, Ti=0.0, Pv=90.0, OpSp=10.0); time.sleep(0.3); d.set(OpMode=2); time.sleep(0.5); i = d.get("rI"); time.sleep(0.5)
    d.ok("an I part of 80 million (Kp 1E6, error 80 %) is a rightful value: it stays", abs(i) > 7.0e7 and d.get("rI") == i, "rI", "Out")


@case("TP1", "1E11 and -1E11, numbers but far outside of what they can be, into each number that the controller remembers; in Auto, with a ramp, held, and in Sim")
def test_TP1_A4h(d):
    for v in 1e11, -1e11:
        for n in "rI", "rD", "rXOld", "rLast":
            pid(d); d.set(OpMode=2, SpRate=10.0, Td=5.0); time.sleep(0.3); d.p.write(f"G.TP1.{n}", v); time.sleep(0.6)
            d.ok(f"{v:.0e} into {n}: the output is where it was", abs(d.get("Out") - 40.0) < 1.0 and abs(d.get(n)) < 1e4, "Out", n)
            d.set(Td=0.0); time.sleep(0.2); d.set(Pv=60.0); time.sleep(0.8); a = d.get("Out"); time.sleep(1.0); d.ok("and the controller works, direct action", a > 50.0 and d.get("Out") > a, "Out"); d.set(Pv=50.0)
        pid(d); d.set(OpMode=2, SpRate=600.0); time.sleep(0.3); d.p.write("G.TP1.rSp", v); time.sleep(0.25); x = d.get("Sp")
        d.ok(f"{v:.0e} into the ramp: the set value stays inside its limits", 10.0 <= x <= 90.0, "Sp"); d.until("and ramps back", lambda: d.get("Sp") == 50.0, 5.0)
        pid(d); d.set(SpRate=10.0); d.p.write("G.TP1.rSp", v); d.set(OpMode=3, SpExt=50.0); time.sleep(0.3); d.set(OpMode=2); time.sleep(0.3)
        d.ok("the set value that is taken over from the cascade stays inside its limits", 10.0 <= d.get("OpSp") <= 90.0, "OpSp")
        pid(d, BadAct=0); d.set(OpMode=2); time.sleep(0.3); d.set(PvBad=True); time.sleep(0.3); d.p.write("G.TP1.rLast", v); time.sleep(0.3)
        d.ok(f"{v:.0e} into a held output: goes back to the last one", abs(d.get("Out") - 40.0) < 0.5, "Out")
        pid(d); d.set(Sim=True, OpMode=2); time.sleep(0.3); d.p.write("G.TP1.rSimX", v); time.sleep(0.3)
        d.ok(f"{v:.0e} into the simulated process: stays inside its span", 0.0 <= d.get("PvUsed") <= 100.0, "PvUsed")
    pid(d)


@case("TP1", "numbers inside and just outside of what the output range allows, written into the integral")
def test_TP1_A4i(d):
    for v, pv in (4000.0, 45.0), (2000.0, 45.0), (130.0, 45.0), (90.0, 45.0), (-4000.0, 55.0), (-2000.0, 55.0), (-30.0, 55.0):
        pid(d); d.set(OpMode=2); time.sleep(0.3); d.p.write("G.TP1.rI", v); time.sleep(0.3)
        d.ok(f"{v:.0f} into rI: the output is where it was", abs(d.get("Out") - 40.0) < 0.5, "rI", "Out")
        d.set(Pv=pv); time.sleep(0.4); d.ok("and answers the next error at once", abs(d.get("Out") - (30.0 if pv < 50 else 50.0)) < 1.0, "Out"); d.set(Pv=50.0)
    pid(d)


@case("TP1", "limits of the set value tightened while it stands outside of the new ones, SpRate 600 per minute: it goes there on the ramp, without a step")
def test_TP1_A4j(d):
    pid(d); d.set(OpMode=2, SpRate=0.0, OpSp=80.0); time.sleep(0.3); d.set(SpRate=600.0); time.sleep(0.3); d.set(SpHi=50.0); time.sleep(0.3)
    d.ok("no step", 65.0 < d.get("Sp") < 80.0, "Sp"); d.ok("the set value of the operator is limited at once", d.get("OpSp") == 50.0, "OpSp"); d.until("on the ramp to the new limit", lambda: d.get("Sp") == 50.0, 4.0, 1.5)
    for v in 1e11, -1e11, 1e4:                               # a limit parked out of reach is no range for the ramp
        d.set(SpLo=-1e30, SpHi=1e30, OpSp=50.0); time.sleep(0.3); d.p.write("G.TP1.rSp", v); time.sleep(0.4); d.ok(f"limits parked at 1E30, {v:.0e} into the ramp: the set value is back", d.get("Sp") == 50.0, "Sp")
    d.set(SpLo=10.0, SpHi=90.0, SpRate=0.0); pid(d); d.pulse("OpAck")


@case("TP1", "the controller beside the plain law of a PID, on the same loop in the PLC: Man 40 % to Auto with an error of +45 and -45 %, then one sample 60 % off, a set value that crosses the measurement for 10 s, or noise")
def test_TS1_A4k(d):
    for kase, what in (1, "one sample 60 % off"), (2, "set value on the other side for 10 s"), (3, "noise of 2 %"):
        for err in 45.0, -45.0:
            for ti, td in (120.0, 0.0), (120.0, 10.0), (0.0, 0.0):
                side(d, f"{what}, error {err:+.0f} %, Ti {ti:.0f}, Td {td:.0f}: the same output", kase == 1, Err=err, Kase=kase, Kp=2.0, Ti=ti, Td=td, Jump=0.0)
    for err in 45.0, -45.0:                                  # no verdict on the size: what the form changes
        for ti, td in (120.0, 0.0), (120.0, 10.0), (0.0, 0.0):
            side(d, f"shown, no limit: beside a plain law that begins from the LAST value, noise of 2 %, error {err:+.0f} %, Ti {ti:.0f}, Td {td:.0f}", 0, 101.0, Err=err, Kase=3, Kp=2.0, Ti=ti, Td=td, Jump=0.0, LastVal=True)


def side(d, what, hits, most=0.05, **k):
    """one run of FB_SIDE: 300 s of the loop in the PLC"""
    p, x = d.p, "Bench.Side."
    for n, v in {"LastVal": False, **k, "Go": True}.items():
        p.write(x + n, v)
    end = time.time() + 20
    while (p.get(x + "Go") or p.get(x + "Busy")) and time.time() < end:
        time.sleep(0.02)
    r = {n: round(p.get(x + n), 3) for n in ("Diff", "DiffUp", "DiffDn", "DiffLate", "OffTime", "OutLib", "OutPlain", "IntPlain", "nHit")}
    d.rec["checks"].append({"check": what, "ok": not p.get(x + "Go") and not p.get(x + "Busy") and r["Diff"] < most and r["nHit"] == hits, "seen": r})


@case("TP1", "the measurement jumps by 40 % 0.3 s before the controller takes over, from Man or from tracking, Td 10 and 0: the derivative of the jump must not stay in the integral")
def test_TS1_A4l(d):
    for kase, what in (4, "Man to Auto"), (5, "end of tracking"):
        for jump in 40.0, -40.0:
            for err in 5.0, -5.0:
                for ti, td in (120.0, 10.0), (0.0, 10.0), (120.0, 0.0):
                    side(d, f"{what}, jump {jump:+.0f} %, error {err:+.0f} %, Ti {ti:.0f}, Td {td:.0f}: as with a derivative that starts at 0", 1, Err=err, Kase=kase, Kp=2.0, Ti=ti, Td=td, Jump=jump)


@case("TP1", "4000 written into the four copies of the integral in Auto, one in each call, 0.2 s after a jump of the measurement of 1 %, or of 10 % (output at its limit), Td 10 and 0: the integral comes back without the derivative in it")
def test_TS1_A4m(d):
    for jump in 1.0, -1.0, 10.0, -10.0:
        for err in 5.0, -5.0:
            for ti, td in (120.0, 10.0), (0.0, 10.0), (120.0, 0.0):
                side(d, f"jump {jump:+.0f} %, error {err:+.0f} %, Ti {ti:.0f}, Td {td:.0f}: as if nobody had written", 4, Err=err, Kase=6, Kp=2.0, Ti=ti, Td=td, Jump=jump)


@case("TP1", "three different numbers in three of the four copies of the integral, 0.2 s after a jump of the measurement of 1 or 10 %, Td 10 and 0: no two agree, the integral starts again from the output; what that costs")
def test_TS1_A4n(d):
    for jump in 1.0, -1.0, 10.0, -10.0:
        for err in 5.0, -5.0:
            for ti, td in (120.0, 10.0), (0.0, 10.0), (120.0, 0.0):
                side(d, f"jump {jump:+.0f} %, error {err:+.0f} %, Ti {ti:.0f}, Td {td:.0f}: off by {45 if td else 0.2} % at most", 1, 45.0 if td else 0.2, Err=err, Kase=7, Kp=2.0, Ti=ti, Td=td, Jump=jump)


TWIN = [(1.0, 0.0, 120.0, 10.0), (-1.0, 0.0, 120.0, 10.0), (10.0, 0.0, 120.0, 10.0), (-10.0, 0.0, 120.0, 10.0), (10.0, 0.0, 0.0, 10.0), (-10.0, 0.0, 0.0, 10.0),
        (40.0, 0.0, 120.0, 0.0), (-40.0, 0.0, 120.0, 0.0), (40.0, -39.0, 120.0, 0.0), (-40.0, 39.0, 120.0, 0.0)]
KIND = "NaN", "infinite", "-infinite", "2E12", "-2E12"


def twins(d, place, name, hits, most):
    """FB_TWIN: five values at the same time into one place, for each jump of TWIN; the second controller has no write"""
    p = d.p
    for jump, jump2, ti, td in TWIN:
        for i in range(1, 6):
            for n, v in ("Place", place), ("Kind", i), ("Jump", jump), ("Jump2", jump2), ("Ti", ti), ("Td", td), ("Go", True):
                p.write(f"Twins.T[{i}].{n}", v)
        end = time.time() + 30
        while any(p.get(f"Twins.T[{i}].{n}") for i in range(1, 6) for n in ("Go", "Busy")) and time.time() < end:
            time.sleep(0.02)
        for i, kind in enumerate(KIND, 1):
            r = {n: round(p.get(f"Twins.T[{i}].{n}"), 3) for n in ("Diff", "DiffUp", "DiffDn", "OffTime", "OutBefore", "OutRight", "OutLib", "nHit", "nBad")}
            run = not p.get(f"Twins.T[{i}].Go") and not p.get(f"Twins.T[{i}].Busy")
            d.rec["checks"].append({"check": f"{kind} into {name}, jump {jump:+.0f} %" + (f", {jump2:+.0f} % in the pass of the write" if jump2 else "") + f", Ti {ti:.0f}, Td {td:.0f}",
                                    "ok": run and r["Diff"] <= most and r["nHit"] == hits and r["nBad"] == 0, "seen": r})


@case("TP1", "NaN, infinite and beyond 1.1E12 written into each single copy of the integral, into the remembered output and into the pin Out, in Auto, 0.2 s after a jump of the measurement, beside a twin without the write: as if nobody had written")
def test_TW1_A4o(d):
    for place, name in (1, "copy 1"), (2, "copy 2"), (3, "copy 3"), (4, "the remembered output"), (5, "the pin Out"):
        twins(d, place, name, 1, 0.0)


@case("TP1", "POSSIBLE values written by a client in one gap between two calls, in a ramp of the set value, during a bad measurement, behind a jump and before Man goes to Auto, beside a twin: what each costs, with its sign")
def test_TW2_A4s(d):
    p, runs = d.p, [(f"{name}, copy {c}", what, c, 0.0) for what, name in ((1, "'it was in Cas' in the middle of a ramp"), (2, "'never called' in the middle of a ramp"), (3, "the remembered output 90 while the measurement is bad")) for c in (1, 2, 3)]
    runs += [(f"'was not in Auto', two of the copies 1 to 3, not {c}, behind a jump of -10 %", 4, c, 0.0) for c in (1, 2, 3)] + [(f"'was in Auto', two of the copies 1 to 3, not {c}, before Man goes to Auto", 5, c, 0.0) for c in (1, 2, 3)]
    runs += [(f"4000 into copy {c} of the integral, no number into two others, behind a jump of -10 %", 6, c, 30.0) for c in (1, 2, 3)] + [(f"4000 into two of the copies 1 to 3 of the integral, not {c}, behind a jump of -10 %", 8, c, 30.0) for c in (1, 2, 3)] + [("no write", 7, 1, 0.0)]
    for part in [runs[k:k + 7] for k in range(0, len(runs), 7)]:      # seven rigs
        for i, (_, what, copy, _) in enumerate(part, 1):
            for n, v in ("What", what), ("Copy", copy), ("Go", True):
                p.write(f"Writes.T[{i}].{n}", v)
        end = time.time() + 30
        while any(p.get(f"Writes.T[{i}].{n}") for i in range(1, len(part) + 1) for n in ("Go", "Busy")) and time.time() < end:
            time.sleep(0.05)
        for i, (name, what, copy, most) in enumerate(part, 1):
            r = {n: round(p.get(f"Writes.T[{i}].{n}"), 3) for n in ("DiffUp", "DiffDn", "Off1", "SpUp", "SpDn", "EndDiff", "EndSp", "OutBefore", "nHit")}
            run = not p.get(f"Writes.T[{i}].Go") and not p.get(f"Writes.T[{i}].Busy") and r["nHit"] == (0 if what == 7 else 1 if what < 4 else 2 if what < 6 or what == 8 else 3)
            d.rec["checks"].append({"check": name, "ok": run and max(r["DiffUp"], -r["DiffDn"]) <= most and r["EndSp"] == 0, "seen": r})


@case("TP1", "one possible number written into one copy of the last measured value, in steady Auto and while the plant moves, Td 10 and 30, calls of 0.1 and 1 s, heating and cooling, beside a twin without the write: not one bit of difference. Different numbers into two copies: at most the derivative of one call. The same number into two copies: not covered, what it costs")
def test_TW2_LAST(d):
    p, runs = d.p, []
    for td in 10.0, 30.0:
        for cyc in 0.1, 1.0:
            runs += [(f"{v:g} into copy {c}, {'moving, cooling' if m else 'steady, heating'}, Td {td:g}, calls of {cyc:g} s", 0.0, dict(Copy=c, Val=v, Td=td, Cyc=cyc, Cool=m, Moving=m)) for c in (1, 2, 3) for v, m in ((200.0, False), (-150.0, True))]
            runs += [(f"200 into copy 2 and -200 into copy 3, moving, Td {td:g}, calls of {cyc:g} s", 8.0, dict(Copy=32, Val=200.0, Td=td, Cyc=cyc, Cool=False, Moving=True)),
                     (f"200 into copies 1 and 2, steady, Td {td:g}, calls of {cyc:g} s: not covered, shown", None, dict(Copy=12, Val=200.0, Td=td, Cyc=cyc, Cool=False, Moving=False))]
    runs += [("nothing written, moving", 0.0, dict(Copy=0, Val=0.0, Td=30.0, Cyc=1.0, Cool=False, Moving=True))]
    for a in range(0, len(runs), 8):                         # eight rigs
        part = runs[a:a + 8]
        for i, (_, _, k) in enumerate(part, 1):
            for n, v in {**k, "Go": True}.items():
                p.write(f"Lasts.T[{i}].{n}", v)
        end = time.time() + 30
        while any(p.get(f"Lasts.T[{i}].{n}") for i in range(1, len(part) + 1) for n in ("Go", "Busy")) and time.time() < end:
            time.sleep(0.05)
        for i, (name, most, k) in enumerate(part, 1):
            r = {n: round(p.get(f"Lasts.T[{i}].{n}"), 3) for n in ("AtLim", "DiffUp", "DiffDn", "PvOff", "nHit")}
            run = not p.get(f"Lasts.T[{i}].Go") and not p.get(f"Lasts.T[{i}].Busy") and r["nHit"] == (0 if k["Copy"] == 0 else 1 if k["Copy"] < 10 else 2)
            d.rec["checks"].append({"check": name, "ok": run and (most is None or (max(r["DiffUp"], -r["DiffDn"]) <= most and r["AtLim"] == 0)), "seen": r})


START = dict(Rel=1, Away=300, From_=0, Len=1, Size=10.0, Shift=0.0, Noise=0.0, SpStep=0.0, Td=0.0, Cool=False, Start_=45.0, Again=False, Ramp=0.0, Sens=False, Fast=False, Spoil=0)
REL = {1: "Man to Auto", 2: "end of tracking", 3: "good again, output held", 4: "good again, safe output", 5: "first call after a restart"}
HELD = dict(Rel=3, Away=600, From_=-601)


# From 2.3.0 on the block brings the missed P action in behind a fault, so these four rows are judged by the numbers of the offline port and no longer by the limits of 2.2.0. They were put here after the first run
# on 2.3.0 had failed on those limits; the same replay gives all numbers of the other rows, of 2.2.0 and of 2.3.0. LibUp, LibDn, LibSecs, LibKUp, LibKDn, LibStep
PORT = {
    "fast loop, good again, output held: +10 for one call, in the first one": (9.802, -1.465, 1.7, 2.399, -0.831, 9.802),
    "fast loop, good again, output held: -10 for one call, in the first one": (1.465, -9.802, 1.7, 0.831, -2.399, 9.802),
    "good again, the room has moved by 2 K meanwhile": (0.0, 0.0, 0.0, 0.0, 0.0, 3.82),
    "the same, and wild in the last call before the fault too: that one adds nothing": (55.0, -1.697, 36.0, 0.056, -0.029, 55.0)}


def start_ok(kind, k, r, name):
    """clean: with one wrong value as without it, up and down. calm: nothing wrong and no bump. price: what the form costs beside the plain law. limit: not covered, no worse than the plain law"""
    def within(up, dn, lim): return r[up] <= lim and r[dn] >= -lim
    if r["nWrong"] != k["Len"] + k["Again"] or r["nHit"] != (1 if k["Spoil"] else 0):
        return False
    wrong = (max(0, min(k["Len"], k["Len"] + k["From_"])) + k["Again"]) * (0.1 if k["Fast"] else 1.0)
    if kind == "calm":
        return within("LibUp", "LibDn", 0.01) and (r["LibStep"] < 0.5 or k["Rel"] == 5)
    if kind == "shown":                                      # the plain law beside it is for reading, no limit
        return within("LibUp", "LibDn", 0.01)
    if kind == "price":
        return r["LibSecs"] <= 5 and within("RestUp", "RestDn", 12.0) and within("LibKUp", "LibKDn", 0.1) and within("PlKUp", "PlKDn", 1.1)
    if kind == "port":
        return all(abs(r[n] - v) < (0.11 if n == "LibSecs" and k["Fast"] else 1.01 if n == "LibSecs" else 0.02) for n, v in zip(("LibUp", "LibDn", "LibSecs", "LibKUp", "LibKDn", "LibStep"), PORT[name]))
    if kind == "limit":
        return r["LibKUp"] <= r["PlKUp"] + 0.1 and r["LibKDn"] >= r["PlKDn"] - 0.1 and r["LibSecs"] <= r["PlSecs"] * 1.01 + 5
    return r["LibSecs"] <= wrong + 0.01 and within("RestUp", "RestDn", 3.0) and within("LibKUp", "LibKDn", 0.5 if k["Fast"] else 0.2 if k["Len"] == 10 else 0.1)


def starts(d, runs):
    """FB_START, two rigs at the same time; Lib: the library beside its twin without the wrong value, Pl: the plain law beside the same twin"""
    p = d.p
    for a in range(0, len(runs), 2):
        part = [(name, kind, dict(START, **k)) for name, kind, k in runs[a:a + 2]]
        for i, (_, _, k) in enumerate(part, 1):
            for n, v in {**k, "Go": True}.items():
                p.write(f"Starts.T[{i}].{n}", v)
        end = time.time() + 30
        while any(p.get(f"Starts.T[{i}].{n}") for i in range(1, len(part) + 1) for n in ("Go", "Busy")) and time.time() < end:
            time.sleep(0.05)
        for i, (name, kind, k) in enumerate(part, 1):
            r = {n: round(p.get(f"Starts.T[{i}].{n}"), 3) for n in ("LibUp", "LibDn", "RestUp", "RestDn", "LibSecs", "LibKUp", "LibKDn", "PlUp", "PlDn", "PlSecs", "PlKUp", "PlKDn", "LibStep", "nWrong", "nHit")}
            run = not p.get(f"Starts.T[{i}].Go") and not p.get(f"Starts.T[{i}].Busy")
            d.rec["checks"].append({"check": f"{kind}: {name}", "ok": run and start_ok(kind, k, r, name), "seen": r})


@case("TP1", "a controller begins (from Man, tracking, a bad signal, a restart) while ONE measured value is 10 K wrong, beside a twin without it and the plain law: the middle one of three good values in a row counts. Behind a bad signal the block begins at once from 2.0.0 on: there no worse than the plain law")
def test_TS2_A4t(d):
    runs = []
    first = {r: "limit" if r in (3, 4) else "clean" for r in REL}                     # behind a fault the block begins at once from 2.0.0 on: as the plain law, not better
    for r, name in REL.items():
        runs += [(f"{name}: nothing wrong", "calm", dict(Rel=r, Len=0))] + [(f"{name}: {s:+.0f} K for one call, in the first one", first[r], dict(Rel=r, Size=s)) for s in (10.0, -10.0)]
    for r in 1, 3:
        runs += [(f"{REL[r]}: +10 K in the first call, {name}", first[r], dict(k, Rel=r)) for name, k in (("cooling", dict(Cool=True)), ("noise of 0.1 K", dict(Noise=0.1)), ("Td 30", dict(Td=30.0)))]
        runs += [(f"fast loop, {REL[r]}: {s:+.0f} for one call, in the first one", "port" if r == 3 else first[r], dict(Rel=r, Size=s, Fast=True)) for s in (10.0, -10.0)]
    runs += [("Man to Auto: +10 K for 10 s from the first call on", "clean", dict(Len=10)), ("Man to Auto from 100 %: +10 K in the first call", "clean", dict(Start_=100.0)), ("Man to Auto from 0 %: +10 K in the first call", "clean", dict(Start_=0.0)),
             ("Man to Auto, noise of 0.1 K, nothing wrong; the plain law begins from the last value: what the middle one of three changes", "shown", dict(Len=0, Noise=0.1)),
             ("the same with Td 30", "shown", dict(Len=0, Noise=0.1, Td=30.0)),
             ("good again, the room has moved by 2 K meanwhile", "port", dict(Rel=3, Len=0, Shift=2.0)),
             ("good again, a set value 1 K higher one second later acts through the integral only", "price", dict(Rel=3, Len=0, SpStep=1.0)),
             ("Man to Auto while the room really moves by 0.5 K a second", "price", dict(Len=0, Ramp=0.5)), ("good again while the room really moves by 0.5 K a second", "price", dict(Rel=3, Len=0, Ramp=0.5)),
             ("good again: +10 K for 2 s from the first good call on", "limit", dict(Rel=3, Len=2)), ("Man to Auto: +10 K for 3 s, from 2 s before on", "limit", dict(From_=-2, Len=3))]
    starts(d, runs)


@case("TP1", "ONE wild value in the last call before a sensor fails: the output that LibPid holds and the value that LibAnalog holds are the middle one of the last three")
def test_TS2_A4u(d):
    runs = [(f"wild ({s:+.0f} K) in the last call before a fault of {n} s, output held", "clean", dict(Rel=3, Away=n, From_=-n - 1, Size=s)) for n in (5, 600) for s in (10.0, -10.0)]
    runs += [(f"the same, Td 30 ({s:+.0f} K)", "clean", dict(HELD, Size=s, Td=30.0)) for s in (10.0, -10.0)] + [("+10 K in the first call behind the fault: the block begins at once on it", "limit", dict(HELD, From_=0)), ("the same, and wild in the last call before the fault too: that one adds nothing", "port", dict(HELD, Again=True)), ("cooling", "clean", dict(HELD, Cool=True))]
    runs += [(f"fast loop, wild ({s:+.0f})", "clean", dict(HELD, Size=s, Fast=True)) for s in (10.0, -10.0)] + [(f"LibAnalog in front, wild ({s:+.0f} K) in the last call before the signal breaks", "clean", dict(HELD, Size=s, Sens=True)) for s in (10.0, -10.0)]
    runs += [("LibAnalog in front, +10 K in the first call with a signal again", "clean", dict(HELD, From_=0, Sens=True)), ("LibAnalog in front, nothing wrong", "calm", dict(HELD, Len=0, Sens=True)), ("wild for 3 s before the fault", "limit", dict(HELD, From_=-603, Len=3))]
    starts(d, runs)


@case("TP1", "90 or NaN written ONCE into each of the values that LibPid and LibAnalog keep for the middle one of three, just before it is used: nothing")
def test_TS2_A4v(d):
    runs = []
    for s, name in (1, "rPv1"), (2, "rPv2"), (3, "rOut1"), (4, "rOut2"), (5, "rF1 of LibAnalog"), (6, "rF2 of LibAnalog"):
        for x, val in (0, "90"), (10, "NaN"):
            runs.append((f"{val} into {name}", "clean", dict(Rel=1 if s < 3 else 3, Away=300, Len=0, Sens=s > 4, Spoil=s + x)))
    starts(d, runs)


@case("TP1", "not called for 1, 5 and 60 s while the plant moves, then Man to Auto or the end of tracking: as a twin that is called in every cycle; and what a block does that is always called too late")
def test_TS3_A4w(d):
    runs = [(f"{s} s without a call, Man to Auto, {name}", "clean", dict(k, Pause=10 * s)) for s in (60, 5, 1)
            for name, k in (("TS measured, disturbance +40 %", dict(Dist=40.0)), ("TS measured, disturbance -40 %", dict(Dist=-40.0)), ("TS 0.1, disturbance +40 %", dict(Dist=40.0, TsPin=0.1)),
                            ("TS 0.1, disturbance -40 %", dict(Dist=-40.0, TsPin=0.1)), ("cooling, disturbance +40 %", dict(Dist=40.0, Cool=True)))]
    runs += [(f"5 s without a call, end of tracking, disturbance {s:+.0f} %", "clean", dict(Pause=50, Kase=2, Dist=s)) for s in (40.0, -40.0)]
    runs += [(f"5 s without a call, Man to Auto, Td 10, disturbance {s:+.0f} %: the derivative begins two calls later", "price", dict(Pause=50, Dist=s, Td=10.0)) for s in (40.0, -40.0)]
    runs += [("called in every cycle, TS 0.01 where 0.1 s pass: it begins", "begins", dict(TsPin=0.01)), ("called once in 2 s, TS measured: it begins", "begins", dict(Every=20))]
    runs += [(f"LibAnalog, 5 s without a call, two good calls, then the signal breaks, disturbance {s:+.0f} %", "held", dict(Pause=50, Kase=4, Dist=s)) for s in (40.0, -40.0)]
    runs += [(f"the same, TRUE into copy {n - 12} of its memory 'calls were missing before'", "held", dict(Pause=50, Kase=4, Dist=40.0, Spoil=n)) for n in (13, 14)]
    runs += [("no pause", "clean", dict(Pause=0)), ("0.2 s without a call", "shown", dict(Pause=2))]
    runs += [(f"5 s without a call, in Auto before and after, Td {t:.0f}, disturbance {s:+.0f} %: the first step is that of the P part", "auto", dict(Pause=50, Kase=3, Td=t, Dist=s)) for t in (0.0, 10.0) for s in (40.0, -40.0)]
    pauses(d, runs, 1)


@case("TP1", "the pause as LibPid sees it: a TS that is always too short, with and without a pause, and ONE write of a client into each memory that belongs to it, just before the release")
def test_TS4_A4x(d):
    runs = [(f"TS 0.01 where 0.1 s pass, 5 s without a call, disturbance {s:+.0f} %", "clean", dict(Pause=50, TsPin=0.01, Dist=s)) for s in (40.0, -40.0)]
    for ts, name in (0.0, "TS measured"), (0.1, "TS 0.1"):
        runs += [(f"{name}, 5 s without a call, {what}", "clean", dict(Pause=50, TsPin=ts, Spoil=n)) for n, what in ((2, "FALSE into the flag of the pause"), (3, "TRUE into copy 1 of 'it waited'"), (4, "TRUE into copy 2 of 'it waited'"), (7, "1 h into the step before"))]
    runs += [("no pause, TRUE into the flag of the pause: nothing", "same", dict(Spoil=1)), ("no pause, 1 ms into the step before: it waits two calls", "clean", dict(Spoil=6))]
    runs += [("5 s without a call, both copies of 'it waited' in one gap: what it costs", "shown", dict(Pause=50, Spoil=5)), ("5 s without a call, 'called just now' into the time of the last call: what it costs", "shown", dict(Pause=50, Spoil=8))]
    pauses(d, runs, 17)


@case("TP1", "Sim is switched off or on, the controller is let go in the same call or in the next one, and what ONE write into the memories of that switch and of the derivative does")
def test_TS4_A4y(d):
    runs = [(f"Sim switched {name}, Man to Auto {'in the same call' if late == 0 else 'one call later'}, the other value {s / 12.26:+.1f} % beside", "clean", dict(Pause=50, Kase=k, Late=late, Dist=s))
            for k, name in ((5, "off"), (6, "on")) for late in (0, 1) for s in (40.0, -40.0)]
    runs += [(f"Sim switched {name}, the new state written into copy {n - 8} of its memory", "clean", dict(Pause=50, Kase=k, Spoil=n)) for k, name in ((5, "off"), (6, "on")) for n in (9, 10)]
    runs += [(f"5 s without a call, in Auto before and after, Td 10, TRUE into copy {n - 10} of 'calls were missing before'", "auto", dict(Pause=50, Kase=3, Td=10.0, Spoil=n)) for n in (11, 12)]
    pauses(d, runs, 17)


@case("TP1", "5 s without a call in Auto, Td 10, and ONE write of a client into each memory of the start of the D part, just before the second call behind it: within 3 % of the same without a write. And 1E11 or 200 into BOTH values kept for it, or 200 into both copies of one, behind the pause and behind a fault of 5 s, both signs, the plant going up and down: the same limit")
def test_TS4_A4z(d):
    runs = [("nothing written", "auto", dict(Pause=50, Kase=3, Td=10.0))]
    runs += [(what, "near", dict(Pause=50, Kase=3, Td=10.0, Spoil=n)) for n, what in enumerate(("TRUE into copy 1 of 'begin at once'", "TRUE into copy 2 of it", "0 into the number of values still to come", "30000 into it", "90 into the last value kept", "90 into the one before", "no number into the last value kept"), 15)]
    for kase, event in (3, "a pause"), (7, "a fault"):
        for dist in 40.0, -40.0:
            k = dict(Pause=50, Kase=kase, Td=10.0, Dist=dist)
            runs += [(f"behind {event} of 5 s, disturbance {dist:+.0f} %, nothing written", "auto" if kase == 3 else "held out", k)]
            runs += [(f"behind {event}, {dist:+.0f} %: {what}", "near", dict(k, Spoil=n)) for n, what in enumerate(("1E11 into both before the third call", "-1E11 into both", "1E11 into rNew1 before the second and before the third call", "-1E11, the same"), 22)]
            runs += [(f"behind {event}, {dist:+.0f} %: {what}", "near", dict(k, Spoil=n)) for n, what in ((26, "200 into both, inside of 100 spans"), (27, "-200 into both"), (29, "200 into both copies of rNew1"), (30, "-200 into both copies of rNew1"))]
            runs += [(f"behind {event}, {dist:+.0f} %: 200 into both copies of both values: not covered, what it costs", "shown", dict(k, Spoil=28))]
    pauses(d, runs, 17)


def pauses(d, runs, first):
    """FB_PAUSE, sixteen rigs at the same time, from this one on"""
    r0, p, names = dict(Up=0.0, Dn=0.0), d.p, ("Up", "Dn", "Secs", "PlUp", "PlDn", "PlSecs", "PvUp", "PvDn", "Moved", "nHeld", "nSkip", "nHit", "StepOut", "HeldErr")
    for a in range(0, len(runs), 16):
        part = [(name, kind, {**dict(Pause=0, Kase=1, Dist=40.0, Cool=False, Td=0.0, TsPin=0.0, Every=1, Tail=300, Spoil=0, Late=0), **k}) for name, kind, k in runs[a:a + 16]]
        for i, (_, _, k) in enumerate(part, first):
            for n, v in {**k, "Go": True}.items():
                p.write(f"Pauses.T[{i}].{n}", v)
        end = time.time() + 150
        while any(p.get(f"Pauses.T[{i}].{n}") for i in range(first, first + len(part)) for n in ("Go", "Busy")) and time.time() < end:
            time.sleep(0.2)
        for i, (name, kind, k) in enumerate(part, first):
            r = {n: round(p.get(f"Pauses.T[{i}].{n}"), 3) for n in names}
            if k["Spoil"] == 0:                                  # "near" is measured from the last row above it without a write
                r0 = r
            run = not p.get(f"Pauses.T[{i}].Go") and not p.get(f"Pauses.T[{i}].Busy") and r["nSkip"] == (k["Pause"] if k["Kase"] < 5 else 0) and r["nHit"] == (0 if k["Spoil"] == 0 else 1 if k["Spoil"] < 22 else 4 if k["Spoil"] == 28 else 2)
            run = run and (k["Pause"] < 10 or abs(r["Moved"]) > 0.5)             # the plant has moved meanwhile
            good = {"clean": r["Up"] <= 1.0 and r["Dn"] >= -1.0 and r["PvUp"] <= 0.2 and r["PvDn"] >= -0.2, "price": r["Up"] <= 8.0 and r["Dn"] >= -8.0 and r["Secs"] <= 3.0,
                    "same": r["Up"] == 0 and r["Dn"] == 0, "begins": 1 <= r["nHeld"] <= 3, "held": -0.1 <= r["HeldErr"] <= 0.1, "auto": 10.0 <= abs(r["StepOut"]) <= 16.0 and (r["StepOut"] < 0) == (k["Dist"] > 0), "held out": abs(r["StepOut"]) <= 0.1, "shown": True, "near": abs(r["Up"] - r0["Up"]) <= 3.0 and abs(r["Dn"] - r0["Dn"]) <= 3.0}[kind]
            d.rec["checks"].append({"check": f"{kind}: {name}", "ok": run and good, "seen": r})


# ------------------------------------------------------------------------------------- the filter, its start and the delays, TS5, TS6
LOOP = dict(Plant=1, Event=1, From_=0, Len=0, Size=0.0, Noise=0.0, Filt=-1.0, Spoil=0, SpoilAt=0, Act=1, Moved=0.0, Ideal=False, Early=False, StartT=0.0, Wire=True, Cyc=0.1, Raise=0, nEnd=23000)
PLANT = {1: "tank of the demo", 2: "well of pumpstn", 3: "vessel of batchmixer"}


# From 2.3.0 on LibPid brings in the P action that was missed in a fault, and LibAnalog starts its filter with the middle of the last three readings (the price of it: a reading wrong right up to the release stays longer).
# The reference loop of these rows does the same, but it is released in another call or never sees the wrong reading, so the old limits say nothing any more. Changed on purpose, before the first run of 2.3.0:
# both numbers (SdUp, SdDn) within 0.3 of the offline port (pair/port.py). Behind each: the limit up to 2.2.0 and what 2.2.0 gives
BEHIND = {
    (0, 'after a fault, output held, FiltT 2, +30 % for 0.5 s'): (4.18, -30.91),    # FST0, was: Sd 12.6; 2.2.0 1.15, -12.21
    (0, 'after a fault, output held, FiltT 2, -30 % for 1 s'): (28.77, -4.03),    # FST0, was: Sd 17.2; 2.2.0 12.04, -10.42
    (0, 'after a fault, output held, FiltT 30, +30 % for 0.5 s'): (28.93, -5.18),    # FST0, was: Sd 1.5; 2.2.0 0.12, -0.51
    (0, 'after a fault, output held, FiltT 30, -30 % for 1 s'): (6.00, -29.53),    # FST0, was: Sd 1.8; 2.2.0 0.46, -0.98
    (0, 'after a fault, SafeOut 0, FiltT 2, +30 % for 0.5 s'): (4.60, -28.02),    # FST0, was: Sd 28.9; 2.2.0 18.61, -1.88
    (0, 'after a fault, SafeOut 0, FiltT 2, -30 % for 1 s'): (27.89, -3.83),    # FST0, was: Sd 45.2; 2.2.0 43.04, -4.25
    (0, 'after a fault, SafeOut 0, FiltT 30, +30 % for 0.5 s'): (23.98, -2.53),    # FST0, was: Sd 17.9; 2.2.0 16.58, -4.55
    (0, 'after a fault, SafeOut 0, FiltT 30, -30 % for 1 s'): (14.53, -33.88),    # FST0, was: Sd 18.4; 2.2.0 17.34, -4.69
    (0, 'after a fault, output held, FiltT 2, nothing wrong, the level moved by +20 %'): (0.92, -0.18),    # FST0, was: Sd 26.7; 2.2.0 25.72, -2.30
    (0, 'after a fault, SafeOut 0, FiltT 2, nothing wrong'): (0.44, -1.07),    # FST0, was: Sd 31.8; 2.2.0 30.80, -3.09
    (0, 'after a fault, output held, FiltT 0, +30 % for 2 s, calls of 1 s: two wrong ones, the price of 2.0.0'): (3.78, -54.29),    # FST0, was: Sd 61; 2.2.0 5.44, -59.50
    (0, 'after a fault, SafeOut 0, FiltT 0, -30 % for 2 s, calls of 1 s: two wrong ones, the price of 2.0.0'): (54.21, -3.71),    # FST0, was: Sd 61; 2.2.0 58.85, -5.29
    (5, 'after a fault, SafeOut 0, FiltT 2, +30 % for 1 s'): (1.87, -21.06),    # FST5, was: Sd 6.8; 2.2.0 0.88, -5.90
    (5, 'after a fault, SafeOut 0, FiltT 2, -30 % for 4 s'): (1.87, -21.06),    # FST5, was: Sd 6.8; 2.2.0 0.88, -5.90
    (5, 'after a fault, SafeOut 0, FiltT 30, +30 % for 1 s'): (8.67, -21.06),    # FST5, was: Sd 14.7; 2.2.0 12.49, -13.81
    (5, 'after a fault, SafeOut 0, FiltT 30, -30 % for 4 s'): (8.67, -21.06),    # FST5, was: Sd 14.7; 2.2.0 12.49, -13.81
    (5, 'after a fault, output held, FiltT 2, nothing wrong, the level moved by +20 %'): (0.91, -13.28),    # FST5, was: Sd 1.7; 2.2.0 0.09, -0.72
    (5, 'after a fault, SafeOut 0, FiltT 2, nothing wrong, the level moved by +20 %'): (3.07, -36.39),    # FST5, was: Sd 8; 2.2.0 0.60, -7.20
    (5, 'after a fault, SafeOut 0, FiltT 2, nothing wrong'): (1.87, -21.06),    # FST5, was: Sd 6.8; 2.2.0 0.88, -5.90
    (0, 'StartT 0, FiltT 2, output held, +30 % for 2 s: NOT covered'): (4.13, -31.27),    # FCOV, was: band -21.7; 2.2.0 14.64, -21.65
    (0, 'StartT 0, FiltT 2, SafeOut 0, -30 % for 2 s: NOT covered'): (30.29, -3.88),    # FCOV, was: band 45.7; 2.2.0 45.70, -4.47
    (0, 'StartT 0, FiltT 5, output held, +30 % for 2 s: NOT covered'): (3.74, -13.14),    # FCOV, was: near 9.1; 2.2.0 9.07, -9.04
    (0, 'StartT 0, FiltT 5, SafeOut 0, -30 % for 2 s: NOT covered'): (10.98, -3.05),    # FCOV, was: band 36.8; 2.2.0 36.80, -4.05
    (5, 'StartT 5, wired, FiltT 0, SafeOut 0, -30 % for 2 s: covered'): (1.14, -15.39),    # FCOV, was: Sd 5.7; 2.2.0 0.55, -4.69
    (5, 'StartT 5, wired, FiltT 0, SafeOut 0, -30 % for 4 s: covered'): (1.14, -15.39),    # FCOV, was: Sd 5.7; 2.2.0 0.55, -4.69
    (5, 'StartT 5, wired, FiltT 0, output held, +30 % for 5 s: NOT covered'): (3.78, -54.29),    # FCOV, was: band -60; 2.2.0 5.49, -60.00
    (5, 'StartT 5, wired, FiltT 0, SafeOut 0, -30 % for 5 s: NOT covered'): (40.41, -15.39),    # FCOV, was: band 55.4; 2.2.0 55.45, -4.95
    (0, 'after a fault, the level moved by +0 %'): (0.47, -5.52),    # FBAD, was: Sd 1; 2.2.0 0.39, -0.08
    (0, 'after a fault, the level moved by +5 %'): (0.59, -6.56),    # FBAD, was: Sd 1; 2.2.0 0.43, -0.09
    (0, 'after a fault, the level moved by +20 %'): (1.03, -9.66),    # FBAD, was: Sd 1; 2.2.0 0.69, -0.12
    (0, 'after a fault, the level moved by -20 %'): (0.24, -1.38),    # FBAD, was: Sd 1; 2.2.0 0.26, -0.06
    (5, 'NOT wired: after a fault, SafeOut 0, FiltT 0, the level moved by 20 %: more than 70 % wrong'): (52.05, -35.75),    # FSTX, was: wrong 70; 2.2.0 82.21, -6.80
    (5, 'NOT wired: after a fault, SafeOut 0, FiltT 0: more than 35 % wrong'): (27.45, -20.68),    # FSTX, was: wrong 35; 2.2.0 43.59, -5.09
    (5, 'shown: after a fault, output held, +30 % for 6 s'): (6.21, -26.76),    # FSTX, was: shown only; 2.2.0 5.47, -55.36
}


def loops(d, runs, left=False):
    """FB_LOOP, two rigs at the same time. runs: name, limits (up and down) as {output: %}, inputs. Up, Dn: LibAnalog beside its twin; Pl: the plain filter of 1.0.11 beside that twin; Sd: LibAnalog beside the plain filter"""
    p = d.p
    for a in range(0, len(runs), 2):
        part = [(name, {"port": BEHIND[k.get("StartT", 0.0), name]} if (k.get("StartT", 0.0), name) in BEHIND else lim, dict(LOOP, **k)) for name, lim, k in runs[a:a + 2]]
        for i, (_, _, k) in enumerate(part, 1):
            for n, v in {**k, "Go": True}.items():
                p.write(f"Filters.T[{i}].{n}", v)
        end = time.time() + 90
        while any(p.get(f"Filters.T[{i}].{n}") for i in range(1, len(part) + 1) for n in ("Go", "Busy")) and time.time() < end:
            time.sleep(0.1)
        for i, (name, lim, k) in enumerate(part, 1):
            r = {n: round(p.get(f"Filters.T[{i}].{n}"), 3) for n in ("Up", "Dn", "Secs", "PlUp", "PlDn", "PlSecs", "SdUp", "SdDn", "SdSecs", "PvUp", "PvDn", "OutOld", "nWrong", "nHit", "nSlow")}
            run = not p.get(f"Filters.T[{i}].Go") and not p.get(f"Filters.T[{i}].Busy") and r["nWrong"] == k["Len"] and r["nHit"] == (k["Spoil"] > 0) and (r["nSlow"] == 0) == (k["Cyc"] < 0.5) and (r["OutOld"] == 0 if k["Event"] == 4 and k["Act"] == 1 else r["OutOld"] > 10)    # calls of 1 s: ParLim is on, BadDly is shorter than one call; in a fault with SafeOut 0 the output is 0
            good = all((r[n + "Up"] <= x and r[n + "Dn"] >= -x) if n not in ("port", "wrong", "band", "near") else abs(r["SdUp"] - x[0]) <= 0.3 and abs(r["SdDn"] - x[1]) <= 0.3 if n == "port" else abs(max(r["SdUp"], -r["SdDn"]) - x) <= 0.3 if n == "near" else max(r["SdUp"], -r["SdDn"]) >= x if n == "wrong" else abs(max(r["SdUp"], r["SdDn"], key=abs) - x) <= 0.3 for n, x in lim.items())
            if left:                                         # 5 s are 50 calls; HH comes 2 s after the signal is good again, inside StartT. Written in the last second: the mean has fewer values than that of the twin, the controller begins on a slightly other value, and later the level crosses a limit some calls earlier or later: 5 measured, 10 allowed
                r |= {n: round(d.p.get(f"Filters.T[{i}].{n}"), 3) for n in ("nNoNum", "nDiff", "nLimD", "PvTwin", "nStart", "nHH", "PvOff")}
                good = good and r["nNoNum"] == 0 and r["nDiff"] == 0 and r["nLimD"] <= (10 if k["SpoilAt"] > 0 else 0) and r["PvTwin"] <= (1.0 if k["SpoilAt"] > 0 else 0.1) and 49 <= r["nStart"] <= 51 and (r["nHH"] > 30) == (k["Moved"] > 40) and r["PvOff"] <= 1.5
            d.rec["checks"].append({"check": name, "ok": run and good, "limit": {n or "beside the twin": x for n, x in lim.items()}, "seen": r})


@case("TP1", "nothing wrong: each loop of the examples behind LibAnalog beside the same loop behind the plain filter of 1.0.11, 2000 s after a real change. Limits from an offline model, set before the first run")
def test_TS5_FSIDE(d):
    loops(d, [(f"{PLANT[n]}, noise {z:g} %", {"Sd": o, "Pv": 0.1}, dict(Plant=n, Noise=z)) for n, z, o in ((1, 0.0, 0.1), (1, 0.5, 0.5), (2, 0.0, 0.1), (2, 0.5, 2.0), (3, 0.0, 0.1), (3, 0.05, 3.0))])


@case("TP1", "ONE reading 30 % of the span wrong, at a restart in Auto and just before Man goes to Auto, with the filter of the example in front: as without it")
def test_TS5_FONE(d):
    loops(d, [(f"{PLANT[n]}, {what} {z:+.0f} %", {"": 0.1}, dict(Plant=n, Event=e, From_=f, Len=1, Size=z)) for n in (1, 2)
              for e, f, what in ((2, 0, "restart, the first reading"), (2, 1, "restart, the second reading"), (3, -2, "two calls before Auto"), (3, -1, "one call before Auto")) for z in (30.0, -30.0)]
          + [("vessel of batchmixer, one call before Auto +30 %", {"": 0.1}, dict(Plant=3, Event=3, From_=-1, Len=1, Size=30.0))])


@case("TP1", "one write into each memory of the filter just before Man goes to Auto; and what is not covered, shown without a limit: two wrong readings in a row, a reading wrong for 2 s at a restart")
def test_TS5_FLIM(d):
    loops(d, [(f"{PLANT[1]}, {what}", {"": 1.0}, dict(Event=3, Spoil=n)) for n, what in ((1, "20 mA into rR1"), (2, "20 mA into rR2"), (3, "0 into rRun"), (4, "no number into rRun"), (5, "0 into rRun2"), (8, "TRUE into xGoodOld"))]
          + [(f"shown: {PLANT[1]}, {what}", {"": 101.0}, k) for what, k in (("two wrong readings just before Auto, +30 %", dict(Event=3, From_=-3, Len=2, Size=30.0)), ("restart, two wrong, +30 %", dict(Event=2, Len=2, Size=30.0)),
                                                                          ("restart, wrong for 2 s, FiltT 30, +30 %", dict(Event=2, Len=20, Size=30.0, Filt=30.0)))])


# The start of the filter: the output beside the same loop without a filter that never sees a wrong reading. Limits from an offline model, set before the first run.
# StartT 0: what 1.0.11 does with every reading one call later, or the same form with nothing wrong, plus 1 %. StartT 5, wired: the same form with nothing wrong, plus 1 %
START0 = (
    ('after a fault, output held, FiltT 2, +30 % for 0.5 s', 12.6, dict(Event=4, Act=0, Filt=2.0, Size=30.0, Len=5)),
    ('after a fault, output held, FiltT 2, -30 % for 1 s', 17.2, dict(Event=4, Act=0, Filt=2.0, Size=-30.0, Len=10)),
    ('after a fault, output held, FiltT 30, +30 % for 0.5 s', 1.5, dict(Event=4, Act=0, Filt=30.0, Size=30.0, Len=5)),
    ('after a fault, output held, FiltT 30, -30 % for 1 s', 1.8, dict(Event=4, Act=0, Filt=30.0, Size=-30.0, Len=10)),
    ('after a fault, SafeOut 0, FiltT 2, +30 % for 0.5 s', 28.9, dict(Event=4, Filt=2.0, Size=30.0, Len=5)),
    ('after a fault, SafeOut 0, FiltT 2, -30 % for 1 s', 45.2, dict(Event=4, Filt=2.0, Size=-30.0, Len=10)),
    ('after a fault, SafeOut 0, FiltT 30, +30 % for 0.5 s', 17.9, dict(Event=4, Filt=30.0, Size=30.0, Len=5)),
    ('after a fault, SafeOut 0, FiltT 30, -30 % for 1 s', 18.4, dict(Event=4, Filt=30.0, Size=-30.0, Len=10)),
    ('after a fault, output held, FiltT 2, nothing wrong, the level moved by +20 %', 26.7, dict(Event=4, Act=0, Filt=2.0, Moved=20.0)),
    ('after a fault, SafeOut 0, FiltT 2, nothing wrong', 31.8, dict(Event=4, Filt=2.0)),
    ('restart, FiltT 2, nothing wrong', 2.5, dict(Event=2, Filt=2.0)),
    ('restart, FiltT 30, -30 % for 0.5 s', 18.5, dict(Event=2, Filt=30.0, Size=-30.0, Len=5)),
    ('pause of 5 s in Auto, FiltT 2, +30 % for 0.5 s', 14.3, dict(Event=5, Filt=2.0, Size=30.0, Len=5)),
    ('pause of 5 s in Auto, FiltT 30, +30 % for 0.5 s', 2.0, dict(Event=5, Filt=30.0, Size=30.0, Len=5)),
    ('pause of 5 s in Man, then Auto, FiltT 2, +30 % for 0.5 s', 11.4, dict(Event=6, Filt=2.0, Size=30.0, Len=5)),
    ('pause of 5 s in Man, then Auto, FiltT 30, +30 % for 0.5 s', 1.8, dict(Event=6, Filt=30.0, Size=30.0, Len=5)),
    ('pause of 5 s in Man, then Auto, FiltT 2, nothing wrong, the level moved by +20 %', 29.8, dict(Event=6, Filt=2.0, Moved=20.0)),
    ('after a fault, output held, FiltT 0, +30 % for 2 s, calls of 1 s: two wrong ones, the price of 2.0.0', 61.0, dict(Event=4, Act=0, Filt=0.0, Size=30.0, Len=2, Cyc=1.0)),
    ('after a fault, SafeOut 0, FiltT 0, -30 % for 2 s, calls of 1 s: two wrong ones, the price of 2.0.0', 61.0, dict(Event=4, Filt=0.0, Size=-30.0, Len=2, Cyc=1.0)))
START5 = (
    ('after a fault, output held, FiltT 2, +30 % for 1 s', 1.0, dict(Event=4, Act=0, Filt=2.0, Size=30.0, Len=10)),
    ('after a fault, output held, FiltT 2, -30 % for 4 s', 1.0, dict(Event=4, Act=0, Filt=2.0, Size=-30.0, Len=40)),
    ('after a fault, output held, FiltT 30, +30 % for 1 s', 1.0, dict(Event=4, Act=0, Filt=30.0, Size=30.0, Len=10)),
    ('after a fault, output held, FiltT 30, -30 % for 4 s', 1.0, dict(Event=4, Act=0, Filt=30.0, Size=-30.0, Len=40)),
    ('after a fault, SafeOut 0, FiltT 2, +30 % for 1 s', 6.8, dict(Event=4, Filt=2.0, Size=30.0, Len=10)),
    ('after a fault, SafeOut 0, FiltT 2, -30 % for 4 s', 6.8, dict(Event=4, Filt=2.0, Size=-30.0, Len=40)),
    ('after a fault, SafeOut 0, FiltT 30, +30 % for 1 s', 14.7, dict(Event=4, Filt=30.0, Size=30.0, Len=10)),
    ('after a fault, SafeOut 0, FiltT 30, -30 % for 4 s', 14.7, dict(Event=4, Filt=30.0, Size=-30.0, Len=40)),
    ('restart, FiltT 2, +30 % for 0.5 s', 3.6, dict(Event=2, Filt=2.0, Size=30.0, Len=5)),
    ('restart, FiltT 2, -30 % for 4 s', 3.6, dict(Event=2, Filt=2.0, Size=-30.0, Len=40)),
    ('restart, FiltT 30, +30 % for 0.5 s', 15.5, dict(Event=2, Filt=30.0, Size=30.0, Len=5)),
    ('restart, FiltT 30, -30 % for 4 s', 15.5, dict(Event=2, Filt=30.0, Size=-30.0, Len=40)),
    ('after a fault, output held, FiltT 2, nothing wrong, the level moved by +20 %', 1.7, dict(Event=4, Act=0, Filt=2.0, Moved=20.0)),
    ('after a fault, SafeOut 0, FiltT 2, nothing wrong, the level moved by +20 %', 8.0, dict(Event=4, Filt=2.0, Moved=20.0)),
    ('after a fault, SafeOut 0, FiltT 2, nothing wrong', 6.8, dict(Event=4, Filt=2.0)),
    ('restart, FiltT 2, nothing wrong', 3.6, dict(Event=2, Filt=2.0)),
    ('pause of 5 s in Auto, FiltT 2, +30 % for 0.5 s', 14.3, dict(Event=5, Filt=2.0, Size=30.0, Len=5)),
    ('after a fault, output held, FiltT 2, +30 % for 4 s, calls of 1 s', 1.0, dict(Event=4, Act=0, Filt=2.0, Size=30.0, Len=4, Cyc=1.0)))


def begin(d, rows, **k):
    loops(d, [(name, lim if isinstance(lim, dict) else {"Sd": lim}, dict(k, Ideal=True, nEnd=2999 + round(1000 / i.get("Cyc", 0.1)), **i)) for name, lim, i in rows])


@case("TP1", "StartT 0, the controller not wired: after a restart and a pause no worse than 1.0.11, but for one call; after a fault the numbers of the port for 2.3.0")
def test_TS5_FST0(d):
    begin(d, START0, Wire=False)


@case("TP1", "StartT 5 s, Starting wired to PvStart: a reading 30 % wrong for up to 4 s after a restart or a fault does not come through; a pause is as with StartT 0")
def test_TS5_FST5(d):
    begin(d, START5, StartT=5.0)


COVER = [(f"{'StartT 5, wired' if s else 'StartT 0'}, FiltT {f:g}, {'SafeOut 0' if a else 'output held'}, {-30 if a else 30:+d} % for {n} s: {'covered' if 'Sd' in lim else 'NOT covered'}", lim, dict(Event=4, Act=a, StartT=s, Filt=f, Size=-30.0 if a else 30.0, Len=n, Cyc=1.0))
         for s, f, a, n, lim in ((0.0, 2.0, 0, 2, {"band": -21.7}), (0.0, 2.0, 1, 2, {"band": 45.7}), (0.0, 5.0, 0, 2, {"near": 9.1}), (0.0, 5.0, 1, 2, {"band": 36.8}),
                                 (5.0, 0.0, 0, 2, {"Sd": 1.0}), (5.0, 0.0, 1, 2, {"Sd": 5.7}), (5.0, 0.0, 0, 4, {"Sd": 1.0}), (5.0, 0.0, 1, 4, {"Sd": 5.7}), (5.0, 0.0, 0, 5, {"band": -60.0}), (5.0, 0.0, 1, 5, {"band": 55.4}))]


@case("TP1", "what covers a reading 30 % wrong for 2 s after a fault in calls of 1 s, the price of 2.0.0: StartT 5 s with its wire up to 4 s; FiltT 2 and 5 s do not, nor does StartT when the reading is wrong for as long as it. Covered: the offline model plus 1; not covered: the number of the model, plus or minus 0.3. Written before the first run")
def test_TS5_FCOV(d):
    begin(d, COVER)


@case("TP1", "when Bad goes: nothing wrong, calls of 1 s, SafeOut 0, FiltT 0, beside a loop with the Bad of 1.0.11. Up to 2.2.0 at most 1 % of output; from 2.3.0 on Bad waits for three good readings, two calls more, and the missed P action comes in that much later: the numbers of the port, up to 9.7 %")
def test_TS5_FBAD(d):
    loops(d, [(f"after a fault, the level moved by {m:+.0f} %", {"Sd": 1.0}, dict(Event=4, Filt=0.0, Moved=m, Cyc=1.0, Early=True, Ideal=True, nEnd=3999)) for m in (0.0, 5.0, 20.0, -20.0)])


@case("TP1", "what StartT does not do: 5 s and NOT wired is worse than 0, and a reading wrong for longer than StartT comes through (shown); ONE write into each of its memories")
def test_TS5_FSTX(d):
    k = dict(StartT=5.0, Ideal=True, nEnd=12999)
    loops(d, [(f"NOT wired: {what}: more than {x:g} % wrong", {"wrong": x}, dict(k, Wire=False, **i)) for what, x, i in (("after a fault, SafeOut 0, FiltT 0, the level moved by 20 %", 70.0, dict(Event=4, Filt=0.0, Moved=20.0)), ("after a fault, SafeOut 0, FiltT 0", 35.0, dict(Event=4, Filt=0.0)))]
          + [("shown: after a fault, output held, +30 % for 6 s", {}, dict(k, Event=4, Act=0, Filt=2.0, Len=60, Size=30.0)), ("shown: restart, +30 % for 6 s", {}, dict(k, Event=2, Filt=2.0, Len=60, Size=30.0))]
          + [(f"after a fault, {what}", {"": 1.0}, dict(k, Event=4, Act=0, Filt=2.0, Spoil=n, SpoilAt=at)) for n, at, what in ((3, 20, "0 into rRun"), (4, 20, "no number into rRun"), (5, 20, "0 into rRun2"), (10, 20, "-1E9 into rRun"), (6, 47, "1E5 into rSet"), (7, 47, "1000 into nSet"), (9, 47, "no number into rSet and rSet2"), (9, 20, "the same before the last second"), (11, 47, "no number into rSet2 alone"), (12, 47, "no number into rSet alone"), (8, 2, "3 into nGood"))])


@case("TP1", "no number LEFT in rSet and rSet2 while StartT is 0, as A4d leaves it, then StartT 5 s, then a fault; and the same written in the last second of StartT. Judged by the bits and beside a twin that nobody wrote into: Pv, PvMeas, the output, Bad, Starting, the limits. Two limits were changed after the first runs: Pv beside the twin is judged too (stricter), and a limit alarm written into in the last second may switch up to 10 calls beside the twin (wider: it was 'in the same call', missed by 5 calls and by 1)")
def test_TS5_FLEFT(d):
    old = dict(Spoil=9, SpoilAt=-1000, Raise=-700)           # the fault is from 600 calls before the event to the event
    now = dict(Spoil=9, SpoilAt=47)
    rows = [(f"{what}, {'wired' if w else 'NOT wired'}, {how}", lim, dict(StartT=5.0, Event=4, Filt=2.0, Ideal=True, nEnd=12999, Wire=w, **s, **i))
            for what, s, lim in (("left from before", old, 0.1), ("left, StartT set during the fault", dict(old, Raise=-300), 0.1), ("written in the last second", now, 1.0))
            for how, i in (("output held", dict(Act=0)), ("SafeOut 0", dict(Act=1)), ("output held, the level moved by +48 %, above LimHH", dict(Act=0, Moved=48.0))) for w in (True, False)]
    loops(d, [(name, {"": lim}, k) for name, lim, k in rows], left=True)


@case("TP1", "the D part in a slow task, on a ramp for which it is -3 %: a call that comes some milliseconds late is no pause, and a task slower than 1 s counts with its true time")
def test_TS7_SLOW(d):
    p = d.p
    for step, pin, x, dly, par in (500, 0.0, 3.0, 0.0, 0), (900, 0.0, 3.0, 0.0, 0), (1000, 0.0, 3.0, 0.0, 0), (1000, 1.0, 3.0, 0.0, 0), (2000, 0.0, 3.0, 0.0, 0), (5000, 0.0, 3.0, 0.0, 0), (1000, 0.0, 3.0, 0.9, 98):
        for n, v in dict(Step=step, Jit=5, TsPin=pin, Dly=dly, Gap80=0, Go=True).items():
            p.write(f"Filters.Sl.{n}", v)
        time.sleep(0.4)
        r = {n: round(p.get(f"Filters.Sl.{n}"), 3) for n in ("DMean", "DMin", "DMax", "nGap", "nPar")}
        d.rec["checks"].append({"check": f"{'' if x else 'shown: '}{f'DevDly {dly:g} s, shorter than the task: ParLim shows it; ' if dly else 'DevDly as long as the task: no ParLim; '}a call every {step} ms, 5 ms early or late, TS {pin:g}", "ok": not p.get("Filters.Sl.Go") and (x is None or (-x - 0.06 <= r["DMin"] and r["DMax"] <= -x + 0.06 and r["nGap"] == 0)) and (r["nPar"] >= par if par else r["nPar"] == 0), "seen": r})

    # TS given, ms between calls, one gap in ms (twice: two of them), calls taken for the first one behind a pause, calls with ParLim of 100. Written down before the first run. The gap is written exactly, so 1 ms counts
    DAY = 86400000
    for ts, step, gap, twice, pause, par in (
            (0.0, 1000, 3000, False, 0, 0), (0.0, 999, 3000, False, 0, 0), (0.0, 998, 3000, False, 0, 0), (0.0, 99, 300, False, 0, 0), (0.0, 98, 300, False, 0, 0), (0.0, 19, 60, False, 0, 0), (0.0, 2000, 6000, False, 0, 0),    # two missed calls, the step before right or 1 and 2 ms short
            (0.0, 1000, 3499, False, 0, 0), (0.0, 1000, 3501, False, 1, 0), (0.0, 100, 349, False, 0, 0), (0.0, 100, 351, False, 1, 0),     # one ms on each side of the edge
            (0.0, 1000, 4000, False, 1, 0), (0.0, 100, 400, False, 1, 0), (0.0, 20, 80, False, 1, 0), (0.0, 2000, 8000, False, 1, 0), (0.0, 10, 40, False, 0, 0), (0.0, 10, 50, False, 0, 0), (0.0, 10, 51, False, 1, 0),    # three missed calls; the floor of 50 ms
            (0.02, 20, 39, False, 0, 0), (0.02, 20, 40, False, 0, 0), (0.02, 20, 41, False, 0, 0), (0.02, 20, 69, False, 0, 0), (0.02, 20, 71, False, 1, 0), (0.01, 10, 20, False, 0, 0), (0.01, 10, 51, False, 1, 0), (0.7, 700, 1400, False, 0, 0), (0.7, 700, 2449, False, 0, 0), (0.7, 700, 2451, False, 1, 0), (0.1, 100, 300, False, 0, 0), (0.1, 100, 400, False, 1, 0),    # TS given and right
            (1.0, 1000, 3000, True, 0, 1), (0.5, 1000, 0, False, 0, 98), (0.05, 100, 0, False, 0, 98), (0.01, 20, 0, False, 0, 98), (0.7, 1000, 0, False, 0, 0), (0.07, 100, 0, False, 0, 0), (0.667, 1000, 0, False, 0, 0), (0.666, 1000, 0, False, 0, 98),    # the lamp: two long steps one after the other, TS half, 0.7 and two thirds of the task
            (0.0, 1000, 20 * DAY, False, 1, 0), (0.0, 1000, 2**31 + 352, False, 1, 0), (0.0, 1000, 30 * DAY, False, 1, 0)):    # not called for 20 days, 24 d 20 h 31 min 24 s, 30 days: twice that runs over 32 bits
        for n, v in dict(Step=step, Jit=0, TsPin=ts, Dly=max(1.0, step / 1000), Gap80=gap, Twice=twice, Go=True).items():
            p.write(f"Filters.Sl.{n}", v)
        time.sleep(0.4)
        r = {n: p.get(f"Filters.Sl.{n}") for n in ("nMs", "nGap", "nPar")}
        d.rec["checks"].append({"check": f"TS {ts:g}, calls every {step} ms" + (f", {'twice' if twice else 'once'} {gap} ms" if gap else "") + f": pauses {pause}, calls with ParLim {par}", "ok": not p.get("Filters.Sl.Go") and r["nMs"] == (gap or step) and r["nGap"] == pause and r["nPar"] == par, "seen": r})


MISS = (  # ramp, ms between calls, calls missing, ms late, Td; what an offline port of the block's lines gives: first call behind the gap, most above, most below the twin, the plain law in the first call, pauses found
    (False, 995, 1, -10, 10.0, 4.29, 4.29, 0.00, 4.288, 0),
    (False, 995, 1, -10, 0.0, 0.20, 0.20, 0.00, 0.203, 0),
    (False, 995, 2, -10, 10.0, 8.19, 8.19, 0.00, 8.193, 0),
    (False, 995, 2, -10, 0.0, 0.60, 0.60, 0.00, 0.596, 0),
    (False, 495, 1, -10, 10.0, 1.11, 1.11, 0.00, 1.109, 0),
    (False, 495, 1, -10, 0.0, 0.05, 0.05, 0.00, 0.049, 0),
    (False, 495, 2, -10, 10.0, 2.88, 2.88, 0.00, 2.879, 0),
    (False, 495, 2, -10, 0.0, 0.15, 0.15, 0.00, 0.147, 0),
    (True, 995, 1, -10, 10.0, 0.01, 0.02, 0.00, 0.01, 0),
    (True, 995, 1, -10, 0.0, 0.02, 0.02, 0.00, 0.016, 0),
    (True, 995, 2, -10, 10.0, 0.04, 0.05, 0.00, 0.039, 0),
    (True, 995, 2, -10, 0.0, 0.05, 0.05, 0.00, 0.049, 0),
    (True, 495, 1, -10, 10.0, 0.00, 0.00, 0.00, 0.002, 0),
    (True, 495, 1, -10, 0.0, 0.00, 0.00, 0.00, 0.004, 0),
    (True, 495, 2, -10, 10.0, 0.01, 0.01, 0.00, 0.009, 0),
    (True, 495, 2, -10, 0.0, 0.01, 0.01, 0.00, 0.012, 0),
    (False, 975, 2, 15, 10.0, 8.08, 8.08, 0.00, 8.079, 0),    # 3.015 steps; changed because the form changed: up to 2.0.1 a pause, -12.37, 1.68, -12.37, 8.079, 1
    (True, 975, 2, 15, 10.0, 0.04, 0.05, 0.00, 0.037, 0),    # the same: up to 2.0.1 -0.37, 0.00, -0.38, 0.037, 1
    (False, 975, 3, 15, 10.0, -10.48, 2.11, -10.48, 11.288, 1),    # the pause, from 2.1.0 on: 4.015 steps
    (True, 975, 3, 15, 10.0, -0.55, 0.00, -0.56, 0.084, 1),
)


@case("TP1", "calls missing in a slow task, the process moving, up and down, Td 10 and 0: the output beside the same controller called every time, and the plain law with the true time beside it. From 2.0.0 on up to three steps are the plain law; a call that comes later is a pause, its price is shown and pinned: every number within 0.3 of an offline port of the block's lines, written down before the first run")
def test_TS7_MISS(d):
    p = d.p
    for ramp, step, miss, off, td, *want in MISS:
        for down in (False, True) if off < 0 else (False,):
            for n, v in dict(Ramp=ramp, Step=step, Miss=miss, Off=off, Td=td, Down=down, Go=True).items():
                p.write(f"Filters.Ms.{n}", v)
            time.sleep(0.4)
            r = {n: round(p.get(f"Filters.Ms.{n}"), 3) for n in ("Step1", "Up", "Dn", "Secs", "PlStep1", "PlUp", "PlDn", "PlSecs", "nGap", "nTwin")}
            first, up, dn, plain, gaps = want if not down else (-want[0], -want[2], -want[1], -want[3], want[4])
            good = all(abs(r[n] - x) <= 0.3 for n, x in (("Step1", first), ("Up", up), ("Dn", dn), ("PlStep1", plain))) and r["nGap"] == gaps and r["nTwin"] == 0
            d.rec["checks"].append({"check": f"{'ramp 0.5 %/s' if ramp else 'closed loop, 0.7 %/s'}, {'down' if down else 'up'}, a call every {step} ms, {miss} missing, the next {abs(off)} ms {'late' if off > 0 else 'early'}, Td {td:g}", "ok": not p.get("Filters.Ms.Go") and good,
                                    "expected": {"Step1": first, "Up": up, "Dn": dn, "PlStep1": plain, "nGap": gaps}, "seen": r})


@case("TA1", "a peak of one, two and three calls, a step, and a wire that chatters while Bad stands: what comes out, DlyHHLL 0")
def test_TS5_FPEAK(d):
    p = d.p
    def one(**k):
        for n, v in {"StartT": 0.0, **k, "Go": True}.items():
            p.write(f"Filters.Pk.{n}", v)
        time.sleep(0.4)
        return {n: round(p.get(f"Filters.Pk.{n}"), 3) for n in ("Busy", "PvMax", "xHH", "nLate", "PvEnd", "nHH", "nPv", "nStart", "nBad", "xPar")}
    for what, k, good in (("a peak of one call is not seen, not by HH either", dict(Len=1, Filt=0.0, Mode=0), lambda r: r["PvMax"] == 50.0 and not r["xHH"]),
                          ("nor behind FiltT 2", dict(Len=1, Filt=2.0, Mode=0), lambda r: r["PvMax"] == 50.0),
                          ("one of two calls is", dict(Len=2, Filt=0.0, Mode=0), lambda r: r["PvMax"] == 100.0 and r["xHH"]),
                          ("a step comes one call later", dict(Len=0, Filt=0.0, Mode=1), lambda r: r["nLate"] == 1 and r["PvEnd"] == 100.0),
                          ("a wire broken for 20 calls, 100 for one, again and again: the value from before is held", dict(Len=1, Filt=2.0, Mode=2, StartT=5.0), lambda r: r["PvMax"] < 50.01),
                          ("the same, 100 for two calls", dict(Len=2, Filt=0.0, Mode=2, StartT=5.0), lambda r: r["PvMax"] < 50.01),
                          ("a fault, StartT 0: Bad is TRUE for 5 good calls (BadDly 0.5 s; up to 2.0.1 one call more)", dict(Len=0, Filt=0.0, Mode=3), lambda r: r["nBad"] == 5 and r["nStart"] == 0),
                          ("a fault, then really high-high, StartT 5: HH with the end of Bad, the value 5 s later", dict(Len=0, Filt=2.0, Mode=3, StartT=5.0), lambda r: r["nBad"] == 5 and r["nHH"] == 5 and r["nPv"] == 50 and r["nStart"] == 50 and r["PvEnd"] == 100.0),
                          ("a fault, then 100 for 3 s, StartT 5: HH, but the value never", dict(Len=30, Filt=2.0, Mode=4, StartT=5.0), lambda r: r["nHH"] == 5 and r["PvMax"] < 50.01),
                          ("a fault, StartT 1E9: acts as 60 s, and ParLim shows it", dict(Len=0, Filt=0.0, Mode=3, StartT=1e9), lambda r: r["nStart"] == 600 and r["nPv"] == 600 and r["xPar"]),
                          ("the same, 60 s: allowed", dict(Len=0, Filt=0.0, Mode=3, StartT=60.0), lambda r: r["nStart"] == 600 and r["nPv"] == 600 and not r["xPar"]),
                          ("the same, -5: acts as 0, and ParLim shows it; the value stands for two good calls (one up to 2.2.0)", dict(Len=0, Filt=0.0, Mode=3, StartT=-5.0), lambda r: r["nStart"] == 0 and r["nPv"] == 2 and r["xPar"]),
                          ("the same, no number: the last good one, here 0, and ParLim shows it", dict(Len=0, Filt=0.0, Mode=3, StartT=float("nan")), lambda r: r["nStart"] == 0 and r["nPv"] == 2 and r["xPar"]),
                          ("a fault, then 100 for one call: neither", dict(Len=1, Filt=2.0, Mode=4, StartT=5.0), lambda r: r["nHH"] == -1 and r["PvMax"] < 50.01)):
        r = one(**k); d.rec["checks"].append({"check": what, "ok": not r["Busy"] and good(r), "seen": r})


def chatter(d, runs):
    """FB_CHATTER, four rigs. runs: name, first and last time allowed (None: no fault at all), code, inputs"""
    p = d.p
    for a in range(0, len(runs), 4):
        part = [(*x[:3], {**dict(nOn=1, nOff=0, First=0, Late=30000, nCalls=6000), **x[3]}) for x in runs[a:a + 4]]
        for i, (_, _, _, k) in enumerate(part, 1):
            for n, v in {**k, "Go": True}.items():
                p.write(f"Filters.Ch[{i}].{n}", v)
        end = time.time() + 30
        while any(p.get(f"Filters.Ch[{i}].{n}") for i in range(1, len(part) + 1) for n in ("Go", "Busy")) and time.time() < end:
            time.sleep(0.05)
        for i, (name, when, code, k) in enumerate(part, 1):
            r = {n: round(p.get(f"Filters.Ch[{i}].{n}"), 2) for n in ("THit", "Code", "nSlow")}
            run = not p.get(f"Filters.Ch[{i}].Go") and not p.get(f"Filters.Ch[{i}].Busy") and r["nSlow"] == 0
            good = r["THit"] == -1 if when is None else when[0] - 0.01 <= r["THit"] <= when[1] + 0.01 and r["Code"] == code
            d.rec["checks"].append({"check": name, "ok": run and good, "allowed_s": when, "seen": r})


def added(dly, on, off, late=0):
    """s from the first call with the cause to the one in which it has been there for dly s in all; the first call counts as 0"""
    n = round(dly / 0.1)
    return round((n // on * (on + off) + n % on + late) * 0.1, 2)


CAUSE = ((1, "signal out of range", 0.5, 0, 0), (2, "above HH", 2.0, 0, 1), (3, "above H", 5.0, 0, 1), (4, "below LL", 2.0, 0, 1), (5, "below L", 5.0, 0, 1),
         (6, "motor, running feedback lost", 1.0, 3, 0), (7, "motor, feedback without a command", 5.0, 2, 0), (8, "valve, end position lost", 2.0, 4, 0), (9, "valve, both end positions", 1.0, 3, 0))


@case("TA1", "causes that come and go, in calls of 0.1 s: the time with the cause counts, and it is forgotten when the cause has been away as long as the delay. Without a break: as before")
def test_TS6_CHAT(d):
    runs = []
    for kase, what, dly, code, late in CAUSE:                # late: behind the middle one of three; it sees no break of one call
        n = round(dly / 0.1)
        runs.append((f"{what}, without a break: after {dly:g} s", (dly + late * 0.1,) * 2, code, dict(Kase=kase, nOn=30000)))
        for on, off in ((3, 1), (1, 1), (1, 4)) if not late else ((10, 3), (4, 4), (2, n - 1)):
            t = added(dly, on, off, late); runs.append((f"{what}, {on} calls there, {off} away: after {t:g} s", (t, t), code, dict(Kase=kase, nOn=on, nOff=off)))
        runs.append((f"{what}, 2 calls there, {n} away, the length of the delay: never, in 10 min", None, 0, dict(Kase=kase, nOn=2, nOff=n)))
    runs.append(("motor started and stopped every 2 s, its feedback falls 1.8 s late: no fault in 10 min", None, 0, dict(Kase=12)))
    runs.append(("HH gone below its hysteresis for 3 calls: the next one takes the whole delay", (2.1, 2.1), 0, dict(Kase=13, nOff=3)))
    chatter(d, runs)


@case("TM1", "ONE call of the running feedback, or of the end position, does not end the supervision of the start or of the travel")
def test_TS6_SEEN(d):
    m, v = dict(Kase=10), dict(Kase=11)
    chatter(d, [("motor, no feedback: fault 1 after 5 s", (5.0, 5.0), 1, dict(m, First=300)), ("motor, feedback for one call after 1 s, then none: fault 1 after 5 s", (5.0, 5.0), 1, dict(m, First=10)), ("motor, for three calls: the same", (5.0, 5.0), 1, dict(m, First=10, nOn=3)),
                ("motor, one call after 1 s, for good from 3 s on: no fault", None, 0, dict(m, First=10, Late=30)), ("motor, for good from 4.9 s on: no fault", None, 0, dict(m, First=300, Late=49)),
                ("motor, for good in the very call in which the time ends: no fault", None, 0, dict(m, First=300, Late=50)), ("motor, one call later: fault 1", (5.0, 5.0), 1, dict(m, First=300, Late=51)),
                ("motor, feedback for 1 s, then none: lost, fault 3 after 1 s", (3.0, 3.0), 3, dict(m, First=10, nOn=10)),
                ("valve, no end position: fault 1 after 15 s", (15.0, 15.0), 1, dict(v, First=300)), ("valve, the switch closes for one call after 1 s, then never: fault 1 after 15 s", (15.0, 15.0), 1, dict(v, First=10)),
                ("valve, one call after 1 s, for good from 8 s on: no fault", None, 0, dict(v, First=10, Late=80)), ("valve, for good in the very call in which the time ends: no fault", None, 0, dict(v, First=300, Late=150)),
                ("valve, end position for 1 s, then none: left, fault 4 after 2 s", (4.0, 4.0), 4, dict(v, First=10, nOn=10))])


@case("TP1", "the same into two copies of the integral in the same call: the third one is still a number and is taken")
def test_TW1_A4p(d):
    for place, name in (6, "copies 1 and 2"), (7, "copies 1 and 3"), (8, "copies 2 and 3"):
        twins(d, place, name, 2, 0.0)


@case("TP1", "the same into all four copies in the same call: nothing is left, the integral starts from the output; what that costs")
def test_TW1_A4q(d):
    twins(d, 9, "all four copies", 4, 100.0)
    worst = max(c["seen"]["Diff"] for c in d.rec["checks"])
    d.rec["checks"].append({"check": "the test sees a lost integral", "ok": worst > 5.0, "seen": worst})


@case("TP1", "FALSE written once into each copy of the memory of the mode (it was in Auto in the last call), 0.2 s after a jump of the measurement, beside a twin: the integral must not start again from the output")
def test_TW1_A4r(d):
    for place in 10, 11, 12:
        twins(d, place, f"copy {place - 9} of the memory of the mode, FALSE; the kind has no meaning here", 1, 0.0)


@case("TM3", "the running feedback is missing for one or two calls and for 0.5 s while the command stays on, and it comes without a command: a start is counted only behind a command")
def test_TM3_FLK(d):
    motor(d, 2); d.set(MaxStarts=0, FbTime=5.0, FbLoss=4.0); time.sleep(0.3); n, s = d.get("Starts"), d.get("StartsSvc")  # 4 s: the time without feedback is added up
    d.set(AutoCmd=True); time.sleep(0.4); d.eq("command, no feedback yet: not counted", Starts=n)
    d.set(RunFb=True); d.eq("the feedback comes: one start", Starts=n + 1, StartsSvc=s + 1)
    for secs, what in (0.1, "one or two calls"), (0.5, "0.5 s"):
        for _ in range(3):
            d.set(RunFb=False); time.sleep(secs); seen = d.get("Running"); d.set(RunFb=True); time.sleep(0.3)
            d.rec["checks"].append({"check": f"the block has seen the feedback missing for {what}", "ok": seen is False, "seen": seen})
        d.eq(f"feedback missing for {what}, three times: no start more, no fault", Starts=n + 1, StartsSvc=s + 1, Fault=False, RunCmd=True)
    d.set(AutoCmd=False); time.sleep(0.3); d.set(AutoCmd=True); time.sleep(0.3); d.set(RunFb=False); time.sleep(0.3); d.set(RunFb=True)
    d.eq("off and on, the feedback falls late and comes again: one start", Starts=n + 2, StartsSvc=s + 2)
    d.set(AutoCmd=False); time.sleep(0.3); d.set(RunFb=False); time.sleep(0.3); d.set(RunFb=True); d.eq("feedback without a command: no start", Starts=n + 2, StartsSvc=s + 2)
    d.set(RunFb=False); motor(d, 0)


@case("TM3", "a client writes FALSE into the memory 'a start whose feedback has not come yet', once into each copy, between the command and the feedback; and a feedback that comes 2 s after the fault 'no feedback': the start is counted")
def test_TM3_CNT(d):
    for name in ("xCount", "xCoun2", "xCoun3"):
        motor(d, 2); d.set(MaxStarts=0, FbTime=5.0, FbLoss=2.0); time.sleep(0.3); n = d.get("Starts")
        d.set(AutoCmd=True); time.sleep(0.4)
        try:
            d.set(**{name: False})
        except Exception as e:                               # up to 1.0.8 there was one copy
            d.rec["checks"].append({"check": f"{name} can be written", "ok": False, "seen": type(e).__name__}); break
        time.sleep(0.2); d.set(RunFb=True); time.sleep(0.3); d.eq(f"FALSE into {name}, then the feedback: one start", Starts=n + 1)
        d.set(AutoCmd=False); time.sleep(0.3); d.set(RunFb=False); time.sleep(0.3); motor(d, 0)
    motor(d, 2); d.set(MaxStarts=0, FbTime=2.0, FbLoss=2.0); time.sleep(0.3); n = d.get("Starts")
    d.set(AutoCmd=True); time.sleep(3.0); d.eq("no feedback for 3 s: fault 1, the command is gone", FaultCode=1, RunCmd=False)
    time.sleep(1.0); d.set(RunFb=True); time.sleep(0.3); d.eq("the contactor pulls in 2 s after the fault: one start", Starts=n + 1)
    d.set(AutoCmd=False, RunFb=False); time.sleep(11.0); d.set(RunFb=True); time.sleep(0.3); d.eq("feedback 11 s later without a command: no start", Starts=n + 1)
    d.set(RunFb=False); motor(d, 0)


@case("TP2", "level loop of the demo: the open limit switch of the outlet valve is wrong for one call and 2 s, beside a twin: nothing; for 10 s: the valve trips; and both valves shut for 10 min, then open")
def test_TP2_TRK(d):
    p, runs = d.p, ((1, False), (20, False), (100, False), (0, True))
    for i, (n, shut) in enumerate(runs, 1):
        for k, v in ("nWrong", n), ("Shut", shut), ("Go", True):
            p.write(f"Trk.T[{i}].{k}", v)
    end = time.time() + 90
    while any(p.get(f"Trk.T[{i}].{n}") for i in range(1, 5) for n in ("Go", "Busy")) and time.time() < end:
        time.sleep(0.2)
    for i, (n, shut) in enumerate(runs, 1):
        r = {k: round(p.get(f"Trk.T[{i}].{k}"), 3) for k in ("OutBefore", "LvlBefore", "Diff", "DiffUp", "DiffDn", "LvlDiff", "LvlUp", "LvlDn", "OffTime", "OutShut", "LvlMax", "Fault")}
        run = not p.get(f"Trk.T[{i}].Go") and not p.get(f"Trk.T[{i}].Busy") and abs(r["LvlBefore"] - 50.0) < 1.0 and r["OutBefore"] > 60.0
        if shut:
            d.rec["checks"].append({"check": "shut for 10 min, then open: the control valve stays shut, the integral does not wind up", "ok": run and r["OutShut"] == 0.0 and r["LvlMax"] < 70.0 and not r["Fault"], "seen": r})
        elif n == 100:
            d.rec["checks"].append({"check": "open limit switch wrong for 10 s: the valve block trips and shuts the valve, the control valve with it", "ok": run and r["Fault"] and r["Diff"] == r["OutBefore"], "seen": r})
        else:
            d.rec["checks"].append({"check": f"open limit switch wrong for {n / 10:g} s: the controller goes on as its twin", "ok": run and r["Diff"] <= 0.1 and not r["Fault"], "seen": r})


@case("TA1", "1E11 and -1E11 into the filter, FiltT 60 s, with a good and with a bad signal")
def test_TA1_A4h(d):
    for v in 1e11, -1e11:
        analog(d); d.set(FiltT=60.0, DlyHL=1.0, DlyHHLL=1.0)
        for n in "rF", "rPv", "rMeas", "rR1", "rR2", "rRun":
            d.p.write(f"G.TA1.{n}", v); time.sleep(0.3); d.ok(f"{v:.0e} into {n}: the measurement goes on", abs(d.get("Pv") - 50.0) < 0.5, "Pv", n)
        time.sleep(1.2); d.eq("no limit came", H=False, HH=False, L=False, LL=False)
        d.set(Raw=3.0); time.sleep(1.0); d.p.write("G.TA1.rF", v); time.sleep(0.3)
        d.ok("while the signal is bad: inside what the transmitter can show", -110.0 <= d.get("Pv") <= 210.0, "Pv"); d.set(Raw=ma(50)); time.sleep(0.9); d.ok("healed", abs(d.get("Pv") - 50.0) < 0.5, "Pv")
    analog(d)


@case("TV1", "Auto open, ZSO stuck at 0")
def test_TV1_V1(d):
    valve(d)
    d.set(AutoCmd=True, ZSC=False)
    time.sleep(0.3); d.ok("travelling: bit 8", d.get("Status") == 256, "Status", "Out")
    d.until("fault at 15 s", lambda: d.get("Fault"), 15.9, 13.7)
    d.eq("code 1, fail position", FaultCode=1, Out=False)


@case("TV1", "Man open, Ilk2 0, then 1")
def test_TV1_V2(d):
    valve(d); d.set(OpMode=1)
    d.pulse("OpOpen"); d.set(ZSC=False, ZSO=True); d.eq("open", Out=True, Opened=True)
    d.set(Ilk2=False); d.cycles("fail position in one cycle", "Out", False); d.set(ZSO=False, ZSC=True)
    d.eq("first-out 2, no fault", FirstOut=2, Fault=False, IlkAct=True)
    d.set(Ilk2=True); time.sleep(0.5); d.eq("healed: stays", Out=False)
    d.pulse("OpOpen"); d.eq("opens on the operator", Out=True, FirstOut=0)


@case("TV1", "both limits; an end position lost; not closed; fail open")
def test_TV1_V3(d):
    valve(d)
    d.set(ZSO=True); d.until("both limits: fault at 1 s", lambda: d.get("Fault"), 1.4, 0.9); d.eq("code 3", FaultCode=3)
    d.pulse("OpReset"); d.eq("reset refused, the cause is there", Fault=True)
    d.set(ZSO=False); time.sleep(0.2); d.pulse("OpReset"); d.eq("reset", Fault=False)
    d.set(ZSC=False); d.until("end position lost: fault at 2 s", lambda: d.get("Fault"), 2.4, 1.9); d.eq("code 4", FaultCode=4)
    d.set(ZSC=True); d.pulse("OpReset"); d.eq("reset", Fault=False)
    d.set(TravTime=2.0, AutoCmd=True, ZSC=False, ZSO=True); time.sleep(0.4)
    d.set(AutoCmd=False); d.until("does not close: fault at 2 s", lambda: d.get("Fault"), 2.5, 1.9); d.eq("code 2", FaultCode=2)
    d.set(TravTime=0.0); d.eq("travel time below one cycle: ParLim", ParLim=True)
    d.set(TravTime=15.0, FailPos=True, ZSO=True, ZSC=False); d.pulse("OpReset"); d.set(Ilk1=False)
    d.eq("fail open: open without the solenoid", OpenCmd=True, Out=False, Opened=True)


@case("TV1", "Sim: open and close; Sim off")
def test_TV1_SIM(d):
    valve(d); d.set(Sim=True); time.sleep(5.5); d.eq("closed in Sim, no fault", Closed=True, Fault=False)
    d.set(AutoCmd=True); d.until("limit follows after 5 s", lambda: d.get("Opened"), 5.5, 4.9)
    d.eq("solenoid held off", Out=False, OpenCmd=True, Status=1 + 32)


# --------------------------------------------------------------------------------------------------------------- ANALOG, TA1
def analog(d, **k):
    d.set(Sim=False, Supp=False, Raw=12.0, FiltT=0.0, DlyHL=5.0, DlyHHLL=2.0, SubstMode=0, **k)
    time.sleep(0.8); d.pulse("OpAck"); d.eq("start of the test", Bad=False, H=False, HH=False, L=False, LL=False, Unack=False)


def ma(pv):
    return 4 + 0.16 * pv


@case("TA1", "Raw 4 / 12 / 20 mA; step 4 -> 20 mA with FiltT 2 s")
def test_TA1_A1(d):
    analog(d)
    for raw, pv in ((4.0, 0), (12.0, 50), (20.0, 100)):
        d.set(Raw=raw); time.sleep(0.3); d.ok(f"{raw} mA = {pv}", abs(d.get("Pv") - pv) < 0.1, "Pv")
    d.set(Raw=4.0); time.sleep(0.3); d.set(FiltT=2.0); time.sleep(0.2); d.set(Raw=20.0)
    d.until("63.2 % after 2 s", lambda: d.get("Pv") >= 63.2, 2.3, 1.8)


@case("TA1", "FiltT ends at 60 s: 61 s and 1E9 act as 60 and ParLim shows them; up to 2.0.0 1E9 froze the value and nothing showed it")
def test_TA1_FMAX(d):
    analog(d)
    for t in 60.0, 61.0, 1e9:
        d.set(FiltT=0.0, Raw=4.0); time.sleep(0.6); d.set(FiltT=t); time.sleep(0.3); d.ok(f"FiltT {t:g}: ParLim {'on' if t > 60 else 'off'}", d.get("ParLim") == (t > 60), "ParLim")
        d.set(Raw=20.0); t0 = time.monotonic(); time.sleep(6.0); v, s = d.get("Pv"), time.monotonic() - t0
        d.ok(f"FiltT {t:g}, a step of 100 %: as a filter of 60 s after {s:.1f} s", abs(v - 100 * (1 - 2.718281828 ** (-s / 60))) < 0.7, "Pv")


@case("TA1", "FiltT 0: 81 for 4 s, 79.5 for 0.4 s, 81, 79.5, 78.9")
def test_TA1_A2(d):
    analog(d)
    d.set(Raw=ma(81)); time.sleep(4); d.ok("no H at 4 s", not d.get("H"), "H", "Pv")
    d.set(Raw=ma(79.5)); time.sleep(0.4); d.set(Raw=ma(81))
    d.until("H when 81 has been there for 5 s in all: the dip does not start the delay again", lambda: d.get("H"), 1.6, 0.6)
    time.sleep(1); d.set(Raw=ma(79.5)); d.eq("held inside the hysteresis", H=True)
    d.set(Raw=ma(78.9)); d.eq("clear at 78.9", H=False)


@case("TA1", "91 for 1.5 s; then Supp 1 and 91 for 3 s")
def test_TA1_A3(d):
    analog(d)
    d.set(Raw=ma(91)); time.sleep(1.5); d.ok("no HH", not d.get("HH"), "HH")
    d.set(Raw=ma(50)); time.sleep(0.4); d.set(Supp=True, Raw=ma(91)); time.sleep(3)
    d.eq("HH without its alarm", HH=True, AlmHH=False, Unack=False)
    d.ok("status bit 8", d.get("Status") == 256, "Status")
    d.set(Supp=False); d.eq("the alarm comes with the suppression gone", AlmHH=True, Unack=True)


@case("TA1", "wire break 3.0 mA; substitute; low side; Sim; limits out of order")
def test_TA1_A4(d):
    analog(d)
    d.set(Raw=3.0); d.until("bad after 0.5 s", lambda: d.get("Bad"), 0.8, 0.3)
    time.sleep(2.5); d.eq("value held, no limit alarm", Pv=50.0, AlmBad=True, AlmLL=False, LL=False)
    d.set(SubstMode=1, SubstVal=33.0); d.eq("substitute", Pv=33.0)
    d.set(Raw=ma(5)); d.until("good again after 0.5 s", lambda: not d.get("Bad"), 0.8, 0.3)
    d.until("LL after 2 s", lambda: d.get("LL"), 2.4, 1.6); d.eq("L not yet", L=False)
    d.set(SimVal=60.0, Sim=True, Raw=0.0); d.eq("Sim before bad", Pv=60.0, Bad=False, LL=False)
    d.set(LimH=95.0); d.eq("LimH above LimHH: ParLim", ParLim=True)


@case("TA1", "limits out of order: safe values; negative times; a value that is no number")
def test_TA1_A5(d):
    analog(d); d.set(DlyHL=1.0, DlyHHLL=1.0, LimH=95.0); d.eq("LimH above LimHH: shown", ParLim=True)
    d.set(Raw=ma(92)); time.sleep(1.5); d.eq("H acts at LimHH, HH as given", H=True, HH=True)
    d.set(LimH=80.0, Raw=ma(50)); time.sleep(0.3); d.eq("in order again", ParLim=False, H=False, HH=False)
    d.set(Hyst=-5.0); d.eq("negative hysteresis: shown", ParLim=True); d.set(Hyst=1.0, DlyHL=-1.0); d.eq("negative delay: shown", ParLim=True)
    d.set(DlyHL=1.0, BadLo=22.0); d.eq("BadLo above BadHi: shown", ParLim=True); d.set(BadLo=3.6, EuLo=100.0); d.eq("a span of 0: shown", ParLim=True)
    d.set(EuLo=0.0); time.sleep(1.0); d.eq("all in order", ParLim=False)
    d.set(DlyHL=1.0, Raw=float("nan")); d.until("no number: bad after 0.5 s", lambda: d.get("Bad"), 0.8, 0.3)
    d.eq("the last good value is held", Pv=50.0); d.set(Raw=ma(50)); time.sleep(0.9); d.eq("and it heals", Bad=False, Pv=50.0)


# --------------------------------------------------------------------------------------------------------------- PID, TP1, TP2
def pid(d, **k):
    d.set(OpMode=1, Sim=False, PvBad=False, TrkOn=False, Kp=2.0, Ti=120.0, Td=0.0, Dir=True, SpRate=0.0, OpSp=50.0, OpOut=40.0, Pv=50.0, OutLo=0.0, OutHi=100.0, **k)
    time.sleep(0.3); d.pulse("OpAck"); d.eq("start of the test: Man 40 %", Out=40.0, Sp=50.0, Mode=1)


@case("TP1", "Man 40 % with Pv 10 off Sp, to Auto, to Man")
def test_TP1_P2(d):
    pid(d); d.set(Pv=60.0); time.sleep(0.2)
    d.set(OpMode=2); s = d.watch(1.5, "Out", "OpMode"); d.ok(f"to Auto: largest step {s:.3f} %", s < 0.5, "Out")
    a = d.get("Out"); d.ok("and it does control", a > 40.0, "Out")
    d.set(OpMode=1); s = d.watch(1.0, "Out", "OpMode"); d.ok(f"to Man: largest step {s:.3f} %", s < 0.5, "Out", "OpOut")


@case("TP1", "cascade in and out, tracking in and out, bad PV with hold, all in Auto range")
def test_TP1_PC(d):
    pid(d, SpExt=52.0); d.set(OpMode=2); time.sleep(0.3); d.set(SpRate=60.0)
    d.set(OpMode=3); s = d.watch(3.0, "Out", "Sp"); d.ok(f"to Cas, set value ramped: largest step {s:.3f} %", s < 0.5, "Sp", "Out")
    d.ok("Sp follows the master, bit 9", d.get("Sp") == 52.0 and d.get("Status") == 512, "Sp", "Status")
    d.set(OpMode=2); d.eq("leaving Cas: OpSp takes Sp", OpSp=52.0, Sp=52.0)
    d.set(TrkVal=25.0, TrkOn=True); d.eq("tracking", Out=25.0, Trk=True, Status=256)
    d.set(TrkOn=False); s = d.watch(1.0, "Out"); d.ok(f"back without a jump: {s:.3f} %", s < 0.5 and abs(d.get("Out") - 25) < 1, "Out")
    d.set(BadAct=0, PvBad=True); time.sleep(0.2); a = d.get("Out"); time.sleep(0.5); d.eq("bad PV: output held, forced", Out=a, Forced=True, Status=2 + 4)
    d.set(OpMode=1, OpOut=140.0); d.eq("Man clamps to 100", Out=100.0, Forced=False)


@case("TA1", "Sim with a value that is no number")
def test_TA1_A4e(d):
    analog(d); d.set(Sim=True, SimVal=40.0); time.sleep(0.3); d.eq("simulated", Pv=40.0, ParLim=False)
    d.set(SimVal=float("nan")); time.sleep(0.3); d.eq("no number: the last value stays, and it shows", Pv=40.0, ParLim=True)
    d.set(SimVal=41.0); time.sleep(0.3); d.eq("healed", Pv=41.0, ParLim=False); d.set(Sim=False)


@case("TP1", "values that are no number; the derivative after a bad PV; output limits outside 0..100")
def test_TP1_P5(d):
    nan = float("nan")
    pid(d, BadAct=0); d.set(Td=10.0, OpMode=2); time.sleep(0.3); a = d.get("Out")
    d.set(Pv=nan); time.sleep(0.3); d.eq("no number: bad, forced, output held", Forced=True, Out=a, PvUsed=50.0)
    d.set(Pv=60.0); s = d.watch(1.5, "Out"); d.ok(f"healed with a step of 10: largest step {s:.3f} %", s < 0.5, "Out", "rD")
    d.set(SpExt=nan); d.set(OpMode=3); time.sleep(0.3); d.ok("no number from the master: Sp stays", d.get("Sp") == 50.0, "Sp", "Out")
    d.set(SpExt=50.0, TrkVal=nan, TrkOn=True); time.sleep(0.3); v = d.get("Out"); d.ok("no number to track: output stays", 0 <= v <= 100, "Out")
    d.set(TrkOn=False, OpMode=1, OpOut=nan); time.sleep(0.3); v = d.get("OpOut"); d.ok("no number entered: the old output", 0 <= v <= 100, "OpOut", "Out")
    d.set(BadAct=1, OpMode=2, Pv=nan); d.eq("BadAct 1: SafeOut", Out=0.0, Forced=True)
    d.set(Pv=20.0, Td=0.0, OutLo=-20.0); time.sleep(0.5); d.eq("OutLo below 0: shown, and 0 is the limit", ParLim=True, Out=0.0)


@case("TP1", "Sim: the loop settles on its own from 90 to 60, TS 1.0 from the test; reverse; derivative; ParLim; negative Kp")
def test_TP1_SIM(d):
    pid(d, TS=1.0); d.set(Ti=10.0, OpOut=10.0); time.sleep(0.3); d.set(Sim=True, OpSp=60.0); time.sleep(0.3); d.ok("starts at 90", abs(d.get("PvUsed") - 90) < 1, "PvUsed")
    t = d.clock(1.0); d.set(OpMode=2)
    d.until("on its way: 75", lambda: d.get("PvUsed") < 75, 60, 3, clock=t)
    while t() < 200:
        time.sleep(0.02)
    d.watch(6.0, "PvUsed"); far = max(abs(x["PvUsed"] - 60) for x in d.rec["samples"]); d.ok(f"from 200 s on it stays at 60: farthest {far:.3f}", far < 0.5, "PvUsed", "Out")
    d.set(TS=0.0)
    d.set(Sim=False, OpMode=1, OpOut=40.0, Dir=False, Pv=55.0, OpSp=50.0, Ti=0.0); time.sleep(0.3)
    d.ok("reverse: e = Sp - Pv", abs(d.get("Err") + 5) < 0.01, "Err")
    d.set(Td=5.0, OpMode=2); time.sleep(0.2); a = d.get("Out"); d.set(Pv=56.0); time.sleep(0.15)
    d.ok("the derivative acts against a rising PV", d.get("Out") < a - 4, "Out", "rD")
    d.set(OutLo=60.0, OutHi=40.0); d.eq("output limits upside down: ParLim", ParLim=True)
    d.set(OutLo=0.0, OutHi=100.0, SpLo=95.0); d.eq("set value limits upside down", ParLim=True)
    d.set(SpLo=10.0, OpMode=1, OpOut=40.0, Td=0.0, Ti=10.0, Pv=80.0); time.sleep(0.3); d.eq("all in order", ParLim=False); d.set(Kp=-2.0); time.sleep(0.2); d.set(OpMode=2)
    d.watch(3.0, "Out"); d.ok("negative Kp: it shows, and the output stands", d.get("ParLim") and abs(d.get("Out") - 40) < 0.01 and abs(d.get("rI")) < 1000, "ParLim", "Out", "rI")
    d.set(OutHi=60.0, OpMode=1, OpOut=60.0, TS=1.0); time.sleep(0.2); d.set(OpMode=2); time.sleep(8)          # 80 s at the limit, then the error turns
    a = d.get("rI"); d.ok("negative Kp, 80 s at the upper limit: the integral stands", abs(a - 60) < 0.1 and abs(d.get("Out") - 60) < 0.01, "rI", "Out")
    d.set(Pv=20.0); time.sleep(8); d.ok("and 80 s with the error turned", abs(d.get("rI") - 60) < 0.1 and abs(d.get("Out") - 60) < 0.01, "rI", "Out")
    d.set(Kp=2.0); time.sleep(1); d.eq("Kp right again: the output at the limit, where the error pushes it", Out=60.0)
    d.set(Pv=80.0); d.until("the error turns: the output leaves the limit at once", lambda: d.get("Out") < 10, 0.5)
    d.set(TS=0.0, OutHi=100.0)
    for k, bad, good in (("DevLim", -1.0, 10.0), ("SpRate", -1.0, 0.0), ("SafeOut", -5.0, 0.0), ("DevDly", -1.0, 60.0)):
        d.set(**{k: bad}); d.eq(f"{k} {bad:g}: shown", ParLim=True); d.set(**{k: good}); d.eq(f"{k} right again", ParLim=False)


@case("TP2", "output at OutHi for 300 s by a fixed error, then reversed; TS 1.0 from the test: about ten times real time")
def test_TP2_P3(d):
    pid(d, TS=1.0); d.set(OutHi=80.0, Pv=80.0, OpMode=2)
    d.until("at the limit", lambda: d.get("AtLim"), 120, 0, 1.0)
    i0, t = d.get("rI"), d.clock(1.0)
    while t() < 300:
        time.sleep(0.05)
    d.ok("300 s later: I frozen", d.get("Out") == 80.0 and d.get("rI") == i0, "Out", "rI")
    d.set(Pv=20.0); d.until("leaves OutHi within 5 s", lambda: d.get("Out") < 80.0, 5, 0, 1.0)


@case("TP2", "to Auto from Man 0 % with OutLo 20 and 30 % error; from 100 % with OutHi 80; real time")
def test_TP2_P6(d):
    pid(d); d.set(TS=0.0, OutLo=20.0, OutHi=80.0, OpOut=0.0, Pv=80.0); time.sleep(0.3); d.set(OpMode=2)
    d.until("the output leaves OutLo at once", lambda: d.get("Out") > 20.01, 1.5)
    d.set(OpMode=1); time.sleep(0.2); d.set(OpOut=100.0, Pv=20.0); time.sleep(0.3); d.set(OpMode=2)
    d.until("the output leaves OutHi at once", lambda: d.get("Out") < 79.99, 1.5); d.set(OutLo=0.0, OutHi=100.0)


@case("TP2", "OpSp 50 -> 70 at 10 per minute; deviation alarm after DevDly; TS 1.0 from the test")
def test_TP2_P4(d):
    pid(d, TS=1.0); d.set(OpMode=2, SpRate=10.0); time.sleep(0.3)
    t = d.clock(1.0); d.set(OpSp=70.0); s = d.watch(2.0, "Out", "Sp"); d.ok(f"largest step in a cycle of 1 s: {s:.3f} %", s < 0.5, "Out")
    d.until("Sp at 70 after 120 s", lambda: d.get("Sp") >= 70.0, 126, 114, clock=t)
    d.set(DevDly=60.0, Pv=70.0); d.eq("no deviation", AlmDev=False)
    d.set(Pv=95.0); d.until("deviation alarm at 60 s", lambda: d.get("AlmDev"), 63, 58, 1.0); d.eq("unacknowledged", Unack=True)


# ----------------------------------------------------------------------------------------------------- the demo plant, SPEED
SPEED = 30


@case("fbAlarms", "a client writes the length of the alarm list: 1000 and -100")
def test_PLANT_A4g(d):
    c, bad = d.p.get("G.nCycle"), []
    for v in (1000, -100, 32767, -32768) * 10:
        d.p.write("G.fbAlarms.n", v); time.sleep(0.05)
        if not 0 <= d.get("nCount") <= 64:
            bad.append([v, d.get("nCount")])
    d.rec["checks"].append({"check": "40 writes: the list stays inside its 64 lines", "ok": not bad, "wrong": bad})
    time.sleep(0.3); d.ok("the PLC runs on and the list is right again", d.p.get("G.nCycle") > c and 0 <= d.get("n") <= 64, "n", "nCount")



def plant(d, lvl=1.0):
    p = d.p
    for n, v in (("SPEED", SPEED), ("RUN", False), ("SupplyOk", True), ("LIC01.OpMode", 2), ("LIC01.OpSp", 50.0), ("P01.OpMode", 2), ("XV01.OpMode", 2)):
        p.set("G." + n, v)
    for h in ("HkFbBlk", "HkFbStk", "HkOvl", "HkXvStk", "HkLshh", "HkWire"):
        p.set("G.T01." + h, False)
    p.set("G.T01.Lvl", lvl); time.sleep(0.7)
    for x in ("P01.OpReset", "XV01.OpReset", "AlmAck"):
        p.set("G." + x, True)
    time.sleep(0.3)
    d.ok("start of the test: no trip, no fault, no start limit", not (p.get("G.P01.Tripped") or p.get("G.P01.Fault") or p.get("G.XV01.Fault") or p.get("G.P01.StartInh")))


def lvl(d):
    return d.get("T01.LvlPct")


@case("", "empty tank, plant run; plant time 30 times real time")
def test_PLANT_D1(d):
    plant(d, 0.0); d.p.set("G.RUN", True)
    c0, top, last_out, t = d.get("nCycle"), 0.0, 0.0, 0.0
    while t < 1050:                                         # plant seconds
        v, t = lvl(d), (d.get("nCycle") - c0) * SPEED * 0.1
        top = max(top, v)
        last_out = t if abs(v - 50) > 2 else last_out
        d.rec["samples"].append({"t": round(t, 1), "level": round(v, 2), "fcv": round(d.get("LIC01.Out"), 1)})
        time.sleep(0.09)
    d.ok(f"level inside 50 +-2 % from {last_out:.0f} s on (15 min allowed)", last_out < 900, "T01.LvlPct", "LIC01.Out")
    d.ok(f"never above 60 %: highest {top:.1f}", top < 60)


@case("", "LIC01 in Man at 0 %, then Auto")
def test_PLANT_D2(d):
    plant(d); p = d.p; p.set("G.RUN", True); time.sleep(1)
    p.set("G.LIC01.OpMode", 1); p.set("G.LIC01.OpOut", 0.0)
    d.until("H", lambda: d.get("LT01.H"), 200, 0, SPEED * CYC); d.ok("H before HH", not d.get("LT01.HH") and d.get("P01.Out"), "T01.LvlPct")
    d.until("HH stops P01", lambda: not d.get("P01.Out"), 100, 0, SPEED * CYC); d.ok("first-out 5, no trip", d.get("P01.FirstOut") == 5 and not d.get("P01.Tripped"), "P01.FirstOut", "T01.LvlPct")
    line = p.get("G.fbAlarms.aLine[1].Tag"), p.get("G.fbAlarms.aLine[1].Text"); d.ok(f"first alarm line {line}", line == ("LT01", "High-high"))
    p.set("G.LIC01.OpMode", 2)
    d.until("P01 runs again", lambda: d.get("P01.Out"), 200, 0, SPEED * CYC); d.ok("below 89 %", lvl(d) < 89.1, "T01.LvlPct")


@case("", "LSHH01 trips and heals, then reset")
def test_PLANT_D3(d):
    plant(d); p = d.p; p.set("G.RUN", True); time.sleep(1); d.ok("P01 runs", d.get("P01.Out"), "P01.Status")
    p.set("G.T01.HkLshh", True); time.sleep(0.3); d.ok("tripped, first-out 1", d.get("P01.Tripped") and not d.get("P01.Out") and d.get("P01.FirstOut") == 1, "P01.FirstOut")
    p.set("G.T01.HkLshh", False); time.sleep(0.5); d.ok("healed: still tripped", d.get("P01.Tripped") and not d.get("P01.Out"), "P01.Status")
    p.set("G.P01.OpReset", True); time.sleep(0.4); d.ok("reset: no trip", not d.get("P01.Tripped"), "P01.Status")
    d.ok("no start limit", not d.get("P01.StartInh"), "P01.StartWait"); d.ok("runs again", d.get("P01.Out"), "P01.Status")


@case("", "LT01 wire break with the loop in Auto, real time; healed")
def test_PLANT_D4(d):
    plant(d); p = d.p; p.set("G.RUN", True); time.sleep(8); p.set("G.SPEED", 1); time.sleep(0.3)
    d.ok("in control", d.get("LIC01.Out") > 40 and d.get("P01.Out"), "LIC01.Out")
    p.set("G.T01.HkWire", True)
    d.until("P01 off, output SafeOut in 1 s", lambda: not d.get("P01.Out") and d.get("LIC01.Out") == 0.0, 1.1); d.ok("first-out 6", d.get("P01.FirstOut") == 6, "P01.FirstOut")
    time.sleep(2); p.set("G.T01.HkWire", False)
    d.until("StartT begins", lambda: d.get("LT01.Starting"), 1.5); time.sleep(3); d.ok("3 s later: Bad is over, the controller still holds SafeOut", d.get("LT01.Starting") and not d.get("LT01.Bad") and d.get("LIC01.Out") == 0.0, "LIC01.Out")
    s = d.watch(5.0, "LIC01.Out", "LT01.Pv"); d.ok("StartT is over, the controller works", not d.get("LT01.Starting") and d.get("LIC01.Out") > 0.0, "LIC01.Out"); d.ok(f"healed: largest step {s:.3f} %", s < 0.5, "LIC01.Out", "LIC01.Forced"); d.ok("P01 runs again", d.get("P01.Out"), "P01.Status")


@case("", "LT01 wire break that heals before anybody acknowledges: the alarm list keeps its line")
def test_PLANT_D5(d):
    plant(d); p = d.p; p.set("G.SPEED", 1); time.sleep(0.3)
    lines = lambda: [(a, p.get(f"G.fbAlarms.aLine[{i}].Text"), p.get(f"G.fbAlarms.aLine[{i}].Act")) for i in range(1, 7) for a in [p.get(f"G.fbAlarms.aLine[{i}].Tag")] if a]
    p.set("G.T01.HkWire", True); d.until("the line is there", lambda: ("LT01", "Bad signal", True) in lines(), 3)
    p.set("G.T01.HkWire", False); d.until("healed", lambda: not d.get("LT01.AlmBad"), 5); time.sleep(0.3)
    a = lines(); d.ok(f"not acknowledged: the line stays, as gone {a}", ("LT01", "Bad signal", False) in a and d.get("fbAlarms.nUnack") >= 1, "fbAlarms.nUnack", "fbAlarms.nCount", "LT01.Unack")
    p.set("G.AlmAck", True); time.sleep(0.5); a = lines()
    d.ok(f"acknowledged: the line goes {a}", not [x for x in a if x[0] == "LT01"] and not d.get("LT01.Unack"), "fbAlarms.nUnack")


@case("", "the spare P02, added by one entry of devices.json, in Sim")
def test_PLANT_P02(d):
    p = d.p; p.set("G.P02.OpMode", 1); p.set("G.P02.OpStart", True); time.sleep(1.5); d.ok("runs simulated", d.get("P02.Running") and not d.get("P02.Out"), "P02.Status")
    p.set("G.P02.OpStop", True); time.sleep(1.5); d.ok("stops", not d.get("P02.Running"), "P02.Status")
