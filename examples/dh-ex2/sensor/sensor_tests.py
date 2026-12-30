"""opcua.py <host> --bench test sensor_tests.py : the sensors of the three controllers wrong or out of range, each controller beside a twin that nobody disturbs (sensor.sh).
A call is 0.02 s. Differences are controller minus twin, least and greatest: + of the hot water is too hot. A limit is (least, greatest) that is allowed."""
import math
import time

ZERO = {k: 0 for k in ("kFirst", "nWild", "nBad", "nPer", "nPerOk", "nAfter", "nTrip", "nDead", "nTripPer", "nTripOk")} | {"rWild": 0.0, "rAfter": 0.0, "rTap": 0.0, "rBad": 500.0, "nSens": 6, "xCold": False, "xTwin": False, "nEnd": 10000}
NAMES = ("V1", "V2", "T1", "T2", "SP")
STEP = {"V1": (-1.5, 1.5), "V2": (-1.5, 1.5), "T1": (-0.3, 0.3), "T2": (-0.3, 0.3)}          # nothing but the step at the edge of the dead band


def case(p, what, lim, fault=None, edges=None, shut=None, at=None, opened=None, reach=None, two=None, off2=None, **kw):
    """fault: False none, True one. edges: changes of the fault. shut: changes of "both valves are shut", 0 = the controllers go on; without it a fault must shut them. at: (least, greatest) s
    until the fault. opened: (least, greatest) s with valve 2 open in calls with P2 tripped. reach: (name, value) that must
    be seen, else the case tests nothing. two: {name: ((least, greatest) of the lowest difference, the same of the highest)}. off2: (least, greatest) s with valve 2 more than 2 % off. Returns what is wrong"""
    for k, v in (ZERO | kw).items():
        p.write("B.C." + k, v)
    p.write("B.C.GO", True)
    end = time.time() + 60
    while p.get("B.C.GO") or p.get("B.C.BUSY"):
        assert time.time() < end, "not done in 60 s"
        time.sleep(0.05)
    r, bad = [], []
    for i in 1, 2, 3:
        x = {k: p.get(f"B.Res[{i}].{k}") for k in ("aLo", "aHi", "aOff", "aSp", "tFlt", "nEdge", "xShut", "nShut", "tOpen", "tOff2")}
        r.append(x)
        for j, n in enumerate(NAMES):
            if n in lim and not (lim[n][0] <= x["aLo"][j] and x["aHi"][j] <= lim[n][1]):
                bad.append(f"language {i}: {n} {x['aLo'][j]:+.1f} to {x['aHi'][j]:+.1f}, allowed {lim[n]}")
        if "SP300" in lim and not lim["SP300"][0] <= x["aSp"][1] <= lim["SP300"][1]:
            bad.append(f"language {i}: set value after 300 s {x['aSp'][1]:+.1f}, allowed {lim['SP300']}")
        if reach:
            j = NAMES.index(reach[0])
            if not (x["aHi"][j] >= reach[1] if reach[1] > 0 else x["aLo"][j] <= reach[1]):
                bad.append(f"language {i}: {reach} not reached, the wrong value did not arrive")
        for n, (lo, hi) in (two or {}).items():
            j = NAMES.index(n)
            if not (lo[0] <= x["aLo"][j] <= lo[1] and hi[0] <= x["aHi"][j] <= hi[1]):
                bad.append(f"language {i}: {n} {x['aLo'][j]:+.2f} to {x['aHi'][j]:+.2f}, expected {lo} to {hi}")
        if off2 and not off2[0] <= x["tOff2"] <= off2[1]:
            bad.append(f"language {i}: valve 2 more than 2 % off for {x['tOff2']:.1f} s, expected {off2}")
        if fault is not None and ((x["tFlt"] >= 0) != fault or (fault and shut is None and kw.get("nSens", 6) == 6 and not x["xShut"])):
            bad.append(f"language {i}: fault after {x['tFlt']:.2f} s, shut {x['xShut']}")
        if edges is not None and x["nEdge"] != edges:
            bad.append(f"language {i}: {x['nEdge']} changes of the fault, not {edges}")
        if shut is not None and x["nShut"] != shut:
            bad.append(f"language {i}: the valves went shut and open {x['nShut']} times, not {shut}")
        if at and not at[0] <= x["tFlt"] <= at[1]:
            bad.append(f"language {i}: fault after {x['tFlt']:.2f} s, allowed {at}")
        if opened and not opened[0] <= x["tOpen"] <= opened[1]:
            bad.append(f"language {i}: valve 2 open for {x['tOpen']:.2f} s while P2 was tripped, allowed {opened}")
    a = r[0]
    same = max(abs(x[k][j] - a[k][j]) for x in r for k in ("aLo", "aHi") for j in range(5))
    if same > 0.3:
        bad.append(f"the languages differ by {same:.2f}")
    sp = f"; set value of the heating {a['aSp'][0]:+.1f}, {a['aSp'][1]:+.1f}, {a['aSp'][2]:+.1f} K after 1, 5 and 15 min" if "SP300" in lim else ""
    print(f"   {what}: " + ("no fault" if a["tFlt"] < 0 else f"fault after {a['tFlt']:.2f} s, {a['nEdge']} changes") + f"; valve 1 {a['aLo'][0]:+.1f} to {a['aHi'][0]:+.1f} %, valve 2 {a['aLo'][1]:+.1f} to {a['aHi'][1]:+.1f} %"
          f", more than 1 % off for {a['aOff'][0]:.1f} and {a['aOff'][1]:.1f} s; hot water {a['aLo'][2]:+.1f} to {a['aHi'][2]:+.1f} K, heating {a['aLo'][3]:+.1f} to {a['aHi'][3]:+.1f} K{sp}" + (f"; the valves went shut and open {a['nShut']} times" if shut is not None else "") + (f"; valve 2 open for {a['tOpen']:.2f} s while P2 was tripped, more than 2 % off for {a['tOff2']:.1f} s" if opened else "") + "".join(f"\n      WRONG {b}" for b in bad))
    return [what] * bool(bad)


