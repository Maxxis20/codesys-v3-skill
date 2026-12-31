"""opcua.py <host> --bench test station_tests.py [_L1_ ...] : one station, tests P, S, F and X. All times are plant time.
A lane (L1 .. L8) has its own copy of Station 1, so tests.sh runs all lanes at the same time. The record of a run (starts, stops, alarms, levels) is
made by the PLC itself in every pass of 0.5 s; the tests read it afterwards."""
import json
import math
import time
from pathlib import Path

ALM = {1: "overflow", 2: "high level", 3: "high float", 4: "no pump", 5: "low float", 6: "transmitter", 7: "mains", 8: "no supply 5 min", 9: "no voltage",
       10: "no data", 11: "storm", 12: "high float hangs", 13: "flow meter", 14: "no number", 15: "hold", 16: "start limit", 17: "set value",
       42: "supply dip", 43: "Pump01 kept out", 44: "Pump02 kept out", 45: "Pump03 kept out", 46: "main shut"}
PUMP = {1: "drive", 2: "blocked", 3: "thermal lockout", 4: "thermal trip", 5: "dry run", 6: "capacity 25", 7: "capacity 15", 8: "seal"}
HK = dict(QIn=-1.0, SetL=-1.0, Storm=False, LtMode=0, CurOdd=False, FlowOdd=False, Odd=0.0, HighFloat=0, LowWire=False, LowHang=False, Meter0=False, MeterErr=False, Mains=False,
          NoGen=False, Volt=False, KF=1.0, LtOff=0.0, DipPump=0, DipAfter=1.0, DipSeen=False)
HK3 = dict(Rag=0.0, RagStick=False, Therm=False, NoFb=False, FbHang=False, FbLost=False, Weld=False, Seal=False)
SET = dict(Stop=0.6, SetL=0.9, StartD=1.2, StartA=1.5, StartA2=1.8, HighL=2.1, Kp=200.0, Ti=600.0, MaxStarts=10.0, MinRun=120.0, MinRest=180.0, PdHour=3.0, FlushH=6.0)
H = 3600.0


def pump(no, what):
    """number of a pump's alarm"""
    return 17 + (no - 1) * 8 + {v: k for k, v in PUMP.items()}[what]


def name(a):
    return ALM[a] if a in ALM else f"Pump0{(a - 18) // 8 + 1} {PUMP[(a - 18) % 8 + 1]}"


class Rig:
    def __init__(self, p, lane, what):
        self.p, self.x, self.rec = p, f"Rigs.X[{lane}].", {"stimulus": what, "checks": [], "log": []}

    def get(self, n):
        return self.p.get(self.x + n)

    def st(self, n):
        return self.p.get(f"{self.x}Sta.{n}")

    def put(self, n, v):
        self.p.write(self.x + n, v)

    def hk(self, **k):
        for n, v in k.items():
            self.put("Hk." + n.replace("_", "[") + ("]" if "_" in n else ""), v)      # Rag_2 = Rag[2]

    def par(self, **k):
        for n, v in k.items():
            self.put("Sta.P_Set." + n, v)

    def settle(self):
        """one cycle of the PLC and the write that may have fallen into it"""
        c = self.p.get("G.nCycle")
        self.p.wait("G.nCycle", lambda n: n >= c + 2, 5)

    def run(self, secs, hi=None, lo=None, kind=0):
        """runs for that time or until the level or the event comes; returns the seconds that passed"""
        self.put("StopHi", hi if hi is not None else 9.0)
        self.put("StopLo", lo if lo is not None else -1.0)
        self.put("StopKind", kind)
        t0 = self.get("T")
        end = t0 + secs
        self.put("RunTo", end)
        self.settle()
        assert self.get("RunTo") == end or self.get("T") > t0, "RunTo was not taken"
        last = -1.0
        while True:
            self.settle()
            t = self.get("T")
            if t >= min(end, self.get("RunTo")) - 0.01:
                break
            assert t > last, "the rig stands still"
            last = t
        return t - t0

    def fresh(self, hour=12.0, level=0.9, q=10.0, cfg=1):
        """healthy, set values and modes as specified, start limits and rests forgotten, record empty, inflow q (None = daily curve)"""
        self.hk(**HK)
        for k, v in HK3.items():
            for i in (1, 2, 3):
                self.hk(**{f"{k}_{i}": v})
        for n, v in (("nCfg", cfg), ("DsHigh", False), ("DsAge", 0.0), ("Sta.ByHours", False), ("Sta.TariffOn", False)):
            self.put(n, v)
        for n, v in SET.items():
            self.par(**{n: v})
        for i in (1, 2, 3):
            self.put(f"Sta.P[{i}].OpMode", 2)
            self.put(f"Sta.P[{i}].OpBase", True)
        self.put("SetT", (int(self.get("T") / 86400) + 1) * 86400 + (hour - 1.1) * H)      # always a later day
        self.settle()
        self.hk(QIn=0.0, SetL=level)
        self.run(30)
        self.put("Sta.OpReset", True)
        self.run(1.1 * H - 270)
        self.put("Sta.OpAck", True)
        self.hk(SetL=level)
        self.run(240)                                        # the jump of the level looked like inflow
        self.hk(QIn=-1.0 if q is None else q)
        self.put("ClearLog", True)
        self.settle()
        assert self.st("nAlm") == 0 and self.st("nRun") == 0, ("not healthy at the start", [name(i + 1) for i, x in enumerate(self.st("aAlm")) if x], "LtCode", self.st("LtCode"), "level", self.st("L"), "running", self.st("nRun"))

    def log(self, full=False):
        rec = self.x.replace("X[", "Rec[")
        n = self.p.get(rec + "nLog")
        assert n < 400 or full, "record full"
        a = list(zip(*(self.p.get(rec + k)[:n] for k in ("aTime", "aKind", "aPump", "aLev"))))
        self.rec["log"] = [f"{t:8.1f} s  {lv:5.3f} m  " + ({1: "start", 2: "stop", 3: "cleaning", 4: "locked"}[k] + f" Pump0{q}" if k < 100 else
                           ("alarm " if k < 200 else "gone  ") + name(k % 100)) for t, k, q, lv in a]
        return a

    def kinds(self):
        """the kinds of all events, also of a record that is full"""
        rec = self.x.replace("X[", "Rec[")
        return set(self.p.get(rec + "aKind")[:self.p.get(rec + "nLog")])

    def ev(self, kind, no=None):
        """times of the events of a kind"""
        return [t for t, k, q, _ in self.log() if k == kind and no in (None, q)]

    def alarms(self):
        return {k - 100 for _, k, _, _ in self.log() if 100 < k < 200}

    def ok(self, what, good, **seen):
        self.rec["checks"].append({"check": what, "ok": bool(good), **{k: round(v, 3) if isinstance(v, float) else v for k, v in seen.items()}})

    def no_alarm(self, *but):
        a = self.alarms() - set(but)
        self.ok("no other alarm", not a, seen=[name(x) for x in sorted(a)])


def case(lane, what):
    """a function f(r) becomes test_L<lane>_<name>(p); prints its record in one line for results.py"""
    def wrap(f):
        def test(p):
            r = Rig(p, lane, what)
            try:
                f(r)
                r.log(full=f.__name__ == "B11")               # days of work: more than the record holds
            finally:
                bad = [c for c in r.rec["checks"] if not c["ok"]]
                r.rec["verdict"] = "pass" if r.rec["checks"] and not bad else "fail"
                r.rec["log"] = r.rec["log"][:80]
                print("@" + f.__name__ + " " + json.dumps(r.rec), flush=True)
            assert not bad, "; ".join(json.dumps(c) for c in bad)
        globals()[f"test_L{lane}_{f.__name__}"] = test
        return f
    return wrap


def pairs(r):
    """level of the first start of every run, and of the stop that ends it"""
    on, a, b = 0, [], []
    for _, k, _, lv in r.log():
        if k == 1:
            a += [lv] if on == 0 else []
            on += 1
        elif k == 2:
            on -= 1
            b += [lv] if on == 0 else []
    return a, b


# ---------------------------------------------------------------------------------------------------------------- the pump
@case(1, "dry-weather inflow of the daily curve, 4 h")
def P1(r):
    r.fresh(6.0, 0.9, None)
    r.run(4 * H)
    a, b = pairs(r)
    r.ok("starts at 1.20 +- 0.02 m", a and all(abs(x - 1.2) <= 0.02 for x in a), low=min(a), high=max(a), n=len(a))
    r.ok("stops at 0.60 +- 0.02 m", b and all(abs(x - 0.6) <= 0.02 for x in b), low=min(b), high=max(b))
    r.ok("never slower than the lowest speed", r.get("W.SpdMin") >= r.st("NMin") - 0.01, speed=r.get("W.SpdMin"), lowest=r.st("NMin"))
    r.no_alarm()


@case(1, "impeller of the next pump blocked for good; then one that turning backwards frees")
def P2(r):
    r.fresh()
    i = r.st("nLast") % 3 + 1
    if i == 3:                                               # the fixed pump has its own test, F11
        r.run(H, kind=1)
        r.run(H, kind=2)
        i = 1
    r.hk(**{f"Rag_{i}": 1.0, f"RagStick_{i}": True})
    r.run(2 * H, kind=4)
    t = r.ev(3, i)
    r.ok("3 cleanings within 30 min", len(t) == 3 and t[-1] - t[0] <= 1800, times=t)
    r.ok("then blocked", r.st(f"P[{i}].Blocked"))
    end = r.ev(4, i)[0]
    r.run(60)
    nxt = [x for q in {1, 2, 3} - {i} for x in r.ev(1, q) if x >= end - 1]
    r.ok("next pump within 30 s", nxt and nxt[0] - end <= 30, after_s=nxt[0] - end if nxt else None)
    r.no_alarm(pump(i, "blocked"))
    r.fresh()
    i = r.st("nLast") % 3 + 1
    if i == 3:
        r.run(H, kind=1)
        r.run(H, kind=2)
        i = 1
    r.hk(**{f"Rag_{i}": 1.0})
    r.run(1.0 * H)
    r.ok("a rag that comes off: cleaned once, pump goes on", len(r.ev(3)) == 1 and not r.st(f"P[{i}].Blocked"), cleanings=len(r.ev(3)))
    r.no_alarm()


@case(1, "thermal switch of the running pump opens three times; then seal leak")
def P3(r):
    r.fresh(q=30.0)
    for n in (1, 2, 3):
        r.run(H, kind=1)
        i = r.st("nLast")
        if n == 1:
            first = i
        while i != first:                                    # always the same pump: the others off
            r.put(f"Sta.P[{i}].OpMode", 0)
            r.run(10)
            r.run(2 * H, kind=1)
            i = r.st("nLast")
        r.run(20)
        t0 = r.get("T") - r.get("T0")
        r.hk(**{f"Therm_{i}": True})
        r.run(30)
        t = [x for x in r.ev(2, i) if x >= t0 - 0.1]
        r.ok(f"trip {n}: stops at once", t and t[0] - t0 <= 1.5, after_s=t[0] - t0 if t else None)
        r.hk(**{f"Therm_{i}": False})
        r.run(895)
        early = r.st(f"P[{i}].Fault")
        r.run(10)
        if n < 3:
            r.ok(f"trip {n}: back by itself after 15 min", early and not r.st(f"P[{i}].Fault"))
    r.run(600)
    r.ok("locked after the third", r.st(f"P[{i}].ThermLock") and r.st(f"P[{i}].Fault"))
    r.put("Sta.OpReset", True)
    r.run(5)
    r.ok("the operator unlocks it", r.st(f"P[{i}].Avail"))
    r.fresh()
    r.hk(Seal_1=True, Seal_2=True, Seal_3=True)
    r.run(2 * H)
    r.ok("seal leak: warning only, all pumps run", len({q for _, k, q, _ in r.log() if k == 1}) == 3)
    r.no_alarm(*(pump(i, "seal") for i in (1, 2, 3)))


# ---------------------------------------------------------------------------------------------------------------- the station
@case(2, "38 l/s, more than one pump delivers, 4 h")
def S1(r):
    r.fresh(q=38.0)
    r.run(4 * H)
    a, b = pairs(r)
    s = [(t, lv) for t, k, _, lv in r.log() if k == 1]
    r.ok("duty at 1.20 m", all(abs(x - 1.2) <= 0.02 for x in a), levels=a[:5])
    two = [lv for (_, lv) in s if lv > 1.3]
    r.ok("assist at 1.50 m", two and all(abs(x - 1.5) <= 0.02 for x in two), levels=two[:5])
    r.ok("starts at least 10 s apart", all(y[0] - x[0] >= 10 for x, y in zip(s, s[1:])))
    r.ok("never three", r.get("W.nMax") == 2, most=r.get("W.nMax"))
    r.no_alarm()


