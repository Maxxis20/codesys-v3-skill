"""stale.py : behind a sensor fault in the run, does LibAnalog show the value from BEFORE the fault with Bad FALSE? 1.0.13, 2.0.0 (= 2.0.1), 2.1.0, 2.2.0 and 2.3.0 in the offline port (port.py). No PLC. About two minutes; its output is in results-stale.txt.
LibAnalog and LibPid around a process that integrates (0.02 % a second for each %) or one of 60 s. Fault of 30 s in which the process moves: output held, SafeOut 30 or 0; no load, or 15 % up or down from 2 s after the beginning of the fault or from 10 s before it.
Kp 2 Ti 60 and Kp 4 Ti 120, Td 0 and 10. One reading 30 % wrong, cut to 0 to 100 %, or none. Then 200 s.
Reference: the plain law on right readings that takes over in the first good call, from the same level and the same output."""
import math
from itertools import product
from multiprocessing import Pool

from port import NEW, OLD, V20, V21, V22, Analog, Pid, Plain

FORMS = (OLD, V20, V21, V22, NEW)
WRONG = {"none": [{}], **{f"call {k + 1}": [{k: 30.0}, {k: -30.0}] for k in (0, 1, 2)}}
LOOPS = list(product((True, False), ("held", 30.0, 0.0), ((0.0, 2), (15.0, 2), (-15.0, 2), (15.0, -10), (-15.0, -10)), ((2.0, 60.0), (4.0, 120.0)), (0.0, 10.0)))


def run(x, trace=None):
    """-> level off the plain law, output off it, overshoot (largest distance from the set value on the side where the level did not stand when the fault ended), that of the plain law, good call in which Bad goes, way of the process in the fault, whether Pv there is one of the two readings before the fault, distance from the set value added up (% s), that of the plain law, largest step of the output in one call (first 10 good calls), that of the plain law"""
    form, T, dly, filt, start_t, (tank, out, (load, since), (kp, ti), td), wrong = x
    k = dict(bad_act=int(out != "held"), kp=kp, ti=ti, safe=0.0 if out == "held" else out)
    A, C, R = Analog(filt, start_t, form, bad_dly=dly), Pid(td, form=form, **k), None
    ms, nf, y, yr, old = round(T * 1000), round(30 / T), 50.0, 50.0, (50.0, 50.0)
    C.out, a, lev, off, over, over_r, add, add_r, jump, jump_r, goes = 50.0, math.exp(-T / 60), 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, None

    def step(v, u, q):
        v = v + 0.02 * (u + q - 50) * T if tank else u + q + (v - u - q) * a
        return min(100.0, max(0.0, v))

    for n in range(-nf - round(30 / T), round(200 / T)):
        ok, q = not -nf <= n < 0, load if n >= -nf + round(since / T) else 0.0
        if n < -nf:
            old = (old[1], y)
        if n == 0:                                   # the plain law takes over here
            R, yr, way = Plain(td, **k), y, y - old[1]
            side = 1 if y >= 50 else -1
            R.out = C.out
        pv = A.call(min(100.0, max(0.0, y + wrong[n])) if n in wrong else y, ok, ms)
        last = C.out
        u = C.call(pv, A.bad, A.starting, True, 50.0, ms)
        if n >= 0:
            last_r = R.out
            ur = R.call(yr, False, False, True, 50.0, ms)
            if n < 10:
                jump, jump_r = max(jump, abs(u - last)), max(jump_r, abs(ur - last_r))
            if goes is None and not A.bad and not A.starting:
                goes, was_old = n + 1, min(abs(pv - v) for v in old) < 0.001
            lev, off = max(lev, abs(y - yr)), max(off, abs(u - ur))
            over, over_r = max(over, side * (50 - y)), max(over_r, side * (50 - yr))
            add, add_r = add + abs(y - 50) * T, add_r + abs(yr - 50) * T
            if trace is not None and n < 8:
                trace.append((n + 1, y, pv, A.bad, u, yr, ur))
            yr = step(yr, ur, q)
        y = step(y, u, q)
    return lev, off, over, over_r, goes, way, was_old, add, add_r, jump, jump_r


