# page.py - the operator pages: build.sh load. COL, LOOPS, AREA and ONLY are put above this text by gen.py.
# Main (dark) and MainL (light) are twins, the button in the header changes between them, only in this browser. The i beside a controller opens the one
# shared pop-up Tuner, bound to that loop by its number. Every colour is an expression, F_Col(number, nTheme).
LIGHT, DARK = 1, 2


class D(Page):
    """a page whose colours follow its parameter nTheme, or a page without parameters in one fixed style"""

    def __init__(self, name, w, h, declare='', theme=None):
        self.nt = str(theme or 'nTheme')
        if not theme and one(name):
            one(name).remove()                               # an old one keeps its old parameters
        Page.__init__(self, name, w, h, '#808080', declare=None if theme else declare, dialog=not theme)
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

    def card(self, x, y, w, h):
        self.box(x, y, w, h, 'line')
        return self.box(x + 1, y + 1, w - 2, h - 2, 'card')

    def say(self, x, y, w, h, t, var=None, size=15, on='card', c='ink', **k):
        return self.text(x, y, w, h, t, var, size=size, colour=self.col(on), ink=self.col(c), **k)

    def chip(self, x, y, w, h, t, var, c, size=15, show=None):
        return self.text(x, y, w, h, t, var, size=size, bold=True, align='HCENTER', colour=self.col(c), ink=self.ink(c), show=show)

    def key(self, x, y, w, h, t, st, size=15, c='button', var=None, show=None, can=None):
        """can: BOOL expression; without it the letters are dim"""
        ink = 'SEL(%s, %s, %s)' % (can, self.col('dim'), self.ink(c)) if can else self.ink(c)
        return self.button(x, y, w, h, t, st, size=size, colour=self.col(c), ink=ink, var=var, show=show)

    def entry(self, x, y, w, h, var, fmt):
        self.box(x - 1, y - 1, w + 2, h + 2, 'dim')
        e = self.say(x, y, w, h, fmt, var, size=17, on='air', align='RIGHT')
        e.add_input_action(self.v.input_action_factory.create_write_variable_default(), InputActionEventType.OnMouseClick)

    def big(self, x, y, w, t, var, c):
        self.box(x, y, w, 76, 'line')
        self.box(x + 1, y + 1, w - 2, 74, 'air')
        self.say(x + 10, y + 5, w - 20, 20, t, size=13, on='air', c='dim')
        self.say(x + 10, y + 29, w - 20, 40, '%s', var, size=27, on='air', c=c, bold=True, align='RIGHT')


