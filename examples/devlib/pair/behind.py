"""behind.py : what the controller does behind a sensor fault in which the process has moved: 2.3.0 beside 2.2.0 and 2.0.0 (= 2.0.1) in the offline port (port.py). No PLC. One to two minutes; its output is in results-behind.txt.
LibAnalog and LibPid around a process that integrates (0.02 % a second for each %) or one of 60 s. Fault of 30 s: output held, SafeOut 0, 30 or 100. Load none, or 15 % up or down from 10 s before the fault; it stands behind the fault, or ends with it. Kp 2 Ti 60 and Kp 4 Ti 120, Td 0 and 10. Then 200 s.
(a) from the SET VALUE: peak and distance added up, from the first good call on. (b) from the plain law on right readings that takes over in the first good call from the same level and output."""
import hashlib
import math
import random
from itertools import product
from multiprocessing import Pool
from pathlib import Path

from port import NEW, V20, V22, Analog, Pid, Plain

FORMS = (V20, V22, NEW)
LOOPS = list(product((True, False), ("held", 0.0, 30.0, 100.0), (0.0, 15.0, -15.0), ((2.0, 60.0), (4.0, 120.0)), (0.0, 10.0)))
MOVED = [c for c in LOOPS if c[1] != "held" or c[2]]
ONE = [{k: z} for k in (0, 1, 2) for z in (30.0, -30.0)]
SETS = [(0.1, 0.5, 2.0), (1, 0.5, 2.0), (0.1, 0.5, 10.0), (1, 0.5, 10.0), (0.1, 5, 2.0), (1, 5, 2.0), (0.1, 0, 0.0), (1, 0, 0.0), (0.1, 0.5, 0.0), (1, 0.5, 0.0)]


def run(x):
    """-> peak from the set value, added up, level off the plain law, largest step of the output up to 10 calls behind the end of BadDly, that of the plain law, overshoot past the set value"""
    form, T, dly, filt, (tank, out, load, (kp, ti), td), stands, wrong, seed, *start = x
    k = dict(bad_act=int(out != "held"), kp=kp, ti=ti, safe=0.0 if out == "held" else out)
    A, C, R, rnd = Analog(filt, *(start or [0.0]), form, bad_dly=dly), Pid(td, form=form, **k), None, random.Random(seed)
    ms, nf, n1, y, yr, a = round(T * 1000), round(30 / T), round(10 / T), 50.0, 50.0, math.exp(-T / 60)
    C.out, peak, add, lev, jump, jump_r, over, side = 50.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1

    def step(v, u, q):
        return min(100.0, max(0.0, v + 0.02 * (u + q - 50) * T if tank else u + q + (v - u - q) * a))

    for n in range(-nf - round(30 / T), round(200 / T)):
        ok, q = not -nf <= n < 0, load if n >= -nf - n1 and (stands or n < 0) else 0.0
        if n == 0:
            R, yr, side = Plain(td, **k), y, 1 if y >= 50 else -1
            R.out = C.out
        r = y + (rnd.gauss(0.0, 0.5) if seed else 0.0) + wrong.get(n, 0.0)
        last, u = C.out, C.call(A.call(min(100.0, max(0.0, r)), ok, ms), A.bad, A.starting, True, 50.0, ms)
        if n >= 0:
            last_r, ur = R.out, R.call(yr, False, False, True, 50.0, ms)
            if n < 10 + round(dly / T):
                jump, jump_r = max(jump, abs(u - last)), max(jump_r, abs(ur - last_r))
            peak, add, lev = max(peak, abs(y - 50)), add + abs(y - 50) * T, max(lev, abs(y - yr))
            over = max(over, side * (50 - y))
            yr = step(yr, ur, q)
        y = step(y, u, q)
    return peak, add, lev, jump, jump_r, over


