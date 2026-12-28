# page.py - the operator pages: build.sh load. COL, MAT, RCP and ONLY are put above this text by gen.py.
# Every colour is an expression, F_Col(number, nTheme), so one drawing serves the dark and the light style (themes.json). The browser's pages are a header
# with a frame; each exists once dark and once light, the button in the header changes to its twin, only in this browser.
DARK, LIGHT = 3, 2
U = 'G.U.'
CMD = dict(START=1, HOLD=2, RESTART=3, STOP=4, ABORT=5, RESET=6, ACK=7, ACCEPT=8)
LINES = ['Dose' + m['id'] for m in MAT]
PHS = LINES + ['Agi', 'Temp', 'Trf', 'Cip']                  # number of the phase - 1, as in gen.py


class D(Page):
    """a page whose colours follow its parameter nTheme, or a page without parameters in one fixed style"""

    def __init__(self, name, w, h, declare='', theme=None, dialog=False):
        self.nt = str(theme or 'nTheme')
        if not theme and one(name):
            one(name).remove()                               # an old one keeps its old parameters
        Page.__init__(self, name, w, h, '#808080', declare=None if theme else declare + 'VAR_INPUT\n    nTheme : INT := 3;\nEND_VAR', dialog=dialog)
        self.box(0, 0, w, h, 'page')

    def num(self, c):
        return str(COL.index(c)) if c in COL else c

    def col(self, c):
        return 'F_Col(%s, %s)' % (self.num(c), self.nt)

    def ink(self, c):
        return 'F_Ink(%s, %s)' % (self.num(c), self.nt)

    def pick(self, q, no, yes):
        return 'SEL(%s, %s, %s)' % (q, self.num(no), self.num(yes))

    def box(self, x, y, w, h, c, show=None, radius=False):
        return self.rect(x, y, w, h, '#808080', radius=radius, colour=self.col(c), show=show)

    def card(self, x, y, w, h, t=None, show=None):
        self.box(x, y, w, h, 'line', show=show)
        self.box(x + 1, y + 1, w - 2, h - 2, 'card', show=show)
        if t:
            self.say(x + 14, y + 8, w - 28, 26, t, size=16, bold=True, show=show)

    def say(self, x, y, w, h, t, var=None, size=15, on='card', c='ink', **k):
        return self.text(x, y, w, h, t, var, size=size, colour=self.col(on), ink=self.col(c), **k)

    def chip(self, x, y, w, h, t, var, c, size=15, show=None):
        return self.text(x, y, w, h, t, var, size=size, bold=True, align='HCENTER', colour=self.col(c), ink=self.ink(c), show=show)

    def key(self, x, y, w, h, t, st, size=15, lit=None, var=None, show=None, c='button'):
        c = self.pick(lit, 'button', 'accent') if lit else c
        return self.button(x, y, w, h, t, st, size=size, colour=self.col(c), ink=self.ink(c), var=var, show=show)

    def entry(self, x, y, w, h, var, fmt='%.1f', show=None, align='RIGHT'):
        self.box(x - 1, y - 1, w + 2, h + 2, 'dim', show=show)
        e = self.say(x, y, w, h, fmt, var, size=16, on='air', align=align, show=show)
        e.add_input_action(self.v.input_action_factory.create_write_variable_default(), InputActionEventType.OnMouseClick)
        return e

    def value(self, x, y, w, t, fmt, var, size=18, c='ink', on='card'):
        self.say(x, y, w, 20, t, size=13, c='dim', on=on)
        return self.say(x, y + 19, w, 28, fmt, var, size=size, bold=True, c=c, on=on)


def confirm():
    """ABORT and STOP ask first; nWhat: phase number, 8 the batch; + 100 = STOP"""
    p = D('Confirm', 480, 220, 'VAR_INPUT\n    nWhat : INT;\nEND_VAR\n', dialog=True)
    p.card(0, 0, 480, 220)
    p.say(20, 20, 440, 34, '%s', "CONCAT(SEL(nWhat >= 100, 'ABORT: ', 'STOP: '), F_PhText(nWhat MOD 100))", size=22, bold=True)
    p.say(20, 64, 440, 26, 'It cannot be continued after that.')
    p.say(20, 90, 440, 26, 'What is in the vessel stays there.')
    p.closes(p.key(20, 146, 210, 52, 'Yes', 'G.V.OpEnd := nWhat;', 18, c='fault'), 'Confirm')
    p.closes(p.key(250, 146, 210, 52, 'No', None, 18), 'Confirm')
    p.done()


def asks(p, t, st, x, y, w, h, what, size=16):
    """a button that opens the question; what: number for nWhat"""
    p.opens(p.key(x, y, w, h, t, None, size), 'Confirm', {'nWhat': str(what), 'nTheme': p.nt})


# ---------------------------------------------------------------------------------------------------------------- faceplates, one for each type
FW, FH = 460, 790


def lamps(p, x, y, rows):
    for i, (t, q) in enumerate(rows):
        p.box(x, y + 6 + i * 28, 14, 14, p.pick(q, 'run', 'warn'))   # q: it is blocked
        p.say(x + 24, y + i * 28, 400, 26, '%s' if t.startswith('s') else t, t if t.startswith('s') else None, size=14)


def fp_phase():
    p = D('FpPhase', FW, FH, 'VAR_IN_OUT\n    Ph : FB_PHASE;\nEND_VAR\nVAR_INPUT\n    nPh : INT;\nEND_VAR\n')
    p.card(0, 0, FW, FH)
    p.say(14, 8, 432, 34, '%s', 'F_PhText(nPh)', size=22, bold=True)
    p.chip(14, 48, 432, 38, '%s', 'F_StateText(Ph.State)', 'F_StateCol(Ph.State)', 18)
    p.say(14, 92, 432, 24, '%s', 'F_StepText(nPh, Ph.StepNo)')
    p.say(14, 116, 432, 24, '%s', "SEL(Ph.Held OR Ph.Safe, '', F_CauseText(Ph.HoldCause))", c='warn', bold=True)
    p.say(14, 140, 432, 24, '%s', 'F_RefText(Ph.Refused)', size=13, c='dim')
    for i, (t, v) in enumerate((('Target', 'Target'), ('Actual', 'Actual'), ('Remaining', 'Remain'))):
        p.value(14 + i * 146, 168, 142, t, '%s', "CONCAT(F_R(Ph.%s, 1), F_Unit(nPh))" % v, 19)
    q = 'NOT Ph.InBatch'
    p.say(14, 224, 432, 22, 'The batch commands this phase.', size=13, c='dim', show='Ph.InBatch')
    for i in (1, 2, 3):
        on = "F_ParText(nPh, %d) <> ''" % i
        p.say(14, 214 + i * 36, 280, 28, '%s', 'F_ParText(nPh, %d)' % i, show=on)
        p.entry(306, 212 + i * 36, 140, 30, 'Ph.P%d' % i, '%.2f', show=on)
    for i, t in enumerate(('START', 'HOLD', 'RESTART')):
        p.key(14 + i * 146, 366, 140, 42, t, 'Ph.OpCmd := %d;' % CMD[t], 16)
    asks(p, 'STOP', None, 14, 414, 140, 42, 'nPh + 100')
    asks(p, 'ABORT', None, 160, 414, 140, 42, 'nPh')
    p.key(306, 414, 140, 42, 'RESET', 'Ph.OpCmd := 6;', 16)
    p.key(14, 462, 432, 38, 'Acknowledge', 'Ph.OpCmd := 7;', 15, c=p.pick('Ph.AckNeeded', 'button', 'warn'))
    question(p, 14, 508, 432, 'Ph', 'nPh', 'Ph.OpCmd := %d;', 'Ph.Reason')
    rej = 'nPh = %d AND G.U.Reject' % (len(MAT) + 3)
    p.box(14, 508, 432, 128, 'warn', show=rej)
    p.box(17, 511, 426, 122, 'card', show=rej)
    p.say(24, 516, 412, 24, 'Product of an aborted batch', bold=True, show=rej)
    p.say(24, 542, 412, 22, 'It can only go to a product tank.', size=13, c='dim', show=rej)
    p.key(24, 570, 412, 54, 'Release it for the transfer', 'G.U.Trf.OpRelease := TRUE;', 16, lit='G.U.Trf.Released', show=rej)
    p.say(14, 700, 432, 24, '%s', "CONCAT(CONCAT('Holds ', INT_TO_STRING(Ph.Holds)), CONCAT(', in all ', F_Dur(LREAL_TO_REAL(Ph.HoldSec))))", size=14)
    p.say(14, 724, 432, 24, '%s', "CONCAT(CONCAT('Alarms ', INT_TO_STRING(Ph.Alarms)), CONCAT(', commands ', INT_TO_STRING(Ph.OpActs)))", size=14)
    p.say(14, 748, 432, 24, '%s', "CONCAT(CONCAT('By hand ', F_R(Ph.WgHand, 1)), CONCAT(CONCAT(' kg, added ', F_R(Ph.WgAdd, 1)), CONCAT(CONCAT(' kg, scale off ', F_R(Ph.WgOff, 1)), ' kg')))", size=14, show='nPh <= %d' % len(MAT))
    p.done()