def name(x):
    _, _, _, _, _, (tank, out, (load, since), (kp, _), td), w = x
    return (f"{'integrates' if tank else '60 s'}, {'held' if out == 'held' else f'SafeOut {out:g}'}, load {load:+g}{'' if not load else ' early' if since > 0 else ' before'}, Kp {kp:g}, Td {td:g}"
            + "".join(f", {v:+g} in call {n + 1}" for n, v in w.items()))


def table(pool, sets, forms=FORMS):
    print("| calls every, s | BadDly, s | StartT, s | FiltT, s | wrong reading | version | `Bad` goes in good call | process moved / `Pv` stale | level off the plain law, %: worst | output off it, %: worst | largest step of the output in one call, % (plain law) | overshoot past the SET VALUE more than that of the plain law by up to, % | distance from the SET VALUE added up, against the plain law, % s: worst / best | worst row (level off) |\n|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    same = [0, 0]
    for (T, dly, st, filt), (rd, ws) in product(sets, WRONG.items()):
        keep = {}
        for f in forms:
            X = [(f, T, dly, filt, st, c, w) for c in LOOPS for w in ws]
            r = keep[f] = pool.map(run, X, chunksize=8)
            i = max(range(len(r)), key=lambda j: r[j][0])
            moved = [v for v in r if abs(v[5]) > 2]
            stale = sum(v[6] for v in moved)
            print(f"| {T:g} | {dly:g} | {st:g} | {filt:g} | {rd} | {f} | {'/'.join(map(str, sorted({v[4] for v in r})))} | {len(moved)} / {stale if filt == 0 else '-'} | {r[i][0]:.2f} | {max(v[1] for v in r):.1f} | {max(v[9] for v in r):.1f} ({max(v[10] for v in r):.1f}) | {max(v[2] - v[3] for v in r):.2f} | {max(v[7] - v[8] for v in r):+.0f} / {min(v[7] - v[8] for v in r):+.0f} | {name(X[i])} |")
        if V21 in keep and V22 in keep:
            same[0] += len(keep[V22])
            same[1] += sum(p != q for p, q in zip(keep[V21], keep[V22]))
    if same[0]:
        print(f"\n2.1.0 and 2.2.0 compared in {same[0]} loops: {same[1]} differ.")


def main():
    print("stale.py: offline port, the value from before a fault in the run\n")
    print(f"{len(LOOPS)} loops in each row with no wrong reading, {2 * len(LOOPS)} (too high and too low) with one. Stale: `FiltT` 0, the process moved by more than 2 % in the fault, and in the call in which `Bad` goes `Pv` is one of the two readings from before the fault.")
    with Pool() as pool:
        print("\n## 1. As published\n")
        table(pool, list(product((0.1, 1), (0, 0.5), (0,), (0.0, 2.0))))
        print("\n## 2. Does a longer BadDly cover it? Does StartT?\n")
        table(pool, [(T, d, st, f) for T, d, st in ((1, 0.9, 0), (1, 1, 0), (1, 1.5, 0), (1, 2, 0), (0.1, 0.1, 0), (0.1, 0.15, 0), (1, 0.5, 5), (0.1, 0, 5), (1, 0, 5)) for f in (0.0, 2.0)], (V20, V22, NEW))
    print("\n## 3. Single loops, call by call\n\nProcess that integrates, calls of 1 s, `SafeOut` 30, load -15 % from 10 s before the fault on, `Kp` 4, `Ti` 120, `Td` 0, `FiltT` 0.")
    for dly, w in ((0, {}), (0.5, {0: 30.0})):
        for f in (V20, V22, NEW):
            t = []
            run((f, 1, dly, 0.0, 0.0, (True, 30.0, (-15.0, -10), (4.0, 120.0), 0.0), w), t)
            print(f"\n{f}, BadDly {dly:g}, {'one reading 30 % too high in good call 1' if w else 'nothing wrong'}\n\n| good call | level | Pv | Bad | output | level, plain law | output, plain law |\n|---|---|---|---|---|---|---|")
            for n, y, pv, b, u, yr, ur in t:
                print(f"| {n} | {y:.2f} | {pv:.2f} | {str(b).upper()} | {u:.1f} | {yr:.2f} | {ur:.1f} |")


if __name__ == "__main__":
    main()