@case(2, "12 runs in turn; then by hours; then one pump off")
def S2(r):
    r.fresh(q=12.0)
    while len(r.ev(1)) < 12:
        r.run(H, kind=1)
    o = [q for _, k, q, _ in r.log() if k == 1]
    r.ok("1-2-3-1", all(y == x % 3 + 1 for x, y in zip(o, o[1:])), order=o)
    r.run(H, lo=0.55, kind=2)
    r.put("Sta.ByHours", True)
    good = []
    for _ in range(5):
        h = [r.st(f"P[{i}].Hours") for i in (1, 2, 3)]
        r.run(H, kind=1)
        good.append(h[r.st("nLast") - 1] <= min(h) + 1e-6)
        r.run(H, kind=2)
    r.ok("by hours: the one with the fewest", all(good), runs=good)
    r.put("Sta.ByHours", False)
    r.put("Sta.P[2].OpMode", 0)
    r.put("ClearLog", True)
    r.run(2 * H)
    o = [q for _, k, q, _ in r.log() if k == 1]
    r.ok("a pump that is off is left out", 2 not in o and {1, 3} == set(o), order=o)
    r.no_alarm()


@case(2, "start limit 1 in an hour")
def S3(r):
    r.fresh(q=16.0)
    r.par(MaxStarts=1.0)
    r.run(1.5 * H, hi=2.0)
    o = r.ev(1)
    r.ok("three starts, no fourth below 2.0 m", len(o) == 3 and r.get("W.LMax") >= 1.99, starts=o, highest=r.get("W.LMax"))
    r.run(H, kind=1)
    lv = r.get("G.L")
    r.ok("the fourth at 2.10 m, or an hour after the first", lv >= 2.09 or r.ev(1)[3] - o[0] >= 3599, level=lv, after_s=r.ev(1)[3] - o[0])
    r.ok("alarm start limit", 16 in r.alarms())
    r.no_alarm(16, 2)


@case(3, "transmitter 3.0 mA; frozen at 1.0 m while the well fills; frozen while a pump runs. 2 h each")
def S4(r):
    for what, mode in (("3.0 mA", 2), ("frozen, filling", 1), ("frozen, pump runs", 1)):
        r.fresh()
        if "runs" in what:
            r.run(H, kind=1)
            r.run(H, lo=1.0)
        else:
            r.run(H, hi=1.0)
        r.put("ClearLog", True)
        r.hk(LtMode=mode)
        r.run(2 * H)
        a = [t for t, k, _, _ in r.log() if k == 106]
        r.ok(f"{what}: fault found", a and (a[0] <= 12 or mode == 1), after_s=a[0] if a else None)
        r.ok(f"{what}: level within 0.30 to 2.40 m", r.get("W.LMin") >= 0.29 and r.get("W.LMax") <= 2.4, low=r.get("W.LMin"), high=r.get("W.LMax"))
        r.ok(f"{what}: no call-out for the low float at a normal stop", 5 not in r.alarms())
        r.hk(LtMode=0)
        r.run(60)
        r.put("Sta.OpReset", True)
        r.run(60)
        r.ok(f"{what}: healed, reset, good again", r.st("LtOk"))


@case(3, "storm, 45 l/s more")
def S5(r):
    r.fresh(6.0, 1.0, None)
    v0, n0 = r.get("G.VolOvf"), r.st("OvfCount")
    r.hk(Storm=True)
    r.run(4 * H)
    e, t0, t1, v = r.st("aOvf[1].T0"), r.get("G.OvfT0"), r.get("G.OvfT1"), r.get("G.VolOvf") - v0
    r.ok("storm mode", 11 in r.alarms())
    r.ok("one overflow logged", r.st("OvfCount") == n0 + 1)
    r.ok("start within 60 s", abs(e - t0) <= 60, error_s=e - t0)
    end = e + r.st("aOvf[1].Dur")
    r.ok("end within 60 s", abs(end - t1) <= 60, error_s=end - t1)
    m = r.st("aOvf[1].M3")
    r.ok("volume within 20 %", v > 1 and abs(m / v - 1) <= 0.2, logged_m3=m, true_m3=v)
    r.ok("inflow counts what goes over the weir: within 10 % or 1 l/s", r.get("InErr") <= 1.0, worst_beyond_10_percent=r.get("InErr"))
    r.ok("no transmitter fault, no pump locked", not r.alarms() - {1, 2, 3, 11}, seen=[name(x) for x in r.alarms()])


@case(3, "4 h of the daily curve; then over midnight")
def S6(r):
    r.fresh(6.0, 0.9, None)
    r.run(4 * H)
    r.ok("inflow within 10 % or 0.5 l/s", r.get("InErr") <= 0.5, worst_beyond_10_percent=r.get("InErr"))
    r.fresh(22.0, 0.9, None)
    r.run(2 * H - 1)
    t = {k: r.st("Today." + k) for k in ("M3", "Kwh", "InM3", "RunH", "Starts")}
    r.run(2)
    y = {k: r.st("Yesterday." + k) for k in t}
    r.ok("totals of the day frozen at midnight", all(abs(y[k] - t[k]) <= 0.1 for k in t) and y["M3"] > 1, yesterday={k: round(v, 2) for k, v in y.items()})
    r.ok("the new day starts at 0", r.st("Today.M3") < 0.2 and r.st("Today.Starts") <= 1)


@case(4, "Pump02 loses a fifth of its flow after its baseline")
def S7(r):
    r.fresh(q=16.0)
    r.par(PdHour=22.0)
    while min(r.st(f"P[{i}].CapBase") for i in (1, 2, 3)) <= 0:
        r.run(2 * H)
        r.put("ClearLog", True)
    r.run(H, kind=1)
    r.hk(QIn=10.0)                                           # at 16 l/s the weak pump would run on for ever and never start again
    r.put("ClearLog", True)
    r.hk(Rag_2=0.4, RagStick_2=True)
    r.run(12 * H, kind=100 + pump(2, "capacity 15"))
    n = len(r.ev(1, 2))
    r.ok("warning within 10 of its starts", pump(2, "capacity 15") in r.alarms() and n <= 11, starts=n, percent=r.st("P[2].CapPct"))
    r.ok("no cleaning", not r.ev(3))
    r.no_alarm(pump(2, "capacity 15"))


@case(4, "mains failure at 1.0 m with a pump running, back after 20 min; inflow 38 l/s")
def S8(r):
    r.fresh(q=38.0)
    r.run(H, kind=1)
    r.run(30)
    r.run(H, hi=1.45) if r.get("G.L") < 1.45 else None
    r.put("ClearLog", True)
    r.hk(Mains=True)
    r.run(1200)
    s = [t for t, k, _, _ in r.log() if k == 1]
    r.ok("pumps stop at once", r.ev(2) and r.ev(2)[0] <= 1.5, after_s=r.ev(2))
    r.ok("first on the generator 60 s after it is ready", s and 120 <= s[0] <= 130, after_s=s[0] if s else None)
    r.ok("one pump at most", r.st("nRun") == 1 and len(s) == 1, starts=s)
    r.hk(Mains=False)
    t0 = r.get("T") - r.get("T0")
    r.run(300)
    s = [t - t0 for t in r.ev(1) if t > t0]
    r.ok("back on the mains: 60 s, then 30 s apart", len(s) >= 2 and 60 <= s[0] <= 70 and all(b - a >= 30 for a, b in zip(s, s[1:])), after_s=s)
    r.ok("no dry run, no lockout", not r.alarms() - {1, 2, 3, 7}, seen=[name(x) for x in r.alarms()])


@case(5, "03:00, from a run and from a standing well")
def S9(r):
    for lv, q in ((1.15, None), (0.9, None)):                # the second is F14
        r.fresh(2.95, lv, q)
        r.run(1.5 * H)
        a = r.log()
        low, t = min(((x[3], x[0]) for x in a if x[1] == 2), default=(9, 0))
        dur = t - max([x[0] for x in a if x[1] == 1 and x[0] < t] or [0])
        r.ok(f"from {lv} m: down to 0.35 +- 0.03 m", abs(low - 0.35) <= 0.03, level=low, run_s=dur)
        r.ok(f"from {lv} m: not before 03:00", t >= 0.05 * H, at_s=t)
        if lv == 0.9:
            r.ok("within 180 s", 60 <= dur <= 181, run_s=dur)
        r.no_alarm()


@case(6, "seven days of the daily curve")
def S10(r):
    r.fresh(1.2, 0.9, None)
    f, e, v, w, o = r.st("FlushCount"), 0.0, 0.0, r.get("G.VolIn"), r.get("G.VolOut")
    k0, m0 = [sum(r.st(f"P[{i}].{x}") for i in (1, 2, 3)) for x in ("Kwh", "M3")]
    al = set()
    for _ in range(28):
        r.run(6 * H)
        al |= r.alarms()
        r.put("ClearLog", True)
        r.settle()
    e, v = [sum(r.st(f"P[{i}].{x}") for i in (1, 2, 3)) - y for x, y in (("Kwh", k0), ("M3", m0))]
    f = r.st("FlushCount") - f
    r.ok("the main is flushed", f >= 3, times=f)
    r.ok("0.08 to 0.14 kWh/m3", 0.08 <= e / v <= 0.14, kwh_per_m3=e / v)
    r.ok("counted volume within 1 % of the model", abs(v / (r.get("G.VolOut") - o) - 1) <= 0.01, m3=v)
    r.ok("no alarm in seven days", not al, seen=[name(x) for x in sorted(al)])


@case(5, "high float lifted with the transmitter at 1.0 m")
def S11(r):
    r.fresh()
    r.run(H, hi=1.0)
    r.put("ClearLog", True)
    r.hk(HighFloat=1)
    r.run(10)
    r.ok("a pump starts", r.ev(1) and r.ev(1)[0] <= 5, after_s=r.ev(1))
    r.ok("alarm contradiction", 6 in r.alarms())
    r.run(H)
    r.ok("the well empties, transmitter is believed again, the float is reported", r.st("HfBad") and r.st("LtOk") and 12 in r.alarms())


# ------------------------------------------------------------------------------------------- faults found in finished builds
@case(5, "inflow equal to the pumped flow, all pumps running, 2 h")
def F2(r):
    r.fresh(q=50.0)
    r.run(2 * H, hi=1.9)
    r.run(120)
    r.hk(QIn=r.get("G.QOut"))
    r.run(120)
    r.hk(QIn=r.get("G.QOut"))
    lv = r.get("G.L")
    r.run(2 * H)
    r.ok("the level stood still", abs(r.get("G.L") - lv) < 0.03, change_m=r.get("G.L") - lv)
    r.ok("transmitter is believed", 6 not in r.alarms())


@case(4, "converter pump beside the fixed one")
def F3(r):
    r.fresh(q=38.0)
    r.run(8 * H)
    a, on, both = r.log(), set(), 0
    for _, k, q, _ in a:
        on = on | {q} if k == 1 else on - {q} if k == 2 else on
        both += on >= {3} and len(on) > 1
    r.ok("they ran together", both > 0, times=both)
    r.no_alarm()


@case(7, "Auto to Manual while the pump turns backwards")
def F4(r):
    r.fresh()
    r.run(H, kind=1)
    i = r.st("nLast")
    if i == 3:
        r.run(H, kind=2)
        r.run(H, kind=1)
        i = r.st("nLast")
    r.hk(**{f"Rag_{i}": 1.0})
    r.run(H, kind=3)
    for _ in range(100):
        r.run(1)
        if r.st(f"P[{i}].Cmd.Rev"):
            break
    r.ok("it turned backwards", r.st(f"P[{i}].Cmd.Rev"))
    r.put(f"Sta.P[{i}].OpMode", 1)
    r.run(1)
    r.ok("stops", not r.st(f"P[{i}].Cmd.Run"))
    r.run(300)
    r.ok("stays off", not r.st(f"P[{i}].Cmd.Run"))
    r.put(f"Sta.P[{i}].OpStart", True)
    r.run(5)
    r.ok("the next start is forwards", r.st(f"P[{i}].Cmd.Run") and not r.st(f"P[{i}].Cmd.Rev"))


@case(7, "high float hangs, 3 h; with a good and with a dead transmitter")
def F5(r):
    for mode in (0, 2):
        r.fresh()
        r.hk(HighFloat=1, LtMode=mode)
        r.run(3 * H)
        worst = 0
        for i in (1, 2, 3):
            t = r.ev(1, i)
            worst = max([worst] + [sum(x <= y < x + H for y in t) for x in t])
        r.ok(f"transmitter mode {mode}: at most 10 starts of a pump in an hour", 0 < worst <= 10, worst=worst, all=len(r.ev(1)))
        r.ok(f"transmitter mode {mode}: level stays", r.get("W.LMin") >= 0.29 and r.get("W.LMax") <= 2.4, low=r.get("W.LMin"), high=r.get("W.LMax"))


@case(7, "flow meter reads 0 with a good status, 4 h each at 10, 25 and 33 l/s")
def F6(r):
    for q in (10.0, 25.0, 33.0):
        r.fresh(q=q)
        r.run(H, kind=2)
        r.hk(Meter0=True)
        r.put("ClearLog", True)
        r.run(4 * H)
        r.ok(f"{q} l/s: alarm of the meter", 13 in r.alarms())
        r.ok(f"{q} l/s: no cleaning, no lockout, pumps go on", not r.ev(3) and not r.ev(4) and (len(r.ev(1)) > 1 or r.st("nRun") > 0), starts=len(r.ev(1)))
        r.no_alarm(13)


