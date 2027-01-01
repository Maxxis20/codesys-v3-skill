"""level.py : 2.2.0 beside 2.0.0 and 1.0.13 by the distance of the level from its SET VALUE, in the offline port (port.py, checked call by call in the PLC by pair_tests.py). No PLC. About two minutes; its output is in results-level.txt
A sensor fault of 30 or 60 s, then from the first good reading on for 2000 s: peak = largest distance, on either side; other side = largest distance on the side where the level did not stand when the fault ended; added up = distance x time."""
import itertools
import math
from multiprocessing import Pool

import loops
from port import NEW, V22, OLD, V20, Analog, Pid, Plain

WINDOW = 2000


class Tank:
    """the tank of the demo: 0 to 2 m, valve 10 % a second"""
    def __init__(self, T):
        self.h, self.pos, self.T = 1.0, 70.7107, T

    def step(self, u, load=0.0):
        self.pos += max(-10 * self.T, min(10 * self.T, u - self.pos))
        self.h = min(2, max(0, self.h + (4 * (1 + load / 100) - 8 * self.pos / 100 * math.sqrt(self.h / 2)) / 500 * self.T))
        return self.h * 50


def after_fault(form, plant, T, filt, out, fault, load, wrong, kp, ti, td):
    """level and output from the first good reading on. form None: the plain law on the direct reading, with the Bad of 2.1.0 and 2.2.0. out: "held", or what SafeOut is. The load comes in the middle of the fault"""
    act, safe = (0, 0.0) if out == "held" else (1, float(out))
    sign, u0 = (1, 70.7107) if plant == "tank" else (-1, 50.0)
    k = dict(sign=sign, bad_act=act, kp=kp, ti=ti, safe=safe)
    c = Plain(td, **k) if form is None else Pid(td, form=form, **k)
    a, tank = Analog(filt, 0.0, form or V22), Tank(T)
    ms, q, y, c.out = round(T * 1000), math.exp(-T / 60), 50.0, u0
    n0, nf = round(10 / T), round(fault / T)
    level, output = [], []
    for n in range(-n0 - nf, round(WINDOW / T)):
        good = not -nf <= n < 0
        x = y + wrong.get(n, 0.0)
        pv = a.call(x, good, ms)
        if form is None:
            pv = 50.0 if a.bad else x
        u = c.call(pv, a.bad, False, True, u0, ms)
        w = load if n >= -nf + round(fault / 2 / T) else 0.0
        if n >= 0:
            level.append(y)
            output.append(u)
        if plant == "tank":
            y = tank.step(u, w)
        elif plant == "self-regulating":
            y += (u + w - y) * (1 - q)
        else:
            y = min(150.0, max(-50.0, y + 0.02 * (u + w - 50) * T))
    return level, output


def numbers(level, T):
    side = 1 if level[0] >= 50 else -1
    e = [v - 50 for v in level]
    return max(map(abs, e)), max(0.0, max(-side * v for v in e)), sum(map(abs, e)) * T


def job(k):
    return k, [numbers(after_fault(form, **k)[0], k["T"]) for form in (OLD, V20, V22)]


def rows(loads, faults, wrongs, Ts=(0.1, 0.5, 1.0)):
    for T, plant in itertools.product(Ts, ("tank", "self-regulating", "integrating")):
        tunes = ((2.0, 120.0, 0.0), (2.0, 120.0, 10.0)) if plant == "tank" else ((2.0, 60.0, 0.0), (4.0, 120.0, 10.0))
        for (kp, ti, td), load, out, fault, filt, w in itertools.product(tunes, loads(T), ("held", 0, 30), faults, (0.0, 2.0, 5.0, 10.0), wrongs):
            yield dict(plant=plant, T=T, filt=filt, out=out, fault=fault, load=load, wrong=w, kp=kp, ti=ti, td=td)


def table(title, X, old):
    X = [(k, (q[(OLD, V20).index(old)], q[2])) for k, q in X]
    print(f"\n## {title}: {len(X)} rows, {V22} against {old}\n")
    print("| | worse | better | largest step back | in the row |\n|---|---|---|---|---|")
    for i, (name, eps) in enumerate((("peak, %", 0.05), ("other side, %", 0.05), ("added up, % s", 1.0))):
        k, (a, b) = max(X, key=lambda x: x[1][1][i] - x[1][0][i])
        d = b[i] - a[i]
        where = f"{a[i]:.2f} to {b[i]:.2f}: " + ", ".join(f"{n} {v}" for n, v in k.items()) if d > eps else "-"
        print(f"| {name} (by more than {eps:g}) | {sum(q[1][i] > q[0][i] + eps for _, q in X)} | {sum(q[1][i] < q[0][i] - eps for _, q in X)} | {f'{d:+.2f}' if d > eps else 'none'} | {where} |")
    print(f"\nPeak nearer by more than 0.5 %: {sum(q[1][0] < q[0][0] - 0.5 for _, q in X)} rows.")
    W = [(k, q) for k, q in X if q[1][1] > q[0][1] + 0.05]
    print(f"Of the {len(W)} rows with a worse other side: added up smaller in {sum(q[1][2] < q[0][2] for _, q in W)}, peak nearer in {sum(q[1][0] < q[0][0] - 0.005 for _, q in W)}; by process " + ", ".join(f"{p} {sum(k['plant'] == p for k, _ in W)}" for p in ("tank", "self-regulating", "integrating")))


