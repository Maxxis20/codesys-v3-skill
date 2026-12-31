"""opcua.py <host> --bench test gap_tests.py : no number gets past the guards, also when it is written while the block works (gap.sh)"""
import math
import time

ALL = {"P": {"nPid": "output that is no number", "nJumpP": "jump of the output"}, "A": {"nAna": "measured value that is no number", "nJump": "jump of the measured value"},
       "B": {"nHH": "high-high gone"}, "M": {"nMot": "start limit open, or a fault"}, "V": {"nVal": "fault"}}
SECS = 45


def shoot(p, dev, pins, outs=()):
    """eight times NaN into each pin in turn, then its right value; counted are the calls that went wrong"""
    names = ALL[dev]
    n, hit, w, end = {k: p.get("G." + k) for k in names}, {}, 0, time.time() + SECS
    while time.time() < end:
        for k, v in pins.items():
            a = sum(p.get("G." + x) for x in names)
            for _ in range(8):
                p.write(f"G.{dev}.{k}", math.nan); w += 1
            p.write(f"G.{dev}.{k}", v)
            hit[k] = hit.get(k, 0) + sum(p.get("G." + x) for x in names) - a
        for k, v in outs:                                        # output pins: a block that reads one back works with what the client wrote
            a = sum(p.get("G." + x) for x in names)
            for _ in range(8):
                p.write(f"G.{dev}.{k}", v); w += 1
            hit[k] = hit.get(k, 0) + sum(p.get("G." + x) for x in names) - a
    r = {names[k]: p.get("G." + k) - v for k, v in n.items() if p.get("G." + k) != v}
    print(f"   {dev}: {w} writes, the calls fill {p.get('G.tUsed'):.1f} of 10 ms; calls gone wrong: {r or 'none'}; by pin {({k: x for k, x in hit.items() if x})}")
    assert p.get("G.tUsed") > 2.0, "the blocks work too short a part of the time: most writes fall between the calls"
    assert not r, r


def press(p, pin, seen, want):
    """an operator button until the block has taken it: up to DevLib 1.0.6 about 2 % of the presses fell between its reading and its clearing in this rig (test 6)"""
    for n in range(4):
        p.write(pin, True); time.sleep(0.5)
        if p.get(seen) == want:
            break
    if n:
        print(f"   {pin}: taken at press {n + 1}")


def test_1_controller(p):
    p.set("G.P.BadAct", 0); p.set("G.P.Td", 5.0); p.set("G.P.OpSp", 50.0); p.set("G.P.Pv", 50.0); p.set("G.P.OpMode", 1); p.set("G.P.OpOut", 40.0); time.sleep(0.5)
    p.set("G.P.OpMode", 2); time.sleep(0.5)
    try:
        shoot(p, "P", {"Kp": 2.0, "Ti": 120.0, "Td": 5.0, "OpSp": 50.0, "PvLo": 0.0, "PvHi": 100.0, "SpLo": 10.0, "SpHi": 90.0, "SpRate": 10.0, "OutLo": 0.0, "OutHi": 100.0, "Pv": 50.0, "rI": 40.0})
    finally:
        print("   the output stood at 40, no error; now", round(p.get("G.P.Out"), 2))


def test_2_measurement(p):
    p.set("G.A.Raw", 12.0); p.set("G.A.SubstMode", 0); time.sleep(1.5)
    shoot(p, "A", {"RawLo": 4.0, "RawHi": 20.0, "EuLo": 0.0, "EuHi": 100.0, "FiltT": 2.0, "Hyst": 1.0, "Raw": 12.0, "rF": 50.0})


def test_3_high_high(p):
    p.set("G.B.Raw", 20.0); time.sleep(1.5); p.check("G.B.HH", True); p.set("G.xCountB", True)
    shoot(p, "B", {"LimHH": 90.0, "Hyst": 1.0, "Raw": 20.0, "EuHi": 100.0, "DlyHHLL": 2.0}, (("Pv", 0.0), ("Pv", math.nan), ("PvMeas", 0.0), ("HH", False), ("Bad", True), ("Supp", False)))


def test_4_motor(p):
    p.set("G.M.OvlOk", True); p.set("G.M.LocStop", True); p.set("G.M.LocRem", True)
    p.set("G.M.MaxStarts", 1); p.set("G.M.StartWin", 1e8); p.set("G.M.FbTime", 1e9); p.set("G.M.OpMode", 1); time.sleep(0.5)
    press(p, "G.M.OpReset", "G.M.Fault", False); press(p, "G.M.OpStart", "G.M.RunCmd", True)
    p.check("G.M.RunCmd", True); p.check("G.M.StartInh", True); p.set("G.xCountM", True)
    shoot(p, "M", {"StartWin": 1e8, "FbTime": 1e9, "FbLoss": 1.0})


def test_5_valve(p):
    p.set("G.V.TravTime", 1e9); p.set("G.V.ZSC", False); p.set("G.V.ZSO", False); time.sleep(0.3); press(p, "G.V.OpReset", "G.V.Fault", False)
    p.check("G.V.Fault", False); p.set("G.xCountV", True)
    shoot(p, "V", {"TravTime": 1e9})


def test_6_buttons(p):
    """start and stop, open and close, pressed one after the other: each press must do something"""
    p.set("G.K.OvlOk", True); p.set("G.K.MaxStarts", 0); p.set("G.K.FbTime", 1e9); p.set("G.K.OpMode", 1); p.set("G.W.OpMode", 1); p.set("G.W.TravTime", 1e9); time.sleep(0.5)
    press(p, "G.K.OpReset", "G.K.Fault", False); press(p, "G.W.OpReset", "G.W.Fault", False)
    p.set("G.xPress", True)
    n, lost, end = 0, {}, time.time() + SECS
    while time.time() < end:
        for pin, seen, want in ("K.OpStart", "K.RunCmd", True), ("W.OpOpen", "W.Out", True), ("K.OpStop", "K.RunCmd", False), ("W.OpClose", "W.Out", False):
            p.write("G." + pin, True); n += 1
            t = time.time() + 0.4
            while p.get("G." + seen) != want and time.time() < t:
                time.sleep(0.01)
            if p.get("G." + seen) != want:
                lost[pin] = lost.get(pin, 0) + 1
                press(p, "G." + pin, "G." + seen, want)
    print(f"   K, W: {n} presses of a button, lost: {sum(lost.values())} {lost or ''}; the calls fill {p.get('G.tUsed'):.1f} of 10 ms")
    assert n > 200, n
    assert not lost, lost