@case(8, "no voltage at the pumps for 5 min, the mains signal stays; two pumps ran")
def F7(r):
    r.fresh(q=39.0)
    r.run(2 * H, hi=1.5)
    r.run(60)
    r.put("ClearLog", True)
    r.hk(Volt=True)
    r.run(330)
    r.ok("alarm, of priority 1 after 5 min", 9 in r.alarms() and 8 in r.alarms() and r.st("nPrio") == 1)
    r.hk(Volt=False)
    r.run(300)
    s = [t - 330 for t in r.ev(1)]
    r.ok("60 s wait, then 30 s apart", len(s) >= 2 and s[0] >= 60 and all(b - a >= 30 for a, b in zip(s, s[1:])), after_s=s)
    r.ok("no pump locked", not r.ev(4))


@case(8, "on the generator (one pump allowed) the others are started by hand; then a hand pump first")
def F8(r):
    r.fresh(q=30.0)
    r.hk(Mains=True)
    r.run(H, kind=1)
    r.run(60)
    i = r.st("nLast")
    for j in {1, 2, 3} - {i}:
        r.put(f"Sta.P[{j}].OpMode", 1)
        r.put(f"Sta.P[{j}].OpStart", True)
    r.run(120)
    r.ok("still one", r.get("W.nMax") == 1, most=r.get("W.nMax"))
    r.fresh(q=0.0)
    r.hk(Mains=True)
    r.run(200)
    r.put("Sta.P[1].OpMode", 1)
    r.put("Sta.P[1].OpStart", True)
    r.run(5)
    r.hk(QIn=38.0)
    r.run(0.3 * H)
    r.ok("a hand pump counts", r.st("P[1].Run") and r.get("W.nMax") == 1, most=r.get("W.nMax"))


@case(8, "wire of the low float broken, at 1.0 m and while a pump runs")
def F9(r):
    for runs in (False, True):
        r.fresh()
        r.run(H, hi=1.0)
        if runs:
            r.run(H, kind=1)
            r.run(20)
        r.put("ClearLog", True)
        r.hk(LowWire=True)
        r.run(0.5 * H)
        a = [t for t, k, _, _ in r.log() if k == 105]
        r.ok("alarm of priority 1 as soon as the reading has moved 0.1 m, here within 100 s", a and a[0] <= 100 and r.st("nPrio") == 1, after_s=a)
        r.ok("the transmitter is not blamed for good", r.st("LtOk") and r.st("LfBad"))
        r.hk(LowWire=False)
        r.run(300)
        r.ok("mended: the pumps run again", r.st("nRun") > 0)


@case(6, "hand pump at its lowest speed beside an automatic one; then a hold")
def F10(r):
    r.fresh(q=30.0)
    r.put("Sta.P[1].OpMode", 1)
    r.put("Sta.P[1].ManSpd", 50.0)
    r.run(H, hi=1.15)
    r.put("Sta.P[1].OpStart", True)
    r.run(5)
    r.ok("hand speed not below the lowest", r.st("P[1].Cmd.Spd") >= r.st("NMin") - 0.01, speed=r.st("P[1].Cmd.Spd"))
    r.hk(QIn=45.0)
    r.run(H)
    r.ok("another pump ran beside it", r.get("W.nMax") >= 2)
    r.no_alarm(2, 3, 11, 1)
    r.fresh(q=20.0)
    r.put("DsHigh", True)
    r.run(H)
    a, _ = pairs(r)
    r.ok("no hold for a station without a flag for it" if not a or a[0] < 1.7 else "hold: start at 1.80 m", bool(a) and abs(a[0] - 1.8) <= 0.02, level=a[0] if a else None)
    r.ok("held at the lowest speed", r.st("nRun") <= 1 and r.get("W.nMax") == 1)
    r.no_alarm(15, 2)


@case(6, "fixed pump blocked for good: it cannot turn backwards")
def F11(r):
    r.fresh()
    r.put("Sta.P[1].OpMode", 0)
    r.put("Sta.P[2].OpMode", 0)
    r.hk(Rag_3=1.0, RagStick_3=True)
    r.run(3 * H, kind=4)
    r.run(5)
    r.ok("3 cleanings, then locked, cleaning over", len(r.ev(3, 3)) == 3 and r.st("P[3].Blocked") and not r.st("P[3].Busy"), cleanings=r.ev(3, 3))
    r.ok("no pump left: alarm of priority 1", r.run(10) and 4 in r.alarms())


@case(2, "NaN and infinity in signals and set values")
def F12(r):
    for bad in (math.nan, math.inf, -math.inf, 3e38):
        r.fresh()
        r.run(H, kind=1)
        r.hk(Odd=bad)
        r.hk(FlowOdd=True, CurOdd=True)
        r.run(60)
        f, c = r.st("Flow"), r.st("P[1].Cur")
        r.ok(f"{bad} in flow and current: refused, alarm", math.isfinite(f) and math.isfinite(c) and f < 1e3 and 14 in r.alarms(), flow=f, current=c)
        r.run(H)
        r.ok("pumps go on, none locked", len(r.ev(1)) >= 2 and not r.ev(4))
        r.hk(FlowOdd=False, CurOdd=False, LtMode=3)
        r.run(30)
        r.ok(f"{bad} as level: transmitter fault", not r.st("LtOk") and math.isfinite(r.st("L")), level=r.st("L"))
        r.hk(LtMode=0)
        r.run(60)
        n = r.st("ParRefused")
        for k in SET:
            r.par(**{k: bad})
            r.run(1)
            r.ok(f"{bad} as {k}: refused", abs(r.st("P_Set." + k) - SET[k]) < 1e-5, seen=str(r.st("P_Set." + k)))
        r.ok("each one counted", r.st("ParRefused") == n + len(SET))
        r.put("Sta.P[1].ManSpd", bad)
        r.run(1)
        r.ok(f"{bad} as hand speed", math.isfinite(r.st("P[1].ManSpd")) and r.st("P[1].ManSpd") <= 100)
        t = {k: r.st("Today." + k) for k in ("M3", "Kwh", "InM3")}
        r.ok("the totals are numbers", all(math.isfinite(v) and v < 1e6 for v in t.values()), **t)
    r.par(StartD=0.65)
    r.run(1)
    r.ok("set values in a wrong order: refused", abs(r.st("P_Set.StartD") - 1.2) < 1e-5)


@case(5, "the pump whose turn it is rests")
def F13(r):
    r.fresh(q=16.0)
    r.run(H, kind=2)
    i = r.st("nLast")
    r.put("Sta.nLast", (i + 1) % 3 + 1)                      # its turn again
    r.par(MinRest=1800.0)
    r.run(H, kind=1)
    r.ok("the next one starts at 1.20 m", r.st("nLast") != i and abs(r.get("G.L") - 1.2) <= 0.02, level=r.get("G.L"), pump=r.st("nLast"), rests=i)


@case(4, "current of Pump01 at 2 A: it runs dry")
def X1(r):
    r.fresh(q=25.0)
    r.put("Sta.P[2].OpMode", 0)
    r.put("Sta.P[3].OpMode", 0)
    r.hk(Odd=2.0, CurOdd=True)
    r.run(3 * H, kind=4)
    a, b = r.ev(1, 1), r.ev(2, 1)
    r.ok("three tries, 10 min apart, then locked", len(b) == 3 and r.st("P[1].DryLock") and all(600 <= y - x <= 700 for x, y in zip(b, a[1:])), starts=a, stops=b)


# ------------------------------------------------------------------------------------------- faults that the second reader found in this build
@case(1, "all thermal switches read open for one pass; then open while there is no voltage")
def R1(r):
    r.fresh(q=30.0)
    r.run(H, kind=1)
    r.run(30)
    for k in range(4):
        r.hk(Therm_1=True, Therm_2=True, Therm_3=True)
        r.run(0.5)
        r.hk(Therm_1=False, Therm_2=False, Therm_3=False)
        r.run(20)
    r.ok("four drop-outs are no trip", not r.ev(4) and r.st("nRun") == 1)
    r.hk(Volt=True, Therm_1=True, Therm_2=True, Therm_3=True)
    r.run(120)
    r.hk(Volt=False, Therm_1=False, Therm_2=False, Therm_3=False)
    r.run(200)
    r.ok("nor is a switch without voltage", not r.ev(4) and r.st("nRun") >= 1)
    r.hk(Therm_1=True)
    r.run(60)
    for k in range(3):                                       # mains, generator, mains: the switch stays open all the time
        r.hk(Mains=True)
        r.run(200)
        r.hk(Mains=False)
        r.run(200)
    r.ok("one trip, three mains failures: tripped, not locked", len(r.ev(4, 1)) == 1 and not r.st("P[1].ThermLock"))
    for k in range(3):
        r.hk(Therm_1=False)
        r.run(0.5)
        r.hk(Therm_1=True)
        r.run(30)
    r.ok("a contact that closes for one pass is no new trip", not r.st("P[1].ThermLock"))


@case(5, "Station 2: meter reads 0 at 49 l/s, the well falls slowly; then a pump that is really blocked")
def R2(r):
    r.fresh(q=49.4, cfg=2)
    r.run(H, kind=1)
    r.run(300)
    r.hk(Meter0=True, KF=1.1, Rag_1=0.1, Rag_2=0.1, Rag_3=0.1)     # the main and the pumps are not quite what the station believes
    r.run(2 * H)
    r.ok("alarm of the meter, no cleaning, none locked", 13 in r.alarms() and not r.ev(3) and not r.ev(4))
    m, o = r.st("Today.M3"), r.get("G.VolOut")
    r.run(2 * H)
    m, o = r.st("Today.M3") - m, r.get("G.VolOut") - o
    r.ok("the volume goes on from the pressure, within 8 % with a main 10 % and pumps 5 % off", abs(m / o - 1) <= 0.08, counted_m3=m, true_m3=o)
    r.fresh(q=20.0, cfg=2)
    i = r.st("nLast") % 3 + 1
    r.hk(**{f"Rag_{i}": 1.0, f"RagStick_{i}": True})
    r.run(3 * H, kind=4)
    r.ok("a blocked pump is still found", len(r.ev(3, i)) == 3 and r.st(f"P[{i}].Blocked") and 13 not in r.alarms(), cleanings=len(r.ev(3, i)))


@case(8, "transmitter dead and then the wire of the low float broken")
def R3(r):
    r.fresh()
    r.hk(LtMode=2)
    r.run(60)
    r.put("ClearLog", True)
    r.hk(LowWire=True)
    r.run(700)
    a = [t for t, k, _, _ in r.log() if k == 105]
    r.ok("alarm of priority 1 after 10 min, before the high float", a and a[0] <= 610 and r.get("W.LMax") < 2.3, after_s=a, level=r.get("W.LMax"))


@case(8, "low float open for 4 s at 1.0 m, then good again")
def R4(r):
    r.fresh()
    r.run(H, hi=1.0)
    r.hk(LowWire=True)
    r.run(4)
    r.hk(LowWire=False)
    r.run(5)
    r.ok("the transmitter is doubted", not r.st("LtOk"))
    r.run(300)
    r.ok("and believed again without a reset", r.st("LtOk"))
    r.run(H)
    a, b = pairs(r)
    r.ok("normal running", a and b and abs(a[-1] - 1.2) <= 0.02 and abs(b[-1] - 0.6) <= 0.02, start=a[-1:], stop=b[-1:])


@case(7, "hold while the fixed pump runs by hand")
def R5(r):
    r.fresh(q=45.0)
    r.put("DsHigh", True)
    r.put("Sta.P[3].OpMode", 1)
    r.run(H, hi=1.0)
    r.put("Sta.P[3].OpStart", True)
    r.run(H, hi=1.8)
    r.run(60)
    r.ok("the converter pump beside it runs at 100 %, not without flow", r.st("nRun") == 2 and r.st("Speed") >= 99, speed=r.st("Speed"), running=r.st("nRun"))


@case(3, "transmitter frozen at 2.2 m, overflow")
def R6(r):
    r.fresh(q=60.0)
    r.run(2 * H, hi=2.2)
    r.hk(LtMode=1)
    n = r.st("OvfCount")
    r.run(2 * H)
    r.ok("transmitter fault", 6 in r.alarms())
    r.ok("overflow recorded, its volume marked as incomplete", r.st("OvfCount") == n + 1 and r.st("aOvf[1].NoVol"))


@case(4, "a running hand pump is switched to Auto while the level wants a pump")
def R7(r):
    r.fresh(q=20.0)
    r.put("Sta.P[1].OpMode", 1)
    r.put("Sta.P[2].OpMode", 0)
    r.put("Sta.P[3].OpMode", 0)
    r.run(H, hi=1.3)
    r.put("Sta.P[1].OpStart", True)
    r.run(20)
    r.put("Sta.P[1].OpMode", 2)
    r.run(60)
    r.ok("it runs on", len(r.ev(1)) == 1 and not r.ev(2), stops=r.ev(2))


