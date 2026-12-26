# /// script
# requires-python = ">=3.10"
# dependencies = ["playwright", "asyncua==1.1.8", "cryptography", "pillow"]
# ///
"""webvisu.py - operates a WebVisu page in a headless Chrome and checks it against the PLC over OPC UA.

  uv run webvisu.py <host> <width>x<height> <file.steps> --bench      size = size of the page, so clicks use page coordinates
  uv run webvisu.py <host> --pin <sha256>      once per PLC: stores the certificate of its web server, if its fingerprint is the one that
                                               cds.sh certs read on the PLC itself

One step a line, # is a comment:
  click X Y                 enter X Y VALUE          click a number field, type the value, Enter
  until VAR=VALUE SECONDS   the PLC value must come within the time (numbers: within 0.5 %); also VAR<VALUE, VAR>VALUE
  wait SECONDS              shot FILE.png            beside the steps file; look at every picture
  colour X Y RRGGBB         the pixel gets that colour within 3 s
  reload                    the page as after F5 (the login page comes again: signs in again)

HTTPS only, port CDS_WEB_PORT (8080). The server's certificate must be the stored one, else nothing is typed. If the login page is
there it signs in with CDS_PLC_USER and CDS_PLC_PASSWORD (--login). Exit code 1 if a step failed, 3 if the connection
to the PLC was lost: then nothing is judged."""
import base64
import hashlib
import io
import os
import re
import ssl
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import opcua  # noqa: E402  the reader and writer of values beside this file
from cryptography import x509  # noqa: E402
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat  # noqa: E402
from PIL import Image  # noqa: E402
from playwright.sync_api import Error, sync_playwright  # noqa: E402

PORT = int(os.environ.get("CDS_WEB_PORT", "8080"))
NAME = "webvisu.invalid"      # no authority signs a certificate for .invalid: only the stored key opens this address


def browser_args(host, der):
    """Binds every connection of the browser to the key of the stored certificate. A look at the certificate beforehand is not enough: the browser
    opens connections of its own, and someone in between could answer those with another certificate."""
    key = x509.load_der_x509_certificate(der).public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
    return ["--ignore-certificate-errors-spki-list=" + base64.b64encode(hashlib.sha256(key).digest()).decode(),
            f"--host-resolver-rules=MAP {NAME} {f'[{host}]' if ':' in host else host}", "--no-proxy-server"]


def picture(pg):
    return Image.open(io.BytesIO(pg.screenshot())).convert("RGB")


def loaded(pg, secs=40):
    """WebVisu shows a red ring (205, 0, 28) until the page is there. A page of your own should not use just this red."""
    t = time.monotonic()
    while time.monotonic() - t < secs:
        seen = picture(pg).getcolors(1 << 24)
        if sum(n for n, (r, g, b) in seen if r > 180 and g < 12 and 10 < b < 50) < 500 and len(seen) > 20:
            return
        pg.wait_for_timeout(250)
    raise SystemExit("the page did not load")


def login(pg):
    """The login page of visualisation 4.9, made for 1024 x 768; it scales with the height. Signed in at the size of the page: the PLC puts its
    "Demo mode" sign at the right edge of the window that signed in and leaves it there."""
    w, h = pg.viewport_size["width"], pg.viewport_size["height"]
    if w * 768 < h * 1024:
        raise SystemExit("login: only for a window that is at least 4 : 3 wide")
    for y, t in ((245, os.environ["CDS_PLC_USER"]), (367, os.environ["CDS_PLC_PASSWORD"])):
        pg.mouse.click(w / 2, y * h / 768)
        pg.wait_for_timeout(400)
        pg.keyboard.press("ControlOrMeta+a")
        pg.keyboard.type(t)
    pg.mouse.click(w / 2, 568 * h / 768)
    pg.wait_for_timeout(3000)


def step(pg, p, w, here):
    if w[0] == "click":
        pg.mouse.click(int(w[1]), int(w[2]))
        pg.wait_for_timeout(300)
    elif w[0] == "enter":
        pg.mouse.click(int(w[1]), int(w[2]))
        pg.wait_for_timeout(1200)
        pg.keyboard.press("Control+a")
        pg.keyboard.type(w[3])
        pg.keyboard.press("Enter")
        pg.wait_for_timeout(1500)                            # a click while the entry still closes is lost
    elif w[0] == "until":
        n, op, v = re.fullmatch(r"([^=<>]+)([=<>])(.+)", w[1]).groups()
        try:
            want = opcua.value(v)
        except ValueError:
            want = v                             # a text
        if op != "=":
            return "after %.1f s" % p.wait(n, (lambda x: x < want) if op == "<" else (lambda x: x > want), float(w[2]))
        tol = abs(want) * 0.005 if isinstance(want, (int, float)) and not isinstance(want, bool) else 0
        return "after %.1f s" % p.wait(n, want, float(w[2]), tol)
    elif w[0] == "wait":
        pg.wait_for_timeout(float(w[1]) * 1000)
    elif w[0] == "shot":
        pg.screenshot(path=here / w[1])
    elif w[0] == "colour":
        t = time.monotonic()
        while (got := "%02x%02x%02x" % picture(pg).getpixel((int(w[1]), int(w[2])))) != w[3].lower():
            if time.monotonic() - t > 3:
                raise opcua.Failed("the pixel is " + got)
    else:
        raise SystemExit("unknown step: " + w[0])
    return ""


def main(a):
    if len(a) == 3 and a[1] == "--pin":
        return opcua.pin("webserver", a[0], ssl.PEM_cert_to_DER_cert(ssl.get_server_certificate((a[0], PORT))), a[2])
    if "--bench" not in a:
        raise SystemExit(__doc__)
    host, size, f = [x for x in a if not x.startswith("--")][:3]
    der = opcua.pinned("webserver", host, ssl.PEM_cert_to_DER_cert(ssl.get_server_certificate((host, PORT))), "webvisu.py")
    w, h = map(int, size.split("x"))
    bad = 0
    with opcua.session(host) as c, sync_playwright() as pw:
        p = opcua.Plc(c, False)                              # the page writes, this side only reads
        b = pw.chromium.launch(channel="chrome", args=browser_args(host, der))
        pg = b.new_page(viewport={"width": w, "height": h})      # never ignore_https_errors: it would undo browser_args
        try:
            pg.goto(f"https://{NAME}:{PORT}/webvisu.htm")
        except Error as e:
            if "ERR_CERT" in str(e):
                raise SystemExit(f"{host} showed the browser another certificate than the stored one, nothing typed") from None
            raise
        pg.wait_for_timeout(4000)
        loaded(pg)
        if "--login" in a:
            login(pg)
            pg.wait_for_timeout(1500)
            loaded(pg)
        for line in Path(f).read_text(encoding="utf-8").splitlines():
            words = line.split("#")[0].split()
            if not words:
                continue
            try:
                if words[0] == "reload":
                    pg.reload()
                    pg.wait_for_timeout(4000)
                    loaded(pg)
                    if "--login" in a:
                        login(pg)
                        pg.wait_for_timeout(1500)
                        loaded(pg)
                    print("ok    reload", flush=True)
                    continue
                res = "ok    " + line + "  " + step(pg, p, words, Path(f).resolve().parent)
            except opcua.Failed as e:
                res, bad = f"FAIL  {line}  {e}", bad + 1
            print(res.rstrip(), flush=True)
        b.close()
    print("all steps passed" if not bad else f"{bad} steps failed")
    return 1 if bad else 0


if __name__ == "__main__":
    opcua.end(main)
