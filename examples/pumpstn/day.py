"""opcua.py <host> --bench test day.py : nine days of the chain with a heavy storm on Station 1 and a few faults, so that the pages have something to show"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import chain_tests as c  # noqa: E402


def test_day(p):
    r = c.Chain(p, "")
    r.fresh(8.0)
    r.run(4 * 86400.0)                                       # the baselines of the capacity, then a pump that clogs slowly
    for x in (0.1, 0.2, 0.3, 0.4):
        r.hk(1, Rag_2=x)
        r.run(86400.0)
    r.run(18 * 3600.0)
    r.hk(1, Storm=True, QIn=30.0)
    r.run(4 * 3600.0)
    r.hk(1, QIn=-1.0)
    r.run(8 * 3600.0)
    r.hk(3, Therm_2=True, Seal_1=True)
    r.put("Link[2].Cut", True)
    r.run(500)
    p.write("G.RunTo", 0.0)
    p.write("G.Warp", 1)