@case(7, "a flow of 1E10 for one pass")
def R8(r):
    r.fresh(q=20.0)
    r.run(H, kind=1)
    r.run(60)
    m = r.st("Today.M3")
    r.hk(Odd=1.0e10, FlowOdd=True)
    r.run(0.5)
    r.hk(FlowOdd=False)
    r.run(1)
    r.ok("refused", r.st("Today.M3") - m < 0.2, added_m3=r.st("Today.M3") - m)


@case(4, "two pumps wanted, 20 min after the change to the generator (Station 2, two allowed)")
def R9(r):
    r.fresh(q=40.0, cfg=2)
    for i in (1, 2, 3):
        r.put(f"Sta.P[{i}].OpMode", 0)
    r.hk(Mains=True)
    r.run(1200)
    r.hk(SetL=1.9)
    for i in (1, 2, 3):
        r.put(f"Sta.P[{i}].OpMode", 2)
    r.run(120)
    s = r.ev(1)
    r.ok("two, 30 s apart", len(s) == 2 and s[1] - s[0] >= 30, starts=s)


# ------------------------------------------------------------------------------------------- stretch: electricity tariff
@case(8, "four dry days without and four with the tariff; hours above 1.5 x the median of the day are dear; then a storm in a dear hour")
def E1(r):
    price = json.loads((Path(__file__).parent / "stations.json").read_text())["levels"]["prices"]
    med = sum(sorted(price)[11:13]) / 2
    cost, kwh, dear = {}, {}, {}
    for on in (False, True):
        r.fresh(4.0, 0.9, None)
        r.put("Sta.TariffOn", on)
        c, k, d, old = 0.0, 0.0, 0.0, r.st("Today.Kwh")
        for n in range(96):                                  # one hour after the other. One day says nothing: what is left in the well at its end is worth more than the tariff saves in it
            h = (4 + n) % 24
            r.run(H)
            now = r.st("Today.Kwh")
            e = now - old if now >= old else now             # the totals start again at midnight
            c, k, old = c + e * price[h], k + e, now
            d += e if price[h] >= 1.5 * med else 0.0
            if not on or n != 18:                            # the starts of the first day; the record is full after some days
                continue
            on_, a = 0, []
            for t, kind, _, lv in r.log():
                if kind == 1:
                    a += [((t / H + 4) % 24, lv)] if on_ == 0 else []
                on_ += {1: 1, 2: -1}.get(kind, 0)
            lead = [lv for t, lv in a if 7.1 < t < 8.9 or 17.1 < t < 18.9]
            late = [lv for t, lv in a if 9.05 < t < 9.95 or 19.05 < t < 19.95]
            r.ok("dear hours: start at 1.40 m", lead and all(abs(x - 1.4) <= 0.02 for x in lead), levels=[round(x, 3) for x in lead])
            r.ok("after 2 h as always, 1.20 m", late and all(abs(x - 1.2) <= 0.02 for x in late), levels=[round(x, 3) for x in late])
            r.no_alarm()
        cost[on], kwh[on], dear[on] = c / 100, k, d
    r.ok("less energy in the dear hours", dear[True] < dear[False], without_kwh=dear[False], with_kwh=dear[True])
    r.ok("the four days cost less", cost[True] < cost[False], without_eur=cost[False], with_eur=cost[True], without_kwh=kwh[False], with_kwh=kwh[True])
    r.fresh(7.2, 1.3, 60.0)
    r.put("Sta.TariffOn", True)
    r.run(1.5 * H)
    r.ok("no saving in a storm: all pumps", r.st("Storm") and r.st("nRun") == 3, level=r.st("L"))
    r.put("Sta.TariffOn", False)


@case(2, "the main is partly shut: much pressure, little flow, the meter is right")
def R10(r):
    r.fresh()
    r.run(H, kind=1)
    r.run(120)
    r.hk(KF=8.0)
    r.run(3 * H)
    r.ok("the meter is not blamed, no pump cleaned or locked", 13 not in r.alarms() and not r.ev(3) and not r.ev(4), flow=r.st("Flow"), seen=[name(x) for x in r.alarms()])
    r.hk(Meter0=True)
    r.run(2 * H)
    r.ok("a dead meter is found here too", 13 in r.alarms())
    m, o = r.st("Today.M3"), r.get("G.VolOut")
    r.run(2 * H)
    m, o = r.st("Today.M3") - m, r.get("G.VolOut") - o
    r.ok("and the volume follows the pump curve, within 10 %", abs(m / o - 1) <= 0.1, counted_m3=m, true_m3=o)
    r.fresh()
    r.hk(KF=8.0, LtMode=2)                                   # the floats run the pumps, the level is not known
    r.run(4 * H)
    r.ok("nor blamed while the transmitter is dead", r.st("Backup") or 6 in r.alarms())
    r.ok("no alarm of the meter then", 13 not in r.alarms() and len(r.ev(1)) > 0, starts=len(r.ev(1)))
    r.fresh()
    r.hk(Meter0=True, LtMode=2)
    r.run(2 * H)
    t = [t for t, k, _, _ in r.log() if k == 113]
    r.ok("a dead meter is found with a dead transmitter too, in the first run", t and t[0] - r.ev(1)[0] <= 30, after_s=t[0] - r.ev(1)[0] if t else None)


@case(7, "the reading freezes while a pump runs, then all pumps are switched off")
def R11(r):
    r.fresh()
    r.put("Sta.P[1].OpMode", 0)                              # the fixed pump: the check needs one at full speed
    r.put("Sta.P[2].OpMode", 0)
    r.run(H, kind=1)
    r.run(H, lo=1.0)
    r.hk(LtMode=1)
    r.run(50)
    for i in (1, 2, 3):
        r.put(f"Sta.P[{i}].OpMode", 0)
    r.run(680)
    r.ok("frozen is found by the balance, before any float", r.st("LtCode") == 2 and not r.st("Io.HighFloat"), code=r.st("LtCode"))
    r.fresh()
    r.run(H, kind=1)
    r.run(100)
    r.hk(QIn=0.0)
    r.run(3 * H)
    r.ok("a dry sewer after a stop is no frozen reading", r.st("LtOk") and 6 not in r.alarms() and r.st("nRun") == 0)


@case(8, "transmitter reads 0.5 m too much; then 1.0 m too little")
def R12(r):
    for off, q in ((0.5, 10.0), (-1.0, 40.0)):
        r.fresh(q=q)
        r.hk(LtOff=off)
        r.run(8 * H)
        n = len([1 for _, k, _, _ in r.log() if k == 106])
        r.ok(f"{off} m: believed again once at most, then the floats run the station", 1 <= n <= 2 and not r.st("LtOk"), faults=n)
        r.ok(f"{off} m: no overflow", r.get("W.LMax") < 2.7, highest=r.get("W.LMax"))
        good = 0
        for _ in range(28):                                  # 28 h more: a day later it must not be believed again
            r.put("ClearLog", True)
            r.settle()
            r.run(H)
            good += r.st("LtOk")
        r.ok(f"{off} m: stays doubted until the operator resets", good == 0, hours_believed=good)
        r.hk(LtOff=0.0)                                      # wherever the level and the floats are; R16 has the low float down
        r.run(300)
        r.ok(f"{off} m: also when it reads right again", not r.st("LtOk"), low_float_up=r.st("Io.LowOk"))
        r.put("Sta.OpReset", True)
        r.run(5)
        r.ok(f"{off} m: the reset frees it", r.st("LtOk"))


@case(2, "a hold comes while a converter pump and the young fixed pump run")
def R13(r):
    r.fresh(q=45.0)
    r.put("Sta.P[2].OpMode", 0)
    r.put("Sta.P[3].OpMode", 0)
    r.run(H, kind=1)
    r.run(150)
    r.put("Sta.P[3].OpMode", 2)
    r.run(H, kind=1)
    r.run(30)
    r.ok("both run", r.st("nRun") == 2 and r.st("P[3].Run"))
    r.put("DsHigh", True)
    r.run(110)
    r.ok("the fixed pump stopped, the converter pump goes on", r.ev(2) and not r.ev(2, 1) and len(r.ev(2, 3)) == 1, stops=r.ev(2), level=r.st("L"))


@case(5, "cleaning on the generator")
def R14(r):
    r.fresh(q=20.0)
    r.hk(Mains=True)
    r.run(300)
    i = r.st("nLast") % 3 + 1
    if i == 3:
        r.run(H, kind=1)
        r.run(H, kind=2)
        i = 1
    r.hk(**{f"Rag_{i}": 1.0})
    r.run(3 * H, kind=3)
    c = r.ev(3)[0]
    r.run(120)
    s = [t for t in r.ev(1, i) if t > c]
    r.ok("backwards 15 s after the stop, then full speed 15 s later", len(s) >= 2 and s[1] - s[0] <= 17, starts=s, cleaning=c)


@case(6, "steady overflow with three pumps, one trips; at eight times after the level has settled")
def R15(r):
    seen = []
    for d in (100, 170, 240, 310, 380, 450, 520, 590):
        r.fresh(q=63.0)
        r.hk(SetL=2.72)
        r.run(1500 + d)
        assert r.st("nRun") == 3 and r.st("OvfAct"), "no steady overflow"
        r.hk(Therm_3=True)
        r.run(1300)
        seen.append(r.st("LtCode"))
        r.hk(Therm_3=False)
    r.ok("the transmitter is believed", not any(seen), codes=seen)


@case(1, "a doubted transmitter that read too much comes right while the low float is down; one that jumps up for 3 s; then a broken wire of the float")
def R16(r):
    for off, wait in ((0.5, 0.5), (0.5, 5.0), (1.0, 0.5), (1.5, 0.5)):
        r.fresh(q=10.0)
        r.hk(LtOff=off)
        r.run(12 * H)                                        # doubted twice: until the reset
        a = f"{off} m, {wait} s after the float went down"
        r.ok(f"{a}: doubted before", r.st("LtCode") == 4 and not r.st("LtOk"), code=r.st("LtCode"))
        r.run(4 * H, lo=0.30)
        r.run(wait)
        r.put("ClearLog", True)
        r.settle()
        low, level = r.st("Io.LowOk"), r.get("G.L")
        r.hk(LtOff=0.0)
        r.run(30)
        r.ok(f"{a}: not believed, the low float not called bad", not low and not r.st("LtOk") and not r.st("LfBad") and 5 not in r.alarms(), float_up_before=low, level=level, believed=r.st("LtOk"), float_bad=r.st("LfBad"))
        r.run(600)
        r.ok(f"{a}: still so 10 min later", not r.st("LtOk") and 5 not in r.alarms(), believed=r.st("LtOk"))
    r.fresh(q=10.0)
    r.hk(LtOff=0.5)
    r.run(12 * H, kind=106)                                  # the first contradiction
    r.put("ClearLog", True)
    r.settle()
    r.hk(LtOff=0.0)
    r.run(20)
    r.ok("first contradiction, right again at once: 20 s later not believed, the float not called bad", not r.st("LtOk") and not r.st("LfBad"), believed=r.st("LtOk"), float_bad=r.st("LfBad"))
    r.run(120)
    r.ok("2 min later believed, no alarm of the float in between", r.st("LtOk") and 5 not in r.alarms(), code=r.st("LtCode"), seen=[name(x) for x in sorted(r.alarms())])
    r.fresh(q=10.0)
    r.hk(LtOff=0.5)
    r.run(12 * H, kind=106)
    r.hk(LtMode=3, Odd=19.6)
    r.run(3)
    r.hk(LtMode=0)
    r.run(15)
    r.ok("a jump to 3.9 m for 3 s is no living transmitter", not r.st("LtOk") and not r.st("LfBad"), believed=r.st("LtOk"), float_bad=r.st("LfBad"))
    for q, hi in ((5.0, 0.7), (10.0, 1.0), (40.0, 1.5)):
        r.fresh(q=q)
        for i in (1, 2, 3):
            r.put(f"Sta.P[{i}].OpMode", 0)
        r.run(4 * H, hi=hi)
        r.put("ClearLog", True)
        r.settle()
        r.hk(LowWire=True)
        r.run(600)
        a = [t for t, k, _, _ in r.log() if k == 105]
        most = 0.1 * 7500 / q + 20                           # area 7.5 m2; the published version needs about 12 s more than the rise
        r.ok(f"wire broken at {hi} m, {q} l/s: the float is found, at most 20 s after 0.1 m of rise", a and a[0] <= most and r.st("LfBad") and r.st("LtOk"), after_s=a, most=most)


# ------------------------------------------------------------------------------------------- K1..K14: faults that readers found in a build for another controller
# K1 and K3 need a restart (restart_tests.py), K7 has a second half in chain_tests.py
def on_generator(r, q=20.0, **k):
    """healthy, then on the generator with one pump running for 20 s; returns its number"""
    r.fresh(q=q, **k)
    r.hk(Mains=True)
    r.run(2 * H, kind=1)
    r.run(20)
    return r.st("nLast")


def starts_in_h(r):
    return max([sum(x <= y < x + H for y in t) for t in (r.ev(1, i) for i in (1, 2, 3)) for x in t] + [0])


