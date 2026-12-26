"""restart.sh: F15, the controller restarts during an overflow at Station 1. Part 1 before, part 2 after the restart."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import chain_tests as c  # noqa: E402

F = HERE / "results" / "F15.json"
SEEN = (2, 10, 17)                                           # acknowledged before the restart: high level, no data, set value refused
KEEP = tuple(f"{a}[{i}]" for i in SEEN for a in ("aAlm", "aUn", "aT0")) + ("OvfCount", "aOvf[1].T0", "aOvf[1].M3", "aOvf[1].Dur", "Today.M3", "Today.OvfM3", "MeterBad", "HfBad", "aUn[1]", "aT0[1]", "P[1].Hours", "P[1].Starts", "P[1].CapBase", "P[2].Hours")


def test_before(p):
    r = c.Chain(p, "restart of the controller during an overflow")
    r.fresh(6.0)
    r.run(30 * 3600.0)                                       # long enough for the baselines
    r.hk(1, HighFloat=1)                                     # it hangs: the floats empty the well and the station finds out
    r.until("G.Sta[1].HfBad", bool, 7200, 20)
    r.hk(1, Meter0=True, Therm_3=True)
    r.until("G.Sta[1].MeterBad", bool, 7200, 20)
    r.hk(2, Rag_1=1.0, RagStick_1=True)                       # K1: a pump of Station 2 locks itself as blocked
    r.until("G.Sta[2].P[1].Blocked", bool, 40000, 60)
    r.put("Link[2].Cut", True)
    r.put("Sta[1].P_Set.Stop", 5.0)                          # refused: an alarm that stays until a reset
    r.run(200)
    r.hk(1, QIn=70.0, SetL=2.2)
    r.until("G.Sta[1].aAlm[2]", bool, 120, 5)
    r.put("Sta[1].OpAck", True)
    r.put("Link[2].OpAck", True)
    r.run(1)
    r.until("G.Sta[1].OvfAct", bool, 1800, 10)
    r.put("Sta[3].P_Set.MaxStarts", 1.0)                      # K1: the start limit of Station 3, reached by the start just made
    r.hk(3, SetL=1.3)
    r.until("G.Sta[3].nRun", lambda v: v > 0, 600, 5)
    r.run(300)
    d = {k: r.sta(1, k) for k in KEEP}
    d["TStale"] = r.p.get("G.Link[2].TStale")
    d["T"], d["truth"] = r.now(), r.plant(1, "VolOvf")
    d["cycle"], d["sent"] = p.get("G.nCycle"), p.get("G.Link[1].nSent")
    d["limit"] = [r.sta(3, f"P[{i}].StartInh") for i in (1, 2, 3)]
    d["blocked"], d["starts2"] = r.sta(2, "P[1].Blocked"), r.sta(2, "P[1].Starts")
    assert d["blocked"] and any(d["limit"]), d
    assert d["MeterBad"] and d["HfBad"] and d["aUn[1]"] and d["P[1].CapBase"] > 0 and all(d[f"aAlm[{i}]"] and not d[f"aUn[{i}]"] for i in SEEN) and r.p.get("G.Link[2].Stale") and not r.p.get("G.Link[2].Unack") and r.sta(1, "OvfAct") and r.sta(1, "P[3].FaultCode") == 4, d
    F.write_text(json.dumps(d))
    p.write("G.Warp", 0)
    p.write("G.RunTo", 0.0)


def test_after(p):
    old = json.loads(F.read_text())
    r = c.Chain(p, "restart of the controller during an overflow")
    new = {k: r.sta(1, k) for k in KEEP}
    t = r.now()
    n, sent = p.get("G.nCycle"), p.get("G.Link[1].nSent")
    r.ok("the controller was restarted: its counters that are not kept began again", n < min(old["cycle"], 3000) and sent < old["sent"], cycles=[old["cycle"], n], telegrams=[old["sent"], sent])
    lim = [r.sta(3, f"P[{i}].StartInh") for i in (1, 2, 3)]
    r.ok("K1: the start limit still counts the starts before the restart", all(b for a, b in zip(old["limit"], lim) if a), before=old["limit"], after=lim)
    r.ok("the clock goes on", 0 <= t - old["T"] <= 120, before=old["T"], after=t)
    r.ok("the same overflow, not a second one", new["OvfCount"] == old["OvfCount"] and new["aOvf[1].T0"] == old["aOvf[1].T0"], count=new["OvfCount"])
    for k in ("aOvf[1].M3", "aOvf[1].Dur", "Today.M3", "Today.OvfM3", "P[1].Hours", "P[1].Starts", "P[1].CapBase", "P[2].Hours"):
        r.ok(k + " kept", old[k] - 1e-6 <= new[k] <= old[k] + max(120.0 if k.endswith("Dur") else 6.0, 0.02 * old[k]) and (old[k] == 0 or new[k] > 0), before=old[k], after=new[k])
    r.ok("diagnosed faults known: flow meter, high float", new["MeterBad"] and new["HfBad"])
    r.ok("the overflow alarm still waits for its acknowledgement, with its time", new["aUn[1]"] and new["aT0[1]"] == old["aT0[1]"])
    r.ok("acknowledged alarms are still there, with their time, and do not call again", all(new[f"aAlm[{i}]"] and not new[f"aUn[{i}]"] and new[f"aT0[{i}]"] == old[f"aT0[{i}]"] for i in SEEN),
         seen={k: new[k] for k in new if k[:2] == "aA" or k[:2] == "aU"})
    r.ok("the dead link too", r.p.get("G.Link[2].Stale") and not r.p.get("G.Link[2].Unack") and r.p.get("G.Link[2].TStale") == old["TStale"])
    r.ok("the thermal switch is still open", r.p.get("Kept.Hk[1].Therm[3]"))
    r.hk(1, QIn=10.0)
    for _ in range(2):
        r.hk(1, Mains=True)
        r.run(200)
        r.hk(1, Mains=False)
        r.run(200)
    r.ok("the one thermal trip before the restart is not counted again", not r.sta(1, "P[3].ThermLock"))
    r.run(3600.0)
    r.ok("K1: the blocked pump is still blocked and was not started", r.sta(2, "P[1].Blocked") and r.sta(2, "P[1].Starts") == old["starts2"], starts=r.sta(2, "P[1].Starts") - old["starts2"])
    r.put("Sta[2].OpReset", True)
    r.run(5)
    r.ok("K1: a reset frees it", not r.sta(2, "P[1].Blocked"))
    r.ok("the overflow ended once, still one record", not r.sta(1, "OvfAct") and r.sta(1, "OvfCount") == old["OvfCount"], minutes=r.sta(1, "aOvf[1].Dur") / 60)
    r.ok("pumps ran after the restart", r.plant(1, "L") < 2.7, level=r.plant(1, "L"))
    r.fresh(12.0)                                            # leaves a healthy plant
    p.write("G.RunTo", 0.0)
    r.rec["before"], r.rec["after"] = old, new
    bad = [x for x in r.rec["checks"] if not x["ok"]]
    r.rec["verdict"] = "fail" if bad else "pass"
    print("@F15 " + json.dumps(r.rec))
    assert not bad, bad
