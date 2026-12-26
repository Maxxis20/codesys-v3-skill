# -*- coding: utf-8 -*-
# visu.py - operator pages by script, for jobs of cds.sh:
#   p = Page('Main', 1600, 900, '#e9edf1')          the first page of a project becomes the start page of the WebVisu
#   p.rect(x, y, w, h, fill, line=None, radius=False, when=None, on=None, onLine=None)
#       when: BOOL expression in ST; while it is TRUE the fill is "on" (and the frame "onLine")
#   p.ellipse(...)                                  same arguments as rect; colour='<DWORD expression>' for more than two states
#       (do not stack elements with show= under another one: what becomes visible can be painted over its neighbour)
#   p.polygon([(x, y), ...], fill, line, when=None, on=None)
#   p.text(x, y, w, h, text, var=None, size=16, color=INK, align='LEFT', bold=False, when=None, on=None, bg=None, show=None)
#       var: the text holds one placeholder (%s %d %.1f) and shows this variable; when/on: the letters change colour
#   p.button(x, y, w, h, text, st, size=16, fill=.., color=.., when=None, on=None)      st: ST run by a click
#   p.number(x, y, w, h, var, fmt='%.1f', low=None, high=None)                         a click opens the entry
#   p.trend(x, y, w, h, var, low, high, seconds)    one trend a project, a sample a second, from a template made by hand;
#       var: a REAL, or a list of (variable, colour name of TREND)
#   p.frame(x, y, w, h, [(page, {parameter: expression}), ...], switch=None)      other pages inside this one; switch: INT expression, 0 =
#       the first page of the list
#   p.switch(element, frame, n)                    a click on the element shows page n of that frame, only in this browser
#   p.goto(x, y, w, h, text, page)                  a button that shows another page, only in this browser
#   Page(name, w, h, bg, into=project, declare='VAR_IN_OUT ... END_VAR')    a page inside a library project; a page with parameters
#   rect, ellipse, polygon, text, button: colour=   ST expression for the fill, DWORD 16#FFrrggbb; text also ink= for the letters
#   any element: show='<BOOL expression>' makes it visible only then
#   p.move(element, x=, y=, top=, bottom=, right=)  INT expressions: shifts it, or moves only that edge (a filling tank, a bar)
#   p.curve(points, n, colour, width=2)             a line from the PLC: points = variable, POINTER TO ARRAY OF VisuElems.VisuElemBase.VisuStructPoint
#       (INT iX, iY in pixels of the page), n = how many of them; the program fills the array
#   Page(..., declare=.., dialog=True)              a page that opens over others: p.opens(element, page, {parameter: expression}) and, inside it,
#       p.closes(element, page); an ST action added to the element before it runs first
#   p.done()                                        always last
# An element without anything variable is drawn behind all that have something: give it a when= too if it must lie on top.
# The page needs a background of the full size: Page() draws it, so clicks and page use the same coordinates.
# Measured with visualisation 4.9, English user interface: the property names are the labels of the property view.
import clr
clr.AddReference('System.Drawing')
from System.Drawing import Color
INK = '#1f2933'
TREND = {'Blue': 0x0000ff, 'DarkOrange': 0xff8c00, 'Black': 0x000000, 'Red': 0xff0000, 'Green': 0x008000}      # names that the tool knows


def rgb(s):
    n = int(s.lstrip('#'), 16)
    return Color.FromArgb(n >> 16 & 255, n >> 8 & 255, n & 255)      # the only form that a colour property takes


