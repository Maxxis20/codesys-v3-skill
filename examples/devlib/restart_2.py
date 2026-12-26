"""after the restart: the latches, counters, start history, operator values are there, nothing runs, the rest is fresh"""
import time

KEEP = {"TM1.OpMode": 1, "TM1.FbTime": 7.0, "TM1.Starts": 503, "TM1.rSec": 43200.0, "TM2.OpMode": 1, "TM2.MaxStarts": 1, "TV1.OpMode": 1, "TV1.TravTime": 9.0,
        "TA1.LimH": 77.0, "TA1.DlyHL": 3.0, "TP1.OpSp": 61.0, "TP1.Kp": 1.5, "TP1.DevLim": 22.0, "TP1.OpMode": 2}
DEFAULT = {"TM1.OpMode": 0, "TM1.FbTime": 5.0, "TM1.MaxStarts": 6, "TM2.OpMode": 0, "TM2.MaxStarts": 6, "TV1.OpMode": 2, "TV1.TravTime": 15.0,
           "TA1.LimH": 80.0, "TA1.DlyHL": 5.0, "TP1.OpSp": 50.0, "TP1.Kp": 2.0, "TP1.DevLim": 10.0, "TP1.OpMode": 1}


def test_after(p):
    n = p.get("G.nCycle"); print("   cycles since the restart", n); assert n < 3000, "it did not restart"
    for k, v in KEEP.items():
        p.check("G." + k, v)
    for k, v in (("TM1.Tripped", True), ("TM1.FirstOut", 1), ("TM1.SafIlk1", True), ("TM1.RunCmd", False), ("TM2.StartInh", True), ("TM2.RunCmd", False),
                 ("TV1.Fault", True), ("TV1.FaultCode", 4), ("TV1.Out", False), ("TM1.Unack", True)):
        p.check("G." + k, v)
    age = p.get("G.TM2.aAge[1]"); print("   the start of TM2 is", round(age, 1), "s old"); assert 2 < age < 300
    out = p.get("G.TP1.Out"); print("   TP1 in Auto, output", round(out, 2)); assert out < 1, "the output starts from 0: Pv is 0 after the restart, far below the set value of a direct acting controller"


def test_first_call(p):
    """A4b, warm start: 0 mA (TA2) and no number (TA3) in the first call are bad at once, the motors behind them did not start"""
    for k, v in (("TA2.Bad", True), ("TA3.Bad", True), ("TM4.OpMode", 2), ("TM4.RunCmd", False), ("TM4.Starts", 700), ("TM5.RunCmd", False), ("TM5.Starts", 0),
                 # A4c: these get a NaN in every call, from the first on
                 ("TM5.FbTime", 5.0), ("TA3.LimH", 80.0), ("TP3.Kp", 2.0), ("TP3.Mode", 2), ("TP3.Out", 0.0), ("TV2.TravTime", 15.0), ("TV2.Closed", True)):
        p.check("G." + k, v)


def test_reset(p):
    for d, pin in ("TM1", "Tripped"), ("TV1", "Fault"):
        p.set(f"G.{d}.OpReset", True); time.sleep(0.3); p.check(f"G.{d}.{pin}", False)
    p.check("G.TM1.RunCmd", False)
    for k, v in DEFAULT.items():
        p.set("G." + k, v)
    p.changed = {}
