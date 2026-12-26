"""opcua.py <host> --bench test gap_tests.py : a NaN written while the controllers work disturbs none of them (gap.sh). One test for each controller, all at the same time"""
import math
import time

# both temperature alarms stand: their low limits are far above the temperatures
SET = {"DHW_LO_LIM": 100.0, "HEAT_LO_LIM": 100.0, "DHW_HI_LIM": 110.0, "HEAT_HI_LIM": 110.0, "DHW_ALM_DLY": 0.5, "HEAT_ALM_DLY": 0.5, "TOUT_FILT_T": 5.0}
PINS = {"TOUT_FALLBACK": 0.0, "TOUT_FILT_T": 5.0, "DHW_SP": 58.0, "DHW_PID_P": 60.0, "DHW_PID_I": 15.0, "DHW_HI_LIM": 110.0, "DHW_LO_LIM": 100.0, "DHW_ALM_DLY": 0.5, "SUM_START": 16.0,
        "SUM_STOP": 18.0, "SUM_DLY": 3600.0, "CRV_N20": 58.0, "CRV_0": 41.0, "CRV_P20": 20.0, "TS_MIN": 18.0, "TS_MAX": 70.0, "HEAT_PID_P": 40.0, "HEAT_PID_I": 60.0, "HEAT_HI_LIM": 110.0,
        "HEAT_LO_LIM": 100.0, "HEAT_ALM_DLY": 0.5, "SIM_TOUT": -5.0, "SIM_TAP": 0.0, "SIM_SPEED": 1.0}
SEEN = {"nNan": "output that is no number", "nJump": "jump of an output", "nAlarm": "a standing alarm gone, or a false sensor alarm"}


def test_0_settle(p):
    for g in "DhSt", "DhFbd", "DhLd":
        for k, v in SET.items():
            p.write(f"G.{g}.{k}", v)
        p.write(f"G.{g}.SIM_SPEED", 10.0)
    time.sleep(25)
    for g in "DhSt", "DhFbd", "DhLd":
        p.write(f"G.{g}.SIM_SPEED", 1.0)
    time.sleep(1)
    p.write("B.xCount", True); time.sleep(2)
    n = {k: p.get("B." + k) for k in SEEN}; time.sleep(3)
    m = {k: p.get("B." + k) for k in SEEN}
    assert n == m, f"not at rest without any write: {n}, 3 s later {m}"


def shoot(p, g, secs=45):
    n, w, end = {k: p.get("B." + k) for k in SEEN}, 0, time.time() + secs
    while time.time() < end:
        for k, v in PINS.items():
            for _ in range(4):
                p.write(f"G.{g}.{k}", math.nan); w += 1
            p.write(f"G.{g}.{k}", v)
    r = {SEEN[k]: p.get("B." + k) - v for k, v in n.items() if p.get("B." + k) != v}
    print(f"   {g}: {w} writes of NaN, the passes fill {p.get('B.tUsed'):.1f} of 20 ms; passes gone wrong (all three controllers): {r or 'none'}")
    assert p.get("B.tUsed") > 3.0, "the controllers work too short a part of the time"
    assert not r, r


def test_1_structured_text(p):
    shoot(p, "DhSt")


def test_2_function_blocks(p):
    shoot(p, "DhFbd")


def test_3_ladder(p):
    shoot(p, "DhLd")


def step_time(p, g):
    """1E11 s written into the time step, which the program hands to each block: the delay of the summer stop (an hour) must not end, the filter not jump"""
    p.write(f"G.{g}.SUM_DLY", 3600.0); p.write(f"G.{g}.SIM_TOUT", 30.0); end = time.time() + 60
    while p.get(f"G.{g}.TE2B_F") < 25.0:                     # the filter of 5 s; from here on the delay counts
        assert time.time() < end, "the outdoor temperature does not come"
        time.sleep(0.5)
    assert not p.get(f"G.{g}.SUMMER"), "summer stop before any write"
    w, end = 0, time.time() + 30
    while time.time() < end and not p.get(f"G.{g}.SUMMER"):
        for v in (1e11, -1e11):
            for _ in range(10):
                p.write(f"G.{g}.TS", v); w += 1
    s = p.get(f"G.{g}.SUMMER"); print(f"   {g}: {w} writes of 1E11 and -1E11 into TS; summer stop {'came at once' if s else 'still waits'}")
    assert not s, "a delay of 3600 s ended at once"


def test_4_step_st(p):
    step_time(p, "DhSt")


def test_5_step_fbd(p):
    step_time(p, "DhFbd")


def test_6_step_ld(p):
    step_time(p, "DhLd")
