# faceplates.py - the pages inside the library DevLib: a symbol and a faceplate for each type (build.sh lib makes them with the library).
# Every page gets its device by reference (VAR_IN_OUT Dev), so all devices of a type share it. Both styles are the same page: nStyle picks the
# colours (LibColor). Everything has a colour expression, so what is made later lies on top.
FW, FH = 460, 690
INK, GREY = '#22272d', '#5d666f'
TYPES = {'Motor': 1, 'Valve': 2, 'Analog': 3, 'Pid': 4}


def col(n):
    return 'LibColor(%s, nStyle)' % n


class Lib(Page):
    """a page of the library; texts lie on the card colour unless another number is given"""

    def __init__(self, pr, name, w, h, dev, more='', bg=8):
        Page.__init__(self, name, w, h, '#ffffff', into=pr, declare='VAR_IN_OUT\n    Dev : %s;\n%sEND_VAR\nVAR_INPUT\n    nStyle : INT := 1;\n%sEND_VAR' % (
            dev, more if 'Txt' in more else '', more if 'Txt' not in more else ''))
        self.under = bg
        self.box(0, 0, w, h, bg)

    def box(self, x, y, w, h, c, line=None, radius=False, show=None):
        return self.rect(x, y, w, h, '#ffffff', line, radius, colour=col(c), show=show)

    def label(self, x, y, w, h, text, var=None, size=14, c=None, ink=None, **k):
        return self.text(x, y, w, h, text, var, size=size, colour=col(self.under if c is None else c), ink=ink, **k)

    def markers(self, x, y, marks):
        """letter boxes, a fixed place for each: (letters, condition, colour number)"""
        for i, (t, when, c) in enumerate(marks):
            w = 34 if t == 'MNT' else 20
            self.text(x + i * 23, y, w, 18, t, size=11, align='HCENTER', bold=True, colour=col(c), ink='LibInk(%s)' % c, line=INK, show=when)


MARKS = {'Motor': [('M', 'Dev.Mode = 1', 12), ('L', 'Dev.Mode = 3', 12), ('I', 'Dev.IlkAct', 5), ('S', 'Dev.Sim', 7), ('MNT', 'Dev.MaintDue', 7)],
         'Valve': [('M', 'Dev.Mode = 1', 12), ('I', 'Dev.IlkAct', 5), ('S', 'Dev.Sim', 7)],
         'Analog': [('S', 'Dev.Sim', 7), ('A', 'Dev.Supp', 12)],
         'Pid': [('M', 'Dev.Mode = 1', 12), ('C', 'Dev.Mode = 3', 12), ('T', 'Dev.Trk', 12), ('I', 'Dev.Forced', 5), ('S', 'Dev.Sim', 7)]}


# ---------------------------------------------------------------------------------------------------------------- symbols, 130 x 150
def symbol(pr, typ):
    p = Lib(pr, 'Sym' + typ, 130, 150, 'Lib' + typ, '    xFlash : BOOL;\n    sTag : STRING(12);\n    sName : STRING(8);\n    sNo : STRING(4);\n', bg=9)
    p.box(26, 22, 78, 78, 'SEL(Dev.Unack AND xFlash, 9, 4)', radius=True)                    # the ring of an alarm that nobody acknowledged
    p.box(30, 26, 70, 70, 9)
    if typ in ('Motor', 'Valve'):                            # the pipe goes through the symbol
        p.box(0, 57 if typ == 'Motor' else 70, 130, 8, 11)
    else:
        p.box(0, 60, 130, 2, 14)
    p.markers(6, 2, MARKS[typ])
    state = 'LibStateColor(Dev.Status, %s)' % ('TRUE' if typ == 'Valve' else 'FALSE')
    if typ == 'Motor':
        p.ellipse(39, 35, 52, 52, '#ffffff', INK, colour=col(state))
        p.polygon([(52, 46), (52, 76), (85, 61)], '#ffffff', INK, colour='SEL(Dev.Status.0 OR Dev.Status.1, LibColor(1, 1), DWORD#16#FFFFFFFF)')
        p.label(0, 122, 130, 22, '%s', 'LibMotorState(Dev.Tripped, Dev.FaultCode, Dev.FirstOut, Dev.Status)', size=11, align='HCENTER')
    if typ == 'Valve':
        p.box(64, 48, 3, 24, 11, INK)
        p.box(54, 32, 23, 16, 8, INK)
        p.polygon([(39, 60), (91, 88), (91, 60), (39, 88)], '#ffffff', INK, colour=col(state))
        p.label(0, 122, 130, 22, '%s', 'LibValveState(Dev.FaultCode, Dev.FirstOut, Dev.Status)', size=11, align='HCENTER')
    if typ in ('Analog', 'Pid'):
        p.ellipse(35, 31, 60, 60, '#ffffff', INK, colour=col(8))
        p.box(36, 61, 58, 1, 14)
        p.label(48, 40, 34, 18, '%s', 'sName', size=13, c=8, align='HCENTER', bold=True)
        p.label(48, 65, 34, 18, '%s', 'sNo', size=13, c=8, align='HCENTER')
    if typ == 'Analog':
        c = 'SEL(Dev.Bad OR Dev.HH OR Dev.LL, SEL(Dev.H OR Dev.L, 9, 5), 4)'
        p.text(25, 122, 80, 24, '%.1f %%', 'Dev.Pv', size=15, align='HCENTER', bold=True, colour=col(c), ink='LibInk(%s)' % c)
    if typ == 'Pid':
        p.label(0, 122, 130, 22, 'OUT %.1f %%', 'Dev.Out', size=13, align='HCENTER', bold=True)
    p.label(0, 100, 130, 22, '%s', 'sTag', size=15, align='HCENTER', bold=True)
    p.done()


