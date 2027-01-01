"""replay.py : the rigs FB_START (tests A4t and A4u) and FB_PEAK of demo/ played offline with the port, no PLC, beside the records of the PLC in results/. Where the numbers of the rows "port: ..." in devlib_tests.py come from.
They were put into the tests AFTER the first run on 2.3.0, so they explain that run and do not predict it. The same rows with the port of 2.2.0 stand beside them: a row that gives the same there would say nothing. Output in results-replay.txt"""
import hashlib
import json
import sys
from pathlib import Path

R = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(R / "pair"), str(R)]
import port  # noqa: E402

KEYS = "LibUp", "LibDn", "RestUp", "RestDn", "LibSecs", "LibKUp", "LibKDn", "PlUp", "PlDn", "PlSecs", "PlKUp", "PlKDn", "LibStep"


class Room:
    """the room of FB_START, or its fast loop"""
    def __init__(self):
        self.T, self.h = 21.0, 45.0

    def __call__(self, out, cool, fast, push):
        sign = -1 if cool else 1
        if fast:
            self.h += (out - self.h) * 0.1 / 0.5
            self.T += ((self.h - 45) * sign - (self.T - 21)) * 0.1 / 5 + push
        else:
            self.h += (out - self.h) / 60
            self.T += ((self.h - 45) * 0.4 * sign - (self.T - 21)) / 7200 + push
        return self.T


