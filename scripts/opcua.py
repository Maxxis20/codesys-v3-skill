# /// script
# requires-python = ">=3.10"
# dependencies = ["asyncua==1.1.8", "cryptography"]
# ///
"""opcua.py - read, write and test values of a CODESYS PLC over OPC UA, encrypted.  uv run opcua.py <host> <verb> ...

  read <variable> ...               e.g. G.Blink.xLamp
  write <variable>=<value> ...      TRUE FALSE 12 1.5 'text'
  --pin <sha256>                    once per PLC: stores the server's certificate, if its fingerprint is the one that cds.sh certs read on the PLC
  test <file.py> [part of a name]   the file has  def test_xxx(p):  functions; p has get, set, write, check, wait, stays

User in CDS_PLC_USER, password in CDS_PLC_PASSWORD (environment, never an argument). Writing needs --bench: it says that the host is
a test PLC. Only variables with {attribute 'symbol' := ...} are served. The PLC must trust this client's certificate.
The password goes only to a server that has the stored certificate; without a stored one nothing is sent.
Exit code 1: a test failed. Exit code 3: the connection was lost, so nothing is judged; values a test had set may still be set."""
import asyncio
import contextlib
import hashlib
import importlib.util
import logging
import os
import re
import sys
import time
import traceback
from pathlib import Path

from asyncua import ua
from asyncua.crypto.cert_gen import setup_self_signed_certificate
from asyncua.crypto.uacrypto import CertProperties
from asyncua.crypto.security_policies import SecurityPolicyBasic256Sha256
from asyncua.sync import Client
from cryptography.x509.oid import ExtendedKeyUsageOID

logging.disable(logging.CRITICAL)
D = Path(os.environ.get("CDS_HOME") or Path.home() / ".codesys-skill") / "opcua"
KEY, CERT = D / "key.pem", D / "cert.der"
URI = "urn:bench:opcua-client"
ROOT = os.environ.get("CDS_NODE_ROOT", "CODESYS Control Win V3 x64.Application")


class Failed(Exception):
    pass


LOST = """CONNECTION LOST: this run proves nothing, neither pass nor fail. Values that a test had set may still be set.
It is not known to come from the PLC: look first at the computer that runs this script. A VPN there can close all connections at once
(on a Mac:  /usr/bin/log show --last 5m --info --predicate 'process == "nesessionmanager"'  shows "Re-setting policies" then).
Is the PLC still running? Then repeat the whole run."""


def same(v, want, tol=0.0):
    if callable(want):
        return bool(want(v))
    if isinstance(v, bool) or isinstance(want, bool):       # 1 is not TRUE: a wrong type is a fault
        return isinstance(v, bool) and isinstance(want, bool) and v == want
    if isinstance(v, (int, float)) and isinstance(want, (int, float)):
        return abs(v - want) <= tol
    return v == want