# ------------------------------------------------------------------------------------------------------------------- faceplate tabs
class Tab(Lib):
    """the area under the tab buttons, 456 x 528; the bar at its top marks the button of this tab"""
    dy = 0

    def __init__(self, pr, typ, n):
        Lib.__init__(self, pr, 'Fp%s%d' % (typ, n), 456, 528, 'Lib' + typ, '    Txt : LibTexts;\n' if typ in ('Motor', 'Valve') else '')
        self.box(6 + (n - 1) * 111, 0, 108, 5, 1)
        self.dy = 8

    def place(self, x, y, w, h):
        return Lib.place(self, x, y + self.dy, w, h)

    def head(self, y, t):
        self.label(14, y, 420, 24, t, size=15, bold=True)

    def show(self, y, t, fmt, var):
        self.label(14, y, 210, 24, t, color=GREY)
        self.label(226, y, 218, 24, fmt, var, size=15, bold=True)

    def edit(self, y, t, pin, fmt='%.1f', unit=''):
        self.label(14, y, 252, 28, t)
        self.number(268, y, 110, 28, 'Dev.' + pin, fmt, size=15)
        self.label(386, y, 60, 28, unit, size=13, color=GREY)

    def keys(self, y, items):
        """(text, ST, condition that marks the button)"""
        w = (428 - 8 * (len(items) - 1)) // len(items)
        for i, (t, st, on) in enumerate(items):
            if on:
                self.box(11 + i * (w + 8), y - 3, w + 6, 46, 'SEL(%s, 8, 1)' % on)
            self.button(14 + i * (w + 8), y, w, 40, t, st, colour='DWORD#16#FFE2E6EB')

    def state(self, var, c):
        self.text(14, 4, 428, 34, '%s', var, size=16, align='HCENTER', bold=True, colour=col(c), ink='LibInk(%s)' % c, line=INK)

    def modes(self, y, items):
        self.head(y, 'Mode')
        self.keys(y + 28, [(t, 'Dev.OpMode := %d;' % n, 'Dev.OpMode = %d' % n) for n, t in items])

    def ilks(self, y, title, pins, first, bad, text):
        self.head(y, title)
        for i, pin in enumerate(pins):
            yy = y + 26 + i * 27
            self.box(16, yy + 3, 18, 18, 'SEL(Dev.%s, %d, 13)' % (pin, bad), INK)
            self.label(42, yy, 290, 24, '%s', 'Txt[%d]' % (text + i))
            if first:
                self.text(334, yy, 108, 22, 'FIRST CAUSE', size=12, bold=True, align='HCENTER', colour=col(4), ink='LibInk(4)', show='Dev.FirstOut = %d' % (first + i))


def yes(cond, a, b):
    return "SEL(%s, '%s', '%s')" % (cond, b, a)


