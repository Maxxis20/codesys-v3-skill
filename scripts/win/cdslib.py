# -*- coding: utf-8 -*-
# cdslib.py - what cds.sh calls inside CODESYS; every job can use these functions too. The script API's own names
# (projects, online, system, librarymanager ...) are there as well.
from __future__ import print_function
import io, json, os, re, clr
clr.AddReference('System.Security')
from System import Guid
from System.IO import File
from System.Text import Encoding
from System.Security.Cryptography import ProtectedData, DataProtectionScope, SHA256
WORK = os.environ['CDS_WORK']
PROJECTS = os.path.join(WORK, 'projects')
DEVICE = 'CODESYS Control Win V3 x64'


class Rep(ImportReporter):
    bad = 0
    def error(self, m):
        self.bad += 1
        print('  import ERROR: %s' % m)
    def warning(self, m): print('  import warning: %s' % m)
    def resolve_conflict(self, o): return ConflictResolve.Replace
    def added(self, o): pass
    def replaced(self, o): pass
    def skipped(self, l):
        self.bad += 1
        print('  SKIPPED: %s' % list(l))
    def aborting(self): return False
    aborting = property(aborting)


def prj():
    if not projects.primary:
        raise SystemExit('no project is open: cds.sh new | open')
    return projects.primary


def one(name):
    """The object of that name, or None. find() gives a list."""
    a = prj().find(name, True)
    return a[0] if a else None


def app():
    return one('Application')


def close():
    if projects.primary:                 # saved first: a changed project would raise a question that nobody sees
        projects.primary.save()
        projects.primary.close()


def library(name):
    """A library by its title, newest version. add_library('<text>') takes the text but does not resolve."""
    lm = (app() or prj()).get_library_manager()              # in a library project the manager belongs to the project
    old = [r for r in lm.references if str(r.name).lstrip('#') == name]
    a = [l for l in librarymanager.get_all_libraries(False) if l.displayname.split(',')[0] == name]
    if not a:
        raise SystemExit('library not installed: ' + name)
    a.sort(key=lambda l: [int(x) for x in re.findall(r'\d+', l.displayname.split(',')[1])])
    if old:                                                 # a project keeps the version it was made with, also when a newer one is installed
        now = str(getattr(old[0], 'effective_resolution', '') or old[0].name)
        print('library in use: ' + now)
        if now != a[-1].displayname:                        # a line of its own: scripts/stamp.py takes the one above
            print('NEWEST INSTALLED: ' + a[-1].displayname + ': this project keeps the older one, a new project takes the newest')
    else:
        now = a[-1].displayname
        lm.add_placeholder(name, a[-1])
        print('library in use: ' + now)
    if '(System)' not in now:
        print('library sources: ' + library_sources(now))


MADE = os.path.join(PROJECTS, 'libraries.json')          # sha256 of each library file that make_library() installed -> the checksum of the sources it was made from


def library_sources(shown):
    """The checksum of the sources of an installed library, as the project names it. The installed FILE is looked up, not its version: a library that was made again under the same version is another one."""
    m = re.match(r'(.+), ([\d.]+) \((.*)\)$', shown)
    for r in librarymanager.repositories if m else ():
        d = os.path.join(str(r.root_folder), m.group(3), m.group(1), m.group(2))
        for f in os.listdir(d) if os.path.isdir(d) else ():
            if '.compiled-library' in f:
                h = sha256(os.path.join(d, f))
                return made().get(h) or 'not known, file ' + h[:16]
    return 'not known, no file found'


def sha256(path):
    return ''.join('%02x' % b for b in SHA256.Create().ComputeHash(File.ReadAllBytes(path)))


def made():
    if not os.path.exists(MADE):
        return {}
    with io.open(MADE, encoding='utf-8') as f:
        return json.load(f)


def library_info(name):
    """A list LibInfo in the application, served by OPC UA: which library this program was built with. A test reads it from the PLC, so it sees what is LOADED."""
    lm = app().get_library_manager()
    r = [r for r in lm.references if str(r.name).lstrip('#').split(',')[0] == name]
    if not r:
        raise SystemExit('library_info: the project has no library ' + name)
    now = str(getattr(r[0], 'effective_resolution', '') or r[0].name)
    g = app().find('LibInfo', False)
    text((g and g[0]) or app().create_gvl('LibInfo'), "{attribute 'qualified_only'}\n{attribute 'linkalways'}\n{attribute 'symbol' := 'read'}\nVAR_GLOBAL\n    s%s : STRING(120) := '%s, library sources %s';\nEND_VAR" % (name, re.sub(r'(\d+\.\d+\.\d+)\.0 ', r'\1 ', now), library_sources(now)))


