"""loops.py : closed loops around the blocks of port.py, for pair_tests.py"""
import math

from port import Analog, Pid, Plain

# name: seconds of the event, BadAct, and for each call k < 0 of it: called, bad, mode
A = "auto"
STATES = {
 "first": (0, 1, lambda k, T: (False, False, A)),
 "restart into a fault": (30, 0, lambda k, T: (True, True, A)),
 "fault held": (30, 0, lambda k, T: (True, True, A)),
 "fault safe": (30, 1, lambda k, T: (True, True, A)),
 "fault in Man, Auto with the 1st good call": (30, 0, lambda k, T: (True, True, "man")),
 "fault in Man, Auto with the 2nd": (30, 0, lambda k, T: (True, k < -1, "man")),
 "fault in Man, Auto with the 3rd": (30, 0, lambda k, T: (True, k < -2, "man")),
 "fault while tracking": (30, 0, lambda k, T: (True, True, "track")),
 "not called from the middle of a fault on": (30, 0, lambda k, T: (k * T < -15, True, A)),
 "fault of one call": (0, 0, None), "fault of two calls": (0, 0, None),
 "Man to Auto": (30, 1, lambda k, T: (True, False, "man")),
 "end of tracking": (30, 1, lambda k, T: (True, False, "track")),
 "pause in Auto": (5, 1, lambda k, T: (False, False, A)),
 "pause in Man, Auto with the first call": (5, 1, lambda k, T: (False, False, "man")),
 "pause while tracking": (5, 1, lambda k, T: (False, False, "track")),
}
FRESH = ("first", "restart into a fault")


