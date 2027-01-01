"""price.py : what the start of LibPid behind a sensor fault costs and brings on 2.3.0, against 2.2.0, with the offline port (port.py). No PLC. Its output is results-price.txt, the record of the numbers at the top of the README and under "What is new in 2.3.0".
LibAnalog (BadDly 0.5) and LibPid around a process that integrates (0.02 % a second for each %) or one of 60 s, level, set value and output 50 before the fault. No measured value during the fault, process and load go on. Counted for 300 s from the first good call on.
Three laws: 2.2.0; 2.3.0; "integral only": the filter of 2.3.0 and a controller that goes on from the output that stands there as a plain PID does, which was not built.
price.py [section ...] : all (about four minutes on eight cores), or only these (1 to 7)"""
import hashlib
import math
import sys
import time
from itertools import product
from multiprocessing import Pool
from pathlib import Path

from port import NEW, V22, Analog, Pid, Plain

HERE = Path(__file__).resolve().parent
LAW = {"2.2.0": (V22, 1, 5.0), "2.3.0": (NEW, 5, 5.0), "integral only": (NEW, 1, 5.0), "2.3.0 with 1 s at least": (NEW, 5, 1.0)}
OUTS, SIGNS = (0.0, 30.0, 100.0), (15.0, -15.0)
TUNE = ((2., 60.), (4., 120.), (4., 60.), (2., 120.), (1., 300.))
RIGHT, ONE, TWO = [()], [(k, 1, z) for k in (0, 1, 2) for z in (30., -30.)], [(0, 2, 30.), (0, 2, -30.)]
BASE = dict(T=0.1, filt=2.0, tank=True, out="held", load=15.0, stays=True, late=False, kp=2., ti=60., td=0., sp=0, fault=30, again=0, wrong=(), pause=0, heals=False)


def step(v, u, q, t, tank):
    return min(100.0, max(0.0, v + 0.02 * (u + q - 50) * t if tank else u + q + (v - u - q) * math.exp(-t / 60)))


