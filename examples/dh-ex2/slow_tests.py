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