class Page(object):
    def __init__(self, name, w, h, bg, into=None, declare=None, dialog=False):
        home = into or app()
        old = one(name)
        if old:                          # emptied, not removed: the WebVisu keeps its start page
            self.v = old
            self.v.begin_modify()
            for e in list(self.v.visual_element_list):
                self.v.visual_element_list.remove(e)
        else:
            home.create_visualobject(name)
            self.v = one(name)
            if declare:
                self.declare(home, declare, dialog)
            self.v.begin_modify()
        for o in prj().find('TargetVisu', True):
            o.remove()                   # it would cover the whole screen of the PLC machine
        self.n = 0
        self.bg = bg
        self.rect(0, 0, w, h, bg)

    def declare(self, home, text, dialog=False):
        """The parameters of a page. There is no call for it: native export, the text replaced, imported again."""
        name, x = self.v.get_name(), os.path.join(os.environ['CDS_WORK'], 'host', 'declare.export')
        prj().export_native([self.v], x, False)
        a, k = re.subn(r'(<Single Name="TextBlobForSerialisation" Type="string">VAR_IN_OUT)[^<]*(</Single>)',
                       lambda q: '<Single Name="TextBlobForSerialisation" Type="string">' + text + q.group(2), File.ReadAllText(x))
        if k != 1:
            raise SystemExit('%s: %d declarations in the export' % (name, k))
        if dialog:                           # 0 page, 1 dialog, 2 input keypad
            a = a.replace('<Single Name="VisuUsageType" Type="int">0<', '<Single Name="VisuUsageType" Type="int">1<')
        File.WriteAllText(x, a)
        self.v.remove()
        home.import_native(x)
        self.v = one(name)

    def frame(self, x, y, w, h, pages, switch=None, show=None):
        f = self.add('Frame', self.place(x, y, w, h), show)
        refs = []
        for name, par in pages:
            q = self.v.create_frame_reference(name)
            for k in sorted(par):
                q.set_parameter(k, par[k])
            refs.append(q)
        f.set_frame_references(refs)
        if switch:
            f.set_property('Switch frame variable.Variable', switch)
        return f

    def add(self, kind, props, show=None):
        e = self.v.visual_element_list.add_element(getattr(VisualElementType, kind))
        if show:
            props = props + [('State variables.Invisible', 'NOT (%s)' % show)]
        for k, x in props:
            try:
                e.set_property(k, x)
            except Exception as err:
                raise SystemExit('%s: %s = %r: %s' % (kind, k, x, str(err)[:200]))
        self.n += 1
        return e

    def place(self, x, y, w, h):
        return [('Position.X', x), ('Position.Y', y), ('Position.Width', w), ('Position.Height', h)]

    def colours(self, fill, line, when, on, onLine, colour=None):
        a = [('Color variables.Normal state.Fill color', colour)] if colour else []
        if colour and not line:              # no frame: it gets the colour of the fill
            a.append(('Color variables.Normal state.Frame color', colour))
        a += [('Colors.Normal state.Fill color', rgb(fill)), ('Colors.Normal state.Frame color', rgb(line or fill))]
        if when:
            a += [('Color variables.Toggle color', when), ('Colors.Alarm state.Fill color', rgb(on)),
                  ('Colors.Alarm state.Frame color', rgb(onLine or line or on))]
        return a

    def rect(self, x, y, w, h, fill, line=None, radius=False, when=None, on=None, onLine=None, show=None, colour=None):
        return self.add('RoundedRectangle' if radius else 'Rectangle', self.place(x, y, w, h) + self.colours(fill, line, when, on, onLine, colour), show)

    def ellipse(self, x, y, w, h, fill, line=None, when=None, on=None, onLine=None, show=None, colour=None):
        return self.add('Ellipse', self.place(x, y, w, h) + self.colours(fill, line, when, on, onLine, colour), show)

    def polygon(self, points, fill, line=None, when=None, on=None, onLine=None, show=None, colour=None):
        a = []
        for i, (x, y) in enumerate(points + [points[-1]] * (5 - len(points))):      # a new polygon has five points, none can be removed
            a += [('Position.Points.[%d].X' % i, x), ('Position.Points.[%d].Y' % i, y)]
        return self.add('Polygon', a + self.colours(fill, line, when, on, onLine, colour), show)

    def font(self, size, color, bold, when, on, ink=None):
        a = [('Font variables.Font name', "'Arial'"), ('Font variables.Size', str(size))]
        c = 'DWORD#16#FF%s' % color.lstrip('#').upper()
        if when:
            c = 'SEL(%s, %s, DWORD#16#FF%s)' % (when, c, on.lstrip('#').upper())
        a.append(('Font variables.Color', ink or c))
        if bold:
            a.append(('Font variables.Flags', '2'))         # 1 is italic
        return a

    def text(self, x, y, w, h, text, var=None, size=16, color=INK, align='LEFT', bold=False, when=None, on=None, bg=None, show=None, colour=None, ink=None, line=None):
        a = self.place(x, y, w, h) + self.colours(bg or '#ffffff', line, None, None, None, colour)
        a += [('Texts.Text', text), ('Text properties.Horizontal alignment', align)] + self.font(size, color, bold, when, on, ink)
        if var:
            a.append(('Text variables.Text variable', var))
        return self.add('Rectangle', a, show)

    def button(self, x, y, w, h, text, st, size=16, fill='#e2e6eb', color=INK, line='#aab4be', when=None, on=None, show=None, colour=None, action=None, ink=None, var=None):
        a = self.place(x, y, w, h) + self.colours(fill, line, when, on, None, colour) + [('Texts.Text', text)] + self.font(size, color, False, None, None, ink)
        if var:
            a.append(('Text variables.Text variable', var))
        e = self.add('RoundedRectangle', a, show)
        if not (st or action):               # the caller adds what a click does
            return e
        e.add_input_action(action or self.v.input_action_factory.create_execute_st_code(st), InputActionEventType.OnMouseClick)
        return e

    def switch(self, e, frame, n):
        e.add_input_action(self.v.input_action_factory.create_switch_frame_visualization_locally(frame, n), InputActionEventType.OnMouseClick)
        return e

    def opens(self, e, dialog, par):
        """a click on the element opens a page made with dialog=True in the middle, only in this browser; par: its parameters,
        VAR_INPUT only: the dialog works on a copy, so give it a number and let it use a global array"""
        e.add_input_action(self.v.input_action_factory.create_open_dialog(dialog, par, [], True, True, '0', '0'), InputActionEventType.OnMouseClick)
        return e

    def closes(self, e, dialog):
        e.add_input_action(self.v.input_action_factory.create_close_dialog(dialog, 'OK'), InputActionEventType.OnMouseClick)
        return e

    def goto(self, x, y, w, h, text, page, **k):
        return self.button(x, y, w, h, text, None, action=self.v.input_action_factory.create_change_shown_visualization(ChangeShownVisualizationType.Assignment, page), **k)

    def number(self, x, y, w, h, var, fmt='%.1f', size=18, show=None):
        a = self.place(x, y, w, h) + self.colours('#ffffff', '#808890', None, None, None)
        a += [('Texts.Text', fmt), ('Text variables.Text variable', var), ('Text properties.Horizontal alignment', 'RIGHT')]
        e = self.add('Rectangle', a + self.font(size, INK, False, None, None), show)
        e.add_input_action(self.v.input_action_factory.create_write_variable_default(), InputActionEventType.OnMouseClick)
        return e

    def trend(self, x, y, w, h, var, low, high, seconds):
        """The script API cannot create a trend. The page Tmpl with the element is made once by hand (trend_template()), the recorder is a template;
        the page is shown in a Frame."""
        if not os.path.exists(os.path.join(os.environ['CDS_WORK'], 'host', 'templates', 'trend-page.export')):
            raise SystemExit('no trend template yet: reference/operator-page.md, "The trend template, once"')
        lines = var if isinstance(var, list) else [(var, 'Blue')]
        def fill(name, pairs, modes=(), size=None, more=False):
            t = File.ReadAllText(os.path.join(os.environ['CDS_WORK'], 'host', 'templates', name))
            if more:                                         # one item of this list for each line
                i = t.index('>', t.index('<List Name="TraceMgrVariables"')) + 1
                j = t.index('<Single Name="VariableName" Type="string">G.rValue<', i)
                q = re.compile(r'<(/?)Single\b[^>]*?(/?)>')
                deep, k = 0, i
                while True:                                  # the end of the first item
                    m = q.search(t, k)
                    k = m.end()
                    deep += -1 if m.group(1) else 0 if m.group(2) else 1
                    if deep == 0:
                        break
                item, items = t[i:k], ''
                for v, c in lines:
                    n = TREND[c] - 0x1000000                    # -16776961 is blue
                    items += item.replace('>G.rValue<', '>%s<' % v).replace('>-16776961<', '>%d<' % n).replace('>Blue<', '>%s<' % c)
                t = t[:i] + items + t[k:]
            if size:                                         # the page stores its size, a Frame scales by it
                t = re.sub(r'(<Single Name="Width" Type="int">)\d+<', lambda q: q.group(1) + '%d<' % size[0], t)
                t = re.sub(r'(<Single Name="Height" Type="int">)\d+<', lambda q: q.group(1) + '%d<' % size[1], t)
            for axis, n in modes:                            # scale of an axis: 0 auto, 1 fixed length, 2 fixed
                t, k = re.subn(r'(<Single Name="%s"[^>]*>\s*<Single Name="Mode" Type="int">)0<' % axis, lambda q: q.group(1) + '%d<' % n, t)
                if k != 1:
                    raise SystemExit('%s: %d times the axis %s' % (name, k, axis))
            for a, b in pairs:
                if t.count(a) != 1:
                    raise SystemExit('%s: %d times %s; the trend in it must have the default settings' % (name, t.count(a), a))
                t = t.replace(a, b)
            q = os.path.join(os.environ['CDS_WORK'], 'host', 'gen-' + name)
            File.WriteAllText(q, t)
            app().import_native(q)
        num = lambda n, a, v: ('<Single Name="%s" Type="double">%s</Single>' % (n, a), '<Single Name="%s" Type="double">%s</Single>' % (n, v))
        for n in ('Tmpl', 'Trend Recording Manager'):
            if one(n):
                one(n).remove()
        fill('trend-recorder.export', [], more=True)
        fill('trend-page.export', [num('Max', 10000, seconds * 1000), num('Range', 10000, seconds * 1000), num('Min', -12, low), num('Max', 12, high),
                                   num('Range', 24, high - low), num('TickMarkFixedDistance', 1000, 60000),
                                   ('<Single Name="BufferEntries" Type="uint">100<', '<Single Name="BufferEntries" Type="uint">%d<' % (seconds + 1)),
                                   ('<Single Name="Value" Type="long">10000<', '<Single Name="Value" Type="long">%d<' % (seconds * 1000)),
                                   ('Type="uint">101<', 'Type="uint">%d<' % (seconds + 2))],
             (('tAxis', 1), ('yAxisCommon', 2)), (w, h))
        v = one('Tmpl')
        v.begin_modify()
        for k, n in self.place(0, 0, w, h):
            v.visual_element_list[0].set_property(k, n)
        v.end_modify()
        f = self.add('Frame', self.place(x, y, w, h))
        f.set_frame_references([self.v.create_frame_reference('Tmpl')])

    def move(self, e, x=None, y=None, top=None, bottom=None, right=None):
        for k, v in (('Absolute movement.Movement.X', x), ('Absolute movement.Movement.Y', y),
                     ('Relative movement.Movement top-left.Y', top), ('Relative movement.Movement bottom-right.Y', bottom),
                     ('Relative movement.Movement bottom-right.X', right)):
            if v:
                e.set_property(k, v)
        return e

    def curve(self, points, n, colour, width=2, show=None):
        return self.add('Polyline', [('Dynamic points.Array of points', points), ('Dynamic points.Number of points', n), ('Appearance.Line width', width),
                                     ('Color variables.Normal state.Frame color', colour)], show)

    def done(self):
        self.v.end_modify()                  # saved by load(), once
        print('page %s: %d elements' % (self.v.get_name(), self.n))