def new(name, device=DEVICE):
    close()
    d = os.path.join(PROJECTS, name)
    if not os.path.isdir(d):
        os.makedirs(d)
    p = os.path.join(d, name + '.project')
    if os.path.exists(p):
        os.remove(p)
    ds = [x for x in device_repository.get_all_devices(device, None) if x.device_info.name == device]
    if not ds:
        raise SystemExit('device not installed: ' + device)
    pr = projects.create(p, True)
    pr.add('Device', ds[-1].device_id)
    pr.active_application = app()
    library('Standard')
    app().create_task_configuration().create_task('MainTask')
    pr.save()
    print('new project %s, %s %s, task MainTask' % (p, device, ds[-1].device_id.version))


def open_(name):
    close()
    pr = projects.open(os.path.join(PROJECTS, name, name + '.project'))
    pr.active_application = app()
    print('open %s' % pr.path)


def text(o, decl, body=None):
    if decl:
        o.textual_declaration.replace(decl)
    if body is not None:
        o.textual_implementation.replace(body)


def sources(folder, into=None):
    """objects.json (from st2cds.py) and *.xml of a folder into the application. An object of the same name is replaced.
    into: another place for them, e.g. the project itself when it is a library."""
    a = into or app()
    f = io.open(os.path.join(folder, 'objects.json'), encoding='utf-8')
    objs = json.load(f)
    f.close()
    for x in sorted(n for n in os.listdir(folder) if n.endswith('.xml')):
        n = x[:-4]
        for o in a.find(n, False):
            o.remove()
        r = Rep()
        a.import_xml(r, os.path.join(folder, x))
        if r.bad or not a.find(n, False):
            raise SystemExit('import of %s failed' % x)
        print('  %s (diagram)' % n)
    task = None if into else one('MainTask')
    for o in objs:
        n, k = str(o['name']), o['kind']
        old = a.find(n, False)
        if old:
            p = old[0]
            if k in ('GVL', 'DUT'):
                text(p, o['decl'])
                print('  %s (%s) changed' % (n, k.lower()))
                continue
            p.remove()
        if k == 'GVL':
            p = a.create_gvl(n)
        elif k == 'DUT':
            p = a.create_dut(n)
        elif k == 'FUNCTION':
            p = a.create_pou(n, PouType.Function, None, str(o['returns']))
        else:
            p = a.create_pou(n, PouType.Program if k == 'PROGRAM' else PouType.FunctionBlock)
        text(p, o['decl'], o.get('body'))
        for c in o.get('children', []):
            if c['kind'] == 'METHOD':
                q = p.create_method(str(c['name']), str(c['returns']) if c['returns'] else None)
            else:
                q = p.create_action(str(c['name']))
            text(q, c['decl'], c['body'])
        if n in ('MAIN', 'PLC_PRG') and task and n not in [str(x) for x in task.pous]:
            task.pous.add(n)
        print('  %s (%s)' % (n, k.lower()))
    prj().save()


def make_library(folder, name, version, company='Examples', visu=None):
    """The sources of a folder as a CODESYS library <name>, checked, saved compiled (no source inside) and installed on this machine.
    visu: a function that adds pages to it, called with the project."""
    close()
    d = os.path.join(PROJECTS, name)
    if not os.path.isdir(d):
        os.makedirs(d)
    p = os.path.join(d, name + '.library')
    if os.path.exists(p):
        os.remove(p)
    pr = projects.create(p, True)
    i = pr.get_project_info()
    i.title, i.company, i.author, i.default_namespace = name, company, company, name
    i.version = tuple(int(x) for x in (version + '.0' * (3 - version.count('.'))).split('.'))   # four parts; missing ones are 0
    library('Standard')
    sources(folder, pr)
    if visu:
        visu(pr)
    bad = messages(lambda: pr.check_all_pool_objects())
    if bad:
        raise SystemExit('library not made')
    pr.save()
    c = os.path.join(d, name + '.compiled-library')
    pr.save_as_compiled_library(c)
    pr.close()
    r = [x for x in librarymanager.repositories]
    r = ([x for x in r if x.name == 'User'] or r)[0]
    librarymanager.install_library(c, r, True)
    t = os.path.join(folder, 'sources.txt')              # the checksum of the sources, when the caller sends it
    if os.path.exists(t):
        with io.open(t, encoding='utf-8') as f:
            n = dict(made(), **{sha256(c): f.read().strip()})
        with io.open(MADE, 'w', encoding='utf-8') as f:
            f.write(json.dumps(n, indent=1, sort_keys=True).decode('utf-8'))
    print('library %s %s installed: %s' % (name, version, [l.displayname for l in librarymanager.get_all_libraries(False) if l.displayname.startswith(name + ',')]))