def run(a):
    """-> added up, peak, largest step of the output in 20 s, the same three of a plain PID that takes over in the first good call"""
    law, c = a
    form, n_law, least = LAW[law]
    T, tank = c["T"], c["tank"]
    k = dict(bad_act=int(c["out"] != "held"), kp=c["kp"], ti=c["ti"], safe=0.0 if c["out"] == "held" else c["out"])
    A, C, R = Analog(c["filt"], 0.0, form), Pid(c["td"], form=form, law=n_law, least=least, **k), None
    ms, nf, y, yr, sp, u = round(T * 1000), round(c["fault"] / T), 50.0, 50.0, 50.0, 50.0
    C.out, peak, add, jump, peak_r, add_r, jump_r = 50.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0
    at = -nf + round(10 / T) if c["pause"] else None         # with a pause: 10 s of fault, then no call for so long; the load comes with it
    since = at if c["pause"] else -(nf // 2) if c["late"] else -nf - round(10 / T)
    for n in range(-nf - round(30 / T), round(300 / T)):
        m = ms
        if n == at:
            sp = 60.0 if c["sp"] == 2 else sp
            for _ in range(c["pause"]):
                y = step(y, u, c["load"], 1.0, tank)
            m += c["pause"] * 1000
        elif c["sp"] == 2 and not c["pause"] and n == -(nf // 2):
            sp = 60.0
        elif c["sp"] == 1 and n == -1:
            sp = y
        q = c["load"] if n >= since and (c["stays"] or n < 0) else 0.0
        bad = -nf <= n < 0 or c["again"] and 0 <= n - round(c["again"] / T) < round(5 / T)
        if n == 0:
            R, yr = Plain(c["td"], **k), y
            R.out = C.out
        w = c["wrong"]
        x = y + (w[2] if w and w[0] <= n < w[0] + w[1] else 0.0)
        last, u = C.out, C.call(A.call(min(100.0, max(0.0, x)), not bad, m), A.bad, A.starting, True, 50.0, m, sp=sp)
        if n >= 0:
            lr, ur = R.out, R.call(yr, False, False, True, 50.0, ms, sp=sp)
            if n < round(20 / T):
                jump, jump_r = max(jump, abs(u - last)), max(jump_r, abs(ur - lr))
            peak, add, peak_r, add_r = max(peak, abs(y - sp)), add + abs(y - sp) * T, max(peak_r, abs(yr - sp)), add_r + abs(yr - sp) * T
            yr = step(yr, ur, q, T, tank)
        y = step(y, u, q, T, tank)
    return add, peak, jump, add_r, peak_r, jump_r


def name(c):
    o = f"{'integrates' if c['tank'] else '60 s'}, calls {c['T']:g} s, FiltT {c['filt']:g}, {'held' if c['out'] == 'held' else 'SafeOut %g' % c['out']}, load {c['load']:+g}{'' if c['stays'] or not c['load'] else ' gone'}"
    o += f", Kp {c['kp']:g}, Ti {c['ti']:g}, Td {c['td']:g}{', load from the middle of the fault' if c['late'] else ''}{', fault gone in the pause' if c['heals'] else ''}"
    return o + (f", {c['wrong'][2]:+g} in good call {c['wrong'][0] + 1}{' and 2' if c['wrong'][1] > 1 else ''}" if c["wrong"] else "")


def many(pool, cases, laws):
    return [dict(zip(laws, r)) for r in zip(*(pool.map(run, [(v, c) for c in cases], 16) for v in laws))]


HEAD = ("| {} | loops | slower than 2.2.0, loops | most, % s: worst loop | added up, mean: 2.3.0 / 2.2.0 | peak further than 2.2.0, most, % | step above the plain PID, most, %: 2.3.0 / 2.2.0 | the loop of that step of 2.3.0 | step more than 1 % larger than on 2.2.0, loops | integral only: slower, loops, most, % s |\n|"
        + "---|" * 10)


def slower(a, b):
    return a[0] - b[0] > 5 and a[0] - b[0] > 0.05 * b[0]


def line(what, cases, res):
    if not cases:
        return
    d = [r["2.3.0"][0] - r["2.2.0"][0] for r in res]
    i = max(range(len(d)), key=d.__getitem__)
    f = {v: [r[v][2] - r[v][5] for r in res] for v in ("2.3.0", "2.2.0")}
    j = max(range(len(d)), key=f["2.3.0"].__getitem__)
    mean = lambda v: sum(r[v][0] for r in res) / len(res)
    integ = "" if "integral only" not in res[0] else f"{sum(slower(r['integral only'], r['2.2.0']) for r in res)}, {max(r['integral only'][0] - r['2.2.0'][0] for r in res):+.0f}"
    print(f"| {what} | {len(res)} | {sum(slower(r['2.3.0'], r['2.2.0']) for r in res)} | {d[i]:+.0f}: {name(cases[i])}: {res[i]['2.3.0'][0]:.0f} against {res[i]['2.2.0'][0]:.0f} | {mean('2.3.0'):.0f} / {mean('2.2.0'):.0f} | {max(r['2.3.0'][1] - r['2.2.0'][1] for r in res):+.1f} | "
          f"{max(f['2.3.0']):.1f} / {max(f['2.2.0']):.1f} | {name(cases[j])} | {sum(r['2.3.0'][2] - r['2.2.0'][2] > 1 for r in res)} | {integ} |", flush=True)


STATES = [("held, load stays", 1, 1), ("held, load gone", 1, 0), ("SafeOut, load stays or none", 0, 1), ("SafeOut, load gone", 0, 0)]


def grid(held, stays, **k):
    """process, output, load (from 10 s before the fault and from its middle), tuning, Td, calls of 0.1 and 1 s, FiltT 0, 2 and 10"""
    filt = k.pop("filts", (0., 2., 10.))
    for T, f, tank, out, (load, late), (kp, ti), td in product((.1, 1), filt, (True, False), ("held",) if held else OUTS, [(q, m) for m in (False, True) for q in SIGNS] + ([(0., False)] if stays and not held else []), TUNE, (0., 10.)):
        yield dict(BASE, T=T, filt=f, tank=tank, out=out, load=load, late=late, stays=bool(stays), kp=kp, ti=ti, td=td, **k)


def short(T, filts, tis, held=(1, 0), kps=(1., 2., 4.), tds=(0., 10.), wrong=RIGHT):
    return [dict(BASE, T=T, filt=f, tank=tank, out=o, load=q, stays=s, kp=kp, ti=ti, td=td, wrong=w) for f, h in product(filts, held) for tank, o, (q, s), kp, ti, td, w in
            product((True, False), ("held",) if h else OUTS, [(q, s) for s in (True, False) for q in SIGNS], kps, tis, tds, wrong)]


def show(fault, f, T, q):
    """one row of the table of steps"""
    x, y = max(q, key=lambda e: e[1]["2.3.0"][2] - e[1]["2.2.0"][2])
    print(f"| {fault} | {f:g} | {T:g} | {len(q)} | {sum(e['2.3.0'][2] - e['2.2.0'][2] > 1 for _, e in q)} | {y['2.3.0'][2] - y['2.2.0'][2]:+.1f}: {name(x)}{', set value ' + ('moved to the process' if x['sp'] == 1 else '60') if x['sp'] else ''} | {max(e['2.3.0'][2] for _, e in q):.1f} / {max(e['2.2.0'][2] for _, e in q):.1f} |")


def s1(pool):
    print("\n## 1. Ti 60 to 300, right readings\n\nKp, Ti: 2, 60; 4, 120; 4, 60; 2, 120; 1, 300. Td 0 and 10, FiltT 0, 2 and 10, calls of 0.1 and 1 s, SafeOut 0, 30 and 100, load of 15 % up and down from 10 s before the fault or from its middle.\n\n" + HEAD.format("fault, s; set value; in the fault and behind it"))
    keep, everything = None, []
    for (fault, sp), (what, h, s) in product(((30, 0), (30, 1), (30, 2), (300, 0), (2, 0)), STATES):
        c = list(grid(h, s, fault=fault, sp=sp))
        r = many(pool, c, ("2.2.0", "2.3.0") + (("integral only",) if fault == 30 and sp == 0 else ()))
        line(f"{fault}; {('unchanged', 'moved to the process', 'changed to 60')[sp]}; {what}", c, r)
        everything += [(fault, x, y) for x, y in zip(c, r)]
        if sp != 1 and fault == 30 and not h and s:
            keep = (keep or []) + [(sp, c, r)]
    print("\nThe lines with SafeOut and a load that stays, fault of 30 s, by SafeOut and load (the balance is at 50 less the load):\n\n" + HEAD.format("set value; SafeOut; load; since"))
    for (sp, c, r), o, (q, late) in product(keep, OUTS, [(15., False), (15., True), (-15., False), (-15., True), (0., False)]):
        i = [n for n, x in enumerate(c) if x["out"] == o and x["load"] == q and x["late"] == late]
        line(f"{'60' if sp else 'unchanged'}; {o:g}; {q:+g}; {'-' if not q else 'the middle' if late else 'before'}", [c[n] for n in i], [r[n] for n in i])

    print("\nThe step beside that of 2.2.0 in the same loop, all the loops of the first table, by filter and calls:\n\n| fault, s | FiltT, s | calls, s | loops | step more than 1 % larger than on 2.2.0, loops | most, %: loop | largest step, %: 2.3.0 / 2.2.0 |\n|" + "---|" * 7)
    for fault, f, T in product((2, 30, 300), (0., 2., 10.), (.1, 1)):
        q = [(x, y) for n, x, y in everything if n == fault and x["filt"] == f and x["T"] == T]
        show(fault, f, T, q)
    for f, T in product((0., 2., 10.), (.1, 1)):
        show("all three", f, T, [(x, y) for _, x, y in everything if x["filt"] == f and x["T"] == T])


def s2(pool):
    print("\n## 2. A second fault of 5 s right behind the first of 30 s, FiltT 2, else as in 1., set value unchanged\n\n" + HEAD.format("so long behind it, s; in the fault and behind it"))
    for again, (what, h, s) in product((1, 3, 10), STATES):
        c = list(grid(h, s, again=again, filts=(2.,)))
        line(f"{again}; {what}", c, many(pool, c, ("2.2.0", "2.3.0")))


def s3(pool):
    print("\n## 3. Ti 5 to 60: why the missed part takes 5 s at least\n\nKp 1, 2 and 4, Td 0 and 10, held and SafeOut, load stays and gone, fault of 30 s, right readings; 768 loops for each line of the first table, 192 of the second.\n\n"
          "| FiltT, s | calls, s | at least, s | step more than 1 % larger than on 2.2.0, loops | most, %: loop | slower than 2.2.0, loops | most, % s: worst loop | added up, mean: 2.3.0 / 2.2.0 | peak further, most, % |\n|" + "---|" * 9)
    rest = []
    for f, T in product((2., 0.), (.1, 1)):
        c = short(T, (f,), (5., 10., 20., 60.))
        r = many(pool, c, ("2.2.0", "2.3.0", "2.3.0 with 1 s at least"))
        rest.append((f, T, c, r))
        for v in ("2.3.0 with 1 s at least", "2.3.0"):
            d, j = [x[v][0] - x["2.2.0"][0] for x in r], [x[v][2] - x["2.2.0"][2] for x in r]
            i, k = max(range(len(d)), key=d.__getitem__), max(range(len(j)), key=j.__getitem__)
            mean = lambda w: sum(x[w][0] for x in r) / len(r)
            print(f"| {f:g} | {T:g} | {'5 (2.3.0)' if v == '2.3.0' else '1'} | {sum(x > 1 for x in j)} of {len(c)} | {j[k]:+.1f}: {name(c[k])} | {sum(slower(x[v], x['2.2.0']) for x in r)} | {d[i]:+.0f}: {name(c[i])} | {mean(v):.0f} / {mean('2.2.0'):.0f} | {max(x[v][1] - x['2.2.0'][1] for x in r):+.1f} |", flush=True)
    print("\n2.3.0 by Ti:\n\n" + HEAD.format("FiltT, s; calls, s; Ti, s"))
    for (f, T, c, r), ti in product(rest, (5., 10., 20., 60.)):
        i = [n for n, x in enumerate(c) if x["ti"] == ti]
        line(f"{f:g}; {T:g}; {ti:g}", [c[n] for n in i], [r[n] for n in i])


def s4(pool):
    print("\n## 4. Slow tasks: calls of 2 and 5 s, FiltT 0 and 2, else as in 3.\n\n| calls, s | Ti, s | loops | largest step, %: 2.3.0 / 2.2.0 | step more than 1 % larger than on 2.2.0, loops | most, %: loop | slower than 2.2.0, loops | added up, mean: 2.3.0 / 2.2.0 |\n|" + "---|" * 8)
    for T, ti in product((2, 5), (5., 10., 20., 60.)):
        c = short(T, (0., 2.), (ti,))
        r = many(pool, c, ("2.2.0", "2.3.0"))
        j = [x["2.3.0"][2] - x["2.2.0"][2] for x in r]
        k = max(range(len(j)), key=j.__getitem__)
        print(f"| {T} | {ti:g} | {len(c)} | {max(x['2.3.0'][2] for x in r):.1f} / {max(x['2.2.0'][2] for x in r):.1f} | {sum(x > 1 for x in j)} | {j[k]:+.1f}: {name(c[k])} | {sum(slower(x['2.3.0'], x['2.2.0']) for x in r)} | {sum(x['2.3.0'][0] for x in r) / len(r):.0f} / {sum(x['2.2.0'][0] for x in r) / len(r):.0f} |", flush=True)


def s5(pool):
    print("\n## 5. Readings 30 % wrong right behind the fault\n\nKp 1, 2 and 4, Ti 5, 10, 20, 60, 120 and 300, held and SafeOut, load stays and gone, fault of 30 s. The plain PID gets right readings.\n\n" + HEAD.format("wrong; FiltT, s; calls, s; Td, s"))
    two = []
    for (what, w), f, T, td in product((("one, in good call 1, 2 or 3", ONE), ("the first two", TWO)), (0., 2.), (.1, 1), (0., 10.)):
        c = short(T, (f,), (5., 10., 20., 60., 120., 300.), tds=(td,), wrong=w)
        r = many(pool, c, ("2.2.0", "2.3.0"))
        line(f"{what}; {f:g}; {T:g}; {td:g}", c, r)
        if w is TWO and T == 1:
            two.append((f, td, c, r, many(pool, [dict(x, wrong=()) for x in c], ("2.2.0", "2.3.0"))))
    print("\nWhere the loss comes from: the loops of the lines with the first two wrong and calls of 1 s in which 2.3.0 is slower, beside the same loops with right readings.\n\n| FiltT, s; Td, s | 2.3.0 slower, loops | of these with SafeOut | of these 2.2.0 faster than itself with right readings | of these 2.3.0 slower than itself with right readings | worst loop, added up: 2.2.0 / 2.3.0 | the same with right readings |\n|" + "---|" * 7)
    for f, td, c, r, q in two:
        ix = [i for i, x in enumerate(r) if slower(x["2.3.0"], x["2.2.0"])]
        i = max(ix, key=lambda n: r[n]["2.3.0"][0] - r[n]["2.2.0"][0])
        print(f"| {f:g}; {td:g} | {len(ix)} of {len(c)} | {sum(c[n]['out'] != 'held' for n in ix)} | {sum(r[n]['2.2.0'][0] < q[n]['2.2.0'][0] for n in ix)} | {sum(slower(r[n]['2.3.0'], q[n]['2.3.0']) for n in ix)} | {name(c[i])}: {r[i]['2.2.0'][0]:.0f} / {r[i]['2.3.0'][0]:.0f} | {q[i]['2.2.0'][0]:.0f} / {q[i]['2.3.0'][0]:.0f} |")


def s6(pool):
    better = 0
    print("\n## 6. A pause in the calls during the fault\n\n10 s of fault, then no call for 5, 60 or 600 s, then 10 s of fault, or the fault goes in the pause. The load comes with the pause. Kp, Ti: 4, 60; 2, 120; 1, 300. Calls of 1 s with FiltT 0 and 2, Td 0 and 10; calls of 0.1 s with FiltT 2, Td 0.\n\n" + HEAD.format("set value; in the fault; load; pause, s"))
    for sp, held, stays, pause in product((0, 2), (1, 0), (True, False), (5, 60, 600)):
        c = [dict(BASE, T=T, filt=f, td=td, tank=tank, out=o, load=q, stays=stays, kp=kp, ti=ti, sp=sp, pause=pause, heals=z, fault=10 if z else 20) for (T, f, td), z, tank, o, q, (kp, ti) in
             product([(1, f, td) for f in (0., 2.) for td in (0., 10.)] + [(.1, 2., 0.)], (False, True), (True, False), ("held",) if held else OUTS, SIGNS, ((4., 60.), (2., 120.), (1., 300.)))]
        r = many(pool, c, ("2.2.0", "2.3.0"))
        better += sum(x["2.3.0"][0] for x in r) < sum(x["2.2.0"][0] for x in r)
        line(f"{'60 in the pause' if sp else 'unchanged'}; {'held' if held else 'SafeOut'}; {'stays' if stays else 'gone'}; {pause}", c, r)
    print(f"\nGroups of these 24 in which the mean of 2.3.0 is below that of 2.2.0: {better}")


def s7(_):
    print("\n## 7. LibAnalog alone: a fault of 30 calls, then every third call bad for 600 calls. BadDly 0.5, FiltT 2, StartT 0\n\n| calls, s | version | Bad TRUE in so many of the 600 |\n|---|---|---|")
    for T, (v, form) in product((.1, 1), (("2.2.0", V22), ("2.3.0", NEW))):
        A, n_bad = Analog(2.0, 0.0, form), 0
        for n in range(650):
            A.call(50.0, n < 20 or n >= 50 and (n - 50) % 3 != 2, round(T * 1000))
            n_bad += A.bad and n >= 50
        print(f"| {T:g} | {v} | {n_bad} |")


if __name__ == "__main__":
    want = sys.argv[1:] or list("1234567")
    sha = lambda *p: hashlib.sha256(b"".join(x.read_bytes() for x in p)).hexdigest()[:16]
    print(f"price.py: offline port, no PLC. {time.strftime('%Y-%m-%d')}. The port is the copy of the library whose sources lib/*.st have the sha256 {sha(*sorted((HERE.parent / 'lib').glob('*.st')))} (first 16), the checksum the PLC records name too. pair/port.py {sha(HERE / 'port.py')}, pair/price.py {sha(Path(__file__))}\n")
    print("\"Added up\": distance from the set value, % times s, over 300 s from the first good call on. \"Slower\": added up more than 5 % AND more than 5 % s above 2.2.0 in the same loop. \"Most\" is the largest difference in one loop, minus = 2.3.0 is faster even there. "
          "\"Step\": the largest change of the output from one call to the next in 20 s. The plain PID takes over in the first good call from the same level and output, on right readings.")
    with Pool() as p:
        for s, f in zip("1234567", (s1, s2, s3, s4, s5, s6, s7)):
            if s in want:
                f(p)