class Plc:
    """p.get / p.set by variable name; p.check, p.wait and p.stays judge and raise Failed with the values seen."""

    def __init__(self, client, may_write, host=None):
        self.host, self.client, self.may_write, self.nodes, self.types, self.changed = host, client, may_write, {}, {}, {}

    def node(self, name):
        if name not in self.nodes:
            self.nodes[name] = self.client.get_node(f"ns=4;s=|var|{ROOT}.{name}")
        return self.nodes[name]

    @contextlib.contextmanager
    def line(self):
        """The library closes its socket on its own and then raises anything, even AttributeError: make it one kind of error."""
        try:
            yield
        except Exception as e:
            if type(e).__name__.startswith("BadSession"):    # the server has dropped or not yet activated the session: says nothing about the variable
                raise ConnectionError(f"the server refused the session ({type(e).__name__})") from e
            if getattr(self.client.aio_obj.uaclient.protocol, "state", None) != "open":
                raise ConnectionError(f"the OPC UA connection is closed ({type(e).__name__})") from e
            raise

    def get(self, name):
        try:
            with self.line():
                return self.node(name).read_value()
        except ua.UaStatusCodeError as e:
            raise Failed(f"{name}: {type(e).__name__}") from None

    def write(self, name, value):
        """The old value is not put back after the test: for commands that clear themselves."""
        if not self.may_write:
            raise PermissionError("nothing written: --bench says that this is a test PLC")
        if name not in self.types:
            with self.line():
                self.types[name] = self.node(name).read_data_type_as_variant_type()
        t = self.types[name]
        if t in (ua.VariantType.Float, ua.VariantType.Double):
            value = float(value)
        with self.line():
            self.node(name).write_value(ua.DataValue(ua.Variant(value, t)))

    def set(self, name, value):
        self.changed.setdefault(name, self.get(name))
        self.write(name, value)

    def restore(self):
        for name, value in reversed(list(self.changed.items())):
            self.write(name, value)
        self.changed = {}

    def check(self, name, want, tol=0.0):
        v = self.get(name)
        if not same(v, want, tol):
            raise Failed(f"{name} is {v!r}, expected {want!r}" + (f" +/- {tol}" if tol else ""))
        return v

    def wait(self, name, want, secs, tol=0.0):
        """Wait until the value is there; returns the seconds it took."""
        t0 = time.monotonic()
        while True:
            v, t = self.get(name), time.monotonic() - t0
            if same(v, want, tol):
                return round(t, 2)
            if t > secs:
                raise Failed(f"{name} is {v!r} after {secs} s" + ("" if callable(want) else f", expected {want!r}"))
            time.sleep(0.03)

    def stays(self, name, want, secs, tol=0.0):
        """The value must be there now and for the whole time."""
        t0 = time.monotonic()
        while True:
            self.check(name, want, tol)
            if time.monotonic() - t0 >= secs:
                return
            time.sleep(0.03)


def put_back(p, again=None, tries=5):
    """After a lost connection: what the test had changed gets its old values over a new one, or a repeat would take the changed ones for the old."""
    for i in range(tries if p.changed else 0):
        try:
            with (again or session)(p.host) as c:
                q = Plc(c, p.may_write)
                q.changed = p.changed
                n = len(q.changed)
                q.restore()
            print(f"{n} values put back over a new connection", flush=True)
            return True
        except Exception as e:
            why = f"{type(e).__name__}: {e}"
            time.sleep(2 if i + 1 < tries else 0)
    if p.changed:
        print(f"NOT put back, set them by hand: {p.changed} ({why})", flush=True)
    return not p.changed


def run(p, tests):
    bad = 0
    for name, f in tests:
        t0, res = time.monotonic(), "PASS"
        try:
            f(p)
        except Failed as e:
            res = f"FAIL  {e}"
        except ConnectionError:                              # no result of the PLC: the tests after it would only fail too
            print(f"{name:36} {time.monotonic() - t0:7.1f} s  not judged", flush=True)
            put_back(p)
            raise
        except Exception as e:                               # a broken test is not a passed one
            res = "ERROR " + traceback.format_exception_only(type(e), e)[-1].strip()
        try:
            p.restore()
        except ConnectionError:                              # a FAIL seen before the loss stays a result; a PASS is not one while the values are not back
            print(f"{name:36} {time.monotonic() - t0:7.1f} s  {res if res != 'PASS' else 'not judged'}", flush=True)
            put_back(p)
            raise
        except Exception as e:
            res = f"ERROR values not restored: {e}" if res == "PASS" else f"{res} (values not restored: {e})"
        bad += res != "PASS"
        print(f"{name:36} {time.monotonic() - t0:7.1f} s  {res}", flush=True)
    print(f"{len(tests) - bad} of {len(tests)} passed")
    return bad if tests else 1                               # no test found is no success


def value(s):
    if s.upper() in ("TRUE", "FALSE"):
        return s.upper() == "TRUE"
    if len(s) > 1 and s[0] == s[-1] == "'":
        return s[1:-1]
    return int(s) if s.lstrip("-").isdigit() else float(s)


def stored(kind, host):
    """The file with the certificate that this PLC must show; kind: server (OPC UA) or webserver."""
    return D / f"{kind}-{re.sub(r'[^0-9A-Za-z.-]', '_', host)}.der"