def symbols():
    """A symbol configuration: every variable marked with the attribute 'symbol' is served by OPC UA."""
    if not one('Symbols') and not one('Symbol Configuration'):
        o = app().create_symbol_config(True, True, Guid('0141eb75-141b-4ea1-9a8c-75f952b22a6c'))
        print('  symbol configuration made: %s' % o.get_name())
    prj().save()


def build():
    """Generates code, prints the messages, returns the number of errors."""
    return messages(lambda: app().generate_code())


def messages(work):
    """Runs a check or a build, prints its messages, returns the number of errors."""
    for c in system.get_message_categories(False):
        system.clear_messages(c)
    work()
    bad = warn = 0
    for c in system.get_message_categories(True):
        for m in system.get_message_objects(c):
            s = int(m.severity)                          # 1 fatal error, 2 error, 4 warning
            g = re.match(r'Memory area \d+ contains\s+(.*?): size: (\d+) bytes.*memory gap: (\d+) bytes', m.text)
            if g:                                        # an online change needs room for the new beside the old
                print('  memory: %s: %d of %d kB free in one piece' % (g.group(1), int(g.group(3)) // 1024, int(g.group(2)) // 1024))
            if s not in (1, 2, 4):
                continue
            bad += s < 4
            warn += s == 4
            try:
                w = m.object.get_name()
            except Exception:
                w = '?'                                  # a message can name an object that is gone
            print('  %s %s%s %s [%s]' % ('error' if s < 4 else 'warning', m.prefix, m.number, m.text, w))
    prj().save()
    print('build: %d errors, %d warnings' % (bad, warn))
    return bad


def password():
    b = File.ReadAllBytes(os.environ.get('CDS_PLC_BIN') or os.path.join(WORK, 'plc.bin'))
    return Encoding.UTF8.GetString(ProtectedData.Unprotect(b, None, DataProtectionScope.LocalMachine))


def device():
    """The device, addressed to the PLC on this machine, signed in with the stored user."""
    d = one('Device')
    g = [x for x in online.gateways]
    if not g:                                            # none exists where only scripts ran
        g = [online.gateways.add_new_gateway('Gateway-1', {0: 'localhost', 1: 1217})]
    d.set_gateway_and_ip_address(g[0], '127.0.0.1', 11740)
    online.set_default_credentials(os.environ['CDS_PLC_USER'], password())
    return d


def first_user():
    """Once per PLC: makes its first user (an administrator)."""
    od = online.create_online_device(device())
    od.set_credentials_for_initial_user(os.environ['CDS_PLC_USER'], password(), True, False)
    print('first user made')


def change():
    """Build and ONLINE CHANGE of the running application: every variable that stays keeps its value, retained or not, new ones start with
    their start values. Needs the project as it was loaded last (load() saved it), else the PLC refuses and nothing is changed."""
    if build():
        raise SystemExit('not loaded')
    device()
    on = online.create_online_application(app())
    on.login(OnlineChangeOption.Force, False)
    system.delay(1000)
    print('changed online, state %s' % on.application_state)
    on.create_boot_application()
    on.logout()
    prj().save()


def load():
    """Build, FULL download into the soft PLC on this machine, start, boot application."""
    app().clean()                        # incremental builds fragment the memory: "Out of retain memory" although there is room
    if build():
        raise SystemExit('not loaded')
    device()
    on = online.create_online_application(app())
    on.login(OnlineChangeOption.Never, True)
    on.start()
    system.delay(1000)
    print('loaded, state %s' % on.application_state)
    on.create_boot_application()
    on.logout()
    prj().save()
