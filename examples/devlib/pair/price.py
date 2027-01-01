"""price.py : what the start of LibPid behind a sensor fault costs and brings on 2.3.0, against 2.2.0, with the offline port (port.py). No PLC. Its output is results-price.txt, the record of the numbers at the top of the README and under "What is new in 2.3.0".
LibAnalog (BadDly 0.5) and LibPid around a process that integrates (0.02 % a second for each %) or one of 60 s, level, set value and output 50 before the fault. No measured value during the fault, process and load go on. Counted for 300 s from the first good call on.
Three laws: 2.2.0; 2.3.0; "integral only": the filter of 2.3.0 and a controller that goes on from the output that stands there as a plain PID does, which was not built. In section 5 also "plain behind": a plain PID behind the same LibAnalog of 2.3.0, wrong readings and all.
price.py [section ...] : all (many minutes with CPython, a few with PyPy, the same numbers), or only these (1 to 7)"""
import hashlib
import math
import sys
import time
from itertools import product
from multiprocessing import Pool
from pathlib import Path

from port import NEW, V22, Analog, Pid, Plain

HERE = Path(__file__).resolve().parent
LAW = {"2.2.0": (V22, 1, 5.0), "2.3.0": (NEW, 5, 5.0), "integral only": (NEW, 1, 5.0), "2.3.0 with 1 s at least": (NEW, 5, 1.0), "plain behind": (NEW, 0, 5.0)}
OUTS, SIGNS = (0.0, 30.0, 100.0), (15.0, -15.0)
TUNE = ((2., 60.), (4., 120.), (4., 60.), (2., 120.), (1., 300.))
RIGHT, ONE, TWO = [()], [(k, 1, z) for k in (0, 1, 2) for z in (30., -30.)], [(0, 2, 30.), (0, 2, -30.)]
PAIRS = (("the first two", 0), ("the second and third", 1), ("the third and fourth", 2))          # which two good calls read wrong
BASE = dict(T=0.1, filt=2.0, tank=True, out="held", load=15.0, stays=True, late=False, kp=2., ti=60., td=0., sp=0, fault=30, again=0, wrong=(), pause=0, heals=False, dly=0.5, start=0.0)


def step(v, u, q, t, tank):
    return min(100.0, max(0.0, v + 0.02 * (u + q - 50) * t if tank else u + q + (v - u - q) * math.exp(-t / 60)))


def run(a):
    """-> added up, peak, largest step of the output in 20 s, the same three of a plain PID that takes over in the first good call"""
    law, c = a
    form, n_law, least = LAW[law]
    T, tank = c["T"], c["tank"]
    k = dict(bad_act=int(c["out"] != "held"), kp=c["kp"], ti=c["ti"], safe=0.0 if c["out"] == "held" else c["out"])
    A, R = Analog(c["filt"], c["start"], form, bad_dly=c["dly"]), None
    C = Pid(c["td"], form=form, law=n_law, least=least, **k) if n_law else Plain(c["td"], **k)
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
    return o + (f", {c['wrong'][2]:+g} in good call {c['wrong'][0] + 1}{' and %d' % (c['wrong'][0] + 2) if c['wrong'][1] > 1 else ''}" if c["wrong"] else "")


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
    for f, T in product((2., 0., 10.), (.1, 1)):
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