@case(1, "high float hangs and the transmitter is dead, 20 l/s; the transmitter dies later; a storm with a flickering low float")
def K2(r):
    r.fresh(q=20.0)
    r.hk(HighFloat=1, LtMode=2)
    r.run(4 * H)
    r.ok("both at once, 4 h: no overflow, start limit kept", r.get("W.LMax") < 2.6 and starts_in_h(r) <= 10, high=r.get("W.LMax"), starts=starts_in_h(r))
    r.fresh(q=20.0)
    r.hk(HighFloat=1)
    r.run(3 * H)
    r.put("ClearLog", True)
    r.hk(LtMode=2)
    r.run(2 * H)
    r.ok("the transmitter dies 3 h later: no overflow", r.get("W.LMax") < 2.6, high=r.get("W.LMax"))
    r.fresh()
    r.hk(LtMode=2, QIn=60.0, SetL=2.35)
    r.run(120)
    for _ in range(2):
        r.hk(LowWire=True)
        r.run(1)
        r.hk(LowWire=False)
        r.run(100)
    t = 0.0 if r.st("nRun") > 0 else r.run(900, kind=1)
    r.ok("the low float flickers twice in the storm: a pump runs again within 360 s", t <= 360, after_s=t)


@case(1, "the transmitter is dead for 1 to 2 h while the pumps run by the floats, then good again at the reading at which it died")
def K15(r):
    r.fresh(q=20.0)
    r.hk(LtMode=2)
    r.run(60)
    r.hk(HighFloat=1)                                        # not before: it would contradict a good transmitter
    r.run(H)
    for _ in range(100):                                     # back at the worst moment: pumps at rest, but they ran within the 10 min window of the check
        r.run(30)
        if r.st("nRun") == 0 and abs(r.st("lvlV")) > 1.0:
            break
    r.hk(HighFloat=0, LtMode=0, QIn=0.0, SetL=r.st("L"))
    r.run(1800)
    r.ok("believed again, no alarm left", r.st("LtOk") and r.st("nAlm") == 0, code=r.st("LtCode"))
    r.put("Sta.OpReset", True)
    r.run(5)


@case(2, "the meter fails while the level stands still with three pumps: no number, then 0")
def K4(r):
    for what in ("no number", "0"):
        r.fresh(q=60.0)
        r.hk(SetL=1.9)
        r.run(900)
        r.hk(SetL=2.2)
        for secs in (30, 30, 900):
            r.hk(QIn=r.get("G.QOut"))
            r.run(secs)
        r.ok(f"{what}: three pumps, the level stands", r.st("nRun") == 3 and abs(r.get("G.L") - 2.2) < 0.15, level=r.get("G.L"), run=r.st("nRun"))
        r.hk(**(dict(Odd=math.nan, FlowOdd=True) if what == "no number" else dict(Meter0=True)))
        r.run(1800)
        r.ok(f"{what}: an alarm for the meter, none for the transmitter", r.st("LtCode") == 0 and 6 not in r.alarms() and r.alarms() & {13, 14}, seen=[name(x) for x in sorted(r.alarms())])
        q, e = r.get("G.QOut"), r.st("QPress")
        r.ok(f"{what}: the flow from the pressure is right within 10 %", abs(e / q - 1) <= 0.1, true=q, used=e)


@case(3, "pump limit of the generator: a request that comes back in the minimum run, and a second start by hand")
def K5(r):
    for what in ("transmitter gone for 3 s", "level down and up"):
        r.fresh(q=0.0)
        r.hk(Mains=True, SetL=1.3)
        r.run(900, kind=1)
        r.run(10)
        r.hk(**(dict(LtMode=2) if what[0] == "t" else dict(SetL=0.5)))
        r.run(3 if what[0] == "t" else 8)
        r.hk(**(dict(LtMode=0) if what[0] == "t" else dict(SetL=1.3)))
        r.run(100)
        r.ok(f"{what}: one pump at most", r.get("W.nMax") == 1, most=r.get("W.nMax"))
    for k in range(4):
        r.fresh(q=0.0, cfg=2)
        r.hk(Mains=True, SetL=1.0)
        r.run(200)
        for i in (1, 2):
            r.put(f"Sta.P[{i}].OpMode", 1)
        r.put("Sta.P[1].OpStart", True)
        r.run(30)
        r.hk(SetL=1.4)
        if k:
            r.run(0.5 * k)
        r.put("Sta.P[2].OpStart", True)
        r.run(60)
        r.ok(f"Station 2, two allowed, second hand start {0.5 * k} s after the level: two", r.get("W.nMax") == 2, most=r.get("W.nMax"))


@case(4, "a run feedback hangs on the generator, then the mains is back")
def K6(r):
    i = on_generator(r)
    r.hk(**{f"FbHang_{i}": True})
    r.run(5)
    r.hk(Mains=False)
    r.run(120)
    r.ok("back on the mains within 2 min", r.st("SupplyOk") and not r.st("OnGen"))
    r.run(3 * H)
    r.ok("no overflow, the other pumps run", r.get("W.LMax") < 2.1 and len(r.ev(1)) > 3, high=r.get("W.LMax"))


@case(5, "no number in set values of the library blocks inside; one pump only")
def K7(r):
    for n in ("P[1].M.FbTime", "P[1].M.StartWin", "Pid.Td", "Pid.SpRate"):
        for x in (math.nan, math.inf, 3.0e38):
            r.fresh(q=20.0)
            for i in (2, 3):
                r.put(f"Sta.P[{i}].OpMode", 0)
            r.put("Sta." + n, x)
            r.run(2 * H)
            bad = [k for k in ("Sta.Speed", "Sta.P[1].Hours", "Sta.P[1].Kwh", "Sta.Today.M3") if not math.isfinite(r.get(k))]
            r.ok(f"{n} = {x}: the pump keeps the level, all numbers", r.get("W.LMax") < 1.6 and not bad and len(r.ev(1)) > 1, high=r.get("W.LMax"), bad=bad)


@case(4, "converters that lose their feedback with the voltage, too early or for longer; then a real fault of a drive")
def K8(r):
    def faults():
        return [r.st(f"P[{i}].FaultCode") for i in (1, 2, 3)]

    def all_fb(on):
        r.hk(NoFb_1=on, NoFb_2=on, NoFb_3=on)

    for what, early, off, late, sig in (("outage of 5 min, drives ready with the mains", 0, 300, 0, "Mains"), ("the same, ready 20 s later", 0, 300, 20, "Mains"),
                                        ("dip of 1 s, ready 5 s later", 0, 1, 5, "Volt"), ("dip of 2 s, ready 30 s later", 0, 2, 30, "Volt"),
                                        ("feedback gone 0.5 s before the voltage signal", 0.5, 60, 20, "Volt")):
        r.fresh(q=20.0)
        r.run(H, kind=1)
        r.run(20)
        all_fb(True)
        if early:
            r.run(early)
        r.hk(**{sig: True, "NoGen": True})
        r.run(off)
        r.hk(**{sig: False})
        if late:
            r.run(late)
        all_fb(False)
        t = r.run(900, kind=1)
        r.run(5)
        r.ok(f"{what}: a pump runs again, no drive in fault", r.st("nRun") > 0 and faults() == [0, 0, 0], after_s=t, faults=faults())
    r.fresh(q=60.0)
    r.hk(SetL=1.9)
    r.run(300)
    n = r.st("nRun")
    all_fb(True)                                             # too short for the voltage relay, long enough for contactors and converters
    r.run(3)
    all_fb(False)
    r.run(300)
    r.ok("three pumps run, a dip of 3 s that the voltage signal does not show: no drive in fault, all run again", n == 3 and r.st("nRun") == 3 and faults() == [0, 0, 0], before=n, after=r.st("nRun"), faults=faults())
    r.fresh(q=20.0)
    r.run(H, kind=1)
    r.run(20)
    i = r.st("nLast")
    r.put("ClearLog", True)
    r.hk(**{f"NoFb_{i}": True})
    r.run(120)
    r.ok("a real fault of one drive: its alarm, another pump runs", pump(i, "drive") in r.alarms() and r.st("nRun") == 1 and not r.st(f"P[{i}].Run"), seen=[name(x) for x in sorted(r.alarms())])


@case(6, "totals of a pump after years: 3000 h, 400 000 m3, 60 000 kWh, then one hour more")
def K9(r):
    r.fresh(q=30.0)
    old = {k: r.get("Sta.P[1]." + k) for k in ("M.rSec", "M3", "Kwh")}
    try:
        for k, v in (("M.rSec", 3000 * H), ("M3", 4.0e5), ("Kwh", 6.0e4)):
            r.put("Sta.P[1]." + k, v)
        r.hk(SetL=1.5)
        r.put("Sta.P[1].OpMode", 1)
        r.put("Sta.P[1].OpStart", True)
        r.run(10)
        a = [r.get("Sta.P[1]." + k) for k in ("Hours", "M3", "Kwh")]
        r.hk(SetL=1.5)
        r.run(H)
        d = [r.get("Sta.P[1]." + k) - x for k, x in zip(("Hours", "M3", "Kwh"), a)]
        r.ok("1 h, more than 60 m3, more than 8 kWh", 0.98 < d[0] < 1.02 and d[1] > 60 and d[2] > 8, more=[round(x, 2) for x in d])
    finally:
        for k, v in old.items():
            r.put("Sta.P[1]." + k, v)


@case(7, "a low float that never goes down; healthy floats with a dead transmitter")
def K10(r):
    dry = {pump(i, "dry run") for i in (1, 2, 3)}
    r.fresh(q=5.0)
    r.hk(LowHang=True, SetL=2.35)
    r.run(3 * H)
    r.ok("good transmitter, 3 h: no dry run", r.get("W.LMin") >= 0.32 and not r.alarms() & dry, low=r.get("W.LMin"))
    r.fresh(q=5.0)
    r.hk(LtMode=2)
    r.run(6 * H)
    r.ok("dead transmitter, healthy floats, 6 h: no alarm of the low float", 5 not in r.alarms(), seen=[name(x) for x in sorted(r.alarms())])
    r.fresh(q=5.0)
    r.hk(LowHang=True, LtMode=2)
    r.run(3 * H)
    s = r.ev(1)
    r.ok("dead transmitter too: one dry stop ends the emptying, the other pumps are kept for the next filling", len(s) > 1 and all(b - a > 1800 for a, b in zip(s, s[1:])) and r.get("W.LMax") < 2.6 and not r.ev(4),
         starts=s, high=r.get("W.LMax"), locked=len(r.ev(4)))


@case(8, "Manual while it turns backwards, then Start: the speed")
def K11(r):
    r.fresh()
    for i in (2, 3):
        r.put(f"Sta.P[{i}].OpMode", 0)
    r.hk(Rag_1=1.0)
    r.run(3 * H, kind=3)
    for _ in range(100):
        r.run(1)
        if r.st("P[1].Cmd.Rev"):
            break
    r.run(3)
    r.put("Sta.P[1].OpMode", 1)
    r.run(200)                                               # its rest; a start before it is over is refused
    r.put("Sta.P[1].OpStart", True)
    r.run(20)
    r.ok("runs forwards at 100 %", r.st("P[1].Run") and not r.st("P[1].Cmd.Rev") and r.st("P[1].SpdNow") > 99, speed=r.st("P[1].SpdNow"))


@case(1, "on the generator (one pump allowed) a run feedback hangs, 3 h; that pump Off; its thermal switch open; then a contactor that is really welded")
def K12(r):
    for what in ("feedback hangs", "and that pump switched Off", "and its thermal switch open"):
        i = on_generator(r)
        r.hk(**{f"FbHang_{i}": True})
        if "thermal" in what:
            r.hk(**{f"Therm_{i}": True})
        r.run(900)
        if "Off" in what:
            r.put(f"Sta.P[{i}].OpMode", 0)
        r.run(3 * H)
        r.ok(f"{what}: no overflow, one pump at a time", r.get("W.LMax") < 2.6 and r.get("W.nMax") == 1, high=r.get("W.LMax"), over_m3=r.get("G.VolOvf"), most=r.get("W.nMax"))
    i = on_generator(r, q=38.0)
    r.hk(**{f"Weld_{i}": True})
    r.put(f"Sta.P[{i}].OpMode", 0)
    r.put("ClearLog", True)
    r.run(1200)
    r.ok("a pump that really runs on holds the place: no second one", not r.ev(1), starts=r.ev(1))


@case(3, "3 h after a storm, and with a high float found hanging: the transmitter is gone for 1 s")
def K13(r):
    for hang in (False, True):
        r.fresh(q=5.0)
        r.hk(**(dict(HighFloat=1) if hang else dict(SetL=2.35)))
        r.run(4 * H)
        r.ok("the backup is at rest", r.st("fbFloats.N") == 0 and r.st("HfBad") == hang)
        if r.st("nRun"):
            r.run(H, kind=2)
        r.hk(SetL=1.0, QIn=0.0)
        r.run(30)
        r.put("ClearLog", True)
        r.hk(LtMode=2)
        r.run(1)
        r.hk(LtMode=0)
        r.run(120)
        r.ok(f"{'hanging float' if hang else 'after the storm'}: no pump starts", not r.ev(1) and not r.st("Backup"), starts=r.ev(1))


