"""opcua.py <host> --bench test sensor_tests.py : both temperature sensors out of range, beside a twin that nobody disturbs (sensor.sh). One test for each language, all at the same time"""
import math
import time

PASS = 0.02                                                  # s, the task
# what, passes wrong, value, passes before it with a wild value, degrees too much, is a fault expected, largest difference of a valve in % (None: only shown; 1.25 is the step at the edge of the dead band)
CASES = [("one call 500 degC", 1, 500.0, 0, 0.0, False, 1.5), ("one call no number", 1, math.nan, 0, 0.0, False, 1.5), ("0.1 s 500 degC", 5, 500.0, 0, 0.0, False, 1.5),
         ("1.5 s -200 degC", 75, -200.0, 0, 0.0, False, 1.5), ("1.5 s, the last value before it 10 K too high", 75, 500.0, 1, 10.0, False, None),
         ("a wire that breaks: 0.5 s 40 K too low, then 3 s out of range", 150, -200.0, 25, -40.0, True, None), ("3 s no number", 150, math.nan, 0, 0.0, True, None),
         ("2.5 s 500 degC", 125, 500.0, 0, 0.0, True, None), ("10 s 500 degC", 500, 500.0, 0, 0.0, True, None)]


def speed(p, both, v):
    for x in both:
        p.write(f"{x}.SIM_SPEED", v)


def run(p, i, g, tw):
    bad, t = [], f"B.T[{i}]."
    for x in (g, tw):
        p.write(f"{x}.TOUT_FILT_T", 5.0)
    speed(p, (g, tw), 20.0); time.sleep(17)
    for what, n, v, wild, dw, fault, lim in CASES:
        speed(p, (g, tw), 20.0); time.sleep(8); speed(p, (g, tw), 1.0); time.sleep(0.5)      # both at rest again
        p.write(t + "xClear", True); time.sleep(0.3)
        rest = p.get(t + "D1"), p.get(t + "D2")
        p.write(t + "rBad", v); p.write(t + "rWild", dw); p.write(t + "nWild", wild); p.write(t + "nBad", n)
        time.sleep((n + wild) * PASS + 6)
        r = {k: p.get(t + k) for k in ("D1", "D2", "D3", "D4", "tOff1", "tOff2", "xFlt", "xZero")}
        ok = r["xFlt"] == fault and r["xZero"] == fault and (lim is None or max(r["D1"] - rest[0], r["D2"] - rest[1]) < lim)
        print(f"   {what}: fault {r['xFlt']}, valves {r['D1']:.1f} and {r['D2']:.1f} % from the twin (before it {rest[0]:.1f} and {rest[1]:.1f}), "
              f"more than 1 % off for {r['tOff1']:.1f} and {r['tOff2']:.1f} s of the first {n * PASS + 6:.0f}, {r['D3']:.1f} and {r['D4']:.1f} degC{'' if ok else '  <-- WRONG'}")
        if not ok:
            bad.append(what)
    assert not bad, bad


def test_1_structured_text(p):
    run(p, 1, "G.DhSt", "B.TwSt")


def test_2_function_blocks(p):
    run(p, 2, "G.DhFbd", "B.TwFbd")


def test_3_ladder(p):
    run(p, 3, "G.DhLd", "B.TwLd")