def tuner():
    """a dialog works on a copy of its parameters: a structure given to it would not see the PLC, and closing would write the old copy back. So it gets the number"""
    p = D('Tuner', 1500, 800, 'VAR_INPUT\n    nLoop : INT := 1;\n    sTag : STRING(15);\n    sText : STRING(60);\n    nTheme : INT := 2;\nEND_VAR\n')
    p.box(0, 0, 1500, 54, 'button')
    p.say(22, 10, 170, 34, '%s', 'sTag', size=24, on='button', bold=True)
    p.say(200, 14, 700, 28, '%s', 'sText', size=16, on='button')
    p.chip(1140, 11, 120, 32, '%s', 'F_ModeText(G.H[nLoop].Mode)', p.pick('G.H[nLoop].Mode >= 2', 'warn', 'run'))
    e = p.key(1380, 9, 100, 36, 'Close', 'G.H[nLoop].Ask := FALSE;', c='card')
    p.closes(e, 'Tuner')
    # ---- the values
    p.box(12, 60, 698, 728, 'line')
    p.box(13, 61, 696, 726, 'card')
    p.big(22, 70, 216, 'PV', 'F_Unit(G.H[nLoop].Pv, 1, G.H[nLoop].Unit)', 'pv')
    p.big(252, 70, 216, 'Set value', 'F_Unit(G.H[nLoop].Sp, 1, G.H[nLoop].Unit)', 'sp')
    p.big(482, 70, 216, 'Output to the valve', "F_Unit(G.H[nLoop].Out, 1, '')", 'out')
    p.say(22, 160, 50, 28, 'Mode', c='dim')
    p.key(76, 157, 90, 34, 'Manual', 'G.H[nLoop].OpMode := 1;', c=p.pick('G.H[nLoop].Mode = 1', 'button', 'accent'), show='G.H[nLoop].HasMan')
    p.key(172, 157, 90, 34, 'Auto', 'G.H[nLoop].OpMode := 2;', c=p.pick('G.H[nLoop].Mode = 2', 'button', 'accent'), show='G.H[nLoop].HasMan')
    p.say(272, 160, 90, 28, 'Output', c='dim', show='G.H[nLoop].HasMan')
    e = p.say(362, 158, 80, 32, '%.1f', 'G.H[nLoop].OpOut', size=17, on='air', align='RIGHT', show='G.H[nLoop].HasMan')
    e.add_input_action(p.v.input_action_factory.create_write_variable_default(), InputActionEventType.OnMouseClick)
    p.say(456, 160, 242, 28, '%s', "CONCAT(CONCAT(SEL(G.H[nLoop].Dir, 'Reverse, output ', 'Direct, output '), F_Dec(G.H[nLoop].OutLo, 0)), CONCAT(CONCAT(' to ', F_Dec(G.H[nLoop].OutHi, 0)), ' %'))",
          size=13, c='dim', align='RIGHT')
    p.box(22, 200, 676, 1, 'line')
    for x, t, v, f in ((22, 'Gain Kp', 'Kp', '%.2f'), (172, 'Integral time Ti, s', 'Ti', '%.1f'), (322, 'Derivative time Td, s', 'Td', '%.1f')):
        p.say(x, 206, 140, 20, t, size=13, c='dim')
        p.entry(x, 230, 120, 32, 'G.H[nLoop].' + v, f)
    p.say(456, 206, 242, 20, '%s', "SEL(G.H[nLoop].sApp = '', CONCAT('Last Apply or Undo: ', G.H[nLoop].sBy), 'No tuning applied yet')", size=13, c='dim', align='RIGHT')
    p.say(456, 234, 242, 24, '%s', 'G.H[nLoop].sApp', size=15, align='RIGHT')
    p.say(22, 268, 676, 20, '%s', "SEL(G.H[nLoop].Refused, '', 'Not taken: the typed value is outside its limits, or a test is running.')", size=13, c='warn')
    p.box(22, 292, 676, 1, 'line')
    # ---- the tuner
    p.key(22, 302, 140, 38, '%s', 'F_KeyPress(G.H[nLoop]);', c=p.pick('G.H[nLoop].Live', 'button', 'accent'), var='F_KeyText(G.H[nLoop])')
    for i, (n, t) in enumerate(((1, 'Check'), (2, 'Settle'), (3, 'Relay'), (4, 'Result'))):
        p.chip(178 + i * 132, 305, 124, 32, t, None, p.pick('G.H[nLoop].nStep = %d' % n, 'button', 'accent'))
    p.box(22, 350, 676, 64, 'line')
    p.box(23, 351, 674, 62, 'air')
    p.say(34, 355, 440, 26, '%s', 'F_StepText(G.H[nLoop])', size=17, on='air', bold=True)
    p.say(590, 355, 98, 26, '%.0f s', 'G.H[nLoop].StepT', size=16, on='air', align='RIGHT', show='NOT G.H[nLoop].Ask')
    p.say(34, 383, 456, 24, '%s', 'F_StepNext(G.H[nLoop])', size=14, on='air', c=p.pick('G.H[nLoop].Fault AND NOT G.H[nLoop].Ask', 'dim', 'warn'))
    p.key(498, 381, 92, 28, 'Yes, start', 'F_YesPress(G.H[nLoop]);', c='accent', show='G.H[nLoop].Ask', size=14)
    p.key(598, 381, 90, 28, 'No', 'G.H[nLoop].Ask := FALSE;', show='G.H[nLoop].Ask', size=14)
    p.box(22, 420, 676, 8, 'button')
    p.move(p.box(22, 420, 676, 8, p.pick('G.H[nLoop].Live OR G.H[nLoop].nStep = 4', 'button', 'accent')), right='REAL_TO_INT((LIMIT(0.0, G.H[nLoop].Progress, 100.0) / 100.0 - 1.0) * 676.0)')
    p.say(22, 436, 450, 22, '%s', "SEL(G.H[nLoop].Valid, 'No result yet', SEL(G.H[nLoop].Fresh, CONCAT('Last result, ', G.H[nLoop].sRes), CONCAT('Result of this test, ', G.H[nLoop].sRes)))", size=15, bold=True)
    for i, (t, f, v) in enumerate((('Ku, ultimate gain', '%.2f', 'Ku'), ('Tu, period', '%.1f s', 'Tu'), ('a, swing', '%.2f %%', 'Amp'), ('d, relay', '%.1f %%', 'Dz'), ('h, hysteresis', '%.2f %%', 'Hz'))):
        p.say(22 + i * 136, 460, 130, 20, t, size=13, c='dim')
        p.say(22 + i * 136, 481, 130, 28, f, 'G.H[nLoop].' + v, size=19, bold=True)
    p.box(22, 514, 676, 1, 'line')
    p.say(22, 524, 50, 28, 'Rule', c='dim')
    for i, (t, q) in enumerate((('Calm PI', None), ('Fast PI', None), ('PID', 'G.H[nLoop].HasTd'))):
        p.key(76 + i * 124, 521, 118, 34, t, 'G.H[nLoop].Rule := %d;' % (i + 1), c=p.pick('G.H[nLoop].Rule = %d' % (i + 1), 'button', 'accent'), show=q)
    p.say(456, 524, 242, 28, '%s', "SEL(G.H[nLoop].Clamp, SEL(G.H[nLoop].Rule = 2, SEL(G.H[nLoop].Rule = 3, 'calm, slower', SEL(G.H[nLoop].NoD, 'faster than calm PI', 'dead time too long for D: Td 0')), 'faster, some overshoot'), 'proposal cut to its limits')", size=13, c='dim', align='RIGHT')
    p.box(22, 564, 540, 26, 'button')
    for x, t in ((180, 'present'), (276, 'proposed'), (372, 'change'), (462, 'before Apply')):
        p.say(x, 567, 92, 20, t, size=13, on='button', align='RIGHT')
    for i, (t, now, new, ch, old, f) in enumerate((('Kp', 'Kp', 'PKp', 'DKp', 'OldKp', '%.2f'), ('Ti, s', 'Ti', 'PTi', 'DTi', 'OldTi', '%.1f'), ('Td, s', 'Td', 'PTd', None, 'OldTd', '%.1f'),
                                                    ('Prop. band', 'PBand', 'PPBand', None, None, '%.1f'))):
        y, q = 594 + i * 32, 'G.H[nLoop].PBand > 0.0' if i == 3 else None
        v = 'G.H[nLoop].Valid' + (' AND ' + q if q else '')
        p.say(28, y, 150, 26, t, show=q)
        p.say(180, y, 92, 26, f, 'G.H[nLoop].' + now, size=16, align='RIGHT', show=q)
        p.say(276, y, 92, 26, f, 'G.H[nLoop].' + new, size=16, c='accent', bold=True, align='RIGHT', show=v)
        if ch:
            p.say(372, y, 92, 26, '%s', 'F_Change(G.H[nLoop].%s)' % ch, size=16, align='RIGHT', show='G.H[nLoop].Valid')
        if old:
            p.say(466, y, 92, 26, f, 'G.H[nLoop].' + old, size=16, align='RIGHT', show='G.H[nLoop].CanUndo')
        p.box(22, y + 28, 540, 1, 'line', show=q)
    p.key(578, 594, 120, 40, 'Apply', 'G.H[nLoop].Who := WSTRING_TO_STRING(VisuElems.CurrentUserName); G.H[nLoop].OpApply := TRUE;', c=p.pick('G.H[nLoop].Fresh', 'card', 'run'), size=16, can='G.H[nLoop].Fresh')
    p.key(578, 644, 120, 40, 'Undo', 'G.H[nLoop].Who := WSTRING_TO_STRING(VisuElems.CurrentUserName); G.H[nLoop].OpUndo := TRUE;', c=p.pick('G.H[nLoop].CanUndo', 'card', 'button'), size=16, can='G.H[nLoop].CanUndo')
    p.say(22, 736, 676, 40, 'Tuning on a real plant needs a person present: the test moves the valve, and the PV swings.', size=13, c='dim')
    # ---- the trend, over the full height
    x, w, a = AREA['X0'], AREA['W'], AREA
    p.box(720, 60, 768, 728, 'line')
    p.box(721, 61, 766, 726, 'card')
    p.say(736, 68, 300, 24, 'Trend of the test', size=16, bold=True)
    p.say(1160, 70, 300, 22, 'width %.0f s', 'G.Trend[nLoop].Win', size=13, c='dim', align='RIGHT')
    for yc, hh, top, mid, low, t, c in ((a['YE'], a['HE'], "CONCAT('+', F_Dec(G.H[nLoop].Guard, 0))", '0', "CONCAT('-', F_Dec(G.H[nLoop].Guard, 0))", 'PV minus set value, per cent of span. At the upper and the lower edge the test aborts.', 'pv'),
                                        (a['YU'], a['HU'], 'F_Dec(G.H[nLoop].Ctr + 25.0, 0)', None, 'F_Dec(G.H[nLoop].Ctr - 25.0, 0)', 'Output to the valve, per cent', 'out')):
        p.box(x, yc - hh, w, 2 * hh, 'air')
        for k in range(5):
            p.box(x, yc - hh + k * hh // 2, w, 1, 'line')
        for k in range(6):
            p.box(x + k * w // 5, yc - hh, 1, 2 * hh, 'line')
        p.say(730, yc - hh - 9, 72, 20, '%s', top, size=13, c='dim', align='RIGHT')
        if mid:
            p.say(730, yc - 10, 72, 20, mid, size=13, c='dim', align='RIGHT')
        else:
            p.say(730, yc - 10, 72, 20, '%.0f', 'G.H[nLoop].Ctr', size=13, c='dim', align='RIGHT')
        p.say(730, yc + hh - 10, 72, 20, '%s', low, size=13, c='dim', align='RIGHT')
        p.say(x, yc + hh + 10, w, 22, t, size=13, c=c)
    p.box(x, a['YE'], w, 2, 'sp')
    # a pair of lines for each loop: one pair for all, its array chosen by nLoop, was drawn 50 pixels off for good when two browsers had two loops open
    for i in range(1, len(LOOPS) + 1):
        p.curve('G.Trend[%d].pE' % i, '240', p.col('pv'), show='nLoop = %d' % i)
        p.curve('G.Trend[%d].pU' % i, '240', p.col('out'), show='nLoop = %d' % i)
    p.done()


def loop(p, i, x, y, theme):
    """the card of one loop: a controller with its valve, as on a plant picture"""
    q, h = LOOPS[i], 'G.H[%d]' % (i + 1)
    p.card(x, y, 512, 336)
    p.say(x + 16, y + 10, 130, 32, q['tag'], size=21, bold=True)
    p.say(x + 150, y + 15, 346, 24, q['text'], size=14, c='dim', align='RIGHT')
    p.box(x + 16, y + 150, 480, 10, 'pipe')                  # pipe, valve, controller with its sensor
    vx, vy = x + 110, y + 155
    for s in (-1, 1):
        p.polygon([(vx, vy), (vx + s * 26, vy - 17), (vx + s * 26, vy + 17)], '#808080', colour=p.col('out'))
    p.box(vx - 1, y + 86, 2, 69, 'dim')
    p.box(vx, y + 85, 176, 2, 'dim')
    p.box(x + 330, y + 104, 2, 50, 'dim')
    p.ellipse(x + 286, y + 58, 88, 54, '#808080', colour=p.col('dim'))
    p.ellipse(x + 288, y + 60, 84, 50, '#808080', colour=p.col('card'))
    p.say(x + 298, y + 74, 64, 22, q['tag'], size=14, bold=True, align='HCENTER')
    e = p.key(x + 388, y + 68, 40, 36, 'i', '%s.Ask := FALSE;' % h, size=19, c='accent')
    p.opens(e, 'Tuner', {'nLoop': str(i + 1), 'sTag': "'%s'" % q['tag'], 'sText': "'%s'" % q['text'], 'nTheme': str(theme)})
    p.chip(x + 16, y + 56, 76, 30, 'TUNE', None, 'warn', show='%s.Live' % h)
    for k, (t, v, c) in enumerate((('PV', 'F_Unit(%s.Pv, 1, %s.Unit)' % (h, h), 'pv'), ('Set value', 'F_Unit(%s.Sp, 1, %s.Unit)' % (h, h), 'sp'), ('Output', "F_Unit(%s.Out, 1, '')" % h, 'out'))):
        p.say(x + 16 + k * 162, y + 186, 154, 20, t, size=13, c='dim')
        p.say(x + 16 + k * 162, y + 206, 154, 36, '%s', v, size=24, c=c, bold=True)
    p.box(x + 16, y + 254, 480, 1, 'line')
    p.chip(x + 16, y + 268, 100, 30, '%s', 'F_ModeText(%s.Mode)' % h, p.pick('%s.Mode >= 2' % h, 'warn', 'run'), size=14)
    p.say(x + 130, y + 268, 366, 30, '%s', 'F_KpTi(%s.Kp, %s.Ti, %s.Td)' % (h, h, h), size=15, align='RIGHT')
    p.say(x + 16, y + 304, 480, 22, '%s', "SEL(%s.nStep = 0 AND %s.Info = '', CONCAT(CONCAT('tuner: ', F_StepText(%s)), CONCAT(SEL(%s.Info = '', '. ', ''), %s.Info)), '')" % ((h,) * 5), size=13, c='dim')


def plant(name, twin, theme):
    p = D(name, 1600, 900, theme=theme)
    p.box(0, 0, 1600, 56, 'card')
    p.box(0, 55, 1600, 1, 'line')
    p.say(20, 12, 420, 32, 'PID auto-tuner, one for each loop', size=21, bold=True)
    p.say(450, 17, 300, 24, 'the i beside a controller opens its settings', size=13, c='dim')
    p.say(764, 17, 150, 24, 'Speed of the model', size=13, c='dim', align='RIGHT')
    for i, k in enumerate((1, 10, 60)):
        p.key(924 + i * 60, 10, 54, 36, 'x%d' % k, 'G.Warp := %d;' % k, c=p.pick('G.Warp = %d' % k, 'button', 'accent'))
    p.say(1110, 17, 180, 24, '%s', 'Kept.Evt.sNow', size=14, align='RIGHT')
    p.goto(1300, 10, 110, 36, 'Light' if theme == DARK else 'Dark', twin, size=15, colour=p.col('button'), ink=p.ink('button'))
    for i in range(len(LOOPS)):
        loop(p, i, 16 + i % 3 * 528, 72 + i // 3 * 352, theme)
    p.card(1072, 424, 512, 336)
    p.say(1088, 434, 300, 28, 'Events', size=18, bold=True)
    for i in range(1, 11):
        a, y = 'Kept.Evt.aLine[%d]' % i, 466 + (i - 1) * 29
        p.say(1088, y, 68, 24, '%s', "MID(%s.sTime, 8, 12)" % a, size=13, c='dim')
        p.say(1158, y, 54, 24, '%s', a + '.sTag', size=13, bold=True)
        p.say(1214, y, 62, 24, '%s', a + '.sWhat', size=13)
        p.say(1278, y, 302, 24, '%s', a + '.sText', size=12, c='dim')
    p.say(20, 776, 1560, 24, 'Tuning on a real plant needs a person present: the test moves the valve, and the PV swings.', size=14, on='page', c='dim')
    p.done()


for n in ('Main', 'MainL'):
    if not one(n):
        app().create_visualobject(n)
if not ONLY or 'Tuner' in ONLY:
    tuner()
for a in (('Main', 'MainL', DARK), ('MainL', 'Main', LIGHT)):
    if not ONLY or a[0] in ONLY:                             # PAGES="Tuner" ./build.sh load draws only this one again
        plant(*a)
