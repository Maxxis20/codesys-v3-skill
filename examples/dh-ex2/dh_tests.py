"""opcua.py <host> --bench test dh_tests.py : DH-ex2 on the soft PLC, all controllers at the same time.
A loop rests anywhere inside the PI dead band (0.5 degC): "at the set value" means within 0.8 here."""
import math
import re
import time
from pathlib import Path

REALS = re.findall(r"^    (\w+) : REAL := ([-\d.]+);", (Path(__file__).parent / "vars.st").read_text().split("END_VAR")[0], re.M)
PROGS = ["G.DhSt", "G.DhFbd", "G.DhLd"]
SPEED = 10.0                                                 # ten times faster than real time; the limits below are in plant seconds
FAST = {"SIM_SPEED": SPEED, "TOUT_FILT_T": 10.0, "SUM_DLY": 20.0, "HEAT_ALM_DLY": 20.0, "DHW_ALM_DLY": 20.0}


def put(p, name, value):
    for g in PROGS:
        p.set(f"{g}.{name}", value)


def until(p, what, cond, secs, agree=False):
    """cond(get) true three times in a row in every controller. agree: settled, so the controllers must show the same values"""
    end, hits, t0 = time.time() + secs / SPEED + 1, 0, time.time()
    while time.time() < end:
        ok = [cond(lambda n, g=g: p.get(f"{g}.{n}")) for g in PROGS]
        hits = hits + 1 if all(ok) else 0
        if hits == 3:
            break
        time.sleep(0.1)
    vals = {g: {n: round(float(p.get(f"{g}.{n}")), 2) for n in ("TE1", "TV1", "HEAT_SP", "TE2A", "TV2", "ALARM_SUM")} for g in PROGS}
    print(f"   {what}: {(time.time() - t0) * SPEED:.0f} s of plant time", *(f"\n      {g} {v}" for g, v in vals.items()))
    assert hits == 3, f"{what}: not reached in {secs} s"
    a = vals[PROGS[0]]
    for g, b in vals.items() if agree else ():
        assert all(abs(a[n] - b[n]) <= 0.5 for n in ("TE1", "HEAT_SP", "TE2A")) and all(abs(a[n] - b[n]) <= 2 for n in ("TV1", "TV2")), f"{g} differs from {PROGS[0]}"


def settled(sp):
    return lambda g: abs(g("TE1") - 58) < 0.8 and abs(g("HEAT_SP") - sp) < 0.2 and abs(g("TE2A") - g("HEAT_SP")) < 0.8


def start(p):
    for n, v in FAST.items():
        put(p, n, v)
    # a loop rests anywhere in its dead band, where depends on what happened before: apart from each other, they start again from cold together
    if any(max(v) - min(v) > 0.2 for v in ([p.get(f"{g}.{n}") for g in PROGS] for n in ("TE1", "TE2A"))):
        put(p, "DHW_ENABLE", False); put(p, "HEAT_ENABLE", False); time.sleep(100 / SPEED)
        put(p, "DHW_ENABLE", True); put(p, "HEAT_ENABLE", True)
    until(p, "settled at -5", lambda g: settled(45.25)(g) and not g("ALARM_SUM"), 300, True)


def test_1_pump_faults(p):
    start(p)
    put(p, "SIM_P2_TRIP", True); until(p, "P2 tripped", lambda g: g("P2_FAULT") and g("ALARM_SUM") and g("TV2") == 0 and not g("P2_ON"), 5)
    put(p, "SIM_P2_TRIP", False); until(p, "P2 reset", lambda g: settled(45.25)(g) and not g("ALARM_SUM"), 300, True)
    put(p, "SIM_P1_TRIP", True); until(p, "P1 tripped, TV1 controls", lambda g: g("P1_FAULT") and g("ALARM_SUM") and g("TV1") > 1 and abs(g("TE1") - 58) < 0.8, 10, True)
    put(p, "SIM_P1_TRIP", False); until(p, "P1 reset", lambda g: not g("ALARM_SUM"), 5)


def test_2_tapping(p):
    start(p); v = p.get(f"{PROGS[0]}.TV1")
    put(p, "SIM_TAP", 10.0); until(p, "TE1 dips", lambda g: g("TE1") < 57, 15)
    until(p, "TE1 back at 10 l/min", lambda g: abs(g("TE1") - 58) < 0.8 and g("TV1") > v + 10, 120, True)


def test_3_outdoor(p):
    start(p)
    put(p, "SIM_TOUT", -20.0); until(p, "outdoor -20", settled(58.0), 300, True)
    put(p, "SIM_TOUT", 10.0); until(p, "outdoor +10", settled(30.5), 300, True)


