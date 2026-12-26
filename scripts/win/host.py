# -*- coding: utf-8 -*-
# host.py - runs inside CODESYS (--noUI --runscript): waits for jobs and runs them, the project stays open between them.
# A job is a file job-<id>.py in the host folder. Its output goes to out-<id>.txt; done-<id>.txt ends it ("ok" or "failed").
# A job that raises a question hangs the host: cds.sh then ends the process.
from __future__ import print_function
import io, os, sys, traceback
H = os.path.join(os.environ['CDS_WORK'], 'host')


class Out(object):
    def __init__(self, path):
        self.f = io.open(path, 'w', encoding='utf-8')

    def write(self, s):
        self.f.write(s.decode('utf-8', 'replace') if isinstance(s, bytes) and str is bytes and not isinstance(s, type(u'')) else s)
        self.f.flush()

    def flush(self):
        self.f.flush()


def put(name, text):
    p = os.path.join(H, name)
    f = io.open(p + '.tmp', 'w', encoding='utf-8')
    f.write(u'' + text)
    f.close()
    os.rename(p + '.tmp', p)            # the reader never sees half a file


def source(path):
    f = io.open(path, 'r', encoding='utf-8-sig')
    t = f.read()
    f.close()
    return t


def run(name, i):
    old = sys.stdout, sys.stderr
    out = Out(os.path.join(H, 'out-%s.txt' % i))
    sys.stdout = sys.stderr = out
    g = dict(globals())
    g['__name__'] = 'job'
    ok = u'ok'
    try:
        for f in ('cdslib.py', 'visu.py'):          # read again for every job: a changed library needs no restart
            p = os.path.join(H, f)
            if os.path.exists(p):
                exec(compile(source(p), f, 'exec'), g)
        exec(compile(source(os.path.join(H, name)), name, 'exec'), g)
    except SystemExit as e:
        if e.code:
            ok = u'failed'
            print('stopped: %s' % e.code)
    except BaseException:
        ok = u'failed'
        print(traceback.format_exc())
    sys.stdout, sys.stderr = old
    out.f.close()
    put('done-%s.txt' % i, ok)
    return bool(g.get('STOP_HOST'))


seen, stop = set(), False
put('ready.txt', u'ready')
while not stop:
    for n in sorted(os.listdir(H)):
        if n.startswith('job-') and n.endswith('.py') and n not in seen:
            seen.add(n)
            stop = run(n, n[4:-3]) or stop
    system.delay(100)
system.exit()