def name(x):
    _, _, _, _, (tank, out, load, (kp, _), td), _, w, _ = x
    return f"{'integrates' if tank else '60 s'}, {'held' if out == 'held' else f'SafeOut {out:g}'}, load {load:+g}, Kp {kp:g}, Td {td:g}" + "".join(f", {v:+g} in call {n + 1}" for n, v in w.items())


def main():
    lib = Path(__file__).resolve().parent.parent / "lib"
    print("behind.py: offline port, behind a fault in which the process has moved. The port is the copy of the library whose sources lib/*.st have the sha256", hashlib.sha256(b"".join(p.read_bytes() for p in sorted(lib.glob("*.st")))).hexdigest()[:16], "(first 16)\n")
    print("Worst and best: 2.3.0 less the other version in the same loop, + is further from the set value. \"Worse in\": loops in which the peak is more than 0.5 % further.\n")
    with Pool() as pool:
        for stands in (True, False):
            print(f"## {'1. The load stands behind the fault' if stands else '2. The load ends with the fault'}\n")
            print("| in the fault | calls every, s | BadDly, s | FiltT, s | readings | loops | against | (a) peak, %: worst / best | worse in | better in | (a) overshoot past it, %: worst / best | (a) added up, % s: worst / best | worst loop (peak) |\n|---|---|---|---|---|---|---|---|---|---|---|---|---|")
            B = []
            for (T, d, f), (rd, ws) in product(SETS, (("right", [{}]), ("one 30 % wrong", ONE))):
                if T < 1 and rd != "right":
                    ws = ONE[4:]                             # good call 3, both signs: in calls of 0.1 s to keep the time
                cs = [c for c in MOVED if stands or c[2]]
                X = [(c, stands, w, 0) for c in cs for w in ws]
                r = {v: pool.map(run, [(v, T, d, f, *x) for x in X], chunksize=8) for v in FORMS}
                for held, v in product((True, False), (V22, V20)):
                    K = [m for m, x in enumerate(X) if (x[0][1] == "held") == held]
                    p, s = [a[0] - b[0] for a, b in ((r[NEW][m], r[v][m]) for m in K)], [r[NEW][m][1] - r[v][m][1] for m in K]
                    i, h = max(range(len(p)), key=p.__getitem__), [r[NEW][m][5] - r[v][m][5] for m in K]
                    j = K[i]
                    print(f"| {'held' if held else 'safe value'} | {T:g} | {d:g} | {f:g} | {rd}{' (call 3)' if T < 1 and ws is not ONE and rd != 'right' else ''} | {len(K)} | {v} | {max(p):+.1f} / {min(p):+.1f} | {sum(v_ > 0.5 for v_ in p)} | {sum(v_ < -0.5 for v_ in p)} | {max(h):+.1f} / {min(h):+.1f} | {max(s):+.0f} / {min(s):+.0f} | {name((0, 0, 0, 0, *X[j]))}: {r[v][j][0]:.1f}, 2.3.0 {r[NEW][j][0]:.1f} |")
                B.append((T, d, f, rd, X, r))
            print("\n(b) The same loops: level off the plain law, % / largest step of the output in one call, %\n\n| calls every, s | BadDly, s | FiltT, s | readings | step of the plain law | " + " | ".join(FORMS) + " | worst loop of 2.3.0, level | worst loop of 2.3.0, step |\n|" + "---|" * (7 + len(FORMS)))
            for T, d, f, rd, X, r in B:
                i, j = (max(range(len(X)), key=lambda m: r[NEW][m][q]) for q in (2, 3))
                print(f"| {T:g} | {d:g} | {f:g} | {rd} | {max(v[4] for v in r[NEW]):.1f} | " + " | ".join(f"{max(v[2] for v in r[o]):.1f} / {max(v[3] for v in r[o]):.1f}" for o in FORMS) + f" | {name((0, 0, 0, 0, *X[i]))} | {name((0, 0, 0, 0, *X[j]))} |")
            print()
        print("## 3. Noise, the process does not move: normal, sigma 0.5 %, independent in each call, before and behind the fault\n\nOutput held, no load, all readings right but for the noise; 8 loops with 10 seeds, the same for each version. Largest distance of the level from the plain law without noise, %\n\n| calls every, s | BadDly, s | FiltT, s | " + " | ".join(FORMS) + " |\n|" + "---|" * (3 + len(FORMS)))
        cs = [c for c in LOOPS if c[1] == "held" and not c[2]]
        for T, f in product((0.1, 1), (2.0, 10.0, 60.0)):
            r = [max(v[2] for v in pool.map(run, [(o, T, 0.5, f, c, True, {}, s) for c in cs for s in range(1, 11)], chunksize=4)) for o in FORMS]
            print(f"| {T:g} | 0.5 | {f:g} | " + " | ".join(f"{v:.2f}" for v in r) + " |")
        dstep(pool)
        longer(pool)