@case(8, "dead transmitter and a hanging high float: the well is emptied to the low float, then a wave lifts that float again after 1 to 10 s")
def K14(r):
    r.fresh(q=20.0)
    r.hk(HighFloat=1, LtMode=2)
    again = []
    for wave in (1.0, 1.5, 2.0, 2.5, 4.0, 10.0):
        r.run(3 * H, lo=0.3)
        r.run(wave)
        r.hk(SetL=0.36)
        r.put("ClearLog", True)
        r.settle()
        r.run(150)
        again += [f"{wave} s: {x:.0f} s later" for x in r.ev(1)[:1]]
        r.run(600)
    r.ok("no pump within 150 s after the low float stopped them", not again, seen=again)


# ---- from the independent read of 2026-12-26
@case(7, "a low float that never goes down and a dead transmitter: 12 h at 5 l/s, 8 h at 10 l/s; the same with a frozen one")
def B1(r):
    for q, hours, mode in ((5.0, 12, 2), (10.0, 8, 2), (10.0, 8, 1)):
        r.fresh(level=1.0, q=q)
        r.hk(LowHang=True, LtMode=mode)
        r.run(hours * H)
        what = f"{q:.0f} l/s, transmitter {('', 'frozen', 'dead')[mode]}"
        r.ok(f"{what}: no pump locked for running dry", not any(r.st(f"P[{i}].DryLock") for i in (1, 2, 3)), locked=[i for i in (1, 2, 3) if r.st(f"P[{i}].DryLock")], dry=[r.st(f"P[{i}].nDry") for i in (1, 2, 3)])
        r.ok(f"{what}: no overflow", 1 not in r.alarms(), alarms=[name(x) for x in sorted(r.alarms())])


@case(8, "three pumps run and all thermal switches open together, closed again after 30 s")
def B2(r):
    r.fresh()
    r.hk(SetL=2.0, QIn=75.0)
    for _ in range(40):
        if r.st("nRun") == 3:
            break
        r.run(15)
    r.ok("three pumps run", r.st("nRun") == 3, run=r.st("nRun"))
    r.run(20)
    t0 = r.get("T") - r.get("T0")                       # as in the record
    r.hk(Therm_1=True, Therm_2=True, Therm_3=True)
    r.run(30)
    r.hk(Therm_1=False, Therm_2=False, Therm_3=False)
    r.run(1000)
    a = r.alarms()
    r.ok("a thermal trip of each pump is counted and shown", all(pump(i, "thermal trip") in a for i in (1, 2, 3)), alarms=[name(x) for x in sorted(a)])
    s = [round(t - t0, 1) for t in r.ev(1) if t > t0]
    r.ok("no hot motor starts within 15 min after its switch closed", s and all(t >= 925 for t in s), starts=s[:8])
    r.ok("then they run again", s, starts=s[:8])


@case(5, "the main is shut for 25 min at 10 l/s, then open again; with a good and with a dead transmitter")
def B4(r):
    for mode in (0, 2):
        r.fresh(level=1.1, q=10.0)
        r.hk(LtMode=mode, KF=1.0e6)
        r.run(25 * 60)
        r.hk(KF=1.0)
        r.run(2 * H)
        what = f"transmitter {'dead' if mode else 'good'}"
        r.ok(f"{what}: no pump locked for running dry, the well was full", not any(r.st(f"P[{i}].DryLock") for i in (1, 2, 3)), dry=[r.st(f"P[{i}].nDry") for i in (1, 2, 3)])
        r.ok(f"{what}: pumping again after the main is open", r.st("L") < 1.6 if mode == 0 else r.get("G.L") < 2.0, level=r.get("G.L"))


@case(1, "the start of one pump pulls the voltage of all down for 2 s, 1 s or 8 s after it, seen by the voltage relay or not; 38 and 60 l/s, 3 h each")
def B3(r):
    for q, after, seen in ((38.0, 1.0, False), (38.0, 8.0, False), (60.0, 1.0, False), (60.0, 8.0, True)):
        r.fresh(q=q)
        r.put("Sta.nLast", 1)                                # Pump02 leads, Pump03 comes second
        r.hk(DipAfter=after, DipSeen=seen, DipPump=3)
        r.run(3 * H)
        r.ok(f"{q:.0f} l/s, {after:.0f} s: Pump03 started at least twice", len(r.ev(1, 3)) >= 2, starts=len(r.ev(1, 3)))
        what, a = f"{q:.0f} l/s, {after:.0f} s after the start of Pump03, {'seen' if seen else 'not seen'} by the relay", r.alarms()
        r.ok(f"{what}: Pump03 is kept out, with its alarm, and only that one", r.st("nOut") == 3 and 45 in a and not a & {43, 44}, out=r.st("nOut"), alarms=[name(x) for x in sorted(a)])
        r.ok(f"{what}: the other two work on, no fault", not any(r.st(f"P[{i}].Fault") for i in (1, 2)) and r.st("nRun") >= 1, faults=[r.st(f"P[{i}].FaultCode") for i in (1, 2, 3)], run=r.st("nRun"))
        if q < 50:
            r.ok(f"{what}: no overflow", 1 not in a, high=r.get("W.LMax"))


@case(7, "all pumps lose their feedback: 1 s apart; with one feedback that hangs; again and again")
def B5(r):
    def three():
        r.fresh()
        r.hk(SetL=2.0, QIn=75.0)
        for _ in range(40):
            if r.st("nRun") == 3:
                break
            r.run(15)
        r.run(20)
        r.put("ClearLog", True)
        r.settle()
        return r.st("nRun") == 3
    r.ok("three pumps run", three())
    for i in (1, 2, 3):
        r.hk(**{f"NoFb_{i}": True})
        r.run(1)
    r.run(5)
    r.hk(NoFb_1=False, NoFb_2=False, NoFb_3=False)
    r.run(600)
    r.ok("1 s apart: no pump in fault, they run again, the dip has an alarm", not any(r.st(f"P[{i}].Fault") for i in (1, 2, 3)) and r.st("nRun") >= 2 and 42 in r.alarms(), faults=[r.st(f"P[{i}].FaultCode") for i in (1, 2, 3)], run=r.st("nRun"))
    r.ok("three pumps run", three())
    r.hk(FbHang_2=True, NoFb_1=True, NoFb_2=True, NoFb_3=True)
    r.run(5)
    r.hk(NoFb_1=False, NoFb_2=False, NoFb_3=False)
    r.run(600)
    r.ok("one feedback hangs: that pump has its fault, a contactor that does not open, the other two have none and run again", [r.st(f"P[{i}].FaultCode") for i in (1, 2, 3)] == [0, 2, 0] and r.st("nRun") == 2, faults=[r.st(f"P[{i}].FaultCode") for i in (1, 2, 3)], run=r.st("nRun"))


@case(8, "on the generator: the converter pump that runs stands still while its feedback stays on; the same with a current that is no number")
def B6(r):
    for odd in (False, True):
        for _ in range(4):
            i = on_generator(r)
            if i == 1:
                break
            r.hk(Mains=False)
            r.run(H)
            r.put("Sta.nLast", 3)
        r.ok("Pump01 runs on the generator", i == 1, pump=i)
        r.hk(FbHang_1=True, NoFb_1=True)
        if odd:
            r.hk(Odd=math.nan, CurOdd=True)
        r.run(3 * H)
        what = "current no number" if odd else "current 0"
        r.ok(f"{what}: another pump takes over, no overflow, the pump has its alarm", 1 not in r.alarms() and pump(1, "drive") in r.alarms(), high=r.get("W.LMax"), alarms=[name(x) for x in sorted(r.alarms())])
        r.hk(CurOdd=False)


@case(5, "transmitter dead, high float hangs: waves of 0.5 s at the low float, for two minutes")
def B7(r):
    r.fresh(q=20.0)
    r.hk(HighFloat=1, LtMode=2)
    r.run(3 * H, lo=0.3)
    r.put("ClearLog", True)
    r.settle()
    for _ in range(12):
        r.hk(LowWire=True)
        r.run(0.5)
        r.hk(LowWire=False)
        r.run(9.5)
    r.run(100)
    r.ok("no pump starts at the bottom", not r.ev(1), starts=len(r.ev(1)), low=r.get("W.LMin"))
    r.run(2 * H)
    r.ok("and the well is emptied again later", r.ev(1) and 1 not in r.alarms(), high=r.get("W.LMax"))


# what a client can write into the memory of the station: seconds, sums, places in a list
MEMORY = ("tOn", "tOffs", "tSup", "tDear", "t100", "tStorm", "tPdWait", "tPd", "tRest", "tHigh", "tUp", "tStill", "tDip", "tLowOk", "tAgree", "rSlow", "lvlL0", "lvlQ0", "lvlV",
          "lvlT", "rStill", "rP0", "fbDip.ET", "fbBal.v", "fbBal.t", "fbFloats.tLow", "Today.M3", "Today.Kwh", "Today.InM3",
          "P[1].tOff", "P[1].tRun", "P[1].tGood", "P[1].DryWait", "P[1].CapBase", "P[1].rIBase", "P[1].CapNow", "P[1].aCap[1]", "P[1].aCur[1]", "P[1].rCapQ", "P[1].rCapT",
          "P[1].Kwh", "P[1].M3", "P[1].winStart.aAge[1]", "P[1].winRag.aAge[1]", "P[2].tOff", "P[3].tOff")
PLACES = (("nLast", -5), ("nLast", 9), ("fbBal.i0", -7), ("fbBal.i0", 99), ("fbBal.n", 300), ("P[1].iCap", -5), ("P[1].iCap", 99), ("P[1].nDry", -5), ("P[1].nCap", 99), ("LtCode", 77))


@case(2, "no number, infinity, 1E9, -1E9 and -5 written into 46 values that the station remembers, all at once, twice in each run of 3 h at 20 l/s; places in lists outside of them")
def B8(r):
    for v in (math.nan, math.inf, 1e9, -1e9, -5.0):
        r.fresh(q=20.0)
        for _ in range(2):
            for n in MEMORY:
                r.put("Sta." + n, v)
            r.run(1.5 * H)
        left = [n for n in MEMORY if not math.isfinite(r.st(n))]
        r.ok(f"{v}: the station pumps on, no overflow", len(r.ev(1)) >= 3 and r.get("W.LMax") < 2.3, starts=len(r.ev(1)), high=r.get("W.LMax"))
        r.ok(f"{v}: no pump locked, no value stays no number", not left and not any(r.st(f"P[{i}].Fault") for i in (1, 2, 3)), left=left, faults=[r.st(f"P[{i}].FaultCode") for i in (1, 2, 3)])
    r.fresh(q=20.0)
    c = r.p.get("G.nCycle")
    for n, v in PLACES:
        r.put("Sta." + n, v)
        r.run(600)
    r.run(H)
    r.ok("places outside of their lists: the PLC runs on, the station pumps", r.p.get("G.nCycle") > c and r.get("W.LMax") < 2.3 and len(r.ev(1)) >= 2, high=r.get("W.LMax"), starts=len(r.ev(1)))


@case(3, "a client changes the scaling of the transmitter to 40 mA and the times of a motor block")
def B9(r):
    r.fresh(q=20.0)
    r.put("Sta.Ltx.RawHi", 40.0)
    for i in (1, 2, 3):
        r.put(f"Sta.P[{i}].M.FbTime", 0.0)
        r.put(f"Sta.P[{i}].M.StartWin", 1e9)
    r.run(3 * H)
    far = abs(r.st("L") - r.get("G.L"))
    r.ok("the level is read right, the pumps work", far < 0.05 and r.get("W.LMax") < 1.6 and len(r.ev(1)) >= 2, off_by=far, high=r.get("W.LMax"), starts=len(r.ev(1)), faults=[r.st(f"P[{i}].FaultCode") for i in (1, 2, 3)])


@case(5, "no number, 1E9 and -1E9 written into the timers of the two sequences while they count: the wait for the supply, each step of the cleaning")
def B10(r):
    for v in (math.nan, 1e9, -1e9):
        r.fresh(q=20.0)
        r.run(H, kind=1)
        r.run(30)
        r.hk(Volt=True)
        r.run(5)
        r.hk(Volt=False)
        r.run(10)
        r.put("ClearLog", True)
        r.settle()
        r.put("Sta.fbSupply.ET", v)
        r.run(900)
        r.ok(f"{v} in the wait for the supply: a pump runs within 15 min", r.ev(1), starts=r.ev(1)[:3])
    for v in (math.nan, 1e9, -1e9):
        r.fresh(q=20.0)
        r.run(H, kind=1)
        i = r.st("nLast")
        r.run(60)
        r.hk(**{f"Rag_{i}": 1.0, f"RagStick_{i}": False})
        r.run(H, kind=3)
        seen = 0
        for _ in range(60):                                  # every 2 s of the cleaning
            if not r.st(f"P[{i}].fbClean.Busy"):
                break
            seen += 1
            r.put(f"Sta.P[{i}].fbClean.ET", v)
            r.run(2)
        r.run(300)
        r.ok(f"{v} in the cleaning, written {seen} times: it ends", seen > 0 and not r.st(f"P[{i}].fbClean.Busy"), written=seen)


