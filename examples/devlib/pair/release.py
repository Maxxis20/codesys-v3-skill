"""release.py : in which good call Bad of LibAnalog goes, 2.2.0 beside 2.1.0, in the offline port (port.py). No PLC. About half a minute; its output is in results-release-port.txt.
1. Every pattern of 12 calls, in range or not, from the start of the PLC on: where the two differ. 2. The good call after a restart into a fault, and for a fault right behind the first good call.
3. The loop behind it: LibAnalog and LibPid (Kp 4, Ti 120, Td 10) around a tank and a process of 60 s, fault of 30 s, a load of 15 % from its middle on, measured from the plain law with right readings that begins in the first good call.
The rows of results-release.txt and results-release-pid.txt ran in the PLC; of the settings here BadDly 0 behind a restart into a fault and BadDly 0.5 s in calls of 0.3 s (the call, not the loop) are among them."""
import math
from itertools import product
from multiprocessing import Pool

from port import V22, V21, Analog, Pid, Plain

WRONG = [{}] + [{k: z} for k in (0, 1, 2) for z in (30.0, -30.0)]          # no reading wrong, or good call 1, 2 or 3


def bad(seq, dly, T, form):
    a, out = Analog(0.0, 0.0, form, bad_dly=dly), []
    for c in seq:
        a.call(50.0, c == "g", round(T * 1000))
        out.append(a.bad)
    return out


def goes(seq, dly, T, form):
    """the good call of the last part in which Bad goes"""
    return bad(seq + "g" * 99, dly, T, form)[len(seq):].index(False) + 1


def pattern(x):
    """-> (in the first call that differs: 2.2.0 good earlier or later, how many readings were good up to and with that call, how many of them in a row), and whether a call behind three good readings in a row, Bad FALSE on both, differs"""
    dly, seqs = x
    first, again = {}, 0
    for s in map("".join, seqs):
        a, b = bad(s, dly, 1.0, V21), bad(s, dly, 1.0, V22)
        d = [i for i in range(len(s)) if a[i] != b[i]]
        if d:
            i = d[0]
            k = ("earlier" if a[i] else "later", s[:i + 1].count("g"), i + 1 - (s[:i + 1].rfind("b") + 1))
            first[k] = first.get(k, 0) + 1
        both = [i for i in range(len(s)) if s[:i + 1].count("g") >= 3 and not a[i] and not b[i]]
        again += bool(both and any(i > both[0] for i in d))
    return dly, len(seqs), first, again