def question(p, x, y, w, ph, no, cmd, reason):
    """what only the operator can decide: the weight after a hold, or a dose out of tolerance; 180 high"""
    h = (w - 12) // 2
    a, b = ph + '.AskWeight', '%s.Decision > 0' % ph
    p.box(x, y, w, 180, 'warn', show='%s OR %s' % (a, b))
    p.box(x + 3, y + 3, w - 6, 174, 'card', show='%s OR %s' % (a, b))
    p.say(x + 10, y + 6, w - 20, 24, '%s', "SEL({0}.WgOpen > 0.0, 'The weight is not the one at the hold', CONCAT(CONCAT('By hand: valve ', F_R({0}.WgOpen, 1)), ' kg, the scale disagrees'))".format(ph), bold=True, show=a)
    for i, (t, v) in enumerate((('At the hold', ph + '.WgHeld'), ('Scale now', 'G.U.Sc.Kg'), ('Difference', 'G.U.Sc.Kg - %s.WgHeld' % ph))):
        p.say(x + 10 + i * (w - 20) // 3, y + 32, (w - 20) // 3, 20, t, size=13, c='dim', show=a)
        p.say(x + 10 + i * (w - 20) // 3, y + 50, (w - 20) // 3, 28, '%s', "CONCAT(F_R(%s, 1), ' kg')" % v, size=19, bold=True, show=a)
    p.key(x + 8, y + 84, w - 16, 40, 'The material is in the vessel', cmd % 10, 15, show=a)
    p.key(x + 8, y + 130, w - 16, 40, 'The scale is wrong', cmd % 11, 15, show=a)
    p.say(x + 10, y + 6, w - 20, 24, '%s', "SEL(%s.Decision = 1, SEL(%s.Decision = 2, 'Held by a fault. Accept what is there?', 'Over the tolerance'), 'Under the tolerance')" % (ph, ph), bold=True, show=b)
    p.say(x + 10, y + 32, w - 20, 22, 'Reason for an ACCEPT', size=13, c='dim', show=b)
    for i, t in enumerate(('within limits', 'corrected', 'test', 'other')):
        g = (w - 16) // 4
        p.key(x + 8 + i * g, y + 56, g - 5, 34, t, '%s := %d;' % (reason, i + 1), 13, lit='%s = %d' % (reason, i + 1), show=b)
    p.key(x + 8, y + 100, w - 16, 44, 'ACCEPT', cmd % 8, 17, show=b)
    p.say(x + 10, y + 148, w - 20, 22, 'or STOP / ABORT', size=13, c='dim', show=b)


def faceplate(name, typ, m, kind):
    """motor (m = path of the LibMotor in it), on / off valve, control valve"""
    ilk = ''.join('    s%d : STRING(40);\n' % i for i in (1, 2, 3, 4))
    p = D(name, FW, FH, 'VAR_IN_OUT\n    Dev : %s;\nEND_VAR\nVAR_INPUT\n    sTag : STRING(30);\n%sEND_VAR\n' % (typ, ilk))
    p.card(0, 0, FW, FH)
    p.say(14, 8, 432, 34, '%s', 'sTag', size=22, bold=True)
    if kind == 'motor':
        text, c = 'LibMotorState({0}.Tripped, {0}.FaultCode, {0}.FirstOut, {0}.Status)', 'F_DevCol(%s.Status, FALSE)' % m
    elif kind == 'valve':
        text, c = 'LibValveState({0}.FaultCode, {0}.FirstOut, {0}.Status)', 'F_DevCol(%s.Status, TRUE)' % m
    else:
        text, c = "SEL({0}.Fault, SEL({0}.IlkAct, CONCAT(F_R({0}.Pos, 0), ' %%'), 'Interlocked'), 'Fault: position')".replace('%%', '%'), 'F_DevCol(%s.Status, TRUE)' % m
    p.chip(14, 48, 432, 38, '%s', text.format(m), c, 17)
    modes = (('Off', 0), ('Manual', 1), ('Auto', 2)) if kind == 'motor' else (('Manual', 1), ('Auto', 2))
    g = 438 // len(modes)
    for i, (t, n) in enumerate(modes):
        p.key(14 + i * g, 98, g - 6, 40, t, '%s.OpMode := %d;' % (m, n), 16, lit='%s.OpMode = %d' % (m, n))
    p.say(14, 144, 432, 22, 'In a batch the devices stay in Auto, except in a hold.', size=12, c='dim')
    if kind == 'motor':
        p.key(14, 176, 140, 42, 'Start', m + '.OpStart := TRUE;', 16)
        p.key(160, 176, 140, 42, 'Stop', m + '.OpStop := TRUE;', 16)
    elif kind == 'valve':
        p.key(14, 176, 140, 42, 'Open', m + '.OpOpen := TRUE;', 16)
        p.key(160, 176, 140, 42, 'Close', m + '.OpClose := TRUE;', 16)
    else:
        p.say(14, 182, 150, 28, 'Position by hand, %')
        p.entry(166, 180, 120, 32, m + '.OpPos')
    p.key(306, 176, 140, 42, 'Reset fault', m + '.OpReset := TRUE;', 16)
    y = 236
    if typ == 'FB_VSD':
        p.say(14, y, 280, 28, 'Speed by hand, %')
        p.entry(306, y - 2, 140, 32, 'Dev.OpSpd')
        p.value(14, y + 40, 200, 'Speed set', '%.0f %%', 'Dev.Spd')
        p.value(240, y + 40, 200, 'Speed measured', '%.0f %%', 'Dev.SpdFb')
        y += 100
    if kind == 'motor':
        p.value(14, y, 200, 'Run hours', '%.1f h', m + '.RunHrs')
        p.value(240, y, 200, 'Starts', '%d', m + '.Starts')
        q = 'PrcIlk'
    elif kind == 'valve':
        p.value(14, y, 200, 'Open limit switch', '%s', "SEL(%s.ZSO, 'no', 'yes')" % m)
        p.value(240, y, 200, 'Closed limit switch', '%s', "SEL(%s.ZSC, 'no', 'yes')" % m)
        q = 'Ilk'
    else:
        p.value(14, y, 200, 'Set position', '%.0f %%', m + '.Pos')
        p.value(240, y, 200, 'Measured', '%.0f %%', m + '.PosAct')
        q = 'Ilk'
    p.say(14, y + 66, 400, 24, 'Interlocks, green = free', c='dim')
    n = 4 if kind == 'valve' else 3
    lamps(p, 14, y + 94, [('s%d' % i, 'NOT %s.%s%d' % (m, q, i)) for i in range(1, n + 1)])
    p.done()


def fp_temp():
    p = D('FpCtl', FW, FH)
    q = 'G.U.Temp.'
    p.card(0, 0, FW, FH, 'Temperature controller')
    p.value(14, 50, 140, 'Vessel', '%.1f degC', q + 'T0', 20)
    p.value(160, 50, 140, 'Set value in use', '%.1f degC', q + 'SpU', 20)
    p.value(306, 50, 140, 'Output', '%.0f %%', q + 'U', 20)
    p.say(14, 104, 432, 22, 'Output: below 0 cooling, above 0 heating', size=13, c='dim')
    p.say(14, 140, 280, 28, 'Gain Kp')
    p.entry(306, 138, 140, 32, q + 'Tic.Kp', '%.1f')
    p.say(14, 180, 280, 28, 'Integral time Ti, s')
    p.entry(306, 178, 140, 32, q + 'Tic.Ti', '%.0f')
    p.value(14, 230, 200, 'Soak that counts', '%s', 'F_Dur(LREAL_TO_REAL(%srSoak))' % q)
    lamps(p, 14, 300, [('5 K above the set value', q + 'Hot'), ('Over-temperature trip: acknowledge below 90 degC', q + 'Trip'), ('Sensor', q + 'Tt.Bad'),
                       ('Agitator above 20 %', 'NOT G.U.Agi.Ok20')])
    p.key(14, 430, 432, 40, 'Acknowledge the trip', q + 'Ph.OpCmd := 7;')
    p.done()


def fp_model():
    p = D('FpModel', FW, FH)
    p.card(0, 0, FW, FH, 'Plant model: faults')
    p.say(14, 40, 432, 22, 'For the bench only. A real plant has no such page.', size=13, c='dim')
    a = []
    for i, m in enumerate(MAT, 1):
        a += [('%s coarse stuck closed' % m['id'], 'G.Pl.VC[%d].Stuck = 1' % i, 'G.Pl.VC[%d].Stuck := SEL(G.Pl.VC[%d].Stuck = 1, 1, 0);' % (i, i)),
              ('%s valve opens itself' % m['id'], 'G.Pl.VC[%d].Stuck = 2' % i, 'G.Pl.VC[%d].Stuck := SEL(G.Pl.VC[%d].Stuck = 2, 2, 0);' % (i, i))] if not m['pump'] else []
    a += [('Scale +14 kg', 'G.Pl.WJump = 14.0', 'G.Pl.WJump := SEL(G.Pl.WJump = 14.0, REAL#14.0, REAL#0.0);'), ('Scale +50 kg', 'G.Pl.WJump = 50.0', 'G.Pl.WJump := SEL(G.Pl.WJump = 50.0, REAL#50.0, REAL#0.0);'),
          ('Scale: broken wire', 'G.Pl.WtBreak', None), ('Pour in 20 kg', 'FALSE', 'G.Pl.Mass := G.Pl.Mass + 20.0;'), ('Agitator trip', 'G.Pl.AgTrip', None), ('Transfer pump dry', 'G.Pl.PmpDry', None),
          ('CIP return blocked', 'G.Pl.RetBlock', None), ('Sensor: broken wire', 'G.Pl.TtBreak', None), ('Fill the raw tanks', 'FALSE', ' '.join('G.Pl.aStock[%d] := CFG.aMat[%d].Start;' % (i, i) for i in range(1, len(MAT) + 1))),
          ('Empty P1 and P2', 'FALSE', 'G.Pl.Tank1 := 0.0; G.Pl.Tank2 := 0.0;'), ('Vessel is clean', 'G.U.Clean', 'G.U.Clean := TRUE; G.U.CleanAt := G.Clock.Tm.MT; G.U.Soiled := FALSE;'), ('Empty the vessel', 'FALSE', 'G.Pl.Mass := 0.0;')]
    for i, (t, q, st) in enumerate(a):
        p.key(14 + i % 2 * 220, 74 + i // 2 * 46, 212, 38, t, st or '%s := NOT %s;' % (q, q), 14, lit=q)
    p.say(14, 620, 432, 24, 'Plant time runs faster', c='dim')
    for i, n in enumerate((1, 5, 20, 50)):
        p.key(14 + i * 110, 648, 104, 38, 'x %d' % n, 'G.Clock.Warp := %d;' % n, lit='G.Clock.Warp = %d' % n)
    p.done()


# ---------------------------------------------------------------------------------------------------------------- the process picture
def process():
    p = D('Process', 1600, 850)
    refs = [('FpPhase', {'Ph': 'G.U.%s.Ph' % n, 'nPh': str(i), 'nTheme': 'nTheme'}) for i, n in enumerate(PHS, 1)]
    at = {n: i for i, n in enumerate(PHS)}

    def dev(face, path, tag, *ilk):
        at[path] = len(refs)
        d = {'Dev': 'G.U.' + path, 'sTag': "'%s'" % tag, 'nTheme': 'nTheme'}
        d.update(('s%d' % (i + 1), "'%s'" % (ilk[i] if i < len(ilk) else '-')) for i in range(4))
        refs.append((face, d))
    for n, m in zip(LINES, MAT):
        names = ('Outlet closed', 'No cleaning, no other dose', 'Vessel below 1000 kg', 'Weight settled, for a dose by hand')
        if m['pump']:
            dev('FpVsd', n + '.Pmp', m['name'] + ': pump', *(names[:2] + ('Vessel below 1000 kg, tank not empty, level good',)))
        else:
            dev('FpValve', n + '.XvC', m['name'] + ': coarse', *names)
            dev('FpValve', n + '.XvF', m['name'] + ': fine', *names)
    dev('FpVsd', 'Agi.Ag', 'Agitator', 'Weight above the minimum', 'Scale is good', '-')
    dev('FpValve', 'Temp.XvSt', 'Steam shut-off', 'Heating allowed')
    dev('FpCtlVlv', 'Temp.TcvH', 'Heating valve', 'Heating allowed', 'No trip', '-')
    dev('FpCtlVlv', 'Temp.TcvC', 'Cooling valve', 'Heating proven closed', '-', '-')
    dev('FpValve', 'XvOut', 'Vessel outlet', 'No dose active')
    dev('FpMotor', 'Trf.Pmp', 'Transfer pump', 'Route open', 'No dry run', 'Product tank not full')
    dev('FpValve', 'Trf.XvP1', 'Route to tank P1', 'Cleaning return shut', 'No cleaning liquid, no rejected batch', 'Tank P1 not full')
    dev('FpValve', 'Trf.XvP2', 'Route to tank P2', 'Cleaning return shut', 'No cleaning liquid, no rejected batch', 'Tank P2 not full')
    dev('FpValve', 'Cip.XvS', 'CIP supply valve', 'Product route closed')
    dev('FpMotor', 'Cip.PmpS', 'CIP supply pump', 'Way is open', 'Vessel below 50 kg, scale is good', '-')
    dev('FpValve', 'Cip.XvR', 'CIP return valve', 'Product route closed')
    dev('FpMotor', 'Cip.PmpR', 'CIP return pump', 'Way is open', 'Vessel not empty, or a cleaning runs', '-')
    at['ctl'], at['model'] = len(refs), len(refs) + 1
    refs += [('FpCtl', {'nTheme': 'nTheme'}), ('FpModel', {'nTheme': 'nTheme'})]
    face = p.frame(1126, 48, FW, FH, refs)
    tabs = [(m['id'], n) for m, n in zip(MAT, LINES)] + [('Agit', 'Agi'), ('Temp', 'Temp'), ('Trans', 'Trf'), ('CIP', 'Cip'), ('Ctl', 'ctl'), ('Model', 'model')]
    g = 460 // len(tabs)
    for i, (t, k) in enumerate(tabs):
        p.switch(p.key(1126 + i * g, 8, g - 4, 34, t, None, 13), face, at[k])

    def pipe(x, y, w, h, on):
        p.box(x, y, w, h, p.pick(on, 'pipe', 'flow'))

    def mark(x, y, on, d='x'):
        if d == 'x':
            p.move(p.polygon([(x, y - 5), (x + 10, y), (x, y + 5)], '#808080', colour=p.col('ink'), show=on), x='G.V.nPhase')
        elif d == '-x':
            p.move(p.polygon([(x, y - 5), (x - 10, y), (x, y + 5)], '#808080', colour=p.col('ink'), show=on), x='-G.V.nPhase')
        else:
            p.move(p.polygon([(x - 5, y), (x, y + 10), (x + 5, y)], '#808080', colour=p.col('ink'), show=on), y='G.V.nPhase')

    def click(e, k):
        p.switch(e, face, at[k])

    def valve(x, y, k, tag, analog=False, below=True):
        q = 'G.U.' + k
        c = 'F_DevCol(%s.Status, TRUE)' % q
        click(p.polygon([(x - 18, y - 12), (x - 18, y + 12), (x + 18, y - 12), (x + 18, y + 12)], '#808080', colour=p.col(c)), k)
        p.box(x - 1, y - 22, 3, 22, 'ink')
        click(p.box(x - 9, y - 32, 19, 12, c), k)
        p.say(x + 12, y - 36, 24, 20, 'M', size=13, on='page', bold=True, c='warn', show='%s.OpMode = 1' % q)
        if analog:
            p.say(x - 40, y + 14, 80, 20, '%.0f %%', q + '.PosAct', size=13, on='page', align='HCENTER')
        elif tag:
            p.say(x - 45, y + 14, 90, 20, tag, size=12, on='page', c='dim', align='HCENTER')

    def pump(x, y, k, tag, m='', back=False):
        q = 'G.U.' + k + m
        c = 'F_DevCol(%s.Status, FALSE)' % q
        click(p.ellipse(x - 21, y - 21, 42, 42, '#808080', colour=p.col('ink')), k)
        click(p.ellipse(x - 19, y - 19, 38, 38, '#808080', colour=p.col(c)), k)
        s = -1 if back else 1
        click(p.polygon([(x - 9 * s, y - 13), (x - 9 * s, y + 13), (x + 16 * s, y)], '#808080', colour=p.ink(c)), k)
        p.say(x + 16, y - 36, 24, 20, 'M', size=13, on='page', bold=True, c='warn', show='%s.OpMode = 1' % q)
        if tag:
            p.say(x - 60, y + 24, 120, 20, tag, size=12, on='page', c='dim', align='HCENTER')

    def fill(x, y, w, h, share, c='water'):
        p.box(x - 4, y - 4, w + 8, h + 8, 'wall')
        p.box(x, y, w, h, 'air')
        p.move(p.box(x, y, w, h, c), top='REAL_TO_INT((1.0 - LIMIT(0.0, %s, 1.0)) * %d.0)' % (share, h))

    # raw tanks and dosing lines
    n = len(MAT)
    rh = 534 // n
    any_ = ' OR '.join('G.V.aFlow[%d]' % i for i in range(1, n + 1))
    p.box(496, 100, 8, 14 + (n - 1) * rh + 106 - 100 + 8, 'pipe')
    for i, (k, m) in enumerate(zip(LINES, MAT), 1):
        y, q = 14 + (i - 1) * rh, 'G.U.' + k
        on = 'G.V.aFlow[%d]' % i
        p.say(24, y, 300, 24, m['name'], size=16, on='page', bold=True)
        fill(28, y + 30, 112, 124, '%s.Stock / %.1f' % (q, m['tank']))
        p.chip(36, y + 34, 96, 26, '%.0f kg', q + '.Stock', p.pick('%s.Tk.Bad' % q, 'card', 'fault'), 15)
        my = y + 106
        if m['pump']:
            pipe(144, my, 352, 8, on)
            pump(240, my + 4, k + '.Pmp', 'dosing pump', '.M')
        else:
            pipe(144, my, 46, 8, on)
            p.box(186, my - 28, 8, 64, p.pick(on, 'pipe', 'flow'))
            p.box(312, my - 28, 8, 64, p.pick(on, 'pipe', 'flow'))
            pipe(186, my - 28, 134, 8, '%s.XvC.OpenCmd' % q)
            pipe(186, my + 28, 134, 8, '%s.XvF.OpenCmd' % q)
            valve(252, my - 24, k + '.XvC', None)
            valve(252, my + 32, k + '.XvF', None)
            p.say(202, my - 50, 38, 18, 'coarse', size=11, on='page', c='dim')
            p.say(202, my + 8, 38, 18, 'fine', size=11, on='page', c='dim')
            pipe(320, my, 176, 8, on)
        p.box(496, 104, 8, my - 100, 'flow', show=on) if i > 1 else None
        mark(440, my + 4, on)
        click(p.chip(340, y + 20, 140, 28, '%s', 'F_StateText(%s.Ph.State)' % q, 'F_StateCol(%s.Ph.State)' % q, 14), k)
        p.say(340, y + 50, 140, 24, '%.2f kg', q + '.Ph.Actual', size=16, on='page', bold=True, align='HCENTER', show=q + '.Ph.Active')
        p.say(340, y + 74, 140, 20, 'of %.1f kg', q + '.Ph.Target', size=13, on='page', c='dim', align='HCENTER', show=q + '.Ph.Active')
    pipe(496, 100, 148, 8, any_)
    pipe(640, 100, 8, 86, any_)
    mark(590, 104, any_)
    mark(644, 130, any_, 'y')
    # vessel with jacket and agitator
    jac = 'SEL(G.U.Temp.TcvC.PosAct > 1.0, SEL(G.U.Temp.TcvH.PosAct > 1.0, %s, %s), %s)' % (p.num('wall'), p.num('warn'), p.num('accent'))
    p.box(572, 240, 256, 290, jac)
    fill(590, 190, 220, 330, 'G.U.Sc.Kg / 1000.0')
    pump(700, 150, 'Agi.Ag', '', '.M')
    p.box(698, 171, 5, 320, 'ink')
    for y, off in ((484, 0), (390, 1)):
        for j, w in enumerate((130, 88, 24, 88)):
            p.box(700 - w // 2, y, w, 9, 'ink', show='(G.V.AgPhase + %d) MOD 4 = %d' % (off, j))
    p.say(728, 138, 90, 24, '%.0f %%', 'G.U.Agi.Spd', size=16, on='page', bold=True)
    p.card(846, 196, 264, 330, 'Vessel')
    p.value(860, 230, 236, 'Weight', '%s', "CONCAT(F_R(G.U.Sc.Kg, 1), ' kg')", 24, c=p.pick('G.U.Sc.Wt.Bad', 'ink', 'fault'))
    p.value(860, 284, 116, 'Temperature', '%.1f degC', 'G.U.Temp.T0', 17)
    p.value(982, 284, 116, 'Set value', '%.1f degC', 'G.U.Temp.SpU', 17)
    p.value(860, 338, 236, 'Clean', '%s', "SEL(G.U.Clean, SEL(G.U.Soiled, 'no', 'cleaning liquid inside'), 'yes')", 17)
    for i, (t, k) in enumerate((('Agitate', 'Agi'), ('Temperature', 'Temp'), ('Transfer', 'Trf'))):
        p.say(860, 398 + i * 40, 104, 26, t, size=14, c='dim')
        click(p.chip(966, 394 + i * 40, 132, 30, '%s', 'F_StateText(G.U.%s.Ph.State)' % k, 'F_StateCol(G.U.%s.Ph.State)' % k, 13), k)
    # steam and cooling water to the jacket
    st, cw = 'G.U.Temp.XvSt.Opened AND G.U.Temp.TcvH.PosAct > 1.0', 'G.U.Temp.TcvC.PosAct > 1.0'
    pipe(836, 60, 274, 8, st)
    pipe(836, 60, 8, 188, st)
    pipe(820, 240, 24, 8, st)
    pipe(852, 136, 258, 8, cw)
    pipe(852, 136, 8, 40, cw)
    pipe(836, 172, 24, 8, cw)
    p.say(1050, 36, 60, 20, 'Steam', size=13, on='page', c='dim', align='RIGHT')
    p.say(1010, 112, 100, 20, 'Cooling water', size=13, on='page', c='dim', align='RIGHT')
    valve(1020, 64, 'Temp.XvSt', None)
    valve(930, 64, 'Temp.TcvH', '', analog=True)
    valve(930, 140, 'Temp.TcvC', '', analog=True)
    # outlet, transfer, product tanks
    trf, ret = 'G.V.xTrf', 'G.V.xRet'
    out = '%s OR %s' % (trf, ret)
    pipe(696, 524, 8, 120, out)
    valve(700, 580, 'XvOut', None)
    p.say(724, 570, 60, 20, 'outlet', size=12, on='page', c='dim')
    pipe(700, 640, 190, 8, trf)
    pump(790, 644, 'Trf.Pmp', 'transfer pump')
    for i in (1, 2):
        y = 590 + (i - 1) * 124
        on = '%s AND G.U.Trf.XvP%d.Opened' % (trf, i)
        pipe(890, 640 + (i - 1) * 124, 100, 8, on)
        if i == 2:
            pipe(884, 640, 8, 132, on)
        valve(930, 644 + (i - 1) * 124, 'Trf.XvP%d' % i, None)
        fill(994, y, 112, 88, 'G.U.Trf.L%d.Pv / 3300.0' % i)
        p.chip(1002, y + 36, 96, 26, '%.0f kg', 'G.U.Trf.L%d.Pv' % i, 'card', 14)
        p.say(994, y - 26, 112, 20, 'Tank P%d' % i, size=13, on='page', bold=True)
    mark(836, 644, trf)
    # cleaning
    sup = 'G.U.Cip.PmpS.Running'
    pipe(462, 588, 182, 8, sup)
    pipe(640, 524, 8, 72, sup)
    pump(508, 592, 'Cip.PmpS', 'supply')
    valve(596, 592, 'Cip.XvS', None)
    pipe(462, 700, 242, 8, ret)
    pipe(696, 640, 8, 68, ret)
    pump(508, 704, 'Cip.PmpR', 'return', back=True)
    valve(610, 704, 'Cip.XvR', None)
    q = 'G.U.Cip.'
    p.card(24, 556, 438, 282, 'Cleaning (CIP)')
    click(p.chip(290, 566, 160, 30, '%s', 'F_StateText(%sPh.State)' % q, 'F_StateCol(%sPh.State)' % q, 14), 'Cip')
    p.say(38, 598, 400, 24, '%s', "CONCAT(F_StepText(CFG.phCip, %sPh.StepNo), SEL(%sPh.Held, '', CONCAT(': ', F_CauseText(%sPh.HoldCause))))" % (q, q, q), size=15)
    p.value(38, 630, 126, 'Time that counts', '%s', "F_Dur(LREAL_TO_REAL(%srCnt))" % q, 17)
    p.value(168, 630, 126, 'of', '%s', 'F_Dur(%sPar.Secs)' % q, 17)
    p.value(298, 630, 150, 'Medium', '%s', "SEL(%sMedium = 1, SEL(%sMedium = 2, SEL(%sMedium = 3, '-', 'acid'), 'caustic'), 'water')" % (q, q, q), 17)
    p.value(38, 684, 126, 'Conductivity', '%.2f mS/cm', q + 'Ct.Pv', 17)
    p.value(168, 684, 126, 'Return', '%.1f degC', q + 'Tr.Pv', 17)
    p.value(298, 684, 150, 'Clean is good for', '%.0f h', 'G.U.CleanHrs', 17)
    for i, (t, st) in enumerate((('Start', '{0}Ph.P1 := 0.0; {0}Ph.OpCmd := 1;'), ('Start, with acid', '{0}Ph.P1 := 1.0; {0}Ph.OpCmd := 1;'), ('Reset', '{0}Ph.OpCmd := 6;'))):
        p.key(38 + i * 138, 742, 132, 40, t, st.format(q), 14)
    p.say(38, 790, 410, 40, '%s', 'F_RefText(%sPh.Refused)' % q, size=12, c='dim')
    p.done()


# ---------------------------------------------------------------------------------------------------------------- recipe, sequence, report, log
def table(p, x, y, cols, row, n, dy, names, show):
    """names over the columns, then n lines; cols: (title, width, field, align)"""
    cx = x
    for t, w, f, al in cols:
        p.say(cx, y, w - 8, 22, t, size=13, c='dim', align=al)
        cx += w
    p.box(x, y + 24, cx - x, 1, 'line')
    for i in range(1, n + 1):
        q, cx = row % i, x
        for t, w, f, al in cols:
            if f == '#':
                p.say(cx, y + 30 + (i - 1) * dy, w - 8, 24, str(i), size=15, c='dim', show=q + show)
            else:
                p.say(cx, y + 30 + (i - 1) * dy, w - 8, 24, '%s', q + f, size=15, align=al, show=q + show)
            cx += w


def recipe():
    p = D('Recipe', 1600, 850)
    r = 'G.U.Rcp.'
    p.card(16, 12, 300, 826, 'Recipes')
    for i, t in enumerate(RCP, 1):
        p.key(30, 48 + (i - 1) * 50, 272, 42, t, r + 'OpSel := %d;' % i, 16, lit=r + 'OpSel = %d' % i)
    y = 60 + len(RCP) * 50
    p.say(30, y, 150, 28, 'Batch size, kg')
    p.entry(190, y - 2, 112, 32, r + 'OpSize', '%.0f')
    p.say(30, y + 36, 272, 22, '%s', "CONCAT(CONCAT('allowed: ', F_R(CFG.aRcp[{0}].SizeMin, 0)), CONCAT(' to ', CONCAT(F_R(CFG.aRcp[{0}].SizeMax, 0), ' kg')))".format('LIMIT(1, G.U.Rcp.OpSel, CFG.nRcp)'), size=13, c='dim')
    p.key(30, y + 66, 272, 46, 'Load as control recipe', r + 'OpLoad := TRUE;', 16)
    p.say(30, y + 122, 272, 44, '%s', 'F_MsgText(%sMsg)' % r, size=14, c=p.pick(r + 'Msg > 1', 'dim', 'warn'))
    p.say(30, 480, 272, 24, 'User level', c='dim')
    for i, t in enumerate(('Operator', 'Recipe manager'), 1):
        p.key(30 + (i - 1) * 138, 508, 134, 38, t, r + 'UserLevel := %d;' % i, 14, lit=r + 'UserLevel = %d' % i)
    p.say(30, 552, 272, 60, 'A placeholder: a real plant ties this to the login.', size=12, c='dim')
    p.key(30, 620, 272, 42, 'Save as the master', r + 'OpToMst := TRUE;', 15)
    p.key(30, 670, 272, 42, 'Masters as delivered', r + 'OpDeliv := TRUE;', 15)
    p.say(30, 730, 272, 24, '%s', "CONCAT('Version of the master: ', INT_TO_STRING(G.V.MstVer))", size=14)
    p.card(330, 12, 700, 826)
    p.say(344, 20, 420, 30, '%s', "SEL(G.V.Name = '', CONCAT(G.V.Name, CONCAT(', ', CONCAT(F_R(G.U.Rcp.CtlSize, 0), ' kg'))), 'No control recipe is loaded')", size=20, bold=True)
    p.chip(890, 20, 126, 28, 'edited', None, 'low', 14, show=r + 'Edited')
    for i in range(1, 13):
        y = 60 + (i - 1) * 42
        q = 'G.V.aRcp[%d]' % i
        on = q + '.Phase > 0'
        c = p.pick(r + 'EdStep = %d' % i, 'button', 'accent')
        for x, w, t, v, al in ((344, 44, str(i), None, 'HCENTER'), (388, 220, '%s', q + '.sName', 'LEFT'), (608, 408, '%s', q + '.sPar', 'LEFT')):
            e = p.text(x, y, w, 38, t, v, size=15, align=al, colour=p.col(c), ink=p.ink(c), show=on)
            e.add_input_action(p.v.input_action_factory.create_execute_st_code(r + 'EdStep := %d;' % i), InputActionEventType.OnMouseClick)
    p.box(344, 574, 672, 1, 'line')
    p.say(344, 584, 672, 26, '%s', "SEL(G.V.EdPhase > 0, 'Click a step to change it', CONCAT(CONCAT('Step ', INT_TO_STRING(G.U.Rcp.EdStep)), CONCAT(': ', F_PhText(G.V.EdPhase))))", size=17, bold=True)
    for i in (1, 2, 3):
        y, on = 584 + i * 42, "F_ParText(G.V.EdPhase, %d) <> ''" % i
        p.say(344, y, 250, 28, '%s', 'F_ParText(G.V.EdPhase, %d)' % i, show=on)
        p.entry(600, y - 2, 120, 32, r + 'EdP%d' % i, '%.2f', show=on)
        p.say(736, y, 280, 28, '%s', "CONCAT(F_R(%sEdLo%d, 1), CONCAT(' to ', F_R(%sEdHi%d, 1)))" % (r, i, r, i), size=14, c='dim', show=on)
    p.key(344, 770, 330, 46, 'Take over into the control recipe', r + 'EdSave := TRUE;', 15, show='G.V.EdPhase > 0')
    p.card(1044, 12, 540, 826, 'Start checks')
    k = 'G.U.Chk.'
    need = ', '.join(m['id'] for m in MAT)
    rows = (('Rcp', 'Recipe loaded, within its limits', 'load a recipe'), ('Stock', 'Stock of %s: need + 5 %%' % need, 'fill the raw tank'), ('Empty', 'Vessel empty, below 5 kg', 'empty the vessel'),
            ('Clean', 'Vessel clean', 'start a cleaning'), ('Outlet', 'Outlet closed', 'close the outlet'), ('Dest', 'Product tank has room, route free', 'other tank, or empty it'),
            ('NoCip', 'No cleaning', 'wait for its end'), ('Dev', 'No device fault', 'reset the device'), ('Auto', 'All devices in auto', 'one is in manual'), ('Free', 'Every phase is idle', 'reset the phase'))
    for i, (f, t, why) in enumerate(rows):
        y = 52 + i * 46
        p.chip(1058, y, 56, 34, '%s', "SEL(%s%s, 'NO', 'ok')" % (k, f), p.pick(k + f, 'warn', 'run'), 14)
        p.say(1126, y + 4, 270, 28, t)
        p.say(1396, y + 4, 176, 28, why, size=13, c='warn', show='NOT %s%s' % (k, f))
    p.say(1058, 530, 200, 28, 'Operator')
    p.entry(1270, 528, 300, 32, 'G.U.Proc.OpName', '%s', align='LEFT')
    p.key(1058, 580, 512, 64, 'START the batch', 'G.U.Proc.Ph.OpCmd := 1;', 22, c=p.pick('G.U.Proc.AllOk AND G.U.Proc.Ph.State = 0', 'button', 'run'))
    p.say(1058, 652, 512, 26, '%s', 'F_RefText(G.U.Proc.Ph.Refused)', size=14, c='dim')
    p.value(1058, 690, 250, 'Batch', '%s', "SEL(G.U.Proc.Rep.Id = '', G.U.Proc.Rep.Id, '-')", 20)
    p.say(1330, 690, 240, 20, 'State', size=13, c='dim')
    p.chip(1330, 710, 240, 32, '%s', 'F_StateText(G.U.Proc.Ph.State)', 'F_StateCol(G.U.Proc.Ph.State)', 16)
    p.key(1058, 770, 512, 46, 'RESET after the end of a batch', 'G.U.Proc.Ph.OpCmd := 6;', 15)
    p.done()


def sequence():
    p = D('Sequence', 1600, 850)
    p.card(16, 12, 980, 680)
    p.say(30, 20, 560, 30, '%s', "CONCAT(G.U.Proc.Rep.Id, CONCAT('  ', G.V.Name))", size=20, bold=True)
    p.say(700, 24, 280, 26, '%s', "CONCAT('since START ', F_Dur(G.V.BatchSec))", align='RIGHT')
    for i in range(1, 13):
        q = 'G.V.aRcp[%d]' % i
        y = 88 + (i - 1) * 49
        c = 'SEL({0}.Stat = 1, SEL({0}.Stat = 3, {1}, {2}), {3})'.format(q, p.num('card'), p.num('warn'), p.num('accent'))
        p.box(24, y, 964, 45, c, show=q + '.Phase > 0')
        ink = 'F_StepInk(%s.Stat, %s)' % (q, p.nt)
        for x, w, t, v, al, b in ((30, 34, str(i), None, 'HCENTER', False), (68, 190, '%s', '.sName', 'LEFT', True), (258, 246, '%s', '.sPar', 'LEFT', False), (508, 100, '%s', '.sAct', 'RIGHT', True),
                                  (616, 160, '%s', '.sDev', 'RIGHT', False), (782, 74, '%s', '.sDur', 'RIGHT', False), (862, 120, '%s', '.sHold', 'RIGHT', False)):
            p.text(x, y + 10, w, 26, t, q + v if v else None, size=14, align=al, bold=b, colour=p.col(c), ink=ink, show=q + '.Phase > 0')
    for x, w, t, al in ((68, 190, 'Phase', 'LEFT'), (258, 246, 'Parameters', 'LEFT'), (508, 100, 'Actual', 'RIGHT'), (616, 160, 'Deviation', 'RIGHT'), (782, 74, 'Time', 'RIGHT'), (862, 120, 'Holds', 'RIGHT')):
        p.say(x, 62, w, 22, t, size=13, c='dim', align=al)
    p.card(1010, 12, 574, 680, 'Active step')
    p.say(1024, 44, 546, 30, '%s', "SEL(G.V.sPhase = '', G.V.sPhase, 'none')", size=20, bold=True)
    p.chip(1024, 84, 546, 38, '%s', 'F_StateText(G.V.PhState)', 'F_StateCol(G.V.PhState)', 18)
    for i, (t, v) in enumerate((('Target', 'sTgt'), ('Actual', 'sAct'), ('Remaining', 'sRem'))):
        p.value(1024 + i * 184, 134, 180, t, '%s', 'G.V.' + v, 22)
    p.say(1024, 190, 546, 26, '%s', 'G.V.sExtra', size=14, c='dim')
    p.say(1024, 222, 546, 26, '%s', 'G.V.sCause', size=14, bold=True, c='warn')
    p.say(1024, 250, 546, 26, '%s', 'G.V.sRef', size=14, c='dim')
    ask = 'G.V.PhAsk'
    p.box(1022, 290, 550, 390, 'warn', show=ask + ' > 0')
    p.box(1026, 294, 542, 382, 'card', show=ask + ' > 0')
    p.say(1040, 304, 514, 28, 'Decision of the operator', size=18, bold=True, show=ask + ' > 0')
    p.say(1040, 334, 514, 46, '%s', 'G.V.sAsk', size=15, show=ask + ' > 0')
    four, acc = ask + ' = 4', '%s > 0 AND %s < 4' % (ask, ask)
    for i, (t, v) in enumerate((('At the hold', 'sHeld'), ('Scale now', 'sScale'), ('Difference', 'sDiff'))):
        p.say(1040 + i * 172, 392, 168, 20, t, size=13, c='dim', show=four)
        p.say(1040 + i * 172, 412, 168, 32, '%s', 'G.V.' + v, size=22, bold=True, show=four)
    p.key(1040, 466, 514, 56, 'The material is in the vessel', 'G.V.PhCmd := 10;', 18, show=four)
    p.say(1040, 526, 514, 22, 'It counts, and is booked as added in the hold.', size=13, c='dim', show=four)
    p.key(1040, 560, 514, 56, 'The scale is wrong', 'G.V.PhCmd := 11;', 18, show=four)
    p.say(1040, 620, 514, 22, 'The weight at the hold counts; the dose goes on by difference.', size=13, c='dim', show=four)
    p.say(1040, 646, 514, 22, 'After the answer: RESTART.', size=14, show=four)
    p.say(1040, 392, 514, 22, 'Reason for an ACCEPT', size=13, c='dim', show=acc)
    for i, t in enumerate(('within limits', 'corrected', 'test', 'other')):
        p.key(1040 + i * 130, 418, 124, 40, t, 'G.V.Reason := %d;' % (i + 1), 14, lit='G.V.Reason = %d' % (i + 1), show=acc)
    p.key(1040, 476, 514, 56, 'ACCEPT', 'G.V.PhCmd := 8;', 18, show=acc)
    p.say(1040, 540, 514, 22, 'or STOP / ABORT the batch', size=13, c='dim', show=acc)
    p.card(16, 706, 1568, 132, 'Batch')
    p.chip(110, 716, 300, 30, '%s', 'F_StateText(G.U.Proc.Ph.State)', 'F_StateCol(G.U.Proc.Ph.State)', 16)
    for i, t in enumerate(('HOLD', 'RESTART', 'STOP', 'ABORT', 'RESET')):
        if t in ('STOP', 'ABORT'):
            asks(p, t, None, 30 + i * 200, 762, 190, 60, 8 + 100 * (t == 'STOP'), 20)
        else:
            p.key(30 + i * 200, 762, 190, 60, t, 'G.U.Proc.Ph.OpCmd := %d;' % CMD[t], 20)
    p.key(1030, 762, 260, 60, 'Acknowledge', 'G.U.Proc.Ph.OpCmd := 7; G.U.Late.OpAck := TRUE; G.U.Full.OpAck := TRUE; G.V.PhCmd := 7;', 18, c=p.pick('G.U.Proc.Ph.AckNeeded OR G.U.Late.Alarm OR G.U.Full.Unack', 'button', 'warn'))
    p.say(1310, 768, 260, 24, 'These commands act on every', size=13, c='dim', show='NOT G.V.xOpen')
    p.say(1310, 790, 260, 24, 'phase of the batch', size=13, c='dim', show='NOT G.V.xOpen')
    # its own key: without a limit switch only a person can say that the weight is final, and an ACK of the batch does not say that
    p.key(1310, 762, 260, 60, 'Seen: valve is not shut', 'G.U.OpAlmAck := TRUE;', 18, show='G.V.xOpen', c='warn')
    p.done()


def report():
    p = D('Report', 1600, 850)
    p.card(16, 12, 400, 826, 'Batches, the newest first')
    p.key(30, 48, 372, 40, 'This batch, or the last one', 'G.V.OpRep := 0;', 14, lit='G.V.OpRep = 0')
    for i in range(1, 11):
        c = p.pick('G.V.OpRep = %d' % i, 'button', 'accent')
        e = p.text(30, 52 + i * 46, 372, 38, '%s', 'G.V.aList[%d]' % i, size=13, colour=p.col(c), ink=p.ink(c), show="G.V.aList[%d] <> ''" % i)
        e.add_input_action(p.v.input_action_factory.create_execute_st_code('G.V.OpRep := %d;' % i), InputActionEventType.OnMouseClick)
    p.say(30, 780, 372, 46, 'All batches: file batch_reports.csv in the folder of the controller', size=13, c='dim')
    p.say(30, 740, 372, 24, '%s', "CONCAT('The file cannot be written, error ', UDINT_TO_STRING(G.File.ErrId))", size=14, c='warn', show='G.File.Err')
    h = 'G.V.H.'
    p.card(430, 12, 1154, 110)
    p.say(444, 20, 700, 30, '%s', "SEL({0}Id = '', CONCAT({0}Id, CONCAT('  ', CONCAT({0}Rcp, CONCAT(', version ', INT_TO_STRING({0}Ver))))), 'No batch yet')".format(h), size=20, bold=True)
    p.chip(1330, 22, 240, 30, '%s', "SEL({0}Result = 0, F_StateText({0}Result), 'at work')".format(h), 'F_StateCol(SEL({0}Result = 0, {0}Result, 1))'.format(h), 15, show="%sId <> ''" % h)
    for i, (t, w, v) in enumerate((('Size', 110, "CONCAT(F_R(%sSize, 0), ' kg')" % h), ('Start', 190, h + 'Start_'), ('End', 190, h + 'End_'), ('Duration', 110, 'F_Dur(LREAL_TO_REAL(MAX({0}tEnd - {0}tStart, 0.0)))'.format(h)),
                                   ('Operator', 200, h + 'Oper'), ('In the vessel before the transfer', 240, "CONCAT(F_R(%sMass, 1), ' kg')" % h))):
        x = 444 + sum((110, 190, 190, 110, 200, 240)[:i])
        p.value(x, 62, w - 6, t, '%s', v, 15)
    p.card(430, 134, 1154, 460)
    table(p, 444, 142, (('', 34, '#', 'LEFT'), ('Phase', 180, '.sName', 'LEFT'), ('Target', 100, '.sTgt', 'RIGHT'), ('Actual', 100, '.sAct', 'RIGHT'), ('Deviation', 160, '.sDev', 'RIGHT'), ('Time', 76, '.sDur', 'RIGHT'),
                          ('Holds', 100, '.sHold', 'RIGHT'), ('Al. / cmd', 76, '.sCnt', 'RIGHT'), ('Remarks', 300, '.sNote', 'LEFT')), 'G.V.aRep[%d]', 12, 34, None, '.Phase > 0')
    p.card(430, 606, 330, 232, 'Raw material used')
    for i, m in enumerate(MAT, 1):
        p.say(444, 640 + i * 30 - 30, 170, 26, m['name'], size=14)
        p.say(616, 640 + i * 30 - 30, 130, 26, '%.2f kg', h + 'aCons[%d]' % i, size=15, bold=True, align='RIGHT')
    p.say(444, 746, 170, 20, 'total since the reset', size=12, c='dim')
    p.say(444, 768, 306, 24, '%s', 'G.V.sTot', size=13)
    p.key(444, 796, 160, 34, 'Totals to 0', 'G.U.OpTotRst := TRUE;', 13)
    p.card(774, 606, 810, 232, 'Answers of the operator')
    for i in range(1, 8):
        p.say(788, 612 + i * 27, 786, 24, '%s', 'G.V.aNote[%d]' % i, size=13, show="G.V.aNote[%d] <> ''" % i)
    p.done()


def log():
    p = D('Events', 1600, 850)
    p.card(16, 12, 1568, 826, 'Events, the newest first')
    p.say(330, 20, 900, 24, 'time of the plant since the first start', size=13, c='dim')
    table(p, 30, 50, (('Time', 130, '.sTime', 'LEFT'), ('From', 260, '.sSrc', 'LEFT'), ('What', 1150, '.sText', 'LEFT')), 'G.V.aLog[%d]', 20, 36, None, ".sText <> ''")
    p.done()


def trend(p):
    x0, y0, w, h = 90, 820, 1430, 680                        # the same numbers as in FB_BTREND
    p.card(16, 62, 1568, 826)
    for i, (t, f, v) in enumerate((('Weight, kg', '%s', "CONCAT(F_R(G.U.Sc.Kg, 1), ' kg')"), ('Temperature, degC', '%.1f degC', 'G.U.Temp.T0'), ('Set value, degC', '%.1f degC', 'G.U.Temp.SpU'))):
        x = 90 + i * 400
        p.box(x, 92, 30, 5, 'line%d' % (i + 1))
        p.say(x + 40, 82, 170, 24, t)
        p.say(x + 210, 80, 130, 28, f, v, size=17, bold=True)
    for i in range(0, 11, 2):
        y = y0 - i * h // 10
        p.box(x0, y, w, 1, 'line')
        p.say(30, y - 11, 52, 22, str(i * 100), size=13, c='line1', align='RIGHT')
        p.say(x0 + w + 6, y - 11, 40, 22, str(i * 10), size=13, c='line2')
    for i in range(5):
        x = x0 + i * w // 4
        p.box(x, y0 - h, 1, h, 'line')
        p.say(x - (0 if i == 0 else 40 if i < 4 else 80), y0 + 8, 80, 22, '%s', 'F_Dur(G.Trd.Span * %d.0 / 4.0)' % i, size=13, c='dim', align='LEFT' if i == 0 else 'HCENTER' if i < 4 else 'RIGHT')
    p.say(600, y0 + 32, 400, 22, 'time since START', size=13, c='dim', align='HCENTER')
    for i, v in enumerate(('pKg', 'pT', 'pSp'), 1):
        p.curve('G.Trd.' + v, '121', p.col('line%d' % i))


# ---------------------------------------------------------------------------------------------------------------- the pages of the browser
TOP = [('Process', 'Process'), ('Recipe', 'Recipe'), ('Sequence', 'Sequence'), ('Report', 'Report'), ('Trend', 'Trend'), ('Events', 'Log')]


def name(key, theme):
    return 'Main' if (key, theme) == ('Process', DARK) else 'P%s_%d' % (key, theme)


def top(key, theme):
    p = D(name(key, theme), 1600, 900, theme=theme)
    p.box(0, 0, 1600, 50, 'card')
    p.box(0, 49, 1600, 1, 'line')
    for i, (k, n) in enumerate(TOP):                         # nothing at x > 1420, y < 55: "Demo mode" is shown there without a licence
        c = 'accent' if k == key else 'button'
        p.goto(16 + i * 108, 8, 102, 34, n, name(k, theme), size=15, colour=p.col(c), ink=p.ink(c))
    p.chip(680, 8, 330, 34, '%s', "CONCAT(CONCAT(G.V.Name, ' '), F_StateText(G.U.Proc.Ph.State))", 'F_StateCol(G.U.Proc.Ph.State)', 15)
    p.goto(1020, 8, 270, 34, '%s', name('Sequence', theme), size=14, colour=p.col(p.pick('G.V.nTop > 0', 'button', 'warn')), ink=p.ink(p.pick('G.V.nTop > 0', 'button', 'warn')),
           var='G.V.sTop')
    twin = LIGHT if theme == DARK else DARK
    p.goto(1300, 8, 110, 34, 'Light' if theme == DARK else 'Dark', name(key, twin), size=15, colour=p.col('button'), ink=p.ink('button'))
    if key == 'Trend':
        trend(p)
    else:
        p.frame(0, 50, 1600, 850, [(key, {'nTheme': str(theme)})])
    p.done()


for n in [name(k, t) for t in (DARK, LIGHT) for k, _ in TOP]:
    if not one(n):
        app().create_visualobject(n)
make = [('Confirm', confirm), ('FpPhase', fp_phase), ('FpMotor', lambda: faceplate('FpMotor', 'LibMotor', 'Dev', 'motor')), ('FpVsd', lambda: faceplate('FpVsd', 'FB_VSD', 'Dev.M', 'motor')),
        ('FpValve', lambda: faceplate('FpValve', 'LibValve', 'Dev', 'valve')), ('FpCtlVlv', lambda: faceplate('FpCtlVlv', 'FB_CTLVALVE', 'Dev', 'ctl')), ('FpCtl', fp_temp), ('FpModel', fp_model),
        ('Process', process), ('Recipe', recipe), ('Sequence', sequence), ('Report', report), ('Events', log)]
for n, f in make:                                            # PAGES="Report Trend" ./build.sh load draws only these again, Top = all headers
    if not ONLY or n in ONLY:
        f()
for t in (DARK, LIGHT):
    for k, _ in TOP:
        if not ONLY or k in ONLY or 'Top' in ONLY:
            top(k, t)
