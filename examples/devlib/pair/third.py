"""third.py : what does the rig FB_LOOP (demo/22_filter.st, tank of the demo) not show, because its third loop, the one without a filter, has a LibPid of the same version?
The rig again in the offline port (port.py), once with that third loop and once with the plain law there, beside the numbers of the PLC: 216 rows of 1.0.13 (plc-1.0.13.json) and the rows of FST0, FST5, FCOV, FBAD and FSTX on the version in use (../results/). No PLC, some seconds; output in results-third.txt"""
import json
import sys
from multiprocessing import Pool
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from level import Tank
from port import NEW, OLD, Analog, Pid, Plain

U0 = 70.7107
EVENT = {2: "restart", 4: "after a fault", 5: "pause in Auto", 6: "pause in Man"}


def rig(form, same, Event=4, Act=1, Filt=2.0, Size=0.0, Len=0, From_=0, Moved=0.0, StartT=0.0, Wire=True, Cyc=0.1, Early=False, nEnd=0, **_):
    T, ms, minute = Cyc, round(Cyc * 1000), round(60 / Cyc)
    k = dict(sign=1, bad_act=Act, kp=2.0, ti=120.0, safe=0.0)

    def fresh():
        return [Analog(Filt, StartT, form, T) for _ in range(2)], [Pid(0.0, form=form, pin=T, **k), Pid(0.0, form=form, pin=T, **k), Pid(0.0, form=form, pin=T, **k) if same else Plain(0.0, **k)]
    a, c = fresh()
    for x in c:
        x.out = U0
    tanks = [Tank(T) for _ in range(3)]
    up = down = secs = 0.0
    for n in range(-minute - 400, nEnd - 2999 if nEnd else round(1000 / T)):
        if n == 0 and Event == 2:
            a, c = fresh()
        if Event == 4 and n == -(minute // 2) or Event >= 5 and n == 0:
            for t in tanks:
                t.h += Moved / 50.0
        good, wrong = not (Event == 4 and -minute <= n < 0), From_ <= n < From_ + Len
        if not (Event >= 5 and -(minute // 12) <= n < 0):
            m = ms + (5000 if Event >= 5 and n == 0 else 0)
            y = [t.h * 50 for t in tanks]
            pv = a[0].call(y[0] + (Size if wrong else 0.0), good, m), a[1].call(y[1], good, m), y[2]
            for i, x in enumerate(c):
                bad = a[0].bad if i == 0 else a[1].bad and not (Early and i == 2 and n >= round(0.5 / T + 0.49))
                x.call(pv[i], bad, Wire and i < 2 and a[i].starting, not (Event == 6 and -300 <= n < 0), U0, ms if isinstance(x, Plain) else m)
        for t, x in zip(tanks, c):
            t.step(x.out)
        if n >= 0:
            d = c[0].out - c[2].out
            up, down, secs = max(up, d), min(down, d), secs + (T if abs(d) > 1 else 0.0)
    return up, down, secs


def job(q):
    form, k, plc = q
    return k, plc, rig(form, True, **k), rig(form, False, **k)


def suite():
    import devlib_tests as t
    calls = {}
    t.loops = lambda d, runs, left=False: calls.setdefault(n, []).extend(runs)
    for n in "FST0", "FST5", "FCOV", "FBAD", "FSTX":
        test = getattr(t, f"test_TS5_{n}")                   # the function inside @case makes the rows; no PLC
        next(c.cell_contents for c in test.__closure__ if callable(c.cell_contents))(None)
        seen = [c for c in json.loads((HERE.parent / f"results/TS5_{n}.json").read_text())["checks"] if "seen" in c]
        for (name, _, k), c in zip(calls[n], seen, strict=True):
            assert name == c["check"]
            if not k.get("Spoil"):
                yield n, dict(t.LOOP, **k), [c["seen"][x] for x in ("SdUp", "SdDn", "SdSecs")]


def show(name, X):
    far = lambda a, b: max(abs(a[0] - b[0]), abs(a[1] - b[1]))
    d, g = [far(s, p) for _, p, s, _ in X], [far(s, q) for _, _, s, q in X]
    print(f"| {name} | {len(X)} | {max(d):.4f} | {max(abs(s[2] - p[2]) for _, p, s, _ in X):.2f} | {max(g):.4f} | {sum(v > 0.01 for v in g)} |")


def main():
    print("third.py: largest difference of the output, %. Port against PLC with the same third loop, then the third loop changed to the plain law\n\n| rows | number | port against PLC | the same, s above 1 % | plain law instead | rows with more than 0.01 |\n|---|---|---|---|---|---|")
    old = json.loads((HERE / "plc-1.0.13.json").read_text())
    new = list(suite())
    with Pool(6) as pool:
        for st in 0.0, 5.0:
            show(f"1.0.13, after a fault, StartT {st:g}{' wired' if st else ''}", pool.map(job, [(OLD, {k: v for k, v in r.items() if k != 'plc'}, r["plc"]) for r in old if r["StartT"] == st], 4))
        R = pool.map(job, [(NEW, k, p) for _, k, p in new], 2)
    for n in "FST0", "FST5", "FCOV", "FBAD", "FSTX":
        show(f"{NEW}, {n}", [r for (m, _, _), r in zip(new, R) if m == n])
    show(f"{NEW}, all", R)


if __name__ == "__main__":
    main()