# what a client writes while the station works: the pins that are numbers, and those that the station itself needs again later in the same pass
PINS = ["TS", "T", "DsAge", "Price", "L", "Flow", "QPress", "Press", "Speed", "NMin", "Inflow", "Io.LtMa", "Io.Flow", "Io.Press"] + [
    f"P[{i}].{n}" for i in (1, 2, 3) for n in ("TS", "Spd", "Flow", "Fall", "NMin", "QNom", "INom", "MinRest", "Cur", "SpdNow", "Kw", "CapPct", "Wait", "tRun")]


@case(3, "no number, 1E9 and -1E9 written into the inputs and outputs of a station and its pumps, all the time while it works")
def B11(r):
    r.fresh(q=20.0)
    r.run(86400)
    base = [r.st(f"P[{i}].CapBase") for i in (1, 2, 3)]
    r.ok("baselines learnt before the first write", min(base) > 20, seen=str(base))
    r.put("ClearLog", True)
    r.settle()
    t0, n, end = r.get("T"), 0, time.time() + 25
    r.put("RunTo", t0 + 9e7)
    while time.time() < end:
        for k in PINS:
            for v in (math.nan, 1e9, -1e9):
                r.put("Sta." + k, v)
                n += 1
    r.put("RunTo", r.get("T"))
    r.settle()
    days = (r.get("T") - t0) / 86400
    r.ok("the station worked meanwhile", days > 1, days=days, writes=n)
    r.ok("the level stays between its limits", 0.3 < r.get("W.LMin") and r.get("W.LMax") < 1.6, low=r.get("W.LMin"), high=r.get("W.LMax"))
    a = {i for i, x in enumerate(r.st("aAlm"), 1) if x} | {k - 100 for k in r.kinds() if 100 < k < 200}
    r.ok("no alarm but 'no number'", not a - {14}, seen=[name(x) for x in sorted(a - {14})])
    r.ok("no pump locked or cleaned", not {3, 4} & r.kinds(), kinds=sorted(r.kinds()))
    left = [r.st(f"P[{i}].CapBase") for i in (1, 2, 3)]
    r.ok("the baselines of the pumps are the same", left == base, seen=str(left))
    t = {k: r.st("Yesterday." + k) for k in ("M3", "Kwh", "InM3")}
    r.ok("yesterday's totals are right within 5 %", all(math.isfinite(v) for v in t.values()) and abs(t["M3"] - 1728) < 87 and abs(t["InM3"] - 1728) < 87, **t)


@case(6, "inputs of the library blocks that the station does not use, written once and left so: simulation, local mode, interlocks, a set value from outside")
def B12(r):
    r.fresh(q=20.0)
    for k, v in (("Ltx.Sim", True), ("Ltx.SimVal", 1.0), ("Ltx.FiltT", 1e9), ("Ltx.StartT", 1e9), ("Ltx.DlyHHLL", 1e9), ("Ltx.SubstMode", 1), ("Pid.Sim", True), ("Pid.PvStart", True), ("Pid.BadAct", 0), ("Pid.SafeOut", 50.0), ("Pid.SpExt", 3.0)):
        r.put("Sta." + k, v)
    for i in (1, 2, 3):
        for k, v in (("Sim", True), ("LocRem", False), ("SafIlk1", False), ("SafIlk4", False), ("Perm4", False), ("StartWin", 1e9)):
            r.put(f"Sta.P[{i}].M.{k}", v)
    r.run(3 * H)
    far = abs(r.st("L") - r.get("G.L"))
    r.ok("the level is read right, the pumps work", far < 0.05 and r.get("W.LMax") < 1.6 and len(r.ev(1)) >= 2, off_by=far, high=r.get("W.LMax"), starts=len(r.ev(1)), faults=[r.st(f"P[{i}].FaultCode") for i in (1, 2, 3)])
    r.no_alarm()


@case(5, "the kept good set of values spoiled, then a set value that is refused")
def B13(r):
    r.fresh(q=20.0)
    for k in SET:
        r.put("Sta.fbGuard.Good." + k, math.nan)
    r.par(StartD=math.nan)
    r.run(5)
    seen = {k: r.st("P_Set." + k) for k in SET}
    r.ok("the set values are those of the project again", all(abs(seen[k] - SET[k]) < 1e-5 for k in SET), seen=str(seen["StartD"]))
    r.ok("alarm 'set value'", 17 in r.alarms())
    r.run(3 * H)
    r.ok("the pumps work", len(r.ev(1)) >= 2 and r.get("W.LMax") < 1.3, starts=len(r.ev(1)), high=r.get("W.LMax"))


@case(4, "README, 'What a client can still do': each row that says a value comes back")
def B14(r):
    r.fresh(q=20.0)
    r.run(H, kind=1)
    r.run(30)
    for k in ("L", "Flow", "Press", "Speed", "Inflow", "P[1].Cur", "P[1].SpdNow", "P[2].Kw"):
        a = r.st(k)
        r.put("Sta." + k, 77.0)
        r.run(1)
        r.ok(f"{k}, a wrong but possible number: right again", abs(r.st(k) - a) < max(2.0, 0.1 * abs(a)), was=a, now=r.st(k))
    r.put("Sta.Today.M3", math.nan)
    r.run(1)
    r.ok("a total that is no number starts at 0", 0 <= r.st("Today.M3") < 1, now=r.st("Today.M3"))
    r.put("Sta.Cmd[1].Run", not r.get("Sta.Cmd[1].Run"))
    r.run(1)
    r.ok("the command is right again", r.get("Sta.Cmd[1].Run") == r.st("P[1].Run"))
    r.hk(Seal_1=True)
    r.run(10)
    a = pump(1, "seal")
    r.put("Sta.OpAck", True)
    r.run(1)
    r.put(f"Sta.aAlm[{a}]", False)
    r.run(1)
    r.ok("a standing alarm that was cleared is back at once, not acknowledged", r.get(f"Sta.aAlm[{a}]") and r.get(f"Sta.aUn[{a}]"))
    r.put("Sta.aAlm[2]", True)
    r.run(1)
    r.ok("an alarm without a cause goes", not r.get("Sta.aAlm[2]"))
    r.hk(Seal_1=False)
    for _ in range(3):
        r.hk(Therm_2=True)
        r.run(5)
        r.hk(Therm_2=False)
        r.run(20)
    r.ok("three trips: locked", r.st("P[2].ThermLock"))
    r.put("Sta.P[2].ThermLock", False)
    r.run(1)
    r.ok("the thermal lock is back", r.st("P[2].ThermLock"))


@case(7, "1E11 and -1E11, numbers but impossible, into the memory of the level controller and the level measurement while a pump holds the level")
def B15(r):
    r.fresh(q=28.0)
    r.run(H, kind=1)
    r.run(4 * H)
    was = r.st("Speed")
    r.ok("the controller holds the level, the speed is between its limits", r.st("NMin") + 1 < was < 99, speed=was, level=r.get("G.L"))
    for v in (1e11, -1e11):
        for k in ("Pid.rI", "Pid.rSp", "Pid.rLast", "Pid.rXOld", "Ltx.rF"):
            r.put("Sta." + k, v)
            r.run(60)
            r.ok(f"{v:.0e} into {k}: speed as before", abs(r.st("Speed") - was) < 4 and abs(r.st("L") - r.get("G.L")) < 0.05, speed=r.st("Speed"), level=r.st("L"))
            r.run(H)
    r.no_alarm()


@case(4, "outputs of the step charts written once: supply, generator, cleaning")
def B16(r):
    r.fresh(q=20.0)
    r.run(H, kind=1)
    r.put("Sta.fbSupply.Ok", False)
    r.put("Sta.fbSupply.OnGen", True)
    r.run(2)
    r.ok("on the mains: supply there, not on the generator", r.st("SupplyOk") and not r.st("OnGen"), ok=r.st("SupplyOk"), gen=r.st("OnGen"))
    r.run(120)
    for i in (1, 2, 3):
        for k in ("Busy", "Run", "Rev"):
            r.put(f"Sta.P[{i}].fbClean.{k}", True)
    r.run(2)
    r.ok("no pump is cleaned that is not blocked", not any(r.st(f"P[{i}].{k}") for i in (1, 2, 3) for k in ("Busy", "Cmd.Rev")))
    n = len(r.ev(1))
    r.run(2 * H)
    r.ok("the pumps work", len(r.ev(1)) > n and r.get("W.LMax") < 1.3, starts=len(r.ev(1)) - n, high=r.get("W.LMax"))
    r.no_alarm()
    r.hk(Mains=True)          # True = the mains are lost
    r.run(300)
    was = r.st("OnGen")
    r.put("Sta.fbSupply.OnGen", False)
    r.run(2)
    r.ok("on the generator: it stays known", was and r.st("OnGen") and r.st("SupplyOk"))
    r.put("Sta.fbSupply.Ok", False)
    r.run(2)
    r.ok("and its supply too", r.st("SupplyOk"))


@case(5, "the time an alarm has waited, spoiled while its cause stands: no number, -1E9")
def B17(r):
    for v in (math.nan, -1e9):
        r.fresh(q=0.0)
        r.hk(Mains=True, NoGen=True)          # True = lost
        r.run(100)
        r.ok("the cause is there, the alarm still waits", 50 < r.st("aEt[8]") < 150 and not r.st("aAlm[8]"), waited=r.st("aEt[8]"))
        for i in (8, 7, 9):
            r.put(f"Sta.aEt[{i}]", v)
        r.run(310)
        r.ok(f"{v}: the alarm 'no supply for 5 min' comes", r.st("aAlm[8]"))
        r.hk(Mains=False, NoGen=False)


@case(3, "the pumped volume of the flow meter check after 1E9 litres (470 days at Station 3); 'has emptied the well' written into a pump")
def B18(r):
    r.fresh(q=28.0)
    r.run(H, kind=1)
    r.run(2 * H)
    old = r.st("Inflow")
    r.ok("the volume is that of the last two minutes, not of the three hours before", abs(r.st("fbBal.v")) < 3e4, litres=r.st("fbBal.v"))
    up = 999999000.0 - r.st("fbBal.v")
    a = r.st("fbBal.aV")
    for k, x in enumerate(a):
        r.put(f"Sta.fbBal.aV[{k}]", x + up)
    r.put("Sta.fbBal.v", 999999000.0)
    low = 1e9
    for _ in range(30):
        r.run(10)
        low = min(low, r.st("Inflow"))
    r.ok("the meter is believed", not r.st("MeterBad"))
    r.ok("the inflow is known all the time", abs(low - old) < 0.3 * old, before=old, lowest=low)
    tries = 0
    for _ in range(40):
        r.run(10)
        if r.st("tStill") > 32 and r.st("L") > SET["Stop"] + 0.12:
            r.put("Sta.P[1].Emptied", True)
            r.run(1)
            tries += 1
    r.ok("the transmitter is believed", tries >= 5 and r.st("LtCode") == 0, tries=tries, code=r.st("LtCode"))
    r.no_alarm()


@case(7, "nominal flow and current of the pumps, possible but wrong numbers, written all the time while the station works, 12 s")
def B19(r):
    r.fresh(q=20.0)
    r.run(86400)
    base = [r.st(f"P[{i}].CapBase") for i in (1, 2, 3)]
    r.ok("baselines learnt before the first write", min(base) > 20, seen=str(base))
    n, end = 0, time.time() + 12
    r.put("RunTo", r.get("T") + 9e7)
    while time.time() < end:
        for i in (1, 2, 3):
            for k in ("QNom", "INom"):
                r.put(f"Sta.P[{i}].{k}", 0.1)
                n += 1
    r.put("RunTo", r.get("T"))
    r.settle()
    left = [r.st(f"P[{i}].CapBase") for i in (1, 2, 3)]
    r.ok("the baselines are the same", left == base, seen=str(left), writes=n)


@case(2, "indexes of the test bench itself, written all the time while it runs, 8 s: a stopped program judges nothing")
def B20(r):
    r.fresh(q=20.0)
    c, n, end = r.p.get("G.nCycle"), 0, time.time() + 8
    r.put("RunTo", r.get("T") + 9e7)
    rec = r.x.replace("X[", "Rec[")
    while time.time() < end:
        for v in (30000, -30000, 1):
            for k in ("nCfg", "Hk.DipPump", "iQ"):
                r.put(k, v)
            r.p.write(rec + "nLog", v)
            n += 4
    r.put("RunTo", r.get("T"))
    r.settle()
    r.ok("the PLC runs on", r.p.get("G.nCycle") > c + 40, writes=n, cycles=r.p.get("G.nCycle") - c)
    r.fresh(q=20.0)
    r.run(3 * H)
    r.ok("and the station works on it", len(r.ev(1)) >= 2 and r.get("W.LMax") < 1.3)