def trend_template():
    """Once per installation: the page Tmpl of the open project, with one trend made by hand, goes into the file that p.trend() uses."""
    v = one('Tmpl')
    if not v:
        app().create_visualobject('Tmpl')
        prj().save()
        raise SystemExit('an empty page Tmpl is made. By hand now: cds.sh stop, open this project in the CODESYS window, put one Trend on the page Tmpl, '
                         'change nothing on it, save, close. Then: cds.sh start, open <name>, trend-template')
    a = [str(e.get_property('Type of element')) for e in v.visual_element_list] if v else []
    if len(a) != 1 or 'Trend' not in a[0]:
        raise SystemExit('needs a page Tmpl with one trend and nothing else; it holds %s' % (a or 'nothing'))
    if not one('Tmpl_Trend1'):
        raise SystemExit('the trend recording is not called Tmpl_Trend1: name the page Tmpl before the trend is put on it')
    d = os.path.join(os.environ['CDS_WORK'], 'host', 'templates')
    if not os.path.isdir(d):
        os.makedirs(d)
    prj().export_native([v], os.path.join(d, 'trend-page.export'), True)
    print('trend template stored')


def login_page():
    """The Visualization Manager with user management and login page, made once by hand in the editor and exported; the first page keeps
    the name Main. The users are those of the PLC. Encryption (HTTPS) is a setting of the PLC, not of the project."""
    m = one('Visualization Manager')
    m.remove()
    app().import_native(os.path.join(os.environ['CDS_WORK'], 'host', 'templates', 'webvisu-login.export'))
    for o in prj().find('TargetVisu', True):
        o.remove()
    print('login page imported')
