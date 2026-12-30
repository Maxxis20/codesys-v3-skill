# page.py - the operator page of DH-ex2, three controllers side by side: cds.sh up src page.py
GREY, LINE, CARD, BG = '#6b7785', '#d3dae1', '#ffffff', '#e9edf1'
GREEN, RED, OFF, BLUE = '#2e9e4f', '#c0392b', '#c3cbd3', '#1f5fc0'
HOT, COLD, WARM, COOL = '#c8202f', '#2a66c8', '#e07b20', '#4f9ede'
DEG = u'\u00b0C'
p = Page('Main', 1600, 900, BG)


def value(x, y, w, h, var, unit, size, color=BLUE):
    p.text(x, y, w, h, u'%.1f ' + unit if unit else '%.1f', var, size=size, color=color, bold=True, align='RIGHT')


def valve(x, y, name, var):
    """Centre of the valve on its pipe; the opening is the number and the bar."""
    p.rect(x - 1, y - 24, 3, 24, INK)
    p.rect(x - 11, y - 36, 22, 13, CARD, INK)
    p.polygon([(x - 20, y - 13), (x + 20, y + 13), (x + 20, y - 13), (x - 20, y + 13)], CARD, INK)
    p.text(x - 62, y + 16, 44, 22, name, size=14, bold=True)
    p.text(x - 18, y + 16, 74, 22, '%.1f %%', var, size=15, color=BLUE, bold=True)
    p.rect(x - 58, y + 42, 102, 10, CARD, GREY)
    for k in range(10):                                      # a bar of ten parts
        p.rect(x - 57 + k * 10, y + 43, 9, 7, CARD, when='%s > %.1f' % (var, k * 10 + 0.5), on=GREEN)


def pump(x, y, name, on):
    p.ellipse(x - 20, y - 20, 40, 40, RED, INK, when=on, on=GREEN, onLine=INK)
    p.polygon([(x - 14, y), (x + 9, y - 11), (x + 9, y + 11)], CARD, INK, when=on, on=CARD, onLine=INK)      # variable: lies on the circle
    p.text(x + 24, y + 6, 40, 22, name, size=14, bold=True)


def exchanger(x, y, h):
    p.rect(x, y, 50, h, CARD, INK)
    p.polygon([(x + 1, y + h - 2), (x + 48, y + 1), (x + 49, y + 2), (x + 2, y + h - 1)], INK, INK)


def small(x, y, w, text):
    p.text(x, y, w, 22, text, size=13, color=GREY)


