"""opcua.py <host> --bench test chain_tests.py [N1 ...] : the three stations in their chain, tests N1 to N3, F1 and K7b. All times are plant time.
There is one chain, so these run one after the other; the rigs of station_tests.py may run beside them. F15 (restart) is in restart.sh."""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import station_tests as s  # noqa: E402

H, DAY = 3600.0, 86400.0


class Chain(s.Rig):
    def __init__(self, p, what):
        self.p, self.x, self.rec = p, "G.", {"stimulus": what, "checks": [], "log": []}

    def sta(self, n, what):
        return self.p.get(f"G.Sta[{n}].{what}")

    def plant(self, n, what):
        return self.p.get(f"G.Plant[{n}].{what}")

    def hk(self, n, **k):
        for a, v in k.items():
            self.p.write(f"Kept.Hk[{n}]." + a.replace("_", "[") + ("]" if "_" in a else ""), v)

    def now(self):
        return self.p.get("Kept.T")

    def to(self, t):
        """runs to that plant time"""
        self.put("RunTo", t)
        self.settle()
        last = -1.0
        while self.now() < t - 0.01:
            self.settle()
            assert self.now() > last, "the chain stands still"
            last = self.now()

    def run(self, secs):
        self.to(self.now() + secs)

    def until(self, name, good, secs, step=5.0):
        """runs in steps until the value is good; seconds that passed, None = never"""
        t0 = self.now()
        while self.now() < t0 + secs:
            self.run(step)
            if good(self.p.get(name)):
                return self.now() - t0
        return None

    def fresh(self, hour, q=(-1.0, -1.0, -1.0)):
        """all healthy, set values and modes as specified, levels 0.9 m, at that hour of a later day; the record is empty"""
        self.put("RunTo", self.now())
        self.settle()
        for n in (1, 2, 3):
            self.put(f"Watch[{n}].OnlyAlarms", False)        # a run that lost its connection may have left it on
            self.hk(n, **s.HK)
            for k, v in s.HK3.items():
                self.hk(n, **{f"{k}_{i}": v for i in (1, 2, 3)})
            self.put(f"Link[{n}].Cut", False)
            self.put(f"Sta[{n}].ByHours", False)
            self.put(f"Sta[{n}].TariffOn", False)
            for k, v in s.SET.items():
                self.put(f"Sta[{n}].P_Set.{k}", v)
            for i in (1, 2, 3):
                self.put(f"Sta[{n}].P[{i}].OpMode", 2)
                self.put(f"Sta[{n}].P[{i}].OpBase", True)
            self.hk(n, QIn=0.0, SetL=0.9)
        t = (int(self.now() / DAY) + 1) * DAY + hour * H - 1.1 * H
        self.put("RunTo", t)
        self.p.write("Kept.T", t)
        self.run(30)
        for n in (1, 2, 3):
            self.put(f"Sta[{n}].OpReset", True)
        self.run(1.1 * H - 270)
        for n in (1, 2, 3):
            self.put(f"Sta[{n}].OpAck", True)
            self.put(f"Link[{n}].OpAck", True)
            self.hk(n, SetL=0.9)
        self.run(240)
        for n in (1, 2, 3):
            self.hk(n, QIn=q[n - 1])
            assert self.sta(n, "nAlm") == 0 and self.sta(n, "nRun") == 0, (f"Station {n} not healthy at the start", self.sta(n, "aAlm"))
        self.put("ClearLog", True)
        self.settle()

    def log(self):
        n = self.p.get("G.Rec.nLog")
        a = list(zip(*(self.p.get("G.Rec." + k)[:n] for k in ("aTime", "aKind", "aPump", "aLev"))))
        self.rec["log"] = [f"{t:8.0f} s  Station {q // 10}  {lv:5.3f} m  " + ({1: "start", 2: "stop", 3: "cleaning", 4: "locked"}[k] + f" Pump0{q % 10}" if k < 100 else
                           ("alarm " if k < 200 else "gone  ") + s.name(k % 100)) for t, k, q, lv in a]
        return a

    def starts(self, n):
        """level of the first start of every run of a station"""
        on, a = 0, []
        for t, k, q, lv in self.log():
            if q // 10 == n and k in (1, 2):
                if k == 1 and on == 0:
                    a.append((t, lv))
                on += 1 if k == 1 else -1
        return a

    def alarms(self, n=None):
        return {(q // 10, k - 100) for _, k, q, _ in self.log() if 100 < k < 200 and n in (None, q // 10)}


def case(what):
    def wrap(f):
        def test(p):
            r = Chain(p, what)
            try:
                f(r)
                r.log()
            finally:
                bad = [c for c in r.rec["checks"] if not c["ok"]]
                r.rec["verdict"] = "pass" if r.rec["checks"] and not bad else "fail"
                r.rec["log"] = r.rec["log"][:80]
                print("@" + f.__name__ + " " + json.dumps(r.rec), flush=True)
                p.write("G.RunTo", 0.0)                      # the plant goes on in its own time
            assert not bad, "; ".join(json.dumps(c) for c in bad)
        globals()["test_" + f.__name__] = test
        return f
    return wrap


def names(a):
    return [f"Station {n} {s.name(k)}" for n, k in sorted(a)]


@case("link of Station 1 cut for 30 min")
def N1(r):
    r.fresh(8.0)
    r.run(1.0 * H)
    before = r.starts(1)
    r.put("Link[1].Cut", True)
    r.settle()
    t0 = r.now()
    seen = r.p.get("G.Link[1].Rx.L")
    r.run(181)
    r.ok("overview: stale and alarm within 180 s", r.p.get("G.Link[1].Stale") and r.p.get("G.Link[1].Unack") and r.p.get("G.Link[1].TStale") - t0 <= 180, after_s=r.p.get("G.Link[1].TStale") - t0)
    r.settle()
    r.ok("the alarm list names the station", any("No data" in str(r.p.get(f"G.Alarms.aLine[{i}].Text")) and r.p.get(f"G.Alarms.aLine[{i}].Station") == "Station 1" for i in range(1, 5)))
    r.run(1800 - 181)
    r.ok("the last values stay on the overview", abs(r.p.get("G.Link[1].Rx.L") - seen) < 0.03)
    during = [x for x in r.starts(1) if x[0] > H]
    r.ok("starts at the same level with and without the link", before and during and all(abs(lv - 1.2) <= 0.02 for _, lv in before + during), before=[round(x[1], 3) for x in before], cut=[round(x[1], 3) for x in during])
    r.ok("no alarm in the stations", not r.alarms(), seen=names(r.alarms()))
    r.put("Link[1].Cut", False)
    r.run(60)
    r.ok("values back within 60 s", not r.p.get("G.Link[1].Stale") and abs(r.p.get("G.Link[1].Rx.L") - r.sta(1, "L")) <= 0.03, age_s=r.p.get("G.Link[1].Age"))


@case("Station 2 put to 2.20 m with its pumps off; then the link of Station 2 cut")
def N2(r):
    r.fresh(12.0, (10.0, 0.0, -1.0))
    for i in (1, 2, 3):
        r.put(f"Sta[2].P[{i}].OpMode", 0)
    r.hk(2, SetL=2.2)
    t = r.until("G.Sta[1].Hold", bool, 120)
    r.ok("Station 1 holds within 60 s", t is not None and t <= 60, after_s=t)
    n = len(r.starts(1))
    r.until("G.Sta[1].nRun", lambda v: v > 0, 2 * H, 20)
    a = r.starts(1)[n:]
    r.ok("starts at 1.80 m", a and abs(a[0][1] - 1.8) <= 0.02, level=a[0][1] if a else None)
    r.run(60)
    r.ok("one pump at its lowest speed", r.sta(1, "nRun") == 1 and abs(r.sta(1, "Speed") - r.sta(1, "NMin")) <= 1, running=r.sta(1, "nRun"), speed=r.sta(1, "Speed"))
    r.hk(1, QIn=45.0)
    t = r.until("G.Sta[1].Hold", lambda v: not v, H, 10)
    r.run(40)
    r.ok("past its own 2.10 m it pumps as always", t is not None and r.sta(1, "Speed") >= 99 and r.sta(1, "nRun") >= 2, level=r.sta(1, "L"), running=r.sta(1, "nRun"))
    r.hk(1, QIn=0.0)
    r.until("G.Sta[1].nRun", lambda v: v == 0, H, 20)
    r.run(60)
    r.ok("the hold is there again", r.sta(1, "Hold"))
    r.put("Link[2].Cut", True)
    t = r.until("G.Sta[1].Hold", lambda v: not v, 600)
    r.ok("the hold ends 5 min after the last data", t is not None and 235 <= t <= 310, after_s=t)
    r.ok("alarm: no data from the station downstream", (1, 10) in r.alarms(1))


@case("storm at 02:00 on Station 1, one day of the chain")
def N3(r):
    r.fresh(0.5)
    start = {n: (r.plant(n, "VolIn"), r.plant(n, "VolOut"), r.plant(n, "VolOvf"), r.sta(n, "Today.InM3"), r.sta(n, "Today.M3"), r.sta(n, "Today.OvfM3"), r.plant(n, "L")) for n in (1, 2, 3)}
    r.run(1.5 * H)
    r.hk(1, Storm=True)
    r.run(21.9 * H)
    for n in (1, 2, 3):
        now = (r.plant(n, "VolIn"), r.plant(n, "VolOut"), r.plant(n, "VolOvf"), r.sta(n, "Today.InM3"), r.sta(n, "Today.M3"), r.sta(n, "Today.OvfM3"), r.plant(n, "L"))
        d = [b - a for a, b in zip(start[n], now)]
        area = {1: 7.5, 2: 12.0, 3: 12.0}[n]
        r.ok(f"Station {n}: its own numbers balance within 5 %", abs(d[4] + d[5] + d[6] * area - d[3]) <= 0.05 * d[3], inflow_m3=d[3], pumped_m3=d[4], overflow_m3=d[5], well_m3=d[6] * area)
        r.ok(f"Station {n}: and agree with the model within 5 %", abs(d[3] - d[0]) <= 0.05 * d[0] and abs(d[4] - d[1]) <= 0.05 * d[1], model_in=d[0], model_pumped=d[1], model_overflow=d[2])
    r.ok("Station 1 had its storm", r.p.get("G.Watch[1].LMax") > 1.8, highest=r.p.get("G.Watch[1].LMax"))
    for n in (2, 3):
        r.ok(f"Station {n} never overflows", r.p.get(f"G.Watch[{n}].LMax") < 2.7, highest=r.p.get(f"G.Watch[{n}].LMax"))


@case("five dry days of the chain, all pumps healthy")
def F1(r):
    r.fresh(0.5)
    r.put("Watch[1].OnlyAlarms", True)
    r.put("Watch[2].OnlyAlarms", True)
    r.put("Watch[3].OnlyAlarms", True)
    try:
        r.run(5 * DAY)
        r.ok("no alarm at any time", not r.alarms(), seen=names(r.alarms()))
        for n in (1, 2, 3):
            c = [r.sta(n, f"P[{i}].CapPct") for i in (1, 2, 3)]
            r.ok(f"Station {n}: capacity 95 to 105 % of the baseline", all(95 <= x <= 105 for x in c), percent=[round(x, 1) for x in c])
            r.ok(f"Station {n}: a full day in the totals", r.sta(n, "Yesterday.M3") > 100, m3=r.sta(n, "Yesterday.M3"), kwh_per_m3=r.sta(n, "Yesterday.Kwh") / max(r.sta(n, "Yesterday.M3"), 1))
    finally:
        for n in (1, 2, 3):
            r.put(f"Watch[{n}].OnlyAlarms", False)


@case("no number, infinity and 1E300 written into the clock of the plant")
def K7b(r):
    r.fresh(8.0)
    for x in (math.nan, math.inf, 1e300, -5.0):
        r.put("RunTo", 0.0)
        r.settle()
        t0 = r.now()
        r.p.write("Kept.T", x)
        r.settle()
        t = r.now()
        r.ok(f"{x}: the clock goes on where it was", math.isfinite(t) and 0 <= t - t0 < 60, before=t0, after=t)
        if not math.isfinite(t) or not 0 <= t - t0 < 60:
            r.p.write("Kept.T", t0)
            r.settle()
    r.put("RunTo", 0.0)
    for x in (math.nan, 1e300):                                 # both copies at once, and while the PLC works in short passes
        t0 = r.now()
        for _ in range(60):
            r.p.write("Kept.TGood", x)
            r.p.write("Kept.T", x)
        r.settle()
        t = r.now()
        r.ok(f"{x} into the clock and its copy, 60 times: a number, and the plant's day begins at 06:00 at the worst", math.isfinite(t) and (0 <= t - t0 < 60 or abs(t - 21600) < 60), before=t0, after=t)
        r.p.write("Kept.T", t0)
        r.settle()
    r.run(2 * H)
    r.ok("the stations go on pumping", all(math.isfinite(r.sta(n, "Today.M3")) and r.plant(n, "L") < 2.1 for n in (1, 2, 3)), levels=[r.plant(n, "L") for n in (1, 2, 3)])