def loop(x):
    """-> largest distance of the level from that of the plain law, the same of the output, peak of the level from the set value"""
    form, first_good, dly, T, tank, held, filt, wrong = x
    A, k = Analog(filt, 0.0, form, bad_dly=dly), dict(bad_act=int(not held), kp=4.0, ti=120.0, safe=30.0)
    C, R, nf, ms, y, yr, lev, out, peak = Pid(10.0, form=form, **k), Plain(10.0, **k), round(30 / T), round(T * 1000), 50.0, 50.0, 0.0, 0.0, 0.0
    for n in range(-nf - first_good, round(100 / T) + 1):
        ok = n >= 0 or n < -nf
        u = C.call(A.call(y + (wrong.get(n, 0.0) if n >= 0 else 0.0), ok, ms), A.bad, A.starting, True, 50.0, ms)
        ur = R.call(yr, not ok, False, True, 50.0, ms)
        if n >= 0:
            lev, out, peak = max(lev, abs(y - yr)), max(out, abs(u - ur)), max(peak, abs(y - 50))
        q = 15.0 if n >= -(nf // 2) else 0.0
        if tank:
            y, yr = y + (u + q - 50) / 60 * T, yr + (ur + q - 50) / 60 * T
        else:
            a = math.exp(-T / 60)
            y, yr = u + q + (y - u - q) * a, ur + q + (yr - ur - q) * a
    return lev, out, peak


def main():
    print("release.py: offline port, 2.2.0 beside 2.1.0")
    S = list(product("gb", repeat=12))
    print(f"\n## 1. All {len(S)} patterns of 12 calls of 1 s, StartT 0\n\n| BadDly, in calls | patterns that differ | in the first call that differs `Bad` of 2.2.0 goes | good readings since the start, with this one | good calls in a row | patterns that differ again after both were good behind three good readings |\n|---|---|---|---|---|---|")
    D = (0.0, 0.5, 1.0, 1.1, 1.5, 2.0, 2.1, 3.0, 5.0)
    with Pool() as pool:
        for d, _, f, again in pool.map(pattern, [(d, S) for d in D]):
            side = sorted({k[0] for k in f})
            print(f"| {d:g} | {sum(f.values())} | {' and '.join(side) or '-'} | {', '.join(map(str, sorted({k[1] for k in f}))) or '-'} | {', '.join(map(str, sorted({k[2] for k in f}))) or '-'} | {again} |")
        print("\n## 2. The good call in which Bad goes, 2.1.0 -> 2.2.0\n\n| BadDly, s | calls every, s | BadDly in calls | restart into a fault | start, one good call, fault | start, two good calls, fault |\n|---|---|---|---|---|---|")
        for d, T in [(0, t) for t in (0.1, 1, 2)] + [(0.3, t) for t in (0.1, 0.15, 0.2, 0.25, 0.3, 0.5)] + [(0.5, t) for t in (0.1, 0.2, 0.25, 0.3, 0.4, 0.5, 1)] + [(1, t) for t in (0.1, 0.4, 0.5, 0.6, 0.8, 1, 2)] + [(2, t) for t in (0.5, 0.8, 1, 1.5, 2)]:
            c = [(goes(s, d, T, V21), goes(s, d, T, V22)) for s in ("b" * 10, "g" + "b" * 10, "gg" + "b" * 10)]
            print(f"| {d:g} | {T:g} | {d / T:.3g} | " + " | ".join(f"{a} -> {b}" + (" later" if b > a else " earlier" if b < a else "") for a, b in c) + " |")
        print("\n## 3. The loop\n\nIn brackets the largest over a tank and a process of 60 s, output held and SafeOut 30, FiltT 0 and 2. \"Further\" and \"nearer\": the largest change in one case, level off that of the plain law, %.\n")
        print("| case | BadDly, s | calls every, s | readings | level off the plain law, %: 2.1.0 -> 2.2.0 | output off, %: 2.1.0 -> 2.2.0 | level further by up to | nearer by up to | peak from the set value greater by up to |\n|---|---|---|---|---|---|---|---|---|")
        for name, fg, set_ in ("start, one good call, fault", 1, ((0, 0.1), (0, 1))), ("restart into a fault", 0, ((0, 0.1), (0, 1), (0.3, 0.2), (0.5, 0.3), (1, 0.5), (1, 0.8), (2, 1), (2, 1.5))):
            for (d, T), (rd, ws) in product(set_, (("right", WRONG[:1]), ("one 30 % wrong, in good call 1 or 3", WRONG[1:3] + WRONG[5:]), ("one 30 % wrong, in good call 2", WRONG[3:5]))):
                X = [(fg, d, T, *c, w) for c in product((True, False), (True, False), (0.0, 2.0)) for w in ws]
                a, b = (pool.map(loop, [(f, *x) for x in X]) for f in (V21, V22))
                m = lambda r, j: max(v[j] for v in r)
                g = lambda j, s: max(0.0, max(s * (q[j] - p[j]) for p, q in zip(a, b)))
                print(f"| {name} | {d:g} | {T:g} | {rd} | {m(a, 0):.2f} -> {m(b, 0):.2f} | {m(a, 1):.2f} -> {m(b, 1):.2f} | {g(0, 1):.2f} | {g(0, -1):.2f} | {g(2, 1):.2f} |")

        print("\nSingle cases: start, one good call, fault, BadDly 0, all readings right. Level off that of the plain law, %\n\n| calls every, s | process | output in the fault | FiltT, s | 2.1.0 | 2.2.0 | more |\n|---|---|---|---|---|---|---|")
        for T, tank, held, filt in product((0.1, 1), (True, False), (True, False), (0.0, 2.0)):
            a, b = (loop((f, 1, 0, T, tank, held, filt, {}))[0] for f in (V21, V22))
            print(f"| {T:g} | {'tank' if tank else '60 s'} | {'held at 0' if held else 'SafeOut 30'} | {filt:g} | {a:.2f} | {b:.2f} | {b - a:+.2f} |")


if __name__ == "__main__":
    main()