def test_4_outdoor_sensor(p):
    start(p)
    put(p, "SIM_TOUT", -60.0); until(p, "sensor fault, fallback 0", lambda g: g("TE2B_FAULT") and g("ALARM_SUM") and abs(g("HEAT_SP") - 41) < 0.3, 60)


def test_5_summer_stop(p):
    start(p)
    put(p, "SIM_TOUT", 25.0); until(p, "summer stop", lambda g: g("SUMMER") and not g("P2_RUN") and g("TV2") == 0, 60)
    put(p, "SIM_TOUT", 17.0); until(p, "17: still stopped", lambda g: g("SUMMER") and g("TE2B_F") < 17.5, 30)
    put(p, "SIM_TOUT", 10.0); until(p, "heating again", lambda g: not g("SUMMER") and g("P2_RUN"), 30)


def test_6_temperature_alarms(p):
    start(p)
    for heat, dhw in ((("HEAT_HI_LIM", 40.0, 80.0), ("DHW_LO_LIM", 60.0, 50.0)), (("HEAT_LO_LIM", 60.0, 8.0), ("DHW_HI_LIM", 40.0, 65.0))):
        t0 = time.time()
        put(p, *heat[:2]); put(p, *dhw[:2])
        while time.time() - t0 < 1.5:                        # 15 of the 20 s
            early = [f"{g}.{n}" for g in PROGS for n in ("HEAT_TEMP_ALM", "DHW_TEMP_ALM", "ALARM_SUM") if p.get(f"{g}.{n}")]
            assert not early, f"alarm before its delay: {early}"
        until(p, f"{heat[0]} and {dhw[0]} passed for the delay", lambda g: g("HEAT_TEMP_ALM") and g("DHW_TEMP_ALM") and g("ALARM_SUM"), 15)
        put(p, heat[0], heat[2]); put(p, dhw[0], dhw[2])
        until(p, "limits back, no latch", lambda g: not g("ALARM_SUM"), 5)


def test_7_enables(p):
    start(p)
    put(p, "DHW_ENABLE", False); put(p, "HEAT_ENABLE", False)
    until(p, "both off", lambda g: not g("P1_RUN") and not g("P2_RUN") and g("TV1") == 0 and g("TV2") == 0, 5)


def test_8_no_number(p):
    """NaN, both infinities and a number too small to divide by, into every REAL input: the last good one comes back and nothing stays spoiled"""
    start(p)
    names = [n for n, _ in REALS]
    for bad in (float("nan"), float("inf"), float("-inf"), 1e-38):
        good = {f"{g}.{n}": p.get(f"{g}.{n}") for g in PROGS for n in names}
        for n in good:
            p.write(n, bad)
        time.sleep(0.5)
        wrong = {n: p.get(n) for n, v in good.items() if p.get(n) != v}
        for n, v in good.items():                            # so that only what is spoiled for good is left to see
            p.write(n, v)
        time.sleep(0.5)
        now = {f"{g}.{n}": p.get(f"{g}.{n}") for g in PROGS for n in ("TE2B_F", "HEAT_SP", "TE1", "TE2A", "TV1", "TV2")}
        spoiled = [n for n, v in now.items() if not math.isfinite(v)]
        print(f"   {bad}: {len(wrong)} of {len(good)} inputs not put back, spoiled: {spoiled}")
        assert not wrong and not spoiled, f"{bad}: {len(wrong)} not put back, spoiled {spoiled}"
    until(p, "still at the set values", lambda g: settled(45.25)(g) and not g("ALARM_SUM"), 300, True)


def test_9_memory(p):
    """a client can write the memory of the blocks too: NaN and infinite there are gone by themselves"""
    start(p)
    inner = ("fbOutFilt.rY", "fbPI1.rI", "fbPI2.rI", "fbPlant.fbTe1.rY", "fbPlant.fbTe2.rY") + tuple(f"{s}.{m}" for s in ("fbTe2b", "fbTe1", "fbTe2a") for m in ("rN1", "rN2", "rN3", "rG1", "rG2", "rG3", "rAge", "rT", "rOld")) + ("fbOutFilt.rRun", "fbP2Dly.rOn", "fbP2Dly.rOff", "fbPI1.rLast", "fbPI2.rLast")
    for bad in (float("nan"), float("inf")):
        for g in PROGS:
            for n in inner:
                p.write(f"{g}.{n}", bad)
        time.sleep(0.5)
        spoiled = [f"{g}.{n}" for g in PROGS for n in inner + ("TE2B_F", "HEAT_SP", "TE1", "TE2A", "TV1", "TV2") if not math.isfinite(p.get(f"{g}.{n}"))]
        assert not spoiled, f"{bad}: still spoiled {spoiled}"
        # not compared with each other: spoiled one after the other, they may rest at different places of the dead band
        until(p, f"{bad} into the memory, back at the set values", lambda g: settled(45.25)(g) and not g("ALARM_SUM"), 300)


