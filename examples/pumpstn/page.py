# page.py - the operator pages: build.sh load. COL, STATIONS and LEVELS are put above this text by gen.py.
# Every colour is an expression, F_Col(number, nTheme): one drawing serves all stations and all styles (themes.json: 1 high performance, 2 light, 3 dark).
# Each page exists once for the dark and once for the light style; the button in the header changes to its twin, only in this browser.
DARK, LIGHT = 3, 2
WX, WY, WW, PX = 130, 130, 470, 180                          # the well: left, top (3.0 m), width, pixels a metre
FLOOR = WY + 3 * PX


class D(Page):
    """a page whose colours follow its parameter nTheme, or a page without parameters in one fixed style"""

    def __init__(self, name, w, h, declare='', theme=None):
        self.nt = str(theme or 'nTheme')
        if not theme and one(name):
            one(name).remove()                               # an old one keeps its old parameters
        Page.__init__(self, name, w, h, '#808080', declare=None if theme else declare + 'VAR_INPUT\n    nTheme : INT := 3;\nEND_VAR')
        self.box(0, 0, w, h, 'page')

    def col(self, c):
        return 'F_Col(%s, %s)' % (COL.index(c) if c in COL else c, self.nt)

    def ink(self, c):
        return 'F_Ink(%s, %s)' % (COL.index(c) if c in COL else c, self.nt)

    def entry(self, x, y, w, h, var, fmt='%.1f'):
        """a number that a click opens for entry"""
        self.box(x - 1, y - 1, w + 2, h + 2, 'dim')
        e = self.say(x, y, w, h, fmt, var, size=16, on='air', align='RIGHT')
        e.add_input_action(self.v.input_action_factory.create_write_variable_default(), InputActionEventType.OnMouseClick)
        return e

    def box(self, x, y, w, h, c, show=None, radius=False):
        return self.rect(x, y, w, h, '#808080', radius=radius, colour=self.col(c), show=show)

    def card(self, x, y, w, h):
        self.box(x, y, w, h, 'line')
        return self.box(x + 1, y + 1, w - 2, h - 2, 'card')

    def say(self, x, y, w, h, t, var=None, size=15, on='card', c='ink', **k):
        return self.text(x, y, w, h, t, var, size=size, colour=self.col(on), ink=self.col(c), **k)

    def chip(self, x, y, w, h, t, var, c, size=15, show=None):
        """a field in a colour that means something, with letters that can be read on it"""
        return self.text(x, y, w, h, t, var, size=size, bold=True, align='HCENTER', colour=self.col(c), ink=self.ink(c), show=show)

    def key(self, x, y, w, h, t, st, size=14, lit=None, var=None):
        """a button; lit: BOOL expression, then it has the accent colour"""
        c = 'button' if not lit else 'SEL(%s, %d, %d)' % (lit, COL.index('button'), COL.index('accent'))
        return self.button(x, y, w, h, t, st, size=size, colour=self.col(c), ink=self.ink(c), var=var)

    def shape(self, kind, points, c, show=None):
        return self.polygon(points, '#808080', colour=self.col(c), show=show) if kind == 'poly' else self.ellipse(*points, fill='#808080', colour=self.col(c), show=show)

    def value(self, x, y, w, t, fmt, var, on='card', size=17):
        self.say(x, y, w, 20, t, size=13, on=on, c='dim')
        self.say(x, y + 19, w, 26, fmt, var, size=size, on=on, bold=True)

    def bar(self, x, y, w, h, var, top, c, marks=()):
        """a horizontal bar from 0 to top"""
        self.box(x, y, w, h, 'line')
        self.move(self.box(x, y, w, h, c), right='REAL_TO_INT((LIMIT(0.0, %s, %s) / %s - 1.0) * %d.0)' % (var, top, top, w))
        for m in marks:
            if isinstance(m, str):
                self.move(self.box(x, y - 4, 2, h + 8, 'ink'), x='REAL_TO_INT(LIMIT(0.0, %s, %s) / %s * %d.0)' % (m, top, top, w))
            else:
                self.box(x + int(m * w / float(top)), y - 4, 2, h + 8, 'ink')