def start(form, k):
    """one rig: the block beside its twin without the wrong value, and the plain law; not for Rel 5, Sens, Spoil"""
    ts, kp, ti = (0.1, 1.0, 5.0) if k["Fast"] else (1.0, 20.0, 400.0)
    sign = 1 if k["Cool"] else -1
    mk = lambda: port.Pid(k["Td"], sign, 1 if k["Rel"] == 4 else 0, form, kp, ti, 30.0, pin=ts)
    lib, twin, pl = mk(), mk(), port.Plain(k["Td"], sign, 1 if k["Rel"] == 4 else 0, kp, ti, 30.0)
    rl, rt, rp = Room(), Room(), Room(); ol = ot = op = 45.0; old = 0.0; rnd = 4711; rs = dict.fromkeys(("LibUp", "LibDn", "RestUp", "RestDn", "LibSecs", "LibKUp", "LibKDn", "PlUp", "PlDn", "PlSecs", "PlKUp", "PlKDn", "LibStep"), 0.0)
    for n in range(1, 9001):
        away = 1000 - k["Away"] <= n < 1000
        push = (k["Shift"] if n == 1000 - k["Away"] // 2 else 0.0) + (k["Ramp"] if 990 < n <= 1010 else 0.0)
        a, b, c = rl(ol, k["Cool"], k["Fast"], push), rt(ot, k["Cool"], k["Fast"], push), rp(op, k["Cool"], k["Fast"], push)
        rnd = (rnd * 1103515245 + 12345) & 0xFFFFFFFF; no = k["Noise"] * ((rnd >> 16 & 0x7FFF) / 16384 - 1)
        wrong = 1000 + k["From_"] <= n < 1000 + k["From_"] + k["Len"] or k["Again"] and n == 1000
        w = k["Size"] if wrong else 0.0
        sp, bad = 21.0 + (k["SpStep"] if n > 1000 else 0.0), away and k["Rel"] >= 3
        man = n <= 60 or away and k["Rel"] == 1; trk = away and k["Rel"] == 2; out = 45.0 if n <= 60 else k["Start_"]
        ms = round(ts * 1000)
        ol, ot = (q.call(pv, bad, False, not man, out, ms, trk, sp) for q, pv in ((lib, a + no + w), (twin, b + no)))
        op = pl.call(c + no + w, bad, False, n > 60 and not (away and k["Rel"] <= 2), 45.0 if n <= 60 else k["Start_"], ms, False, sp)
        if n >= 1000:
            d = ol - ot; rs["LibUp"], rs["LibDn"] = max(rs["LibUp"], d), min(rs["LibDn"], d); rs["LibSecs"] += ts * (abs(d) > 5)
            if not wrong: rs["RestUp"], rs["RestDn"] = max(rs["RestUp"], d), min(rs["RestDn"], d)
            d = op - ot; rs["PlUp"], rs["PlDn"] = max(rs["PlUp"], d), min(rs["PlDn"], d); rs["PlSecs"] += ts * (abs(d) > 5)
            if n < 1010: rs["LibStep"] = max(rs["LibStep"], abs(ol - old))
        if n > 60:
            d = a - b; rs["LibKUp"], rs["LibKDn"] = max(rs["LibKUp"], d), min(rs["LibKDn"], d)
            d = c - b; rs["PlKUp"], rs["PlKDn"] = max(rs["PlKUp"], d), min(rs["PlKDn"], d)
        old = ol
    return rs


def peak(form, k):
    """FB_PEAK, modes 3 and 4: calls from the first good one behind the fault to the end of Bad and to the first Pv above 50.01"""
    a = port.Analog(k["Filt"], min(max(k["StartT"], 0.0), 60.0) if k["StartT"] == k["StartT"] else 0.0, form, pin=0.1); r = dict(nPv=-1, nBad=0)
    for n in range(1, 1001):
        m = n - 201; ok = not 0 <= m < 30; x = 100.0 if m >= 30 and (k["Mode"] == 3 or m < 30 + k["Len"]) else 50.0
        pv = a.call(x, ok, 100)
        if m >= 30:
            r["nBad"] += a.bad
            if r["nPv"] < 0 and pv > 50.01: r["nPv"] = m - 30
    return r


def rows():
    """the rows of the two tests, taken from devlib_tests.py itself"""
    src = (R / "devlib_tests.py").read_text(); ns = {}
    i = src.index("START = dict("); exec(src[i:src.index("def start_ok", i)], ns)
    for t in "A4t", "A4u":
        i = src.index(f"def test_TS2_{t}(d):"); got = []
        exec(src[i:src.index("    starts(d, runs)", i)] + "    return runs\n", ns)
        yield t, [(f"{kind}: {name}", dict(ns["START"], **k)) for name, kind, k in ns[f"test_TS2_{t}"](None)]


def main():
    print("replay.py: offline port, no PLC. The port is the copy of the library whose sources lib/*.st have the sha256", hashlib.sha256(b"".join(p.read_bytes() for p in sorted((R / "lib").glob("*.st")))).hexdigest()[:16], "(first 16)")
    print("\nA row is the same when each number is within 0.02 or 0.1 % of the record of the PLC, seconds within one call. Not played: rows of the first call after a restart, with a LibAnalog in front, or with a write into the memory (Rel 5, Sens, Spoil).\n\n| test | rows | the same as the PLC on 2.3.0 | the same with the port of 2.2.0 |\n|---|---|---|---|")
    shown = []
    for t, rr in rows():
        seen = {c["check"]: c["seen"] for c in json.loads((R / f"results/TS2_{t}.json").read_text())["checks"] if "seen" in c}
        n = {port.NEW: 0, port.V22: 0}
        rr = [(name, k) for name, k in rr if not (k["Rel"] == 5 or k["Sens"] or k["Spoil"])]
        for name, k in rr:
            mine = {f: start(f, k) for f in n}
            for f in n:
                near = lambda a, v: max(0.02, 0.001 * abs(v)) + (0 if not a.endswith("Secs") else 0.11 if k["Fast"] else 1.01)
                n[f] += all(abs(v - seen[name][a]) <= near(a, v) for a, v in mine[f].items())
            if name.startswith("port: "):
                shown.append((t, name, mine, seen[name]))
        print(f"| {t} | {len(rr)} | {n[port.NEW]} | {n[port.V22]} |")
    print("\nThe rows judged by these numbers:\n\n| test, row | | " + " | ".join(KEYS) + " |\n|" + "---|" * (len(KEYS) + 2))
    for t, name, mine, rec in shown:
        for who, v in (("PLC, 2.3.0", rec), ("port, 2.3.0", mine[port.NEW]), ("port, 2.2.0", mine[port.V22])):
            print(f"| {t}, {name[6:]} | {who} | " + " | ".join(f"{v[a]:.3f}" for a in KEYS) + " |")
    print("\nFB_PEAK, calls from the first good one to the first new value and to the end of Bad:\n\n| StartT | 2.3.0 | 2.2.0 |\n|---|---|---|")
    for v in (0.0, -5.0, float("nan")):
        a, b = (peak(f, dict(Len=0, Filt=0.0, Mode=3, StartT=v)) for f in (port.NEW, port.V22))
        print(f"| {v:g} | {a['nPv']}, {a['nBad']} | {b['nPv']}, {b['nBad']} |")


if __name__ == "__main__":
    main()