def motor(pr):
    p = Tab(pr, 'Motor', 1)
    p.state('LibMotorState(Dev.Tripped, Dev.FaultCode, Dev.FirstOut, Dev.Status)', 'LibStateColor(Dev.Status, FALSE)')
    p.modes(48, [(0, 'Off'), (1, 'Manual'), (2, 'Auto')])
    p.head(132, 'Manual')
    p.keys(160, [('Start', 'Dev.OpStart := TRUE;', None), ('Stop', 'Dev.OpStop := TRUE;', None)])
    p.show(220, 'Mode in force', '%s', 'LibMode(Dev.Mode, 1)')
    p.show(248, 'Run command', '%s', yes('Dev.RunCmd', 'on', 'off'))
    p.show(276, 'Running feedback', '%s', yes('Dev.Running', 'on', 'off'))
    p.show(304, 'Start limit', '%s', yes('Dev.StartInh', 'reached', 'not reached'))
    p.show(332, 'Wait for a start, s', '%.0f', 'Dev.StartWait')
    p.done()
    p = Tab(pr, 'Motor', 2)
    p.ilks(0, 'Safety interlocks (trip, reset needed)', ['SafIlk%d' % i for i in range(1, 5)], 1, 4, 1)
    p.ilks(140, 'Process interlocks', ['PrcIlk%d' % i for i in range(1, 5)], 5, 5, 5)
    p.ilks(280, 'Start permissives', ['Perm%d' % i for i in range(1, 5)], 0, 5, 9)
    p.done()
    p = Tab(pr, 'Motor', 3)
    p.head(0, 'Supervision')
    p.edit(28, 'Feedback time at start and stop', 'FbTime', unit='s')
    p.edit(64, 'Feedback lost while running', 'FbLoss', unit='s')
    p.head(110, 'Start limit')
    p.edit(138, 'Starts in the window (0 = no limit)', 'MaxStarts', '%d')
    p.edit(174, 'Window', 'StartWin', '%.0f', 's')
    p.show(220, 'Fault', '%s', 'LibMotorText(Dev.FaultCode)')
    p.show(248, 'Trip', '%s', yes('Dev.Tripped', 'latched', 'none'))
    p.done()
    p = Tab(pr, 'Motor', 4)
    p.head(0, 'Counters')
    p.show(28, 'Run hours, total', '%.2f', 'Dev.RunHrs')
    p.show(56, 'Starts, total', '%d', 'Dev.Starts')
    p.show(84, 'Run hours since service', '%.2f', 'Dev.RunHrsSvc')
    p.show(112, 'Starts since service', '%d', 'Dev.StartsSvc')
    p.show(140, 'Maintenance', '%s', yes('Dev.MaintDue', 'DUE', 'not due'))
    p.head(184, 'Service interval, whichever comes first')
    p.edit(212, 'Run hours', 'MaintHrs', '%.0f', 'h')
    p.edit(248, 'Starts', 'MaintStarts', '%d')
    p.keys(300, [('Service done', 'Dev.OpSvcDone := TRUE;', None)])
    p.show(356, 'Wait for a start, s', '%.0f', 'Dev.StartWait')
    p.done()


def valve(pr):
    p = Tab(pr, 'Valve', 1)
    p.state('LibValveState(Dev.FaultCode, Dev.FirstOut, Dev.Status)', 'LibStateColor(Dev.Status, TRUE)')
    p.modes(48, [(1, 'Manual'), (2, 'Auto')])
    p.head(132, 'Manual')
    p.keys(160, [('Open', 'Dev.OpOpen := TRUE;', None), ('Close', 'Dev.OpClose := TRUE;', None)])
    p.show(220, 'Commanded position', '%s', yes('Dev.OpenCmd', 'open', 'closed'))
    p.show(248, 'Open limit switch', '%s', yes('Dev.ZSO', 'on', 'off'))
    p.show(276, 'Closed limit switch', '%s', yes('Dev.ZSC', 'on', 'off'))
    p.show(304, 'Solenoid', '%s', yes('Dev.Out', 'energised', 'off'))
    p.done()
    p = Tab(pr, 'Valve', 2)
    p.ilks(0, 'Interlocks to the fail position', ['Ilk%d' % i for i in range(1, 5)], 1, 5, 1)
    p.done()
    p = Tab(pr, 'Valve', 3)
    p.edit(4, 'Travel time supervision', 'TravTime', unit='s')
    p.show(44, 'Fault', '%s', 'LibValveText(Dev.FaultCode)')
    p.show(72, 'Fail position', '%s', yes('Dev.FailPos', 'open', 'closed'))
    p.done()