# ---------------------------------------------------------------------------------------------------------------- the pump faceplate, one for all pumps
def faceplate():
    p = D('FpPump', 460, 790, 'VAR_IN_OUT\n    Pump : FB_Pump;\n    Io : ST_PumpIn;\nEND_VAR\nVAR_INPUT\n    sTag : STRING(30);\nEND_VAR\n')
    p.card(0, 0, 460, 790)
    p.say(14, 8, 300, 34, '%s', 'sTag', size=22, bold=True)
    p.say(300, 14, 146, 24, '%s', "SEL(Pump.Vsd, 'fixed speed', 'speed converter')", c='dim', align='RIGHT')
    p.chip(14, 48, 432, 38, '%s', 'F_PumpText(Pump)', 'F_PumpColor(Pump.State)', size=18)
    for i, (t, m) in enumerate((('Off', 0), ('Manual', 1), ('Auto', 2))):
        p.key(14 + i * 146, 98, 140, 38, t, 'Pump.OpMode := %d;' % m, 16, lit='Pump.OpMode = %d' % m)
    p.key(14, 144, 140, 38, 'Start', 'Pump.OpStart := TRUE;', 16)
    p.key(160, 144, 140, 38, 'Stop', 'Pump.OpStop := TRUE;', 16)
    p.key(306, 144, 140, 38, 'Reset faults', 'Pump.OpReset := TRUE;', 15)
    p.say(14, 192, 200, 28, 'Manual speed, %', c='dim')
    p.entry(306, 190, 140, 30, 'Pump.ManSpd')
    p.say(14, 236, 140, 24, 'Speed', c='dim')
    p.say(306, 234, 140, 28, '%.0f %%', 'Pump.SpdNow', size=19, bold=True, align='RIGHT')
    p.bar(14, 266, 432, 16, 'Pump.SpdNow', '100.0', 'SEL(Pump.Run, 8, 9)', ('Pump.NMin',))
    p.say(14, 290, 432, 20, 'mark: lowest speed %.1f %% keeps the rising main clean', 'Pump.NMin', size=12, c='dim')
    for i, (t, f, v) in enumerate((('Current', '%.1f A', 'Pump.Cur'), ('Power', '%.1f kW', 'Pump.Kw'), ('Run hours', '%.1f h', 'Pump.Hours'),
                                   ('Starts, this hour', '%d', 'Pump.StartsH'), ('Starts, today', '%d', 'Pump.StartsDay'), ('Starts, total', '%d', 'Pump.Starts'),
                                   ('Pumped', '%.0f m3', 'Pump.M3'), ('Energy', '%.0f kWh', 'Pump.Kwh'), ('Cleanings, 30 min / all', '%s', "CONCAT(INT_TO_STRING(Pump.Cleans), CONCAT(' / ', DINT_TO_STRING(Pump.CleanTot)))"))):
        p.value(14 + i % 3 * 146, 322 + i // 3 * 56, 142, t, f, v)
    p.say(14, 498, 200, 24, 'Capacity', c='dim')
    p.say(200, 496, 246, 28, '%s', "SEL(Pump.CapBase > 0.0, 'learning the baseline', CONCAT(DINT_TO_STRING(REAL_TO_DINT(Pump.CapPct)), ' % of baseline'))", size=16, bold=True, align='RIGHT')
    p.bar(14, 530, 432, 16, 'Pump.CapPct', '110.0', 'SEL(Pump.CapAlm, SEL(Pump.CapWarn, 9, 14), 13)', (75, 85, 100))
    for x, t in ((75, '-25 %'), (85, '-15 %'), (100, '100')):
        p.say(14 + x * 432 // 110 - 22, 552, 44, 18, t, size=11, c='dim', align='HCENTER')
    p.say(14, 574, 280, 22, 'now %.1f l/s', 'Pump.CapNow', size=14)
    p.say(160, 574, 140, 22, 'baseline %.1f l/s', 'Pump.CapBase', size=14)
    p.key(306, 572, 140, 28, 'New baseline', 'Pump.OpBase := TRUE;', 13)
    p.say(14, 616, 300, 22, 'Alarms of this pump', c='dim')
    for i, (t, q, c) in enumerate((('Drive', 'Pump.Fault AND Pump.FaultCode <> 4', 12), ('Thermal', 'Pump.ThermLock OR Pump.Fault AND Pump.FaultCode = 4', 12), ('Blocked', 'Pump.Blocked', 12),
                                   ('Dry run', 'Pump.DryLock OR Pump.DryWait > 0.0', 13), ('Capacity', 'Pump.CapWarn', 13), ('Seal leak', 'Io.Seal', 14),
                                   ('Start limit', 'Pump.StartInh', 14), ('Signal', 'Pump.SigBad', 13))):
        c = 'SEL(%s, %d, %d)' % (q, COL.index('button'), c)
        p.chip(14 + i % 4 * 110, 642 + i // 4 * 42, 102, 34, t, None, c, size=13)
    p.done()


def settings():
    p = D('FpSet', 460, 790, 'VAR_IN_OUT\n    Sta : FB_Station;\nEND_VAR\n')
    p.card(0, 0, 460, 790)
    p.say(14, 8, 400, 34, 'Set values', size=22, bold=True)
    for i, (t, v, f) in enumerate((('Stop, m', 'Stop', '%.2f'), ('Level controller, m', 'SetL', '%.2f'), ('Start duty, m', 'StartD', '%.2f'), ('Start assist, m', 'StartA', '%.2f'),
                                   ('Start second assist, m', 'StartA2', '%.2f'), ('High level alarm, m', 'HighL', '%.2f'), ('Controller gain, % per m', 'Kp', '%.0f'),
                                   ('Controller Ti, s', 'Ti', '%.0f'), ('Starts an hour, each pump', 'MaxStarts', '%.0f'), ('Shortest run, s', 'MinRun', '%.0f'),
                                   ('Shortest rest, s', 'MinRest', '%.0f'), ('Daily pump-down at, h', 'PdHour', '%.1f'), ('Flush after slow hours', 'FlushH', '%.1f'))):
        p.say(14, 54 + i * 40, 270, 28, t)
        p.entry(306, 52 + i * 40, 140, 32, 'Sta.P_Set.' + v, f)
    p.say(14, 584, 432, 44, 'A value outside its limits or in a wrong order is refused: the old one comes back.', size=12, c='dim')
    p.say(14, 640, 200, 28, 'Order of the pumps')
    p.key(220, 638, 110, 34, 'In turn', 'Sta.ByHours := FALSE;', lit='NOT Sta.ByHours')
    p.key(336, 638, 110, 34, 'By hours', 'Sta.ByHours := TRUE;', lit='Sta.ByHours')
    p.say(14, 684, 200, 28, 'Electricity tariff')
    p.key(220, 682, 110, 34, 'Ignore', 'Sta.TariffOn := FALSE;', lit='NOT Sta.TariffOn')
    p.key(336, 682, 110, 34, 'Use', 'Sta.TariffOn := TRUE;', lit='Sta.TariffOn')
    p.done()


def model():
    p = D('FpModel', 460, 790, 'VAR_IN_OUT\n    Hk : ST_Hk;\nEND_VAR\n')
    p.card(0, 0, 460, 790)
    p.say(14, 8, 400, 34, 'Plant model: faults', size=22, bold=True)
    p.say(14, 42, 432, 22, 'For the bench only. A real station has no such page.', size=13, c='dim')
    a = [('Storm, once', 'Hk.Storm', 'Hk.Storm := TRUE;'), ('Mains failure', 'Hk.Mains', None), ('Generator fails', 'Hk.NoGen', None), ('No voltage at the pumps', 'Hk.Volt', None),
         ('Transmitter frozen', 'Hk.LtMode = 1', 'Hk.LtMode := SEL(Hk.LtMode = 1, 1, 0);'), ('Transmitter 3.0 mA', 'Hk.LtMode = 2', 'Hk.LtMode := SEL(Hk.LtMode = 2, 2, 0);'),
         ('High float hangs', 'Hk.HighFloat = 1', 'Hk.HighFloat := 1 - Hk.HighFloat;'), ('Low float: broken wire', 'Hk.LowWire', None),
         ('Flow meter reads 0', 'Hk.Meter0', None), ('Flow meter fault', 'Hk.MeterErr', None)]
    for i in (1, 2, 3):
        a += [('Pump0%d blocked' % i, 'Hk.Rag[%d] > 0.0' % i, 'Hk.Rag[%d] := SEL(Hk.Rag[%d] > 0.0, REAL#1.0, REAL#0.0); Hk.RagStick[%d] := Hk.Rag[%d] > 0.0;' % (i, i, i, i)),
              ('Pump0%d thermal trip' % i, 'Hk.Therm[%d]' % i, None), ('Pump0%d seal leak' % i, 'Hk.Seal[%d]' % i, None), ('Pump0%d no feedback' % i, 'Hk.NoFb[%d]' % i, None)]
    for i, (t, q, st) in enumerate(a):
        p.key(14 + i % 2 * 220, 76 + i // 2 * 48, 212, 40, t, st or '%s := NOT %s;' % (q, q), lit=q)
    p.done()


# ---------------------------------------------------------------------------------------------------------------- the station picture, one for all stations
def station():
    p = D('Station', 1600, 850, 'VAR_IN_OUT\n    Sta : FB_Station;\n    Hk : ST_Hk;\nEND_VAR\nVAR_INPUT\n    sName : STRING(20);\n    sTo : STRING(30);\nEND_VAR\n')
    air = 'air'
    p.say(16, 10, 150, 36, '%s', 'sName', size=22, on='page', bold=True)
    p.chip(180, 10, 560, 34, '%s', 'F_StationText(Sta)', 'F_StationColor(Sta)', size=16)
    # rising main and what is measured on it
    p.box(214, 88, 896, 10, 'SEL(Sta.Flow > 2.0, 6, 7)')
    for i in range(6):
        x = 520 + i * 90
        p.move(p.shape('poly', [(x, 87), (x + 12, 93), (x, 99)], 'ink', show='Sta.Flow > 2.0'), x='G.nPhase * 3 / 2')
    p.say(760, 56, 170, 26, 'Flow %.1f l/s', 'Sta.Flow', size=16, on='page', bold=True)
    p.say(935, 56, 175, 26, '%.0f kPa', 'Sta.Press', size=16, on='page', bold=True)
    p.say(910, 100, 200, 20, '%s', 'sTo', size=13, on='page', c='dim', align='RIGHT')
    # the well in section
    p.box(WX - 12, WY - 4, 12, 3 * PX + 16, 'wall')
    p.box(WX + WW, WY - 4, 12, 3 * PX + 16, 'wall')
    p.box(WX - 12, FLOOR, WW + 24, 12, 'wall')
    p.box(WX, WY, WW, 3 * PX, air)
    p.move(p.box(WX, WY, WW, 3 * PX, 'water'), top='F_Down(Sta.L)')
    p.box(WX - 12, WY - 6, WW + 24, 7, 'wall')
    # inlet sewer and overflow
    y = WY + int((3 - LEVELS['sewer_invert']) * PX)
    p.box(14, y - 20, WX - 14, 20, 'pipe')
    for i in range(1):
        p.move(p.shape('poly', [(30, y - 16), (42, y - 10), (30, y - 4)], 'ink', show='Sta.Inflow > 0.5'), x='G.nPhase')
    p.say(12, y + 4, 104, 18, 'Inlet', size=13, on='page', c='dim')
    p.say(12, y + 22, 104, 24, '%.1f l/s', 'Sta.Inflow', size=16, on='page', bold=True)
    y = WY + int((3 - LEVELS['weir_crest']) * PX)
    p.box(14, y - 14, WX - 14, 14, 'SEL(Sta.Io.Ovf, 6, 12)')
    p.say(12, y - 34, 104, 18, 'Overflow', size=13, on='page', c='dim')
    # levels as marks beside the well; the set values move with their value
    for t, v, c in (('Weir', '%.2f' % LEVELS['weir_crest'], 12), ('High float', '%.2f' % LEVELS['high_float'], 13), ('High level', 'Sta.P_Set.HighL', 13), ('2nd assist', 'Sta.P_Set.StartA2', 3),
                    ('Assist', 'Sta.P_Set.StartA', 3), ('Duty', 'Sta.P_Set.StartD', 3), ('Control', 'Sta.P_Set.SetL', 16), ('Stop', 'Sta.P_Set.Stop', 3), ('Low float', '%.2f' % LEVELS['low_float'], 13)):
        dy = 'F_Down(%s)' % v
        p.move(p.box(WX + WW - 14, WY - 1, 36, 3, str(c)), y=dy)
        p.move(p.say(WX + WW + 26, WY - 10, 44, 20, '%.2f', v if 'Sta' in v else 'REAL#' + v, size=14, on='page', bold=True), y=dy)
        p.move(p.say(WX + WW + 70, WY - 10, 70, 20, t, size=12, on='page', c='dim'), y=dy)
    # pumps, risers, check valves
    symbols = {}
    for i in (1, 2, 3):
        q, x = 'Sta.P[%d]' % i, WX + 90 * i + (i - 1) * 40
        on = '(%s.Run AND NOT %s.Cmd.Rev)' % (q, q)
        p.box(x - 5, 98, 10, FLOOR - 40 - 98, 'SEL(%s, 6, 7)' % on)
        for k in range(3):
            y = 560 - k * 120
            p.move(p.shape('poly', [(x - 5, y), (x + 5, y), (x, y - 11)], 'ink', show=on), y='-(G.nPhase * 2)')
        p.shape('poly', [(x - 11, 121), (x + 11, 121), (x, 103)], 'SEL(%s, 8, 7)' % on)
        p.box(x - 12, 101, 24, 3, 'ink')
        p.shape('ell', (x - 31, FLOOR - 69, 62, 62), 'ink')
        symbols[i] = [p.shape('ell', (x - 29, FLOOR - 67, 58, 58), 'F_PumpColor(%s.State)' % q),
                      p.polygon([(x - 17, FLOOR - 28), (x + 17, FLOOR - 28), (x, FLOOR - 60)], '#808080', colour=p.ink('F_PumpColor(%s.State)' % q))]
        p.say(x - 45, FLOOR + 14, 90, 20, 'Pump0%d' % i, size=14, on='page', bold=True, align='HCENTER')
    # the two floats on their cables: hanging, or lifted and tilted
    for x, lev, up, bad in ((WX + 34, LEVELS['high_float'], 'Sta.Io.HighFloat', 'Sta.Io.HighFloat'), (WX + WW - 34, LEVELS['low_float'], 'Sta.Io.LowOk', 'NOT Sta.Io.LowOk')):
        y = WY + int((3 - lev) * PX)
        p.box(x - 1, WY, 2, y - WY - 8, 'ink')
        p.shape('ell', (x - 9, y - 10, 18, 28), 'SEL(%s, 4, 13)' % bad, show='NOT ' + up)
        p.shape('ell', (x - 3, y - 17, 30, 18), 'SEL(%s, 4, 13)' % bad, show=up)
    p.chip(WX + 236, WY + 10, 92, 34, '%.2f m', 'Sta.L', 'SEL(Sta.LtOk, 12, 1)', size=19)
    # pump cards
    refs = [('FpPump', {'Pump': 'Sta.P[%d]' % i, 'Io': 'Sta.Io.P[%d]' % i, 'nTheme': 'nTheme', 'sTag': "CONCAT(sName, '  Pump0%d')" % i}) for i in (1, 2, 3)]
    refs += [('FpSet', {'Sta': 'Sta', 'nTheme': 'nTheme'}), ('FpModel', {'Hk': 'Hk', 'nTheme': 'nTheme'})]
    face = p.frame(1130, 52, 460, 790, refs)
    for i, t in enumerate(('Pump01', 'Pump02', 'Pump03', 'Set values', 'Model')):
        p.switch(p.key(1130 + i * 93, 10, 88, 34, t, None, 13), face, i)
    for i in (1, 2, 3):
        q, y = 'Sta.P[%d]' % i, 130 + (i - 1) * 186
        p.card(760, y, 350, 176)
        p.say(772, y + 6, 100, 28, 'Pump0%d' % i, size=18, bold=True)
        p.say(880, y + 10, 142, 22, '%s', 'F_ModeText(%s.OpMode)' % q, c='dim', align='RIGHT')
        p.chip(772, y + 38, 326, 30, '%s', 'F_PumpText(%s)' % q, 'F_PumpColor(%s.State)' % q)
        p.say(772, y + 76, 100, 22, 'Speed', size=13, c='dim')
        p.say(998, y + 74, 100, 24, '%.0f %%', q + '.SpdNow', bold=True, align='RIGHT')
        p.bar(840, y + 82, 160, 10, q + '.SpdNow', '100.0', 'SEL(%s.Run, 8, 9)' % q, (q + '.NMin',))
        for k, (t, f, v) in enumerate((('Current', '%.1f A', 'Cur'), ('Run hours', '%.1f h', 'Hours'), ('Starts, hour', '%d', 'StartsH'), ('Capacity', '%s', None))):
            p.value(772 + k * 83, y + 112, 80, t, f, q + '.' + v if v else "SEL(%s.CapBase > 0.0, '--', CONCAT(DINT_TO_STRING(REAL_TO_DINT(%s.CapPct)), ' %%'))" % (q, q), size=15)
        p.switch(p.key(1032, y + 7, 66, 26, 'Open', None, 13), face, i - 1)
        for e in symbols[i]:                                 # a click on the pump opens it too
            p.switch(e, face, i - 1)
    # supply, balance, station buttons
    y = 746
    p.card(16, y, 1094, 96)
    for i, (t, q, c) in enumerate((('Mains', 'Sta.Io.Mains', 13), ('Generator', 'Sta.Io.Gen', 0), ('Voltage', 'Sta.Io.Volt', 13))):
        p.chip(28, y + 9 + i * 27, 104, 23, t, None, ('SEL(%s, 13, 9)' if c else 'SEL(%s, 8, 9)') % q, size=13)
    for i, (t, f, v) in enumerate((('Pumped today', '%.0f m3', 'Today.M3'), ('Yesterday', '%.0f m3', 'Yesterday.M3'), ('kWh per m3', '%.3f', 'KwhM3'), ('Overflow today', '%.1f m3', 'Today.OvfM3'),
                                   ('Lowest speed', '%.1f %%', 'NMin'), ('Alarms', '%d', 'nAlm'))):
        p.value(150 + i * 118, y + 24, 114, t, f, 'Sta.' + v, size=16)
    p.key(866, y + 12, 114, 34, 'Reset station', 'Sta.OpReset := TRUE;')
    p.key(986, y + 12, 114, 34, 'Acknowledge', 'Sta.OpAck := TRUE;')
    p.say(866, y + 52, 234, 34, 'Reset: clears faults whose cause is gone', size=11, c='dim')
    p.done()


# ---------------------------------------------------------------------------------------------------------------- the pages of the browser: header + content
N = len(STATIONS)
TOP = [('Net', 'Network')] + [('Sta%d' % (i + 1), n) for i, n in enumerate(STATIONS)] + [('Kpi', 'Figures'), ('Trend', 'Trends'), ('Alarm', 'Alarms')]


def name(key, theme):
    return 'Main' if (key, theme) == (TOP[0][0], DARK) else '%s_%d' % (key, theme)


def table(p, x, y, w, lines, rows=1):
    """lines of the alarm list"""
    for i in range(1, lines + 1):
        q, v = 'G.Alarms.aLine[%d]' % i, y + (i - 1) * 34
        on = q + '.Prio > 0'
        p.chip(x, v + 3, 44, 26, '%d', q + '.Prio', '11 + MAX(%s.Prio, 1)' % q, size=14, show=on)
        p.say(x + 60, v + 5, 130, 24, '%s', q + '.Came', on='card', show=on)
        p.say(x + 200, v + 5, 100, 24, '%s', q + '.Station', on='card', show=on)
        p.say(x + 310, v + 5, 440, 24, '%s', q + '.Text', on='card', bold=True, show=on)
        p.say(x + 770, v + 5, 240, 24, '%s', "CONCAT(SEL({0}.Act, 'gone', 'active'), SEL({0}.Unack, '', ', not acknowledged'))".format(q), on='card', c='dim', show=on)


def ack():
    return ' '.join('G.Sta[%d].OpAck := TRUE; G.Link[%d].OpAck := TRUE;' % (n, n) for n in range(1, N + 1))


def network(p, theme):
    TW, GAP, Y = 384, 86, 76
    for n in range(1, N + 1):
        q, x = 'G.Link[%d]' % n, 24 + (n - 1) * (TW + GAP)
        rx = q + '.Rx'
        ink = 'SEL(%s.Stale, 3, 4)' % q                      # old values are grey
        flows = '%s.Flow > 2.0 AND NOT %s.Stale' % (rx, q)
        # the main to the next one
        p.box(x + TW, Y + 251, GAP, 10, 'SEL(%s, 6, 7)' % flows)
        p.move(p.shape('poly', [(x + TW + 6, Y + 250), (x + TW + 18, Y + 256), (x + TW + 6, Y + 262)], 'ink', show=flows), x='G.nPhase')
        p.card(x, Y, TW, 500)
        p.say(x + 16, Y + 10, 180, 34, STATIONS[n - 1], size=22, bold=True)
        p.goto(x + TW - 104, Y + 12, 90, 34, 'Open', name('Sta%d' % n, theme), size=15, colour=p.col('button'), ink=p.ink('button'))
        p.chip(x + 16, Y + 56, TW - 32, 34, '%s', "SEL(%s.Stale, %s.Text, 'NO DATA: these values are old')" % (q, rx), 'SEL(%s.Stale, %s.Color, 11)' % (q, rx), size=15)
        # the well
        wx, wy, px = x + 28, Y + 120, 90
        p.box(wx - 6, wy, 6, 3 * px + 6, 'wall')
        p.box(wx + 110, wy, 6, 3 * px + 6, 'wall')
        p.box(wx - 6, wy + 3 * px, 122, 6, 'wall')
        p.box(wx, wy, 110, 3 * px, 'air')
        p.move(p.box(wx, wy, 110, 3 * px, 'SEL(%s.Stale, 5, 11)' % q), top='F_Down(%s.L) / 2' % rx)
        for v, c in ((LEVELS['weir_crest'], 12), ('G.Sta[%d].P_Set.HighL' % n, 13), ('G.Sta[%d].P_Set.StartD' % n, 3), ('G.Sta[%d].P_Set.Stop' % n, 3)):
            p.move(p.box(wx + 104, wy - 1, 18, 3, str(c)), y='F_Down(%s) / 2' % v)
        p.say(wx - 6, wy + 3 * px + 12, 122, 32, '%.2f m', rx + '.L', size=20, bold=True, c=ink, align='HCENTER')
        for k, (t, f, v) in enumerate((('Flow', '%.1f l/s', 'Flow'), ('Inflow', '%.1f l/s', 'Inflow'), ('Pressure', '%.0f kPa', 'Press'), ('Pumped today', '%.0f m3', 'Today.M3'))):
            p.say(x + 176, Y + 120 + k * 50, 190, 20, t, size=13, c='dim')
            p.say(x + 176, Y + 138 + k * 50, 190, 28, f, rx + '.' + v, size=18, bold=True, c=ink)
        for i in (1, 2, 3):
            c, cx = 'SEL(%s.Stale, F_PumpColor(%s.aState[%d]), 11)' % (q, rx, i), x + 176 + (i - 1) * 62
            p.shape('ell', (cx, Y + 334, 46, 46), 'ink')
            p.shape('ell', (cx + 2, Y + 336, 42, 42), c)
            p.polygon([(cx + 11, Y + 364), (cx + 35, Y + 364), (cx + 23, Y + 342)], '#808080', colour=p.ink(c))
            p.say(cx - 6, Y + 384, 58, 18, 'Pump0%d' % i, size=11, c='dim', align='HCENTER')
        p.chip(x + 16, Y + 448, 110, 34, '%s', "CONCAT(INT_TO_STRING(%s.nAlm), SEL(%s.nAlm = 1, ' alarms', ' alarm'))" % (rx, rx),
               'SEL(%s.Stale, SEL(%s.nPrio = 0, 11 + %s.nPrio, 8), 11)' % (q, rx, rx), size=14)
        p.chip(x + 134, Y + 448, 80, 34, 'HOLD', None, 'warn', size=14, show='%s.Hold AND NOT %s.Stale' % (rx, q))
        p.say(x + 222, Y + 456, 146, 22, 'data %.0f s old', q + '.Age', size=13, c='SEL(%s.Stale, 4, 13)' % q, align='RIGHT')
    x = 24 + N * (TW + GAP)
    p.card(x, Y + 196, 1600 - 14 - x, 120)
    p.say(x + 6, Y + 222, 1600 - 26 - x, 24, 'Treatment', size=15, bold=True, align='HCENTER')
    p.say(x + 6, Y + 246, 1600 - 26 - x, 24, 'plant', size=15, bold=True, align='HCENTER')
    p.card(24, 600, 1324, 284)
    p.say(40, 608, 400, 28, 'Most important alarms', size=17, bold=True)
    p.say(40, 642, 300, 24, 'No alarm', c='dim', show='G.Alarms.aLine[1].Prio = 0')
    table(p, 40, 642, 1000, 7)
    p.key(1194, 612, 140, 34, 'Acknowledge all', ack())
    p.card(1362, 600, 224, 284)                              # the model's own switches, not part of a plant
    p.say(1376, 608, 200, 26, 'Model: cut the link of', size=14, c='dim')
    for n in range(1, N + 1):
        p.key(1376, 602 + n * 44, 196, 36, STATIONS[n - 1], 'G.Link[%d].Cut := NOT G.Link[%d].Cut;' % (n, n), lit='G.Link[%d].Cut' % n)


def figures(p, theme):
    p.card(24, 66, 1552, 440)
    p.say(40, 76, 400, 30, 'Figures of the stations', size=20, bold=True)
    for n in range(1, N + 1):
        p.say(440 + (n - 1) * 380, 78, 340, 28, STATIONS[n - 1], size=18, bold=True, align='RIGHT')
    rows = [('Pumped today', '%.0f m3', '{0}.Today.M3'), ('Pumped yesterday', '%.0f m3', '{0}.Yesterday.M3'), ('Energy today', '%.1f kWh', '{0}.Today.Kwh'),
            ('Energy per m3, today', '%.3f kWh/m3', 'SEL({0}.Today.M3 > 1.0, 0.0, {0}.Today.Kwh / MAX({0}.Today.M3, 1.0))'),
            ('Energy per m3, yesterday', '%.3f kWh/m3', 'SEL({0}.Yesterday.M3 > 1.0, 0.0, {0}.Yesterday.Kwh / MAX({0}.Yesterday.M3, 1.0))'),
            ('Inflow now', '%.1f l/s', '{0}.Inflow'), ('Inflow today', '%.0f m3', '{0}.Today.InM3'), ('Run hours today, all pumps', '%.1f h', '{0}.Today.RunH'),
            ('Starts today, all pumps', '%d', '{0}.Today.Starts'), ('Overflow today', '%.1f m3', '{0}.Today.OvfM3')]
    for i, (t, f, v) in enumerate(rows):
        y = 116 + i * 38
        p.box(40, y, 1520, 1, 'line')
        p.say(40, y + 7, 380, 26, t)
        for n in range(1, N + 1):
            p.say(440 + (n - 1) * 380, y + 7, 340, 26, f, v.format('G.Link[%d].Rx' % n), size=16, bold=True, align='RIGHT', c='SEL(G.Link[%d].Stale, 3, 4)' % n)
    for n in range(1, N + 1):
        x = 24 + (n - 1) * 524
        p.card(x, 520, 504, 364)
        p.say(x + 16, 530, 460, 28, 'Overflows of %s' % STATIONS[n - 1], size=17, bold=True)
        p.say(x + 16, 560, 460, 20, 'start and end, duration, volume; the newest first', size=12, c='dim')
        p.say(x + 16, 588, 460, 24, 'none', c='dim', show='G.Sta[%d].OvfCount = 0' % n)
        for i in range(1, 11):
            p.say(x + 16, 588 + (i - 1) * 28, 470, 24, '%s', 'F_OvfText(G.Sta[%d].aOvf[%d])' % (n, i), show='G.Sta[%d].aOvf[%d].Dur > 0.0' % (n, i))


def plot(p, x, y, h, title, value, unit, ticks, lo, hi, xs, legend=()):
    """axes of one drawing, 440 wide; y = its lower edge. The curves come from FB_History, which knows the same numbers (gen.py)"""
    p.card(x - 66, y - h - 46, 514, h + 74)
    p.say(x - 54, y - h - 40, 240, 24, title, size=15, bold=True)
    if value:
        p.say(x + 240, y - h - 40, 200, 24, value[0], value[1], size=15, bold=True, align='RIGHT')
    for t in ticks:
        v = y - int((t - lo) * h / float(hi - lo))
        p.box(x, v, 440, 1, 'line')
        p.say(x - 60, v - 10, 52, 20, ('%g' % t) + unit, size=12, c='dim', align='RIGHT')
    for f, t in xs:
        p.say(x + int(f * 440) - (0 if f == 0 else 60 if f == 1 else 30), y + 4, 60, 20, t, size=12, c='dim', align='LEFT' if f == 0 else 'RIGHT' if f == 1 else 'HCENTER')
    for i, t in enumerate(legend):
        dx = x + 440 - (len(legend) - i) * 84
        p.box(dx, y - h - 27, 16, 4, 'line%d' % (i + 1))
        p.say(dx + 20, y - h - 38, 62, 22, t, size=13)


def trends(p, theme):
    day = [(i / 4.0, t) for i, t in enumerate(('-24 h', '-18 h', '-12 h', '-6 h', 'now'))]
    for n in range(1, N + 1):
        x, s, q = 90 + (n - 1) * 520, STATIONS[n - 1], 'G.Hist[%d]' % n
        plot(p, x, 300, 180, s + ': level, m', ('%.2f m', 'G.Sta[%d].L' % n), '', (0, 1, 2, 3), 0, 3, day)
        plot(p, x, 580, 180, s + ': flow, l/s', ('%.0f l/s', 'G.Sta[%d].Flow' % n), '', (0, 40, 80, 120), 0, 120, day)
        plot(p, x, 850, 170, s + ': capacity', None, '%', (60, 75, 85, 100), 60, 110, [(0, '-30 days'), (1, 'now')], ('Pump01', 'Pump02', 'Pump03'))
        p.curve(q + '.pLev', '720', p.col('line1'))
        p.curve(q + '.pFlow', '720', p.col('line3'))
        for i in (1, 2, 3):
            p.curve('%s.pCap[%d]' % (q, i), '30', p.col('line%d' % i))


def alarms(p, theme):
    p.card(24, 66, 1552, 818)
    p.say(40, 76, 100, 30, 'Alarms', size=20, bold=True)
    p.say(150, 82, 760, 24, 'Priority 1: call out at once.  2: today.  3: next visit.  An alarm that is gone stays until it is acknowledged.', size=13, c='dim')
    p.key(1390, 76, 170, 38, 'Acknowledge all', ack())
    for i, (x, t) in enumerate(((40, 'Prio'), (100, 'Time'), (240, 'Station'), (350, 'Alarm'), (810, 'State'))):
        p.say(x, 126, 200, 22, t, size=13, c='dim')
    p.box(40, 150, 1520, 1, 'line')
    p.say(40, 160, 300, 24, 'No alarm', c='dim', show='G.Alarms.aLine[1].Prio = 0')
    table(p, 40, 158, 1500, 20)


def top(key, theme):
    p = D(name(key, theme), 1600, 900, theme=theme)
    p.box(0, 0, 1600, 50, 'card')
    p.box(0, 49, 1600, 1, 'line')
    for i, (k, n) in enumerate(TOP):                         # nothing at x > 1420, y < 55: "Demo mode" is shown there without a licence
        c = 'accent' if k == key else 'button'
        p.goto(16 + i * 112, 8, 106, 34, n, name(k, theme), size=15, colour=p.col(c), ink=p.ink(c))
    p.say(16 + len(TOP) * 112, 12, 1070 - 16 - len(TOP) * 112, 26, '%s', 'G.Clock', size=15, align='RIGHT')
    p.goto(1086, 8, 204, 34, '%s', name('Alarm', theme), size=14, colour=p.col('G.Alarms.Color'), ink=p.ink('G.Alarms.Color'),
           var="CONCAT(INT_TO_STRING(G.Alarms.n), CONCAT(SEL(G.Alarms.n = 1, ' alarms, new: ', ' alarm, new: '), INT_TO_STRING(G.Alarms.nUnack)))")
    twin = LIGHT if theme == DARK else DARK
    p.goto(1300, 8, 110, 34, 'Light' if theme == DARK else 'Dark', name(key, twin), size=15, colour=p.col('button'), ink=p.ink('button'))
    if key.startswith('Sta'):
        i = int(key[3:])
        p.frame(0, 50, 1600, 850, [('Station', {'Sta': 'G.Sta[%d]' % i, 'Hk': 'Kept.Hk[%d]' % i, 'nTheme': str(theme), 'sName': 'Data.Cfg[%d].Name' % i,
                                                'sTo': "'to %s'" % (STATIONS[i] if i < N else 'the treatment plant')})])
    else:
        {'Net': network, 'Kpi': figures, 'Trend': trends, 'Alarm': alarms}[key](p, theme)
    p.done()


keep = [name(k, t) for t in (DARK, LIGHT) for k, _ in TOP]
for n in ('Sta1_1',):                                        # style 1 was only there for the comparison
    if one(n):
        one(n).remove()
for n in keep:
    if not one(n):
        app().create_visualobject(n)
if not ONLY or 'Station' in ONLY:                            # PAGES="Net Trend" ./build.sh load draws only these again
    faceplate()
    settings()
    model()
    station()
for t in (DARK, LIGHT):
    for k, _ in TOP:
        if not ONLY or k in ONLY or 'Station' in ONLY and k.startswith('Sta'):
            top(k, t)
