"""opcua.py test cold.py, once right after build.sh load (test A4b, cold start): no good signal in the first call, no start of the motor behind it"""
import time


def test_cold(p):
    n = p.get("G.nCycle"); print("   cycles since the download", n); assert n < 3000, "too late: load again"
    for k, v in (("TA2.Bad", True), ("TA3.Bad", True), ("TM4.OpMode", 2), ("TM4.RunCmd", False), ("TM4.Starts", 0), ("TM5.RunCmd", False), ("TM5.Starts", 0),
                 # A4c: these get a NaN in every call, from the first on
                 ("TM5.FbTime", 5.0), ("TA3.LimH", 80.0), ("TP3.Kp", 2.0), ("TP3.Mode", 2), ("TP3.Out", 0.0), ("TV2.TravTime", 15.0), ("TV2.Closed", True)):
        p.check("G." + k, v)
    p.set("G.TA2.Raw", 12.0); time.sleep(0.25); p.check("G.TA2.Bad", True)          # a later change still takes BadDly
    time.sleep(1.0); p.check("G.TA2.Bad", False); p.check("G.TM4.RunCmd", True); p.check("G.TM4.Starts", 1)