def test_1_short(p):
    """shorter than 2 s: no fault, and the controller goes on as if nothing were"""
    bad = []
    for v in 500.0, -200.0, math.nan:
        for n in 1, 5, 75:
            bad += case(p, f"{n * 0.02:.2f} s {v:.0f} degC", STEP, False, nBad=n, rBad=v)
    bad += case(p, "tapping 0 to 10 l/min, 1.5 s dead from 2 s after it", {"V1": (-8, 2), "T1": (-1, 0.3)}, False, rTap=10.0, kFirst=100, nBad=75)
    assert not bad, bad


def test_2_wrong_before_it_fails(p):
    """believable wrong values, then out of range"""
    bad, lim = [], {"T1": (-0.3, 0.3), "T2": (-0.3, 0.3)}
    for d in 10.0, -10.0:
        bad += case(p, f"one call {d:+.0f} K, then 1.5 s dead", lim, False, nWild=1, rWild=d, nBad=75)
    bad += case(p, "0.5 s -40 K, then 1.9 s dead", {"T1": (-1, 4), "T2": (-0.5, 1)}, False, nWild=25, rWild=-40.0, nBad=95)
    bad += case(p, "0.5 s +40 K, then 1.9 s dead", {"T1": (-4, 1.5), "T2": (-1, 0.5)}, False, nWild=25, rWild=40.0, nBad=95)
    bad += case(p, "0.5 s -40 K, then 3 s dead", {"T1": (-5, 4), "T2": (-6, 1)}, True, 2, nWild=25, rWild=-40.0, nBad=150)
    bad += case(p, "0.5 s +40 K, then 3 s dead", {"T1": (-10, 1), "T2": (-6, 1)}, True, 2, nWild=25, rWild=40.0, nBad=150)
    assert not bad, bad


def test_3_fault(p):
    """a dead sensor: the fault, both valves shut, and back"""
    bad = []
    for n, lo in (110, -4), (150, -8), (500, -35):
        bad += case(p, f"{n * 0.02:.1f} s dead", {"T1": (lo, 5), "T2": (-7, 1)}, True, 2, nBad=n)
    assert not bad, bad


def test_4_release(p):
    """the first value after a fault is wrong: no controller begins with it"""
    bad = []
    for d in 40.0, -40.0:
        bad += case(p, f"3 s dead, the first good value {d:+.0f} K", {"V1": (-7, 10), "V2": (-25, 5)}, True, 2, nBad=150, nAfter=1, rAfter=d)
    assert not bad, bad