def main():
    print(f"level.py: by the set value, offline port, window {WINDOW} s from the first good reading on")
    print("\n## Demo tank, Kp 2, Ti 120, fault of 60 s, SafeOut 0, FiltT 2, StartT 0\n\n| calls | first reading | version | peak, % | added up, % s | output beside the plain law that sees nothing wrong, % / s above 1 % |\n|---|---|---|---|---|---|")
    base = dict(plant="tank", filt=2.0, out=0, fault=60, load=0.0, kp=2.0, ti=120.0, td=0.0)
    for T, z in itertools.product((1.0, 0.1), (30.0, 0.0)):
        ref = after_fault(None, T=T, wrong={}, **base)[1]
        for form in (OLD, V20, V22, None):
            y, u = after_fault(form, T=T, wrong={0: z} if z else {}, **base)
            p, d = numbers(y, T), [a - b for a, b in zip(u, ref)]
            print(f"| {T:g} s | {'+30 % wrong' if z else 'right'} | {form or 'plain law'} | {p[0]:.2f} | {p[2]:.0f} | {max(d, key=abs) + 0.0:+.1f} / {sum(abs(v) > 1 for v in d) * T:.0f} |")
    with Pool(8) as pool:
        X = pool.map(job, list(rows(lambda T: (0.0, 15.0) if T > 0.1 else (15.0,), (30, 60), ({},))), 8)
        for old in (V20, OLD):
            table("Nothing wrong", X, old)
        one = [{n: z} for n in (0, 1, 2) for z in (30.0, -30.0)]
        X = pool.map(job, list(rows(lambda T: (0.0, 15.0), (60,), one)), 8)
        for old in (V20, OLD):
            table("One reading 30 % wrong, in call 0, 1 or 2 behind a fault of 60 s", X, old)
        two = lambda calls: [{n: z, n + 1: z} for n in calls for z in (30.0, -30.0)]
        X = pool.map(job, list(rows(lambda T: (0.0, 15.0), (60,), two((3, 4, 5)), (0.1,))) + list(rows(lambda T: (0.0, 15.0), (60,), two((0, 1, 2)), (0.5, 1.0))), 8)
        for old in (V20, OLD):
            table("TWO readings one after the other 30 % wrong, about the call in which Bad goes (from call 3, 4 or 5 on in calls of 0.1 s, else 0, 1 or 2) behind a fault of 60 s", X, old)
        for T in (0.1, 0.5, 1.0):
            D = [q[2][0] - q[1][0] for k, q in X if k["T"] == T]
            print(f"\nPeak, calls of {T:g} s, 2.2.0 less 2.0.0: {min(D):+.2f} to {max(D):+.2f} %, mean {sum(D) / len(D):+.3f}, worse by more than 0.5 % in {sum(d > 0.5 for d in D)} and better in {sum(d < -0.5 for d in D)} of {len(D)}")
    print("\n## Demo tank, Kp 2, Ti 120, calls of 1 s, fault of 60 s, StartT 0, the first TWO readings wrong: peak of the level, %\n\n| SafeOut | FiltT, s | readings | 1.0.13 | 2.0.0 | 2.2.0 | 2.3.0 |\n|---|---|---|---|---|---|---|")
    for out, filt, z in itertools.product(("held", 0), (0.0, 2.0, 5.0), (0.0, 30.0, -30.0)):
        q = [numbers(after_fault(form, "tank", 1.0, filt, out, 60, 0.0, {0: z, 1: z} if z else {}, 2.0, 120.0, 0.0)[0], 1.0)[0] for form in (OLD, V20, V22, NEW)]
        print(f"| {out} | {filt:g} | {f'{z:+g} %' if z else 'right'} | " + " | ".join(f"{v:.1f}" for v in q) + " |")
    print("\n## LibPid alone, one value 30 % wrong in the first call behind a fault of 30 s: peak of the level, %\n\n| Kp | Ti | Td | 1.0.13 | 2.2.0 | in the row |\n|---|---|---|---|---|---|")
    for kp, ti, td in (2.0, 60.0, 0.0), (2.0, 60.0, 10.0), (4.0, 120.0, 0.0), (4.0, 120.0, 10.0):
        X = [(max(abs(v - 50) for v in loops.begins(form, s, i, T, td, None, 0.0, 0.0, "mid", {0: z}, kp=kp, ti=ti)[0]), form, f"{s}, {'integrating' if i else 'self-regulating'}, {T:g} s")
             for form in (OLD, V22) for s in ("fault held", "fault safe") for i in (False, True) for T in (0.1, 0.5, 1.0) for z in (30.0, -30.0)]
        held = [x for x in X if x[2].startswith("fault held")]
        a, b = (max((x for x in held if x[1] == f), key=lambda x: x[0]) for f in (OLD, V22))
        print(f"| {kp:g} | {ti:g} | {td:g} | {a[0]:.2f} | {b[0]:.2f} | {b[2]} |")


if __name__ == "__main__":
    main()