def analog(pr):
    p = Tab(pr, 'Analog', 1)
    p.state('LibAnalogState(Dev.Bad, Dev.HH, Dev.H, Dev.L, Dev.LL)', 'SEL(Dev.Bad OR Dev.HH OR Dev.LL, SEL(Dev.H OR Dev.L, 0, 5), 4)')
    p.label(14, 60, 270, 56, '%.1f', 'Dev.Pv', size=40, align='RIGHT', bold=True)
    p.label(296, 72, 100, 40, '%s', 'Dev.Unit', size=24)
    p.show(140, 'Raw signal, mA', '%.2f', 'Dev.Raw')
    p.show(168, 'Before the filter', '%.1f', 'Dev.PvMeas')
    p.show(196, 'Quality', '%s', yes('Dev.Bad', 'bad', 'good'))
    p.edit(240, 'Value in simulation', 'SimVal')
    p.done()
    p = Tab(pr, 'Analog', 2)
    for i, (t, k, u) in enumerate((('Raw at the low end', 'RawLo', 'mA'), ('Raw at the high end', 'RawHi', 'mA'), ('Value at the low end', 'EuLo', ''), ('Value at the high end', 'EuHi', ''),
                                   ('Bad below', 'BadLo', 'mA'), ('Bad above', 'BadHi', 'mA'), ('Bad delay', 'BadDly', 's'), ('Filter time', 'FiltT', 's'), ('Substitute value', 'SubstVal', ''))):
        p.edit(2 + i * 36, t, k, unit=u)
    p.edit(326, 'On bad: 0 hold, 1 substitute', 'SubstMode', '%d')
    p.done()
    p = Tab(pr, 'Analog', 3)
    for i, (t, k, on) in enumerate((('High-high', 'LimHH', 'HH'), ('High', 'LimH', 'H'), ('Low', 'LimL', 'L'), ('Low-low', 'LimLL', 'LL'))):
        p.box(2, 3 + i * 36, 8, 26, 'SEL(Dev.%s, 8, %d)' % (on, 4 if len(on) > 1 else 5))
        p.edit(2 + i * 36, t, k)
    p.edit(150, 'Hysteresis', 'Hyst')
    p.edit(186, 'Delay of high and low', 'DlyHL', unit='s')
    p.edit(222, 'Delay of HH and LL', 'DlyHHLL', unit='s')
    p.show(268, 'Alarms of this signal', '%s', yes('Dev.Supp', 'SUPPRESSED', 'in use'))
    p.keys(300, [('Suppress on / off', 'Dev.Supp := NOT Dev.Supp;', None)])
    p.done()


def pid(pr):
    p = Tab(pr, 'Pid', 1)
    p.state("SEL(Dev.Forced, SEL(Dev.Trk, SEL(Dev.AlmDev, SEL(Dev.AtLim, 'Normal', 'Output at its limit'), 'Deviation'), 'Tracking'), 'FORCED: bad measurement')",
            'SEL(Dev.Forced, SEL(Dev.Trk, SEL(Dev.AlmDev, SEL(Dev.AtLim, 0, 2), 5), 2), 4)')
    p.modes(48, [(1, 'Manual'), (2, 'Auto'), (3, 'Cascade')])
    for i, (t, k) in enumerate((('Measured', 'PvUsed'), ('Set value in force', 'Sp'), ('Output, %', 'Out'))):
        p.show(140 + i * 32, t, '%.1f', 'Dev.' + k)
        for j in range(12):                                  # a bar of twelve parts
            p.box(322 + j * 10, 144 + i * 32, 9, 16, 'SEL(Dev.%s > %.1f, 9, %d)' % (k, j * 100 / 12.0 + 0.5, (7, 11, 1)[i]))
    p.edit(250, 'Set value (Auto)', 'OpSp')
    p.edit(288, 'Output (Manual)', 'OpOut', unit='%')
    p.show(330, 'Error, % of span', '%.1f', 'Dev.Err')
    p.text(16, 368, 300, 20, 'External value is no number', size=12, align='HCENTER', colour=col(5), show='Dev.ExtBad')
    p.done()
    p = Tab(pr, 'Pid', 2)
    for i, (t, k, f, u) in enumerate((('Gain Kp', 'Kp', '%.2f', ''), ('Integral time (0 = none)', 'Ti', '%.0f', 's'), ('Derivative time', 'Td', '%.1f', 's'), ('Set value ramp (0 = none)', 'SpRate', '%.1f', '/min'))):
        p.edit(2 + i * 36, t, k, f, u)
    p.show(150, 'Direction', '%s', yes('Dev.Dir', 'direct', 'reverse'))
    p.done()
    p = Tab(pr, 'Pid', 3)
    for i, (t, k, u) in enumerate((('Set value, lowest', 'SpLo', ''), ('Set value, highest', 'SpHi', ''), ('Output, lowest', 'OutLo', '%'), ('Output, highest', 'OutHi', '%'), ('Safe output', 'SafeOut', '%'),
                                   ('Deviation alarm', 'DevLim', '%'), ('Deviation delay', 'DevDly', 's'))):
        p.edit(2 + i * 36, t, k, unit=u)
    p.edit(254, 'On bad: 0 hold, 1 safe output', 'BadAct', '%d')
    p.done()