def test_5_bad_contact(p):
    """good and bad by turns. The alarm comes when it is bad for more than half of the time, once; the controllers stop only when there is no good value for 2 s, and else do as if nothing were"""
    bad = case(p, "10 s of 3 s dead and one good call by turns", {"T1": (-35, 5), "T2": (-7, 1)}, True, 2, 2, nBad=502, nPer=151, nPerOk=1)
    bad += case(p, "10 s with every second call dead", STEP, False, shut=0, nBad=500, nPer=2, nPerOk=1)
    for good, dead, at in (1, 94, (1.9, 2.2)), (2, 3, (9, 11)), (3, 4, (13, 15)), (3, 10, (3, 4)), (3, 47, (2, 2.5)), (25, 75, (2.5, 3.5)), (40, 60, (6, 8)), (50, 51, (95, 108)):
        bad += case(p, f"120 s, by turns {good} good and {dead} dead", STEP, True, 2, 0, at, nBad=6000, nPer=good + dead, nPerOk=good, nEnd=9000)
    bad += case(p, "3 s dead, then 120 s by turns 3 good and 3 dead", {"T1": (-8, 5), "T2": (-7, 1)}, True, 2, 2, (1.9, 2.1), nBad=6150, nDead=150, nPer=6, nPerOk=3, nEnd=9000)
    bad += case(p, "120 s, by turns 1 good and 101 dead (not covered: they stop for good)", {"T1": (-51, 7), "T2": (-21, 1)}, True, 2, 2, (1.9, 2.1), nBad=6000, nPer=102, nPerOk=1, nEnd=9000)
    for tap, lim in (10.0, {"V1": (-10, 3), "T1": (-1.5, 0.5)}), (30.0, {"V1": (-12, 3), "T1": (-1.5, 0.5)}):
        bad += case(p, f"tapping 0 to {tap:.0f} l/min at the start of 120 s, by turns 3 good and 47 dead", lim, True, 2, 0, rTap=tap, nBad=6000, nPer=50, nPerOk=3, nEnd=9000)
    assert not bad, bad


def test_6_start(p):
    """both from cold; the outdoor sensor of the first is wrong at the start. With +30 K in the first call valve 2 of this one stands at 50 % beside 100 in that call, and the lag of the
    plant MODEL takes its first input as its start: the 11.9 K and 101 s in that line come from the model, no real plant jumps. What the test judges is the set value"""
    bad, lim = [], {"SP300": (-0.5, 0.5)}
    for d in 30.0, -30.0:
        bad += case(p, f"start, the first call of the outdoor sensor {d:+.0f} K", lim, False, xCold=True, nSens=1, nWild=1, rWild=d, nEnd=50000)
    bad += case(p, "start, the outdoor sensor dead for the first 5 calls", lim, True, 2, xCold=True, nSens=1, nBad=5, nEnd=50000)
    for d in 30.0, -30.0:
        bad += case(p, f"start, the second call of the hot water and heating sensors {d:+.0f} K", {"T1": (-1, 1), "T2": (-1, 1)}, False, xCold=True, kFirst=1, nWild=1, rWild=d)     # in the first call the plant model takes its start value
    assert not bad, bad


