"""opcua.py test restart_1.py, then cds.sh plc start (it restarts the soft PLC), then restart_2.py: what must survive it"""
import time

KEEP = {"TM1.OpMode": 1, "TM1.FbTime": 7.0, "TM1.Starts": 503, "TM1.rSec": 43200.0, "TM2.OpMode": 1, "TM2.MaxStarts": 1, "TV1.OpMode": 1, "TV1.TravTime": 9.0,
        "TA1.LimH": 77.0, "TA1.DlyHL": 3.0, "TP1.OpSp": 61.0, "TP1.Kp": 1.5, "TP1.DevLim": 22.0, "TP1.OpMode": 2}


def test_before(p):
    for d in "TM1", "TM2":
        for n, v in (("OpMode", 1), ("RunFb", False), ("OvlOk", True), ("MaxStarts", 0), ("SafIlk1", True), ("Sim", False)):
            p.set(f"G.{d}.{n}", v)
        time.sleep(0.3); p.set(f"G.{d}.OpReset", True); time.sleep(0.3); p.set(f"G.{d}.OpStart", True); time.sleep(0.3)   # taken before KEEP sets a start limit
        p.set(f"G.{d}.RunFb", d == "TM2")                      # a real start: one in Sim is not in the start history
    for n, v in (("Sim", False), ("PvBad", False), ("TrkOn", False), ("Pv", 61.0), ("OutLo", 0.0), ("OutHi", 100.0), ("OpMode", 1), ("OpOut", 40.0)):    # an output to lose
        p.set(f"G.TP1.{n}", v)
    time.sleep(0.3)
    for n, v in KEEP.items():
        p.set("G." + n, v)
    p.set("G.TV1.ZSC", False); time.sleep(2.6)            # an end position lost: fault 4
    p.set("G.TM1.SafIlk1", False); time.sleep(0.3)
    for n, v in (("TM1.Tripped", True), ("TM1.FirstOut", 1), ("TM2.StartInh", True), ("TM2.RunCmd", True), ("TV1.FaultCode", 4)):
        p.check("G." + n, v)
    out = p.get("G.TP1.Out"); assert out > 20, f"TP1 stands at {out}: that it starts from 0 after the restart would prove nothing"
    print("   the start of TM2 is", round(p.get("G.TM2.aAge[1]"), 1), "s old, TP1 output", round(p.get("G.TP1.Out"), 1), ", cycles", p.get("G.nCycle"))
    p.set("G.TA2.Raw", 12.0); time.sleep(1.2)                 # A4b: the motor behind TA2 runs; its counter gets a value to recognise
    p.check("G.TM4.RunCmd", True); p.set("G.TM4.Starts", 700); time.sleep(0.3); p.check("G.TM4.Starts", 700)
    for n in "TP1.Kp", "TA1.LimH", "TM1.FbTime", "TV1.TravTime":          # A4c: back to the value of KEEP, and that survives
        p.set("G." + n, float("nan")); time.sleep(0.3); p.check("G." + n, KEEP[n])
    p.changed = {}                                           # keep it for the restart