# ------------------------------------------------------------------------------------------------------------------- the shells
def shell(pr, typ, tabs):
    ilk = typ in ('Motor', 'Valve')
    p = Lib.__new__(Lib)                                     # it declares more than a tab, so it is made here in full
    Page.__init__(p, 'Fp' + typ, FW, FH, '#ffffff', into=pr, declare='VAR_IN_OUT\n    Dev : Lib%s;\n%sEND_VAR\nVAR_INPUT\n    nStyle : INT := 1;\n'
                  '    xFlash : BOOL;\n    sTag : STRING(12);\n    sDesc : STRING(40);\nEND_VAR' % (typ, '    Txt : LibTexts;\n' if ilk else ''))
    p.under = 8
    p.box(0, 0, FW, FH, 8, INK)
    p.label(12, 6, 90, 32, '%s', 'sTag', size=22, bold=True)
    p.label(106, 10, 300, 26, '%s', 'sDesc', size=13, color=GREY)
    p.markers(12, 46, MARKS[typ])
    p.text(158, 45, 140, 20, 'Not acknowledged', size=12, align='HCENTER', colour=col('SEL(xFlash, 8, 4)'), ink='LibInk(SEL(xFlash, 8, 4))', show='Dev.Unack')
    p.text(306, 45, 140, 20, 'Parameter limited', size=12, align='HCENTER', colour=col(5), show='Dev.ParLim')
    par = {'Dev': 'Dev', 'nStyle': 'nStyle'}
    if ilk:
        par['Txt'] = 'Txt'
    f = p.frame(2, 106, 456, 528, [('Fp%s%d' % (typ, i + 1), par) for i in range(len(tabs))])
    for i, t in enumerate(tabs):                             # the tab is a matter of the browser: no variable in the PLC
        p.switch(p.button(8 + i * 111, 76, 108, 28, t, None, size=13, colour='DWORD#16#FFE2E6EB'), f, i)
    p.button(14, FH - 46, 136, 36, 'Reset', 'Dev.OpReset := TRUE;', colour='DWORD#16#FFE2E6EB')
    p.button(162, FH - 46, 136, 36, 'Acknowledge', 'Dev.OpAck := TRUE;', colour='DWORD#16#FFE2E6EB')
    p.button(310, FH - 46, 136, 36, 'Simulation', 'Dev.Sim := NOT Dev.Sim;', colour='DWORD#16#FFE2E6EB')
    p.done()


def faceplates(pr):
    for t in ('Motor', 'Valve', 'Analog', 'Pid'):
        symbol(pr, t)
    motor(pr)
    valve(pr)
    analog(pr)
    pid(pr)
    shell(pr, 'Motor', ['Operation', 'Interlocks', 'Alarms', 'Maintenance'])
    shell(pr, 'Valve', ['Operation', 'Interlocks', 'Alarms'])
    shell(pr, 'Analog', ['Operation', 'Signal', 'Limits'])
    shell(pr, 'Pid', ['Operation', 'Tuning', 'Limits'])
    e = Page('FpNone', FW, FH, '#ffffff', into=pr, declare='VAR_INPUT\n    nStyle : INT := 1;\nEND_VAR')
    e.rect(0, 0, FW, FH, '#ffffff', colour='LibColor(9, nStyle)')
    e.text(0, 300, FW, 30, 'Click a symbol to open its faceplate', size=15, align='HCENTER', color=GREY, colour='LibColor(9, nStyle)')
    e.done()


make_library(FILES, 'DevLib', '1.0.4.0', visu=faceplates)