def test_7_pump_trip(p):
    """valve 2 is never open in a call in which P2 is tripped, whatever the pattern; what the trips cost the heating, limits on both sides. The numbers expected are those of a model"""
    bad = []
    for what, n, per, ok, v, off, lo, hi in (
            ("for one call", 1, 0, 0, 1.3, 0, 0.0, 0.0), ("for 0.5 s", 25, 0, 0, 2.3, 3.3, -0.4, 0.2), ("for 0.98 s", 49, 0, 0, 3.2, 11.2, -0.8, 0.3), ("for 3 s", 150, 0, 0, 1.2, 90.6, -4.7, 0.0),
            ("for 5 s", 250, 0, 0, 1.2, 90.0, -4.9, 0.0), ("for 60 s, away for one call every 0.5 s", 3000, 25, 1, 30.6, 93.1, -21.2, 0.0), ("for 60 s, away for one call every 0.98 s", 3000, 49, 1, 30.8, 93.3, -21.3, 0.0),
            ("for 60 s, away for one call every 1.04 s", 3000, 52, 1, 30.9, 93.3, -21.3, 0.0), ("in every second call for 60 s", 3000, 2, 1, 25.6, 88.5, -19.2, 0.0),
            ("for 0.9 s and not for 1.1 s by turns, 60 s", 3000, 100, 55, 22.3, 199.3, -5.8, 2.0), ("for 0.98 s and not for 1.02 s by turns, 60 s", 3000, 100, 51, 24.6, 206.3, -6.7, 2.1),
            ("for 0.9 s and not for 10 s by turns, 60 s", 3000, 545, 500, 4.8, 123.7, -0.9, 1.0), ("for one call every 1.1 s, 60 s", 3000, 55, 54, 1.8, 1.1, 0.0, 0.3)):
        t = 0.1 if n == 1 else 0.4
        bad += case(p, f"P2 trips {what}", {}, False, opened=(0, 0), off2=(max(0, off - 5), off + 5), two={"V2": ((-25, -22), (v - 1.5, v + 1.5)), "T2": ((lo - t, min(0, lo + t)), (max(0, hi - t), hi + t))},
                    nTrip=n, nTripPer=per, nTripOk=ok, nEnd=n + 20000)
    for d, v in (30.0, -5.0), (-30.0, 50.0):                 # the integral is let go 1 s after the trip, in call 300: the controller begins with the wrong value
        bad += case(p, f"P2 trips for 5 s in both, the first heating value of the controller after it {d:+.0f} K", {"T2": (-0.3, 0.3)}, False, reach=("V2", v), nTrip=250, xTwin=True, nSens=4, kFirst=300, nWild=1, rWild=d)
    assert not bad, bad


def one(p, go, a=0.0, b=0.0):
    p.write("B.One.A", a); p.write("B.One.B", b); p.write("B.One.GO", go)
    end = time.time() + 15
    while p.get("B.One.GO"):
        assert time.time() < end, "not done in 15 s"
        time.sleep(0.05)
    return p.get("B.One.Q"), p.get("B.One.Y")


def test_8_memory(p):
    """-1E11 written into the time of the sensor block and of the delay"""
    r = one(p, 1)[0], one(p, 2)[0]
    print(f"   sensor dead for 5 s: fault {r[0]}; delay of 2 s after 5 s: {r[1]}")
    assert r == (True, True)


def test_9_pause(p):
    """3 s without a call: the value held afterwards is not one from before"""
    bad = []
    for a, b in (40.0, 60.0), (60.0, 40.0):
        y = one(p, 3, a, b)[1]
        print(f"   {a:.0f} degC before the pause, {b:.0f} after it, then dead: holds {y:.1f}")
        bad += [(a, b, y)] * (abs(y - b) > 0.1)
    assert not bad, bad


def test_10_task(p):
    """the sensor block called every 20 ms, 0.1 s, 0.95 and 1.05 s by turns, 1.5 s: one value 40 K too low, then dead, then good again. The fault goes after 2 s of good calls, three at least"""
    bad = []
    for i in range(1, 5):
        p.write(f"B.Task[{i}].GO", False)
    time.sleep(0.2)
    for i in range(1, 5):
        p.write(f"B.Task[{i}].GO", True)
    end = time.time() + 200
    while any(p.get(f"B.Task[{i}].GO") for i in range(1, 5)):
        assert time.time() < end, "not done in 200 s"
        time.sleep(0.2)
    for i, (n, most) in enumerate((("20 ms", 3), ("0.1 s", 3), ("0.95 and 1.05 s", 4), ("1.5 s", 6)), 1):
        x = {k: p.get(f"B.Task[{i}].{k}") for k in ("Held", "xCame", "nEnd", "tEnd")}
        print(f"   {n}: holds {x['Held']:.1f}, fault {x['xCame']}, gone " + (f"after {x['nEnd']} good calls, {x['tEnd']:.1f} s" if x["nEnd"] else "never"))
        if abs(x["Held"] - 58.5) > 0.1 or not x["xCame"] or not 0 < x["tEnd"] <= most:
            bad.append((n, x))
    assert not bad, bad