def test_10_memory_of_the_delays(p):
    """NaN and infinite into the three delays while they count: the alarm neither stays away nor comes at once"""
    start(p)
    on = {"HEAT_LO_LIM": 60.0, "DHW_LO_LIM": 60.0, "SUM_STOP": -20.0, "SUM_START": -30.0}
    normal = {n: float(v) for n, v in REALS if n in on}
    out = {"fbAlm1": "DHW_TEMP_ALM", "fbAlm2": "HEAT_TEMP_ALM", "fbSumDly": "SUMMER"}
    for bad in (float("nan"), float("inf")):
        for n, v in on.items():
            put(p, n, v)
        time.sleep(0.5)
        t0 = time.time()
        for g in PROGS:
            for n in out:
                assert p.get(f"{g}.{n}.rT") > 0, f"{g}.{n} does not count"
                p.write(f"{g}.{n}.rT", bad)
        while time.time() - t0 < 1.5:
            early = [f"{g}.{n}" for g in PROGS for n in out.values() if p.get(f"{g}.{n}")]
            assert not early, f"{bad}: at once {early}"
        until(p, f"{bad} into the delays, they start again and end", lambda g: all(g(n) for n in out.values()), 20)
        for n, v in normal.items():
            put(p, n, v)
        until(p, "limits back", lambda g: not g("ALARM_SUM") and not g("SUMMER"), 10)


def test_11_one_wrong_value(p):
    """NaN, infinite and a value far out of range as a measured temperature for one cycle: no fault, no alarm, and the valves do not move. (The plant model writes
    the next value in the same cycle.) That a longer one is a fault, and what a sensor that fails costs: sensor.sh"""
    start(p)
    until(p, "at the set values", lambda g: settled(45.25)(g) and not g("ALARM_SUM"), 300, True)
    put(p, "SIM_SPEED", 1.0); time.sleep(3)                  # the bad time of a sensor counts down again
    seen, old, wrong = set(), {f"{g}.{v}": p.get(f"{g}.{v}") for g in PROGS for v in ("TV1", "TV2")}, []
    for bad in (float("nan"), float("inf"), 500.0):
        for g in PROGS:
            for n in ("TE2B", "TE1", "TE2A"):
                for _ in range(10):                          # a write that falls into the cycle itself is lost
                    p.write(f"{g}.fbPlant.{n}", bad)
                    if p.get(f"{g}.fb{n.capitalize()[0]}{n[1:].lower()}.rT") > 0:
                        seen.add((g, n, str(bad)))
                    wrong += [f"{g}.{n} = {bad}: {w}" for w in (f"{n}_FAULT", "ALARM_SUM") if p.get(f"{g}.{w}")]
                    wrong += [f"{g}.{n} = {bad}: {v} {p.get(f'{g}.{v}')}, before {old[f'{g}.{v}']}" for v in ("TV1", "TV2") if not abs(p.get(f"{g}.{v}") - old[f"{g}.{v}"]) < 3]
    print("   disturbed:", *(wrong or ["nothing"]), sep="\n      ")
    miss = [(g, n, str(b)) for g in PROGS for n in ("TE2B", "TE1", "TE2A") for b in (float("nan"), float("inf"), 500.0) if (g, n, str(b)) not in seen]
    print(f"   writes that the sensor block saw: {len(seen)} of 27 kinds")
    assert not wrong, f"{len(wrong)} times disturbed"
    assert not miss, f"no write arrived for {miss}"


def test_12_speed(p):
    """SIM_SPEED 0 or below may not stop the time: a delayed alarm still comes"""
    start(p)
    put(p, "HEAT_ALM_DLY", 2.0)
    for v in (0.0, -5.0):
        put(p, "SIM_SPEED", v)
        put(p, "HEAT_HI_LIM", 40.0)
        until(p, f"SIM_SPEED {v}: the alarm comes", lambda g: g("HEAT_TEMP_ALM"), 40)
        put(p, "HEAT_HI_LIM", 80.0)
        until(p, "and goes", lambda g: not g("ALARM_SUM"), 10)