def settles(c):
    """does the loop come to rest by itself? No fault, no limits: a PID behind the middle one of three (one call late) and the filter, pushed by 0.01; swings on = the swing of 900 to 1200 s is more than half of that of 300 to 600 s"""
    T, y, f, late, x, i, d, top = c["T"], 0.01, 0.0, 0.0, None, 0.0, 0.0, [0.0] * 4
    for n in range(round(1200 / T)):
        f = late if c["filt"] <= 0.001 else f + (late - f) * (1 - math.exp(-T / c["filt"]))
        late, x = y, f if x is None else x
        d = d + (-c["kp"] * c["td"] * (f - x) / T - d) * T / (c["td"] / 10 + T) if c["td"] else 0.0
        x, i = f, i - c["kp"] * T / c["ti"] * f
        u = i + d - c["kp"] * f
        y = y + 0.02 * u * T if c["tank"] else u + (y - u) * math.exp(-T / 60)
        k = int(n * T // 300)
        top[k] = max(top[k], abs(y))
        if abs(y) > 1e6:
            return False
    return top[3] <= 0.5 * top[1]


def s5(pool):
    print("\n## 5. Readings 30 % wrong right behind the fault\n\nKp 1, 2 and 4, Ti 5, 10, 20, 60, 120 and 300, FiltT 0, 2 and 10, held and SafeOut, load stays and gone, fault of 30 s. The plain PID gets right readings. Two wrong ones in calls of 0.1 s lie inside BadDly wherever they come, so only the first two are run there.\n\n" + HEAD.format("wrong; FiltT, s; calls, s; Td, s"))
    two, tis, laws, ten = [], (5., 10., 20., 60., 120., 300.), ("2.2.0", "2.3.0"), []
    for (what, w), f, T, td in product((("one, in good call 1, 2 or 3", ONE), *((n, [(k, 2, z) for _, _, z in TWO]) for n, k in PAIRS)), (0., 2., 10.), (.1, 1), (0., 10.)):
        if T < 1 and w is not ONE and w[0][0]:
            continue                                         # all inside BadDly, as the first two
        c = short(T, (f,), tis, tds=(td,), wrong=w)
        r = many(pool, c, laws)
        line(f"{what}; {f:g}; {T:g}; {td:g}", c, r)
        if f == 10:
            ten.append((what, T, c, r))
        if w is not ONE and T == 1:
            two.append((what, f, td, c, r, many(pool, [dict(x, wrong=()) for x in c], laws)))
    print("\nWhere the loss comes from: the loops of the lines with two wrong and calls of 1 s in which 2.3.0 is slower, beside the same loops with right readings.\n\n| wrong; FiltT, s; Td, s | 2.3.0 slower, loops | of these with SafeOut | of these 2.2.0 faster than itself with right readings | of these 2.3.0 slower than itself with right readings | worst loop, added up: 2.2.0 / 2.3.0 | the same with right readings |\n|" + "---|" * 7)
    for what, f, td, c, r, q in two:
        ix = [i for i, x in enumerate(r) if slower(x["2.3.0"], x["2.2.0"])]
        i = max(ix, key=lambda n: r[n]["2.3.0"][0] - r[n]["2.2.0"][0])
        print(f"| {what}; {f:g}; {td:g} | {len(ix)} of {len(c)} | {sum(c[n]['out'] != 'held' for n in ix)} | {sum(r[n]['2.2.0'][0] < q[n]['2.2.0'][0] for n in ix)} | {sum(slower(r[n]['2.3.0'], q[n]['2.3.0']) for n in ix)} | {name(c[i])}: {r[i]['2.2.0'][0]:.0f} / {r[i]['2.3.0'][0]:.0f} | {q[i]['2.2.0'][0]:.0f} / {q[i]['2.3.0'][0]:.0f} |")

    cell = lambda x: f"{x[0]:.0f}; {x[1]:.1f}"
    print("\nFiltT 10 by Ti, Td 0 and 10 together. \"Settles\": the loop comes to rest by itself, without any fault (a PID behind the middle one of three and the filter; a process that integrates needs about Ti > FiltT for that). Each pair: added up, % s; peak of the level, %.\n\n"
          "| wrong; calls, s; Ti, s | settles | loops | slower than 2.2.0, loops | added up, mean: 2.3.0 / 2.2.0 | most, % s: worst loop: 2.3.0 against 2.2.0; plain PID behind the same LibAnalog | peak further than 2.2.0, loops by more than 1 % | most, %: worst loop: 2.3.0 against 2.2.0; plain PID behind the same LibAnalog |\n|" + "---|" * 8)
    for what, T in product(("one, in good call 1, 2 or 3", *(n for n, _ in PAIRS)), (.1, 1)):
        c, r = [x for w, t, a, _ in ten if (w, t) == (what, T) for x in a], [x for w, t, _, b in ten if (w, t) == (what, T) for x in b]
        calm = {k: settles(dict(BASE, T=T, filt=10., tank=k[0], kp=k[1], ti=k[2], td=k[3])) for k in {(x["tank"], x["kp"], x["ti"], x["td"]) for x in c}}
        for ti, ok in product(tis, (True, False)):
            i = [n for n, x in enumerate(c) if x["ti"] == ti and calm[x["tank"], x["kp"], ti, x["td"]] == ok]
            if not i:
                continue
            a, b = (max(i, key=lambda n: r[n]["2.3.0"][m] - r[n]["2.2.0"][m]) for m in (0, 1))
            mean = lambda v: sum(r[n][v][0] for n in i) / len(i)
            tell = lambda n, m: f"{r[n]['2.3.0'][m] - r[n]['2.2.0'][m]:+.{m}f}: {name(c[n])}: {cell(r[n]['2.3.0'])} against {cell(r[n]['2.2.0'])}; {cell(run(('plain behind', c[n])))}"
            print(f"| {what}; {T:g}; {ti:g} | {'yes' if ok else 'NO'} | {len(i)} | {sum(slower(r[n]['2.3.0'], r[n]['2.2.0']) for n in i)} | {mean('2.3.0'):.0f} / {mean('2.2.0'):.0f} | {tell(a, 0)} | {sum(r[n]['2.3.0'][1] - r[n]['2.2.0'][1] > 1 for n in i)} | {tell(b, 1)} |", flush=True)

    print("\nOne loop by Ti and FiltT: integrates, calls 1 s, SafeOut 30, load +15, Kp 2, Td 0, two readings 30 too low. Added up, % s; peak of the level, %.\n\n| wrong | FiltT, s | Ti, s | settles | 2.3.0 | 2.2.0 | plain PID behind the same LibAnalog | 2.3.0, right readings | 2.2.0, right readings |\n|" + "---|" * 9)
    X = dict(BASE, T=1, out=30., kp=2., wrong=(0, 2, -30.))
    for (what, k), f, ti in product(PAIRS, (0., 2., 10.), tis):
        c = dict(X, filt=f, ti=ti, wrong=(k, 2, -30.))
        print(f"| {what} | {f:g} | {ti:g} | {'yes' if settles(c) else 'NO'} | " + " | ".join(cell(run((v, x))) for v, x in (("2.3.0", c), ("2.2.0", c), ("plain behind", c), ("2.3.0", dict(c, wrong=())), ("2.2.0", dict(c, wrong=())))) + " |")

    print("\nThe cover, two readings wrong in calls of 1 s: the last wrong one comes 2, 3 or 4 s behind the fault, FiltT 0, 2 and 10, Td 0 and 10, 3456 loops for each line. \"Left\": against the same loop with right readings and the same times. \"Costs\": with right readings, against BadDly 0.5 and StartT 0.\n\n"
          "| wrong | BadDly, s | StartT, s | the loop above, FiltT 10, Ti 10: wrong | right | slower than with right readings, loops | left, most, % s: loop | left, peak, most, % | slower than 2.2.0 with the same times, loops | most, % s: loop | peak further than 2.2.0, most, % | the times cost, most, % s: loop | cost, peak, most, % |\n|" + "---|" * 13)
    c = short(1, (0., 2., 10.), tis, wrong=TWO)
    sets = {what: [dict(x, wrong=(k, 2, x['wrong'][2])) for x in c] for what, k in PAIRS}
    plain = [dict(x, wrong=()) for x in c]
    base = many(pool, plain, ("2.3.0",))
    times = [(.5, 0), (1, 0), (2, 0), (3, 0), (4, 0), (5, 0), (6, 0), (7, 0), (.5, 3), (.5, 4), (.5, 5), (.5, 6), (.5, 10)]
    rights = {t: many(pool, [dict(x, dly=t[0], start=float(t[1])) for x in plain], ("2.3.0",)) for t in times}
    for (what, k), (dly, start) in product(PAIRS, times):
        t, c = dict(dly=dly, start=float(start)), sets[what]
        r, q = many(pool, [dict(x, **t) for x in c], laws), rights[dly, start]
        most = lambda a, b, m: max(((x[m] - y[m], n) for n, (x, y) in enumerate(zip(a, b))))
        new, old, right, was = [x["2.3.0"] for x in r], [x["2.2.0"] for x in r], [x["2.3.0"] for x in q], [x["2.3.0"] for x in base]
        d = [most(a, b, 0) for a, b in ((new, right), (new, old), (right, was))]
        print(f"| {what} | {dly:g} | {start} | {cell(run(('2.3.0', dict(X, filt=10., ti=10., **dict(t, wrong=(k, 2, -30.))))))} | {cell(run(('2.3.0', dict(X, filt=10., ti=10., wrong=(), **t))))} | {sum(map(slower, new, right))} | {d[0][0]:+.0f}: {name(c[d[0][1]])} | {most(new, right, 1)[0]:+.1f} | {sum(map(slower, new, old))} | {d[1][0]:+.0f}: {name(c[d[1][1]])} | {most(new, old, 1)[0]:+.1f} | {d[2][0]:+.0f}: {name(plain[d[2][1]])} | {most(right, was, 1)[0]:+.1f} |", flush=True)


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