def dstep(pool):
    print("\n## 4. The D part on one wrong reading: calls of 1 s, Td 10, FiltT 0, load stands; largest step of the output, %\n\n| BadDly, s | wrong in good call | step of the plain law | " + " | ".join(FORMS) + " | loops in which 2.3.0 steps more than 0.5 % further than 2.2.0, and by how much at most |\n|" + "---|" * (4 + len(FORMS)))
    cs = [c for c in MOVED if c[4]]
    for d, k in product((0, 0.5, 2, 5), (0, 1, 2, 3, 5)):
        r = {o: pool.map(run, [(o, 1, d, 0.0, c, True, {k: z}, 0) for c in cs for z in (30.0, -30.0)], chunksize=8) for o in FORMS}
        w = [a[3] - b[3] for a, b in zip(r[NEW], r[V22])]
        print(f"| {d:g} | {k + 1} | {max(v[4] for v in r[NEW]):.1f} | " + " | ".join(f"{max(v[3] for v in r[o]):.1f}" for o in FORMS) + f" | {sum(x > 0.5 for x in w)} of {len(w)}, {max(w):+.1f} |")


def longer(pool):
    print("\n## 5. Readings 30 % wrong for longer, from the first good call on, too high and too low\n\nLevel off the plain law on right readings, % / largest step of the output, % / peak from the set value, %. Moved: as in 1., the load stands. Not moved: output held, no load\n\n| process | calls every, s | wrong for, s | BadDly, s | StartT, s | FiltT, s | " + " | ".join(FORMS) + " | loops in which 2.3.0 is further off the plain law than 2.2.0 by more than 0.5 % |\n|" + "---|" * (7 + len(FORMS)))
    still = [c for c in LOOPS if c[1] == "held" and not c[2]]
    for (T, secs, d, st), f, (what, cs) in product(((0.1, 0.5, 0.5, 0), (0.1, 1, 0.5, 0), (0.1, 1, 2, 0), (0.1, 1, 0.5, 5), (1, 2, 0.5, 0), (1, 2, 5, 0), (1, 2, 0.5, 5)), (0.0, 2.0, 10.0), (("not moved", still), ("moved", MOVED[::2]))):
        r = {o: pool.map(run, [(o, T, d, f, c, True, {k: z for k in range(round(secs / T))}, 0, float(st)) for c in cs for z in (30.0, -30.0)], chunksize=4) for o in FORMS}
        w = [a[2] - b[2] for a, b in zip(r[NEW], r[V22])]
        print(f"| {what} | {T:g} | {secs:g} | {d:g} | {st:g} | {f:g} | " + " | ".join(f"{max(v[2] for v in r[o]):.1f} / {max(v[3] for v in r[o]):.0f} / {max(v[0] for v in r[o]):.1f}" for o in FORMS) + f" | {sum(x > 0.5 for x in w)} of {len(w)}, {max(w):+.1f} |")


if __name__ == "__main__":
    main()