def pin(kind, host, served, want):
    """Stores the certificate a server shows, if it has the fingerprint that was read on the PLC itself."""
    have = hashlib.sha256(served).hexdigest()
    if have != want.lower().replace(":", ""):
        raise SystemExit(f"NOT stored: the server shows a certificate with the fingerprint\n  {have}\nCompare with the list of: scripts/cds.sh certs")
    D.mkdir(parents=True, exist_ok=True)
    stored(kind, host).write_bytes(served)
    print("stored:", stored(kind, host))
    return 0


def pinned(kind, host, served, tool):
    """The stored certificate; ends the program before anything is sent when there is none or the server shows another one."""
    f = stored(kind, host)
    if not f.exists():
        raise SystemExit(f"no certificate is stored for {host}, nothing sent. Read its fingerprint on the PLC (scripts/cds.sh certs), then: {tool} {host} --pin <sha256>")
    if f.read_bytes() != served:
        raise SystemExit(f"{host} shows another certificate than the stored one, nothing sent. If the PLC got a new one: --pin again")
    return served


def served_by(host):
    """The certificate that the OPC UA server of a host offers, asked without a user."""
    c = Client(f"opc.tcp://{host}:4840", timeout=6)
    try:
        a = [e.ServerCertificate for e in c.connect_and_get_server_endpoints() if e.SecurityMode == ua.MessageSecurityMode.SignAndEncrypt]
    finally:
        c.tloop.stop()
    if not a or not a[0]:
        raise SystemExit(f"{host} offers no encrypted endpoint, nothing sent")
    return a[0][: int.from_bytes(a[0][2:4], "big") + 4]       # the first of a chain


def connect(host):
    cert = pinned("server", host, served_by(host), "opcua.py")
    asyncio.run(setup_self_signed_certificate(KEY, CERT, URI, "bench", [ExtendedKeyUsageOID.CLIENT_AUTH], {}))
    c = Client(f"opc.tcp://{host}:4840", timeout=6)
    c.application_uri = URI
    c.set_security(SecurityPolicyBasic256Sha256, str(CERT), str(KEY), server_certificate=CertProperties(cert, "der"), mode=ua.MessageSecurityMode.SignAndEncrypt)
    c.set_user(os.environ["CDS_PLC_USER"])
    c.set_password(os.environ["CDS_PLC_PASSWORD"])
    return c


@contextlib.contextmanager
def session(host):
    """A connection. A fault while it closes must not hide the fault before it."""
    c = connect(host)
    c.connect()
    try:
        yield c
    finally:
        try:
            c.disconnect()
        except Exception as e:
            print("OPC UA connection was already gone at the end:", type(e).__name__, e, file=sys.stderr)
            c.tloop.stop()


def main(a):
    bench = "--bench" in a
    a = [x for x in a if x != "--bench"]
    if len(a) == 3 and a[1] == "--pin":
        return pin("server", a[0], served_by(a[0]), a[2])
    if len(a) < 3 or a[1] not in ("read", "write", "test"):
        raise SystemExit(__doc__)
    host, verb, rest = a[0], a[1], a[2:]
    with session(host) as c:
        p = Plc(c, bench, host)
        if verb == "test":
            spec = importlib.util.spec_from_file_location("bench_tests", rest[0])
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            return 1 if run(p, [(k, f) for k, f in vars(m).items() if k.startswith("test_") and callable(f) and (len(rest) < 2 or rest[1] in k)]) else 0
        for x in rest:
            n, _, v = x.partition("=")
            if verb == "write":
                p.write(n, value(v))
            print(n, "=", p.get(n))
    return 0


def end(main):
    """Runs main and ends the program with its exit code, always: after a lost connection a thread of the client library can hang a normal exit."""
    try:
        rc = main(sys.argv[1:])
    except ConnectionError as e:
        print(f"{LOST}\n({type(e).__name__}: {e})", file=sys.stderr)
        rc = 3
    except SystemExit as e:
        rc = e.code if isinstance(e.code, int) else 0 if e.code is None else print(e.code, file=sys.stderr) or 1
    except BaseException:
        traceback.print_exc()
        rc = 1
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(rc)


if __name__ == "__main__":
    end(main)