def panel(x, title, inst):
    v = 'G.%s.' % inst
    p.rect(x, 10, 510, 880, CARD, LINE)
    p.text(x + 18, 16, 330, 36, title, size=24, bold=True)
    # ---- TC1: hot water leaves at the top, the circulation with P1 comes in at mid-height, cold water at the bottom
    p.text(x + 18, 56, 260, 26, 'TC1  Domestic hot water', size=17, bold=True)
    p.text(x + 330, 56, 162, 26, 'G.' + inst, size=15, color=GREY, align='RIGHT')
    p.rect(x + 18, 136, 172, 8, HOT)
    p.rect(x + 18, 236, 172, 8, COLD)
    p.rect(x + 240, 136, 252, 8, WARM)
    p.rect(x + 240, 186, 252, 8, WARM)
    p.rect(x + 240, 236, 252, 8, COOL)
    exchanger(x + 190, 122, 136)
    valve(x + 104, 140, 'TV1', v + 'TV1')
    pump(x + 400, 190, 'P1', v + 'P1_ON')
    small(x + 18, 112, 70, 'DH supply')
    small(x + 18, 246, 100, 'DH return')
    p.text(x + 254, 104, 44, 28, 'TE1', size=16, bold=True)
    value(x + 300, 98, 118, 36, v + 'TE1', DEG, 24)
    p.text(x + 420, 104, 28, 28, 'set', size=14, color=GREY)
    value(x + 448, 104, 44, 28, v + 'DHW_SP', '', 16, INK)
    small(x + 254, 162, 90, 'circulation')
    small(x + 254, 212, 90, 'cold water')
    # ---- TC2: P2 stands in the return
    p.text(x + 18, 286, 200, 26, 'TC2  Heating', size=17, bold=True)
    p.text(x + 254, 286, 130, 26, 'Outdoor, filtered', size=14, color=GREY)
    value(x + 390, 286, 102, 26, v + 'TE2B_F', DEG, 16, INK)
    p.rect(x + 18, 366, 172, 8, HOT)
    p.rect(x + 18, 456, 172, 8, COLD)
    p.rect(x + 240, 366, 252, 8, WARM)
    p.rect(x + 240, 456, 252, 8, COOL)
    exchanger(x + 190, 352, 126)
    valve(x + 104, 370, 'TV2', v + 'TV2')
    pump(x + 400, 460, 'P2', v + 'P2_ON')
    small(x + 18, 342, 70, 'DH supply')
    small(x + 18, 466, 100, 'DH return')
    p.text(x + 254, 334, 48, 28, 'TE2A', size=16, bold=True)
    value(x + 302, 328, 116, 36, v + 'TE2A', DEG, 24)
    p.text(x + 420, 334, 28, 28, 'set', size=14, color=GREY)
    value(x + 448, 334, 44, 28, v + 'HEAT_SP', '', 16, INK)
    small(x + 254, 430, 110, 'heating return')
    p.text(x + 254, 386, 200, 26, 'Heating season', size=14, color=GREY, show='NOT %sSUMMER' % v)
    p.text(x + 254, 386, 200, 26, 'Summer stop', size=14, color=GREY, show=v + 'SUMMER')
    # ---- alarms
    al = v + 'ALARM_SUM'
    p.text(x + 18, 498, 120, 26, 'Alarms', size=17, bold=True)
    p.rect(x + 252, 496, 240, 30, '#dff1e4', when=al, on=RED)
    p.text(x + 262, 499, 220, 24, 'No alarm', size=15, color=GREEN, bold=True, align='HCENTER', bg='#dff1e4', show='NOT ' + al)
    p.text(x + 262, 499, 220, 24, 'COMMON ALARM', size=15, color=CARD, bold=True, align='HCENTER', bg=RED, show=al)
    for i, (n, t) in enumerate((('TE2B_FAULT', 'Outdoor sensor TE2B'), ('TE1_FAULT', 'Hot water sensor TE1'),
                                ('TE2A_FAULT', 'Heating sensor TE2A'), ('P1_FAULT', 'Pump P1 motor protection'),
                                ('DHW_TEMP_ALM', 'Hot water temperature'), ('HEAT_TEMP_ALM', 'Heating temperature'),
                                ('P2_FAULT', 'Pump P2 motor protection'))):
        cx, cy = x + (18 if i < 4 else 252), 534 + (i % 4) * 28
        p.ellipse(cx, cy + 4, 16, 16, OFF, when=v + n, on=RED)
        p.text(cx + 26, cy, 148 if i < 3 else 206, 24, t, size=15)
        if i < 3:                                            # the lamp is the alarm; the field: no good value for 2 s, the controller has stopped (outdoor: works with the fallback)
            lost = '%sxLost%d' % (v, i)
            p.rect(cx + 176, cy + 3, 56, 18, CARD, when=lost, on=RED)
            p.text(cx + 177, cy + 4, 54, 16, 'fallback' if i == 0 else 'stopped', size=12, color=CARD, bold=True, align='HCENTER', bg=RED, show=lost)
    # ---- the plant model of this controller
    p.rect(x + 18, 656, 474, 1, LINE)
    p.text(x + 18, 664, 400, 28, 'Plant model of this controller (test)', size=17, bold=True)
    for i, (t, n, u, low, high) in enumerate((('Outdoor temperature', 'SIM_TOUT', DEG, -60, 40), ('Hot water tapping', 'SIM_TAP', 'l/min', 0, 30))):
        y, w = 700 + i * 46, v + n
        p.text(x + 18, y + 5, 150, 28, t, size=15)
        value(x + 170, y + 4, 108, 30, w, u, 18)
        p.button(x + 288, y, 98, 38, '-5', '%s := MAX(%d.0, %s - 5.0);' % (w, low, w))
        p.button(x + 394, y, 98, 38, '+5', '%s := MIN(%d.0, %s + 5.0);' % (w, high, w))
    for i, n in enumerate(('P1', 'P2')):
        y, trip = 792 + i * 46, '%sSIM_%s_TRIP' % (v, n)
        p.text(x + 18, y + 5, 170, 28, n + ' motor protection', size=15)
        p.text(x + 190, y + 5, 88, 28, 'TRIPPED', size=15, color=RED, bold=True, align='RIGHT', show=trip)
        p.text(x + 190, y + 5, 88, 28, 'ok', size=15, color=GREEN, bold=True, align='RIGHT', show='NOT ' + trip)
        p.button(x + 288, y, 98, 38, 'Trip', trip + ' := TRUE;')
        p.button(x + 394, y, 98, 38, 'Reset', trip + ' := FALSE;')


panel(20, 'Structured Text', 'DhSt')
panel(545, 'Function block diagram', 'DhFbd')
panel(1070, 'Ladder', 'DhLd')
p.done()
