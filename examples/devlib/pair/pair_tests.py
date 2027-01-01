"""pair_tests.py : 1.0.13 beside the library in use (2.3.0) in one task of the PLC (pair.sh runs it).
test_rows: what else counts time (motor, valve, alarms, deviation, ramp, Sim, ParLim), in tasks of 0.1 to 45 s, with calls missing. Expected numbers written down before the first run, by reading.
test_play: every call of the offline port (port.py) again in the PLC, output against output, for 1.0.13 (POld), the library in use (PNew) and the plain law (PPl). A loop runs in the port, the PLC gets its measured values and its steps.
python3 pair_tests.py : how many rows, without a PLC"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import loops
from port import NEW, OLD, Analog, Pid, Plain

START = ("first", "restart into a fault", "fault held", "fault safe", "fault in Man, Auto with the 1st good call", "not called from the middle of a fault on")
CHAINS = ((None, 0.0), (0.0, 0.0), (2.0, 0.0))          # FiltT (None: LibPid alone), StartT
WIRED = ((0.0, 5.0), (2.0, 5.0))
P = {"P1": (100, 2), "P2": (1000, 2), "P3": (1000, 3), "P4": (2000, 0)}
#  name, kase, {pattern: (1.0.13, library in use)}: true seconds
D = (("D1 motor, no feedback, 5 s", 1, (7, 5), (8, 8), (10, 6)), ("D2 motor does not stop, 5 s", 2, (7, 5), (8, 8), (10, 6)), ("D3 feedback lost, 1 s", 3, (3, 3), (4, 4), (2, 2)), ("D4 feedback of a start stands, 0.3 s", 4, (3, 3), (4, 4), (2, 2)),
     ("D5 valve, travel, 15 s", 5, (17, 15), (18, 18), (30, 16)), ("D6 end position left, 2 s", 6, (4, 3), (5, 5), (4, 2)), ("D7 both limits, 1 s", 7, (3, 3), (4, 4), (2, 2)), ("D8 end position stands, 0.3 s", 8, (3, 3), (4, 4), (2, 2)),
     ("D9 HH, 2 s", 9, (4, 3), (5, 5), (4, 2)), ("D10 H, 5 s", 10, (7, 5), (8, 8), (10, 6)), ("D11 Bad comes, 0.5 s", 11, (3, 3), (4, 4), (2, 2)), ("D11 Bad goes, 0.5 s, not before the third good call", 12, (4, 4), (5, 5), (4, 4)), ("D12 deviation, 60 s", 13, (62, 60), (63, 63), (120, 60)))
# In calls of 0.1 s (P1) both must be the same; D11 'Bad goes' (12) not: from 2.1.0 on Bad goes one call earlier there. From 2.3.0 on it needs three good calls, so in the slow tasks it goes in the call of 1.0.13 again (2.1.0 and 2.2.0: one call earlier)
# name, inputs, what is read, 1.0.13, library in use
T = [("T1 end position left, away in the call behind 2 missing ones", dict(Kase=14, Task=1000, Miss=2), ("THit",), (5,), (6,)), ("T2 run time of 50 calls of 2 s", dict(Kase=16, Task=2000), ("R1",), (50,), (100,)), ("T3 start limit, 60 s", dict(Kase=17, Task=2000), ("THit",), (120,), (60,)),
     *((f"T4 feedback {n} calls of 2 s behind the stop, counted", dict(Kase=18, Task=2000, Par2=n), ("R1",), (a,), (b,)) for n, a, b in ((5, 1, 1), (6, 1, 0), (10, 1, 0), (11, 0, 0))),
     ("T5 motor in Sim", dict(Kase=19, Task=2000), ("THit",), (2,), (2,)), ("T5 valve in Sim", dict(Kase=20, Task=2000), ("THit",), (10,), (6,)), ("T6 FiltT 10 s: calls to 63.2 %", dict(Kase=21, Task=2000), ("R1",), (10,), (5,)), ("T7 StartT 5 s behind a fault", dict(Kase=22, Task=2000, Par=5.0), ("THit",), (10,), (6,)),
     ("T8 ramp 60 a minute, 2 s: one call, six calls", dict(Kase=23, Task=2000), ("R1", "R2"), (1, 6), (2, 12)), ("T8 ramp, 1 s, one call missing", dict(Kase=23, Task=1000, Miss=1), ("R1", "R2"), (1, 6), (2, 7)),
     *((f"T9 controller in Sim, {t} s a call: largest simulated value", dict(Kase=26, Task=t * 1000), ("R1",), "<=100.001", "<=100.001") for t in (10, 30, 45)),
     ("T10 ParLim, FbLoss 1 s, 1 call missing at 0.6 s: before, in the call behind, after", dict(Kase=24, Task=600, Miss=1, Par=1.0), ("R1", "R2", "R3"), (0, 0, 0), (0, 0, 0)),
     ("T10b task of 1 s, 5 ms early and late, times of 1 s: calls of 100 with ParLim, motor, measurement, valve", dict(Kase=25, Task=1000, Par=1.0), ("R1", "R2", "R3"), (0, 0, 0), (0, 0, 0)),
     ("T10b task of 0.5 s, times of 0.5 s", dict(Kase=25, Task=500, Par=0.5), ("R1", "R2", "R3"), (50, 50, 50), (0, 0, 0)),
     ("T10c task of 1 s, times of 0.9 s: it shows", dict(Kase=25, Task=1000, Par=0.9), ("R1", "R2", "R3"), (100, 100, 100), (100, 100, 100)),
     *((f"T10d task of 1 s, times of 1 s, two calls {j} ms late, one {2 * j} ms early", dict(Kase=25, Task=1000, Par=1.0, Par2=j), ("R1", "R2", "R3"), (0, 0, 0), (n, n, n)) for j, n in ((50, 0), (56, 33))),
     *((f"T11 {w} written: run time of that call, way of the output, calls with a fault or ParLim", dict(Kase=27, Task=400, Par2=n), ("R1", "R2", "R3"), (0.4, 0.004, 0), (0.4, 0.004, 0)) for n, w in enumerate(("TS 1E9", "TS -1", "TS no number", "tStep 0", "tStep 1 ms", "tStep 1 h", "tStep2 0", "tStep2 1 ms", "tStep2 1 h"), 1))]


def rows(p):
    bad = 0; out = []
    todo = [(f"{n}, {q}", dict(Kase=k, Task=P[q][0], Miss=P[q][1]), ("THit",), e and (e[0],), e and (e[1],)) for n, k, *w in D for q, e in zip(P, ((0.6, 0.5) if k == 12 else None, *w))] + T
    for name, k, read, old, new in todo:
        seen = {}
        for v in "ROld", "RNew":
            for n, x in {**dict(Miss=0, Par=0.0, Par2=0), **k, "Go": True}.items(): p.write(f"Rig.{v}.{n}", x)
        end = time.time() + 20
        while (p.get("Rig.ROld.Go") or p.get("Rig.RNew.Go")) and time.time() < end: time.sleep(0.05)
        done = not (p.get("Rig.ROld.Go") or p.get("Rig.RNew.Go"))
        for v in "ROld", "RNew": seen[v] = [round(p.get(f"Rig.{v}.{n}"), 3) for n in read]
        fits = lambda s, w: all(x <= 100.001 for x in s) if isinstance(w, str) else all(abs(a - b) <= max(0.011 if "T2 " in name or "T8" in name or "T11" in name else 0.001, 0.0) for a, b in zip(s, w))
        ok = done and (seen["ROld"] == seen["RNew"] and seen["ROld"][0] > 0 if old is None else fits(seen["ROld"], old) and fits(seen["RNew"], new)); bad += not ok
        out.append(f"| {name} | {old if old else 'the same'} | {seen['ROld']} | {new if new else 'the same'} | {seen['RNew']} | {'ok' if ok else '**MISS**'} |")
    print("\n".join(out)); print(f"rows: {len(todo) - bad} of {len(todo)} as expected"); return bad


# ---------------------------------------------------------------- the calls of the port
class Tape(list): pass
def tape(run):
    """runs one closed loop of the port and writes down what each block was given: x, ms, flags; the output of the port; the output before the first call"""
    t = Tape(); a, b, c = Analog.call, Pid.call, Plain.call; last = {}
    def ana(s, x, ok, ms): last["raw"] = (x, ok); return a(s, x, ok, ms)
    def ctl(f):
        def g(s, pv, bad, starting, auto, man, ms, trk=False, sp=50.0):
            if not t: t.out0 = s.out
            x, ok = last.pop("raw", (pv, not bad)); u = f(s, pv, bad, starting, auto, man, ms, trk=trk, sp=sp); t.append((x, ms, (not ok) + 2 * bool(auto or trk) + 4 * bool(trk), u)); return u
        return g
    Analog.call, Pid.call, Plain.call = ana, ctl(b), ctl(c)
    try: run()
    finally: Analog.call, Pid.call, Plain.call = a, b, c
    return t


EDGE = ", on the edge, either answer"


def plays():
    """name, front, settings of 1.0.13, settings of the library in use, run(o)"""
    R = []; UP = 30.0
    def add(name, run, tf, st, kp, ti, td, act, conv=None, plain=True): R.append((name, tf, st, kp, ti, td, act, conv, run, plain))
    kinds = (("nothing wrong", {}), ("one wrong from call 0", {0: UP}), ("two from call 0", {0: -UP, 1: -UP}), ("two from call 1", {1: UP, 2: UP}))
    for sc in loops.STATES:                                                                                # every beginning of the first table
        for tf, st in CHAINS + (WIRED if sc in START else ()):
            for T_, kk in (1.0, kinds), (0.1, kinds[1:4:2]):
                for kn, w in kk:
                    n = round(5 / T_); w2 = {q + n - 1: z for q, z in w.items()} if st else w
                    add(f"{sc}, {'alone' if tf is None else f'FiltT {tf:g} StartT {st:g}'}, {T_:g} s, {kn}", lambda o, a=(sc, False, T_, 10.0, tf, st, 15.0, "mid", w2): loops.begins(o, *a, kp=4.0, ti=120.0, secs=30 if a[2] < 1 else 100), tf, st, 4.0, 120.0, 10.0, loops.STATES[sc][1], plain=not ("Man" in sc and "fault" in sc or "tracking" in sc))
    for base in "first", "fault":                                                                   # Auto while Starting is TRUE; the two places of the flag
        for mode in "man", "track":
            for wn, ka in (("2 s into StartT", 2), ("in the last call of Starting", 4), ("in the call in which it goes", 5), ("one call later", 6), ("two calls later", 7)):
                for kn, w in ("nothing wrong", {}), ("two wrong from its end on", {5: UP, 6: UP}): add(f"FLAG Auto {wn}, {base}, {mode}, {kn}", lambda o, a=(base, mode, ka, 1.0, False, 0.0, 5.0, 10.0, 4.0, 120.0, 15.0, w): loops.during(o, *a, secs=60), 0.0, 5.0, 4.0, 120.0, 10.0, 0, plain=False)
    for tf in None, 0.0, 2.0:
        for kn, w in ("nothing wrong", {}), ("one wrong", {0: UP}): add(f"FLAG a fault in Man, then a pause of 5 s in Man, Auto with the first call, {tf}, {kn}", lambda o, a=("fault", "man", 0, 1.0, False, tf, 0.0, 10.0, 4.0, 120.0, 15.0, w): loops.during(o, *a, hole=5, secs=60), tf, 0.0, 4.0, 120.0, 10.0, 0, plain=False)
    for T_, miss in ((2.0, 3), (2.0, 1), (1.0, 1), (1.0, 2), (1.0, 3), (1.0, 5), (0.5, 2), (0.1, 5)):   # calls missing in Auto; (2 s, 3 missing) is a call 8 s late; one 10 s late is below
        for tf in None, 2.0:
            for kn, w in ("nothing wrong", {}), ("one wrong", {0: UP}): add(f"{miss} missing at {T_:g} s, {'alone' if tf is None else 'FiltT 2'}, {kn}", lambda o, a=(T_, 10.0, tf, miss, w): loops.missing(o, *a), tf, 0.0, 2.0, 60.0, 10.0, 1)
    for td in 0.0, 10.0:
        for tf in None, 2.0:
            for gap in 10, 7: add(f"task of 2 s with a pause of {gap} s, Td {td:g}, {'alone' if tf is None else 'FiltT 2'}{EDGE if gap == 7 else ''}", lambda o, td=td, tf=tf, gap=gap: loops.late(o, td, tf, gap), tf, 0.0, 2.0, 60.0, td, 0)   # 7 s: exactly three and a half steps, no verdict from 2.1.0 on
    for T_ in 2.0, 5.0, 20.0:                                                                       # slow tasks; the conversion rule
        for td in 0.0, 10.0:
            for tf in None, 2.0:
                add(f"slow task {T_:g} s, Td {td:g}, {'alone' if tf is None else 'FiltT 2'}, the same numbers", lambda o, a=(T_, td, tf): loops.steady(o, *a, 2.0, 60.0), tf, 0.0, 2.0, 60.0, td, 0)
                add(f"CONVERSION {T_:g} s, Td {td:g}, {'alone' if tf is None else 'FiltT 2'}: the library in use with every time x T", lambda o, a=(T_, td, tf): loops.steady(o, a[0], a[1] * (a[0] if o == NEW else 1), a[2] and a[2] * (a[0] if o == NEW else 1), 2.0, 60.0 * (a[0] if o == NEW else 1)), tf, 0.0, 2.0, 60.0, td, 0, conv=T_, plain=False)
    return R


def one(R):
    name, tf, st, kp, ti, td, act, conv, run, plain = R; J = []
    for rig, o in ("POld", OLD), ("PNew", NEW), ("PPl", None):
        if o is None and not plain: continue
        t = tape(lambda: run(o)); g = conv if conv and rig == "PNew" else 1.0
        x = [q[0] for q in t]; near = [abs(v) for v in x if v < -2.2 or v > 105.5]
        J.append((rig, t, dict(Kp=kp, Ti=ti * g, Td=td * g, Act=act, Out0=t.out0, **({} if rig == "PPl" else dict(Front=tf is not None, FiltT=(tf or 0.0) * g, StartT=st))), bool(near) and tf is not None and rig != "PPl"))
    return J


def play(p, lane, part, of=8):
    allr = plays()[4 * part + lane::4 * of]; bad = 0; worst = {"POld": 0.0, "PNew": 0.0, "PPl": 0.0}; calls = {k: 0 for k in worst}; skip = 0; lines = []; conv = []; back = 0
    for a in range(0, len(allr), 1):
        go = []
        for i, R in enumerate(allr[a:a + 1], lane + 1):
            for rig, t, k, far in one(R):
                if far or len(t) > 1600: skip += 1; lines.append(f"left out: {R[0]}, {rig}: {'the signal leaves the transmitter' if far else f'{len(t)} calls'}"); continue
                q = f"Rig.{rig}[{i}]"
                for n, x in dict(k, N=len(t), aX=[float(z[0]) for z in t] + [0.0] * (1600 - len(t)), aMs=[z[1] for z in t] + [0] * (1600 - len(t)), aFl=[z[2] for z in t] + [0] * (1600 - len(t))).items(): put(p, f"{q}.{n}", x)
                go.append((q, rig, R, t))
        for q, *_ in go: p.write(f"{q}.Go", True)
        end = time.time() + 60
        while any(p.get(f"{q}.Go") for q, *_ in go) and time.time() < end: time.sleep(0.1)
        got = {}
        for q, rig, R, t in go:
            u = p.get(f"{q}.aOut")[:len(t)]; d = [abs(x - z[3]) for x, z in zip(u, t)]; w = max(d); done = not p.get(f"{q}.Go"); lost = 0 if rig == "PPl" else p.get(f"{q}.nLost"); back += 0 if rig == "PPl" else p.get(f"{q}.nBack")
            calls[rig] += len(t); worst[rig] = max(worst[rig], w); ok = done and not lost and w <= 0.02; got[R[0], rig] = u
            if not ok and EDGE in R[0] and done and not lost: lines.append(f"shown, no verdict: {R[0]}, {rig}: largest {w:.3f}"); continue
            if not ok: bad += 1; k = next((n for n, z in enumerate(d) if z > 0.02), 0); lines.append(f"MISS {R[0]}, {rig}: largest {w:.3f}, first in call {k} of {len(t)} (PLC {u[k]:.3f}, port {t[k][3]:.3f}), done {done}, lost {lost}")
        for R in allr[a:a + 1]:
            if R[7] and (R[0], "POld") in got and (R[0], "PNew") in got: conv.append((R[0], max(abs(x - y) for x, y in zip(got[R[0], "POld"], got[R[0], "PNew"]))))
    print("\n".join(lines)); [print(f"{n}: 1.0.13 with the old numbers beside it in the PLC, largest difference of the output {w:.4f} %") for n, w in conv]
    print(f"play lane {lane} part {part}: {len(allr)} rows, {bad} not as the port, {skip} runs left out; calls {calls}; largest difference {({k: round(v, 4) for k, v in worst.items()})}; {back} calls made again for the clock"); return bad
def put(p, name, value):
    if not isinstance(value, list): return p.write(name, value)
    from asyncua import ua
    node = p.node(name); kind = {"aX": ua.VariantType.Float, "aMs": ua.VariantType.Int32, "aFl": ua.VariantType.Int16}[name.rsplit(".", 1)[1]]
    with p.line(): node.write_value(ua.DataValue(ua.Variant(value, kind)))


def test_rows(p): assert not rows(p)
def lanes(lane, part): return lambda p: play(p, lane, part) and (_ for _ in ()).throw(AssertionError())
for _l in range(4):
    for _k in range(8): globals()[f"test_play_{_l}{_k}"] = lanes(_l, _k)
if __name__ == "__main__":
    R = plays(); far = big = n = 0; mx = 0
    for r in R:
        for rig, t, k, f in one(r): n += 1; far += f; big += len(t) > 1600; mx = max(mx, len(t))
    print(f"{len(D) * 4 + len(T)} rows for the other users; {len(R)} rows to play, {n} runs, {far} leave the transmitter, {big} too long, longest {mx} calls")
