"""opcua.py <host> --bench test slow_tests.py : the filter, the delay and the PI controller of src/10_blocks.st alone, at real cycle times and full lengths.
slow.sh makes the project (it needs one of its own) and runs this.
dh_tests.py runs sped up, with steps so large that rounding never shows."""
import time

CYCLES = [0.02, 0.01, 0.001]                                 # s


def run(p, x0, x1):
    for i, ts in enumerate(CYCLES, 1):
        g = f"G.Slow[{i}]"
        p.set(f"{g}.GO", False)
        for n, v in {"TS": ts, "X0": x0, "X1": x1, "SECS": 14400.0}.items():
            p.set(f"{g}.{n}", v)
    time.sleep(0.5)
    for i in range(1, 4):
        p.set(f"G.Slow[{i}].GO", True)
    end = time.time() + 120
    while not all(p.get(f"G.Slow[{i}].DONE") for i in range(1, 4)):
        assert time.time() < end, "not done in 120 s"
        time.sleep(0.5)
    return [{n: p.get(f"G.Slow[{i}].{n}") for n in ("Y", "TDLY", "I0", "I1")} for i in range(1, 4)]


def check(p, x0, x1):
    bad = []
    for ts, r in zip(CYCLES, run(p, x0, x1)):
        assert abs(r["I0"] - 70.5) < 0.6, f"the integral starts at {r['I0']}, not at 70: near 0 rounding does not show"
        rise = r["I1"] - r["I0"]
        print(f"   cycle {ts * 1000:.0f} ms: filter {x0} to {x1}: {r['Y'] - x1:+.4f} off after 4 h; delay of 3600 s: {r['TDLY']:.1f} s; PI, 0.5 off for one TI of 3600 s: {rise:+.3f} (right: +0.500)")
        bad += [f"{ts}: filter"] * (abs(r["Y"] - x1) > 0.01) + [f"{ts}: delay"] * (abs(r["TDLY"] - 3600) > 0.5) + [f"{ts}: PI"] * (abs(rise - 0.5) > 0.01)
    assert not bad, bad


def test_1_after_summer(p):
    check(p, 25.0, 15.5)


def test_2_up(p):
    check(p, 0.0, 18.5)


def side(p, what, band, ti, off, spoil, hold=0, wr=0, most=0.05):
    for n, v in ("HOLD", hold), ("WR", wr), ("OFF", off), ("SPOIL", spoil), ("PBAND", band), ("TI", ti), ("GO", True):
        p.write("G.Side." + n, v)
    end = time.time() + 60
    while p.get("G.Side.GO") or p.get("G.Side.BUSY"):
        assert time.time() < end, "not done in 60 s"
        time.sleep(0.05)
    r = {n: round(p.get("G.Side." + n), 2) for n in ("Y0", "YA", "YB", "DIFF", "YH")}
    print(f"   band {band:.0f} K, TI {ti:.0f} s, {what}: output {r['Y0']} % before; 1 s after it {r['YA']} %, plain law {r['YB']} %; largest difference in 40 min {r['DIFF']} %" + (f"; highest during the hold {r['YH']} %" if hold else ""))
    return [(band, what, r)] * (r["DIFF"] > most or r["YH"] != 0 or not 20 < r["Y0"] < 80)


def test_3_bad_sample(p):
    """one sample of the measurement 60 K off: the controller beside the plain law of a PI, the integral of which only stands still at a limit"""
    bad = []
    for band, ti in (60.0, 15.0), (40.0, 60.0):
        for off in 60.0, -60.0:
            bad += side(p, f"one sample {off:+.0f} K off", band, ti, off, False)
    assert not bad, bad


def test_4_spoiled(p):
    """4000 written into one copy of the integral between two calls: as if nobody had written"""
    bad = side(p, "4000 into the integral", 60.0, 15.0, 0.0, True) + side(p, "4000 into the integral", 40.0, 60.0, 0.0, True)
    assert not bad, bad


def test_5_hold(p):
    """HOLD for 0.5 s: the output is 0 in every call of it, and afterwards the controller goes on from where it was, beside a plain law the integral of which stood still. Also when a client wrote into one, two or all
    three copies of the integral during it (two or three: the output goes on from its last value, not from the 0 of the hold), and when PV was no number"""
    bad = []
    for band, ti in (60.0, 15.0), (40.0, 60.0):
        for wr, what, most in (0, "nothing written", 0.05), (1, "one copy written", 0.05), (2, "two copies written", 3), (3, "three copies written", 3), (4, "PV is no number", 0.05):
            bad += side(p, f"hold of 0.5 s, {what}", band, ti, 0.0, False, 5, wr, most)
    assert not bad, bad
