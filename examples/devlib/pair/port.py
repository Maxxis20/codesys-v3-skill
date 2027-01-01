"""port.py : an offline copy of the lines of LibCycle, of the value path of LibAnalog and of LibPid (P, I, D), for 1.0.13, 2.0.0, 2.1.0, 2.2.0 and 2.3.0, and the plain law of a PID with the true time.
The form 2.0.0 stands for 2.0.1 too as long as nothing is written into the memory of the block and the measured value stays within 100 spans of PvLo: only there do those two differ.
pair_tests.py plays its calls again in the PLC and compares each output; level.py makes the comparisons with it that need thousands of loops.
Not in it: the rounding of REAL, cascade, Sim, the ramp of the set value, the votes over spoiled memory, alarms."""
import math

NONE = 1e30
OLD = "1.0.13"
NEW = "2.3.0"
V22 = "2.2.0"
V21 = "2.1.0"    # only the release of Bad differs from V22, and only until three readings were good since the start: release.py
V20 = "2.0.0"    # and 2.0.1: Bad goes one call later, a pause begins at more than three steps
FORMS = (OLD, NEW)


def mid(a, b, c):
    return max(min(a, b), min(max(a, b), c))


class Cycle:
    """the step between two calls; ms: whole ms since the last call, pin TS 0. pin: the step of a pin TS that is given (a pause is found with the clock all the same)"""
    def __init__(self, form, pin=None):
        self.form, self.pin, self.step, self.init, self.gap, self.ti = form, pin, 0, False, False, 0.0

    def __call__(self, ms):
        d = ms if self.init else 0
        real = d / 1000
        self.gap = d > 50 and self.step > 0 and (d // 3 > self.step if self.form in (OLD, V20) else 2 * d > 7 * self.step)
        if self.form == OLD:
            self.ti = min(real, 1.0)
        elif self.init and self.step > 0:                    # the true time; behind a pause 1 s, in a slower task one step
            self.ti = min(real, max(self.step / 1000, 1.0), 30.0) if self.gap else min(real, 30.0)
        else:
            self.ti = min(real, 1.0)
        if self.pin:
            self.ti = self.pin
        self.step, self.init = d, True


class Analog:
    """x in EU, ok: the signal is in range; returns Pv"""
    def __init__(self, filt, start_t, form, pin=None, bad_dly=0.5):
        self.bad_dly, self.good = bad_dly, 0
        self.filt, self.start_t, self.c = filt if form == OLD else min(filt, 60.0), start_t, Cycle(form, pin)
        self.f = self.mean = 0.0
        self.f1 = self.f2 = self.r1 = self.r2 = NONE
        self.run = self.t_bad = self.t_good = -1.0
        self.n = 0
        self.had_mid = self.init = self.gap_old = self.ran = self.out = self.bad = self.good_old = self.starting = False

    def call(self, x, ok, ms):
        self.c(ms)
        cyc, new = self.c.ti, self.out and self.bad
        self.out = not ok
        self.t_bad = -1.0 if ok else 0.0 if self.t_bad < 0 else self.t_bad + cyc
        self.t_good = -1.0 if not ok else 0.0 if self.t_good < 0 else self.t_good + cyc
        is_bad, is_good = self.t_bad >= max(self.bad_dly - 0.0005, 0.0), self.t_good >= max(self.bad_dly - 0.0005, 0.0)
        last = self.c.form == NEW                            # 2.3.0: behind a fault the filter is set to the middle of the last three good readings, the last time in the call in which Bad goes
        was = self.bad
        before = self.good                                   # good readings since the last fault, without this one
        wait = last and ok and self.had_mid and before < 2
        free = before >= 2 if last else self.good_old if self.c.form in (OLD, V20) else self.had_mid or (self.good_old if self.c.form == V21 else self.good >= 2)      # from 2.1.0 on: in the call in which BadDly is over, once the middle of three has three values; 2.2.0: or two good readings came since the fault
        self.bad = (self.bad and not (is_good and free)) or is_bad or (self.out and not self.ran) or wait
        begin = last and ok and (before == 2 or before > 2 and was)
        self.good = 0 if self.out and self.bad else self.good + ok
        if last and self.out and self.bad:
            self.r1 = self.r2 = NONE                         # nothing from before the fault goes into a middle behind it
        self.good_old, self.ran = is_good, True
        gap = self.c.gap and not self.gap_old
        self.gap_old = self.c.gap
        if ok:
            if self.start_t <= 0:
                self.run = 1e6
            elif new or self.run < 0:
                self.run, self.n = 0.0, 0
            elif self.run < 1e6:
                self.run += cyc
        start = self.start_t > 0 and self.run < 1e6
        end = start and ok and self.run >= self.start_t - 0.0005 and (not last or self.good >= 3)
        first = not self.had_mid
        if ok:
            m = x
            if self.r1 != NONE and self.r2 != NONE:
                m, self.had_mid = mid(x, self.r1, self.r2), True
            self.r2, self.r1 = self.r1, x
            if not wait:
                self.f2, self.f1 = self.f1, self.f
            if not wait and (not self.init or gap or first or begin):
                self.f1 = self.f2 = NONE
            if start and self.run > self.start_t - 0.9995 and (not last or self.good >= 3):   # the mean of the last second of StartT
                if self.n < 1:
                    self.n, self.mean = 0, m
                self.n += 1
                self.mean += (m - self.mean) / self.n
            if wait:
                pass
            elif end:
                self.f, self.f1, self.f2, self.run, start = self.mean, NONE, NONE, 1e6, False
            elif not self.init or first or (not start and (self.filt <= 0.001 or begin)):
                self.f = m
            elif not start:
                self.f += (m - self.f) * (1.0 - math.exp(-cyc / self.filt))
            self.init = True
        elif self.f1 != NONE and self.f2 != NONE:
            self.f = self.f1 = self.f2 = mid(self.f, self.f1, self.f2)
        self.starting = start
        return self.f


class Pid:
    """sign 1: direct, -1: reverse action. bad_act 0: hold the output, 1: safe"""
    def __init__(self, td, sign=-1, bad_act=1, form=OLD, kp=2.0, ti=60.0, safe=30.0, pin=None, law=None, least=5.0):
        self.least, self.law, self.er, self.ef, self.miss = least, law or (5 if form == NEW else 1), [], None, 0.0      # law 5: what 2.3.0 does behind a fault; 1: up to 2.2.0
        self.td, self.sign, self.bad_act, self.form, self.kp, self.ti, self.safe, self.c = td, sign, bad_act, form, kp, ti, safe, Cycle(form, pin)
        self.out = self.i = self.d = 0.0
        self.o1 = self.o2 = -1.0
        self.p1 = self.p2 = NONE
        self.x = None
        self.bad_old = self.gap_old = self.was = self.wait_old = self.soon = False
        self.n_new, self.new = 0, []

    def call(self, pv, bad, starting, auto, man, ms, trk=False, sp=50.0):
        new_form = self.form != OLD
        self.c(ms)
        gap = self.c.gap and not self.gap_old
        heal = self.bad_old and not bad
        if self.x is None:
            self.x = pv
        if heal or gap:                                      # the memory of the D part
            self.x = pv
            if new_form:
                self.n_new, self.new = 3, []
        self.gap_old = self.c.gap
        if gap:                                              # what came last counts: a pause lets it wait, a fault or PvStart lets it begin at once
            self.soon = False
        if heal or starting or bad:
            self.soon = True
        self.bad_old = bad
        last, p1, p2 = self.out, self.p1, self.p2
        if self.c.gap and not self.wait_old:
            p1 = p2 = NONE
        begin = auto and not trk and not bad and not self.was
        three = p1 != NONE and p2 != NONE
        wait = begin and (starting or not (three or (new_form and self.soon)))
        begin = begin and not wait
        self.wait_old = wait
        pe = mid(pv, p1, p2) if begin and three else pv
        self.p2, self.p1 = (NONE, NONE) if bad or starting else (p1, pv)
        e, use = (pe - sp) * self.sign, True
        if self.n_new > 0 and not bad:
            self.n_new -= 1
            self.new.append(pv)
            if self.n_new > 0:
                use = False
            else:
                self.x = mid(*self.new)
        if abs(self.d) > 20 * self.kp * max(abs(e), 100.0):
            self.d = 0.0
        if self.td > 0 and not bad:
            t = self.c.ti
            if t > 0 and use:
                self.d += (self.kp * self.td * (pv - self.x) * self.sign / t - self.d) * t / (self.td / 10 + t)
        else:
            self.d = 0.0
        self.x = pe
        forced = bad and auto and not trk
        work = auto and not trk and not forced and not wait
        if not auto or trk:
            self.ef = None
        elif forced and self.was:                            # the error when the fault came, less what had not come in yet
            self.ef = mid(*self.er) - self.miss if self.law == 5 else None
        if not work:
            self.miss = 0.0
        if trk:
            u = man
        elif forced:
            u = min(100.0, max(0.0, self.safe))
            if self.bad_act != 1:
                u = mid(self.out, self.o1, self.o2) if self.was and self.o1 >= 0 and self.o2 >= 0 else self.out
        elif wait:
            u = self.out
        elif not work:
            u = man
        else:
            if not self.was:
                self.miss = 0.0 if self.ef is None else min(max(e - self.ef, min(e, 0.0)), max(e, 0.0))
                self.d, self.i, self.ef, self.er = 0.0, self.out - self.kp * (e - self.miss), None, [e, e]
            elif self.ti > 0 and not (self.out >= 99.9999 and e > 0) and not (self.out <= 0.0001 and e < 0):
                self.i += self.kp * self.c.ti / max(self.ti, self.c.ti) * e
            if self.was:
                self.miss *= math.exp(-self.c.ti / min(max(self.ti / 10, self.least), 10.0))
                self.miss = self.miss if abs(self.miss) >= 1e-6 else 0.0
            self.er = [e, *self.er[:2]]
            u, self.soon = min(100.0, max(0.0, self.kp * (e - self.miss) + self.i + self.d)), False
        self.was, self.o2, self.o1, self.out = work, self.o1, last, u
        return u


class Plain:
    """P, I, D with the true time; begins at once from the output that is there and the present value"""
    def __init__(self, td, sign=-1, bad_act=1, kp=2.0, ti=60.0, safe=30.0):
        self.td, self.sign, self.bad_act, self.kp, self.ti, self.safe = td, sign, bad_act, kp, ti, safe
        self.out = self.i = self.d = 0.0
        self.x, self.was = None, False

    def call(self, pv, bad, starting, auto, man, ms, trk=False, sp=50.0):
        t = ms / 1000
        if bad:
            self.was, self.x, self.d = False, None, 0.0
            self.out = self.safe if self.bad_act == 1 else self.out
            return self.out
        e = (pv - sp) * self.sign
        self.x = pv if self.x is None else self.x
        if self.td > 0:
            self.d += (self.kp * self.td * (pv - self.x) * self.sign / t - self.d) * t / (self.td / 10 + t)
        self.x = pv
        if not auto or trk:
            self.out, self.was = man, False
            return self.out
        if not self.was:
            self.d, self.i = 0.0, self.out - self.kp * e
        elif not (self.out >= 100 and e > 0) and not (self.out <= 0 and e < 0):
            self.i += self.kp * t / self.ti * e
        self.was, self.out = True, min(100.0, max(0.0, self.kp * e + self.i + self.d))
        return self.out
