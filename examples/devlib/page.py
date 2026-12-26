# page.py - the operator pages of the demo plant: build.sh load. Main = style 1, high performance; Style2 = style 2, traditional.
# Symbols and faceplates come from the library DevLib. The faceplate that is open, its tab and the style belong to the browser: the PLC knows nothing of them.
# DEVICES and TITLE are put above this text by gen.py, from devices.json.
INK, GREY = '#22272d', '#5d666f'
FX, FY = 1130, 62
KIND = {'LibMotor': 'Motor', 'LibValve': 'Valve', 'LibAnalog': 'Analog', 'LibPid': 'Pid'}
AT = {'P01': (160, 273), 'P02': (160, 423), 'XV01': (755, 510), 'LT01': (745, 279), 'LIC01': (895, 279)}      # left top corner of each symbol


def view(name, st):
    p = Page(name, 1600, 900, '#dadddf' if st == 1 else '#eef2f5')
    c = lambda n: 'DevLib.LibColor(%s, %d)' % (n, st)

    def box(x, y, w, h, n, line=None, radius=False, show=None):
        p.rect(x, y, w, h, '#ffffff', line, radius, colour=c(n), show=show)

    def say(x, y, w, h, t, var=None, size=14, n=9, **k):
        p.text(x, y, w, h, t, var, size=size, colour=c(n), **k)

    def key(x, y, w, h, t, st_, size=14):
        p.button(x, y, w, h, t, st_, size=size, colour='DWORD#16#FFE2E6EB')

    box(0, 0, 1600, 900, 9)
    # ---- bar on top
    box(0, 0, 1600, 50, 8)
    say(16, 8, 340, 34, TITLE, size=17, n=8, bold=True)
    say(370, 8, 150, 34, '%s', "SEL(G.RUN, 'Plant: STOP', 'Plant: RUN')", size=16, n=8, bold=True)
    key(530, 8, 80, 34, 'Run', 'G.RUN := TRUE;')
    key(616, 8, 80, 34, 'Stop', 'G.RUN := FALSE;')
    say(716, 8, 170, 34, '%s', "SEL(G.SupplyOk, 'NO SUPPLY', 'Supply available')", size=15, n=8)
    key(896, 8, 130, 34, 'Supply on / off', 'G.SupplyOk := NOT G.SupplyOk;')
    # nothing in the corner x > 1420, y < 55: without a licence the browser shows "Demo mode" there, 160 x 40, 10 from the edges
    box(1052 + (st - 1) * 172, 5, 168, 40, 1)
    for i, (t, q) in enumerate((('1 High performance', 'Main'), ('2 Traditional', 'Style2'))):
        p.goto(1055 + i * 172, 8, 162, 34, t, q, size=14, colour='DWORD#16#FFE2E6EB')
    # ---- pipes, tank
    for x, y, w, h in ((40, 330, 380, 8), (110, 330, 8, 158), (110, 480, 230, 8), (332, 330, 8, 158), (412, 210, 8, 128), (412, 210, 90, 8), (720, 580, 390, 8)):
        box(x, y, w, h, 11)
    say(34, 300, 100, 22, 'Feed', color=GREY)
    say(1040, 552, 70, 22, 'Outlet', color=GREY, align='RIGHT')
    for x, y, q in ((60, 334, 'Qin'), (440, 214, 'Qin'), (740, 584, 'Qout'), (1080, 584, 'Qout')):
        p.polygon([(x, y - 9), (x + 18, y), (x, y + 9)], INK, INK, colour='DWORD#16#FF22272D', show='G.T01.%s > 0.05' % q)
    p.rect(500, 160, 220, 450, '#ffffff', INK, colour=c(0) if st == 1 else 'DWORD#16#FFFFFFFF')
    for k in range(50):                                      # the level in steps of 2 %
        box(502, 605 - (k + 1) * 88 // 10, 216, 9, 10, show='G.T01.LvlPct > %d.0' % (k * 2 + 1))
    say(512, 164, 60, 28, 'T01', size=20, n=0 if st == 1 else 8, bold=True)
    for pct, t in ((90, 'HH'), (80, 'H'), (20, 'L'), (10, 'LL')):
        y = 605 - pct * 44 // 10
        p.rect(708, y, 12, 2, INK, colour='DWORD#16#FF22272D')
        say(724, y - 10, 24, 20, t, size=12)
    p.text(520, 372, 116, 36, '%.1f %%', 'G.T01.LvlPct', size=22, bold=True, align='HCENTER', colour='DWORD#16#FFFFFFFF', line=INK)
    # ---- level switch, signal lines, control valve
    p.rect(720, 189, 60, 2, GREY, colour='DWORD#16#FF5D666F')
    p.ellipse(780, 160, 60, 60, '#ffffff', INK, colour=c(8))
    p.rect(781, 190, 58, 1, INK, colour='DWORD#16#FF22272D')
    say(789, 169, 42, 18, 'LSHH', size=13, n=8, bold=True, align='HCENTER')
    say(793, 194, 34, 18, '01', size=13, n=8, align='HCENTER')
    p.text(850, 178, 160, 24, '%s', "SEL(G.T01.LshhOk, 'HIGH-HIGH 95 %', 'healthy')", size=14, bold=True, colour=c('SEL(G.T01.LshhOk, 4, 9)'), ink='DevLib.LibInk(SEL(G.T01.LshhOk, 4, 9))')
    p.rect(720, 339, 60, 2, GREY, colour='DWORD#16#FF5D666F')
    p.rect(840, 339, 90, 2, GREY, colour='DWORD#16#FF5D666F')
    p.rect(960, 420, 2, 140, GREY, colour='DWORD#16#FF5D666F')
    p.polygon([(934, 568), (986, 600), (986, 568), (934, 600)], '#ffffff', INK, colour=c('SEL(G.T01.FcvPos >= 1.0, 0, %d)' % (2 if st == 1 else 1)))
    p.ellipse(946, 536, 30, 18, '#ffffff', INK, colour=c(8))
    say(910, 604, 100, 22, 'FCV01', size=15, bold=True, align='HCENTER')
    say(910, 624, 100, 20, '%.1f %%', 'G.T01.FcvPos', align='HCENTER')
    # ---- the faceplate of the device that this browser selected
    refs = [('DevLib.FpNone', {'nStyle': str(st)})]
    for i, d in enumerate(DEVICES):
        q = {'Dev': 'G.' + d['tag'], 'nStyle': str(st), 'xFlash': 'G.fbAlarms.Flash', 'sTag': "'%s'" % d['tag'], 'sDesc': "'%s'" % d['desc']}
        if d['type'] in ('LibMotor', 'LibValve'):
            q['Txt'] = 'G.Txt_' + d['tag']
        refs.append(('DevLib.Fp' + KIND[d['type']], q))
    refs.append(('TrendT01', {}))
    face = p.frame(FX, FY, 460, 690, refs)
    p.switch(p.button(FX + 420, FY + 8, 32, 30, 'X', None, colour='DWORD#16#FFE2E6EB'), face, 0)
    # ---- the devices: symbol, and a click on it
    for i, d in enumerate(DEVICES):
        t = d['tag']
        x, y = AT[t]
        q = {'Dev': 'G.' + t, 'nStyle': str(st), 'xFlash': 'G.fbAlarms.Flash', 'sTag': "'%s'" % t, 'sName': "'%s'" % t[:-2], 'sNo': "'%s'" % t[-2:]}
        p.switch(p.frame(x, y, 130, 150, [('DevLib.Sym' + KIND[d['type']], q)]), face, i + 1)
    for i, (t, q) in enumerate((('PV', 'PvUsed'), ('SP', 'Sp'), ('OUT', 'Out'))):
        say(1008, 306 + i * 24, 36, 22, t, size=13, color=GREY)
        say(1044, 306 + i * 24, 74, 22, '%.1f %%', 'G.LIC01.' + q, bold=True)
    p.switch(p.button(1008, 384, 110, 28, 'Trend, 10 min', None, size=13, colour='DWORD#16#FFE2E6EB'), face, len(refs) - 1)
    # ---- faults of the plant model, for tests
    box(16, 664, 1100, 88, 8)
    say(28, 668, 400, 24, 'Plant model: faults for tests', n=8, bold=True)
    for i, (t, h) in enumerate((('P01 feedback blocked', 'HkFbBlk'), ('P01 overload', 'HkOvl'), ('XV01 stuck', 'HkXvStk'), ('LSHH01 trips', 'HkLshh'), ('LT01 wire break', 'HkWire'))):
        x = 28 + i * 216
        box(x - 3, 695, 206, 44, 'SEL(G.T01.%s, 8, 7)' % h)
        key(x, 698, 200, 38, t, 'G.T01.%s := NOT G.T01.%s;' % (h, h))
    # ---- alarm list
    box(16, 760, 1574, 132, 8)
    say(28, 764, 100, 26, '%d active', 'G.fbAlarms.nCount', size=15, n=8, bold=True)
    say(134, 764, 200, 26, '%d not acknowledged', 'G.fbAlarms.nUnack', size=15, n=8, bold=True)
    key(28, 800, 160, 44, 'Acknowledge all', 'G.AlmAck := TRUE;')
    for k in range(1, 6):
        a, y = 'G.fbAlarms.aLine[%d]' % k, 764 + (k - 1) * 25
        box(370, y + 3, 18, 18, 'SEL(%s.Prio = 0 OR (%s.Unack AND NOT G.fbAlarms.Flash), %s.Prio + 3, 8)' % (a, a, a))
        say(400, y, 80, 24, '%s', a + '.Tag', size=15, n=8, bold=True)
        say(480, y, 420, 24, '%s', a + '.Text', size=15, n=8)
        say(910, y, 200, 24, '%s', "SEL(%s.Prio = 0, SEL(%s.Unack, 'acknowledged', SEL(%s.Act, 'gone, not acknowledged', 'not acknowledged')), '')" % (a, a, a), n=8, color=GREY)
    p.done()


for n in ('Main', 'Style2'):                                 # both exist before one refers to the other
    if not one(n):
        app().create_visualobject(n)
q = Page('TrendT01', 460, 690, '#e9ebec')                    # the trend needs a recorder of the project, so it cannot live in the library
q.text(12, 6, 300, 32, 'Level control of T01', size=20, bold=True, bg='#e9ebec')
for i, (t, v, c) in enumerate((('Measured, %', 'PvUsed', '#0000ff'), ('Set value, %', 'Sp', '#ff8c00'), ('Output LIC01, %', 'Out', '#000000'))):
    q.rect(14, 60 + i * 26, 30, 6, c)
    q.text(54, 50 + i * 26, 200, 24, t, size=14, bg='#e9ebec')
    q.text(260, 50 + i * 26, 100, 24, '%.1f', 'G.LIC01.' + v, size=15, bold=True, bg='#e9ebec')
q.trend(6, 136, 448, 540, [('G.TrendPv', 'Blue'), ('G.TrendSp', 'DarkOrange'), ('G.TrendOut', 'Black')], 0, 100, 600)
q.done()
view('Main', 1)
view('Style2', 2)