@case(6, "'the chart cleans' written once into a pump that runs in Manual, and into the others")
def B21(r):
    r.fresh(q=60.0, level=1.2)
    r.put("Sta.P[1].OpMode", 1)
    r.run(1)
    r.put("Sta.P[1].OpStart", True)
    r.run(20)
    r.ok("pump 1 runs in Manual", r.st("P[1].Run") and r.st("P[1].OpMode") == 1)
    for k in ("fbClean.Busy", "fbClean.Run", "fbClean.Rev", "xBusy1", "xBusy2"):
        for i in (1, 2, 3):
            r.put(f"Sta.P[{i}].{k}", True)
        r.run(5)
        r.ok(f"{k}: it runs on, forwards", r.st("P[1].Run") and not r.st("P[1].Cmd.Rev"))
    r.put("Sta.P[1].OpStop", True)
    r.run(5)
    r.ok("the operator stops it", not r.st("P[1].Run"))


@case(1, "a flood of 2000 l/s over the weir, level 3.76 m")
def B22(r):
    r.fresh()
    r.hk(QIn=2000.0)
    r.run(900)
    r.ok("the level is far over the crest", 3.6 < r.st("L") < 3.9, level=r.st("L"))
    r.ok("the inflow is known", r.st("InOk") and abs(r.st("Inflow") - 2000.0) < 200.0, known=r.st("InOk"), inflow=r.st("Inflow"))
    r.p.write(r.x + "Sta.fbBal.v", 1e9)
    r.run(5)
    r.ok("spoiled: the last inflow is kept", abs(r.st("Inflow") - 2000.0) < 200.0, inflow=r.st("Inflow"))
    r.run(150)
    r.ok("and it is known again", r.st("InOk") and abs(r.st("Inflow") - 2000.0) < 200.0, inflow=r.st("Inflow"))


@case(6, "the step flags of the two charts, which OPC UA serves: no step active, two active, on the mains and on the generator")
def B23(r):
    r.fresh(q=20.0)
    clean = lambda: sum(r.st(f"P[{i}].CleanTot") for i in (1, 2, 3))
    back = lambda: [r.st("nChart")] + [r.st(f"P[{i}].nChart") for i in (1, 2, 3)]
    n0, b0 = clean(), back()
    r.hk(Rag_1=1.0)
    r.run(3 * H)
    ref = (clean() - n0, round(r.get("Hk.Rag[1]"), 2))       # a reverse run of the model takes a quarter of the rag
    r.ok("in normal running with a cleaning the charts are never put back", back() == b0 and ref == (1, 0.75), times=str((b0, back())), cleanings_rag=str(ref))
    served = []
    for n in "ChartStart", "ChartStart.Supply", "ChartStart.Supply.Ok", "ChartStart.Supply.Lost._x", "ChartStart.Clean.Idle._x":
        try:
            r.p.get(n)
            served.append(n)
        except Exception as e:
            if "BadNodeIdUnknown" not in str(e):
                raise
    r.ok("the instances from which a chart is put back are not served", not served, served=str(served))
    for gen, own in (False, "MainsRun"), (True, "GenRun"):
        r.hk(Mains=gen)          # True = the mains are lost
        r.run(400)
        for step, v in (own, False), ("Lost", True), ("WaitMains", True):
            for flag in ("_x", "x"):
                r.put(f"Sta.fbSupply.{step}.{flag}", v)
            n1 = back()[0]
            r.run(3)
            wait = "WaitGen" if gen else "WaitMains"
            on = [x for x in ("Lost", "WaitMains", "WaitGen", "MainsRun", "GenRun") if r.st(f"fbSupply.{x}._x")]
            r.ok(f"{own}: {step} written {v}: put back once", back()[0] == n1 + 1, times=back()[0] - n1)
            r.ok(f"{own}: {step} written {v}: it starts from its first step, the pumps wait", not r.st("SupplyOk") and on == [wait] and 2.0 <= r.st("fbSupply.ET") <= 3.2, steps=str(on), et=r.st("fbSupply.ET"))
            r.run(117)
            r.ok(f"{own}: {step} written {v}: two minutes later the supply is there", r.st("SupplyOk") and r.st("OnGen") == gen)
    r.hk(Mains=False)
    r.run(300)
    r.ok("a minute without pumps after each write: the well stays below the high float", r.get("W.LMax") < 2.3, high=r.get("W.LMax"))
    for step, v in ("Idle", False), ("Backwards", True), ("FlushIt", True):
        for i in (1, 2, 3):
            for flag in ("_x", "x"):
                r.put(f"Sta.P[{i}].fbClean.{step}.{flag}", v)
        n1 = back()[1:]
        r.run(10)
        r.ok(f"cleaning, {step} written {v}: put back once in each pump", back()[1:] == [x + 1 for x in n1], times=str((n1, back()[1:])))
        r.ok(f"cleaning, {step} written {v}: at rest again", not any(r.st(f"P[{i}].{k}") for i in (1, 2, 3) for k in ("Busy", "Cmd.Rev")))
    n0 = clean()
    r.put("W.LMax", 0.0)                                     # from here on
    r.hk(Rag_1=1.0)
    r.run(3 * H)
    now = (clean() - n0, round(r.get("Hk.Rag[1]"), 2))
    r.ok("a blocked pump is cleaned as before the writes, the well stays low", now == ref and r.get("W.LMax") < 1.6, high=r.get("W.LMax"), cleanings_rag=str(now))


@case(3, "the run feedback of a pump that turns is missing for 0.5 and 2 s: beside the same hours without it")
def B24(r):
    def hour(gap):
        """one hour with a pump that holds the level; the feedback goes 90 s after the start, while the speed still comes down. Speeds, starts of the pump"""
        r.fresh(q=20.0)
        i = 1                                                # always Pump01, with a converter: Pump03 has none
        for k in 2, 3:
            r.put(f"Sta.P[{k}].OpMode", 0)
        r.run(H, kind=1)
        r.run(90)
        n0, seen = r.st(f"P[{i}].Starts"), []
        r.hk(**{f"FbLost_{i}": gap > 0})
        r.run(gap or 0.5)
        lost = not r.st(f"P[{i}].Io.Fb")
        r.hk(**{f"FbLost_{i}": False})
        for _ in range(60):
            r.run(5)
            seen.append(r.st("Speed"))
        return i, lost, seen, r.st(f"P[{i}].Starts") - n0, r.st(f"P[{i}].Run"), r.alarms()
    hour(0)                                                  # not judged: the first run of a day may be the flush, at full speed
    _, _, ref, n, runs, alarms = hour(0)
    r.ok("without it: one pump holds the level, its speed is on the move", runs and n == 0 and not alarms and max(ref) - min(ref) > 5.0, starts=n, slowest=min(ref), fastest=max(ref))
    for gap in 0.5, 2.0:
        _, lost, seen, n, runs, alarms = hour(gap)
        up, dn = max(a - b for a, b in zip(seen, ref)), min(a - b for a, b in zip(seen, ref))
        r.ok(f"missing for {gap} s: the station saw it, the pump runs on, no start is counted, no alarm", lost and runs and n == 0 and not alarms, saw=lost, starts=n, alarms=str(sorted(alarms)))
        r.ok(f"missing for {gap} s: the speed within 1 % of the hour without it", up < 1.0 and dn > -1.0, above=up, below=dn)


@case(2, "a client writes 0 into the step timer of the cleaning again and again, while it turns backwards, and while it flushes")
def B25(r):
    for step in "Backwards", "FlushIt":
        r.fresh(q=20.0)
        i = 1                                                # always Pump01, with a converter: Pump03 has none
        for k in 2, 3:
            r.put(f"Sta.P[{k}].OpMode", 0)
        r.run(H, kind=1)
        r.run(60)
        r.hk(**{f"Rag_{i}": 1.0})
        r.run(H, kind=3)
        for _ in range(120):
            r.run(1)
            if r.st(f"P[{i}].fbClean.{step}._x"):
                break
        reached, busy = r.st(f"P[{i}].fbClean.{step}._x"), 0.0
        while r.st(f"P[{i}].Busy") and busy < 400.0:         # 400 s: far over the 130 s that a cleaning may take
            r.put(f"Sta.P[{i}].fbClean.ET", 0.0)
            busy += r.run(2)
        r.ok(f"held in {step}: ended by the limit of the whole cleaning", reached and 20.0 < busy < 150.0, reached=reached, busy_on=busy)
        r.run(30)
        r.ok(f"held in {step}: no pump turns backwards", not any(r.st(f"P[{k}].Cmd.Rev") for k in (1, 2, 3)))
        r.run(H)
        r.ok(f"held in {step}: never from backwards to forwards without a stop", r.get("nFlip") == 0, times=r.get("nFlip"))
        r.ok(f"held in {step}: an hour later the well is under control", r.st("L") < 1.6, level=r.st("L"))


@case(2, "a client writes the flags of the steps of a cleaning before EVERY call, for 15 min: turning backwards, flushing, and flushing with a pump that runs dry")
def B26(r):
    for no, step, dry in (1, "Backwards", False), (2, "FlushIt", False), (2, "FlushIt", True):
        what = f"held in {step}" + (", dry" if dry else "")
        r.fresh(q=20.0)
        for k in 2, 3:
            r.put(f"Sta.P[{k}].OpMode", 0)
        r.run(H, kind=1)
        r.run(60)
        r.put("ClearLog", True)
        r.settle()
        if dry:
            r.hk(CurOdd=True, Odd=0.5)
        r.put("HoldStep", no)
        r.run(900)
        back, flush, flip, wait = r.get("tBack"), r.get("tFlush"), r.get("nFlip"), r.st("P[1].DryWait")
        writes = r.get("nHold")
        r.put("HoldStep", 0)
        r.hk(CurOdd=False, Odd=0.0)
        r.ok(f"{what}: the flags were written before each call of these 15 min", writes == 1800, writes=writes)
        r.ok(f"{what}: the pump follows for 130 s at most, once", 100.0 < back + flush <= 132.0, backwards_s=back, flushing_s=flush)
        r.ok(f"{what}: never from backwards to forwards without a stop", flip == 0, times=flip)
        if dry:
            r.ok(f"{what}: dry run is watched again after the limit", wait > 0.0, waits_s=wait)
        r.run(30)
        r.ok(f"{what}: after the writes no cleaning and nothing backwards", not r.st("P[1].Busy") and not r.st("P[1].Cmd.Rev"))
        r.run(H)
        r.ok(f"{what}: an hour later the well is under control", r.st("L") < 1.6, level=r.st("L"))


@case(5, "the cleaning is held in Backwards until its time limit, and FALSE is written before every call into ONE copy of the memory 'it cleaned in the last call': the stop between backwards and forwards stays")
def B28(r):
    for no in 3, 4:
        what = f"FALSE into xBusy{no - 2}"
        r.fresh(q=20.0)
        for k in 2, 3:
            r.put(f"Sta.P[{k}].OpMode", 0)
        r.run(H, kind=1)
        r.run(60)
        r.put("ClearLog", True)
        r.settle()
        r.put("HoldStep", no)
        r.run(900)
        back, flip, writes = r.get("tBack"), r.get("nFlip"), r.get("nHold")
        r.put("HoldStep", 0)
        r.ok(f"{what}: written before each call of these 15 min, and the pump turned backwards until the limit", writes == 1800 and 100.0 < back <= 132.0, writes=writes, backwards_s=back)
        r.ok(f"{what}: never from backwards to forwards without a stop", flip == 0, times=flip)
        r.run(H)
        r.ok(f"{what}: an hour later the well is under control", r.st("L") < 1.6, level=r.st("L"))


@case(4, "Pump01 wears, is repaired and learns its capacity again; a client writes 10 into the number of its measurements after the first ones. Then it wears again")
def B27(r):
    def until(good, hours=60):
        for _ in range(hours):
            if good():
                return True
            r.run(H)
            r.put("ClearLog", True)
        return good()
    r.fresh(q=10.0)
    r.par(PdHour=22.0)
    r.hk(Rag_1=0.4, RagStick_1=True)
    learnt = until(lambda: min(r.st(f"P[{i}].CapBase") for i in (1, 2)) > 0)
    weak, sound = r.st("P[1].CapBase"), r.st("P[2].CapBase")   # the same type of pump
    r.ok("the worn pump has learnt a lower capacity than Pump02", learnt and weak < 0.9 * sound, worn=weak, pump02=sound)
    r.hk(Rag_1=0.0, RagStick_1=False)
    r.put("Sta.P[1].OpBase", True)
    r.run(5)
    some = until(lambda: r.st("P[1].nCap") >= 2)
    n = r.st("P[1].nCap")
    r.put("Sta.P[1].nCap", 10)
    learnt = until(lambda: r.st("P[1].CapBase") > 0)
    base = r.st("P[1].CapBase")
    r.ok("the write fell into the learning", some and 2 <= n < 9, measurements=n)
    r.ok("the new baseline is that of the repaired pump, within 5 %", learnt and 0.95 * sound < base < 1.05 * sound, baseline=base, pump02=sound)
    r.hk(Rag_1=0.4, RagStick_1=True)
    r.put("ClearLog", True)
    r.run(24 * H, kind=100 + pump(1, "capacity 15"))
    r.ok("it wears again: the warning comes", pump(1, "capacity 15") in r.alarms(), percent=r.st("P[1].CapPct"))