def begins(o, sc, integ, T, td, tf, st, load, when, wrong, kp=2.0, ti=60.0, secs=200):
    """a controller begins from a state of STATES. o: the version, None: the plain law on the direct reading, "ref": the same without the wrong readings. tf None: LibPid alone. integ: the process integrates. wrong: {call from the end of the event: %}.
    when: the load comes in the middle of the event or 10 s before it. Returns level and output from the start of the event on"""
    ref = o == "ref"; plain = o is None or ref; evs, act, f = STATES[sc]; ev = round(evs / T) if evs else {"fault of one call": 1, "fault of two calls": 2}.get(sc, 0)
    if f is None: f = lambda k, T: (True, True, A)
    C = Plain(td, bad_act=act, kp=kp, ti=ti) if plain else Pid(td, bad_act=act, form=o, kp=kp, ti=ti); N = None if plain or tf is None else Analog(tf, st, o)
    ms = round(T * 1000); a = math.exp(-T / 60.0); y = 50.0; u = 50.0; pre = round(60 / T); n1 = pre + ev; t0 = {"mid": pre + ev // 2 if ev > 2 else pre - round(5 / T), "before": pre - round(10 / T)}[when]
    Y, U = [], []; since = ms; C.out = 50.0; C.was = False; fresh = sc in FRESH; premode = f(-1, T)[2]
    for n in range(n1 + round(secs / T)):
        k = n - n1; ld = load if n >= t0 else 0.0; x = y + (wrong.get(k, 0.0) if not ref else 0.0)
        call, bad, mode = f(k, T) if pre <= n < n1 else (not fresh or k >= 0, False, premode if k < 0 else A)
        if fresh and n == pre: C.out = 0.0
        if call:
            m = since; since = ms
            if N: pv = N.call(x, not bad, m); b, s = N.bad, N.starting
            else: pv, b, s = (C.x if bad and C.x is not None else x), bad, False
            tr = mode == "track"; u = C.call(pv, b, s, mode != "man", 50.0, m, trk=tr)
        else: since += ms
        if n >= pre: Y.append(y); U.append(u)
        y = y + (u + ld - y) * (1 - a) if not integ else y + 0.02 * (u + ld - 50.0) * T
        y = min(150.0, max(-50.0, y))
    return Y, U


def during(o, base, mode, ka, T, integ, tf, st, td, kp, ti, load, wrong, hole=0, secs=200):
    """Auto, or the end of tracking, in call ka, counted from the first good signal. base: first call of a fresh block, or a fault of 30 s in Man or while tracking. hole: s without a call before call 0, behind 5 s of good signal. Returns level, output, the call in which control begins"""
    ref = o == "ref"; plain = ref or o is None; act = 0; ev = round(30 / T); h = round(hole / T); g = round(5 / T) if hole else 0
    C = Plain(td, bad_act=act, kp=kp, ti=ti) if plain else Pid(td, bad_act=act, form=o, kp=kp, ti=ti); N = None if plain or tf is None else Analog(tf, st, o); ms = round(T * 1000); a = math.exp(-T / 60.0); y = u = 50.0; since = ms; Y, U = [], []; C.out = 50.0; beg = None; n0 = -round(10 / T) - ev - g - h
    for k in range(n0, round(secs / T)):
        bad = base == "fault" and -ev - g - h <= k < -g - h; call = not (base == "first" and k < 0) and not -h <= k < 0; x = y + (wrong.get(k, 0.0) if not ref else 0.0); ld = load if k >= -round(5 / T) else 0.0
        if call:
            m = since; since = ms
            if N: pv = N.call(x, not bad, m); b, s = N.bad, N.starting
            else: pv, b, s = (C.x if bad and C.x is not None else x), bad, False
            u = C.call(pv, b, s, k >= ka or mode == "track", 50.0, m, trk=mode == "track" and k < ka)
            if beg is None and C.was: beg = k
        else: since += ms
        if k >= 0: Y.append(y); U.append(u)
        y = y + (u + ld - y) * (1 - a) if not integ else y + 0.02 * (u + ld - 50.0) * T
        y = min(150.0, max(-50.0, y))
    return Y, U, beg


def missing(o, T, td, tf, miss, wrong, kp=2.0, ti=60.0, secs=60):
    """in Auto, an integrating process, load 15; miss calls are left out before call 0"""
    C = Plain(td, kp=kp, ti=ti) if o is None else Pid(td, form=o, kp=kp, ti=ti); N = Analog(tf, 0.0, o) if o and tf is not None else None
    ms = round(T * 1000); y = u = 50.0; pre = round(60 / T); t0 = pre - round(5 / T); since = ms; C.out = 50.0
    for n in range(pre + round(secs / T)):
        k = n - pre; x = y + wrong.get(k, 0.0)
        if -miss <= k < 0: since += ms
        else:
            m = since; since = ms; pv, b, s = (N.call(x, True, m), N.bad, N.starting) if N else (x, False, False); u = C.call(pv, b, s, True, 50.0, m)
        y = min(150.0, max(-50.0, y + 0.02 * (u + (15.0 if n >= t0 else 0.0) - 50.0) * T))


def late(o, td, tf, gap=10):
    """a task of 2 s with one gap of that many seconds"""
    C = Plain(td, bad_act=0) if o is None else Pid(td, bad_act=0, form=o); N = Analog(tf, 0.0, o) if o and tf is not None else None; y = u = 50.0; C.out = 50.0
    for n in range(80):
        ms = gap * 1000 if n == 20 else 2000; d = math.exp(-ms / 60000); y = y + (u + (15.0 if n >= 20 else 0.0) - y) * (1 - d) if n else y
        pv, b, s = (N.call(y, True, ms), N.bad, N.starting) if N else (y, False, False); u = C.call(pv, b, s, True, 50.0, ms)


def steady(o, T, td, tf, kp, ti, secs=1200):
    """a steady slow task, an integrating process, load 15, nothing wrong; o None: the plain law on the direct reading"""
    C = Pid(td, bad_act=0, form=o, kp=kp, ti=ti) if o else Plain(td, bad_act=0, kp=kp, ti=ti); N = Analog(tf, 0.0, o) if o and tf is not None else None
    ms = round(T * 1000); y = u = 50.0; C.out = 50.0; pre = round(200 / T)
    for n in range(pre + round(secs / T)):
        pv, b, s = (N.call(y, True, ms), N.bad, N.starting) if N else (y, False, False); u = C.call(pv, b, s, True, 50.0, ms); ld = 15.0 if n >= pre else 0.0
        y = min(150.0, max(-50.0, y + 0.02 * (u + ld - 50) * T))
