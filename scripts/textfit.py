#!/usr/bin/env -S uv run -q
# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow"]
# ///
"""textfit.py - does every text of a page fit into its box? A WebVisu page neither wraps a text nor says so: it cuts it.

  uv run textfit.py <page.py> <functions.st> [<samples.json>] [-v]

Runs the page script (win/visu.py) without CODESYS and measures every text and button in Arial. Behind a variable the longest text counts that the
expression can give: SEL, CONCAT, INT_TO_STRING, and the functions of functions.st with every text that they assign. samples.json: {"pattern of a
variable or a call": "its longest text"}. An expression that it cannot follow is an error too: give it a sample. Exit code 1: something does not fit."""
import json
import re
import sys
from pathlib import Path

from PIL import ImageFont

FONTS = "/System/Library/Fonts/Supplemental/Arial%s.ttf", "C:/Windows/Fonts/arial%s.ttf", "/usr/share/fonts/truetype/msttcorefonts/Arial%s.ttf"
fonts, seen, SAMPLES, FUNCS = {}, [], {}, {}


def width(t, size, bold):
    k = (size, bold)
    if k not in fonts:
        for f in FONTS:
            f = f % ((("_Bold" if "msttcore" in f else "bd" if "Windows" in f else " Bold")) if bold else "")
            if Path(f).exists():
                fonts[k] = ImageFont.truetype(f, size * 10)
                break
        else:
            raise SystemExit("no Arial on this computer")
    return fonts[k].getlength(t) / 10


def split(s):
    """the arguments of a call"""
    out, deep, quote, cur = [], 0, False, ""
    for c in s:
        quote ^= c == "'"
        deep += 0 if quote else (c in "([") - (c in ")]")
        if c == "," and not deep and not quote:
            out.append(cur)
            cur = ""
        else:
            cur += c
    return [x.strip() for x in out + [cur]]


def longest(e, depth=0):
    e = e.strip()
    m = re.fullmatch(r"'((?:[^'$]|\$.)*)'", e)
    if m:
        return m[1].replace("$B0", "°").replace("$'", "'")
    for k, v in SAMPLES.items():
        if re.fullmatch(k, e):
            return v
    m = re.fullmatch(r"(\w+)\((.*)\)", e, re.S)
    if not m or depth > 12:
        raise ValueError(e)
    f, a = m[1], split(m[2])
    if f == "SEL":
        return max((longest(x, depth + 1) for x in a[1:]), key=lambda t: width(t, 10, False))
    if f == "CONCAT":
        return longest(a[0], depth + 1) + longest(a[1], depth + 1)
    if f in ("INT_TO_STRING", "DINT_TO_STRING"):
        return "88"
    if f == "F_Dec":
        return "188.8" if a[1] == "1" else "1888"
    if f == "F_Show":                                        # value, digits, unit, bad, text when bad
        u = longest(a[2], depth + 1)
        return max(("188.8" if a[1] == "1" else "100" if "%" in u else "1888") + u, longest(a[4], depth + 1), key=lambda t: width(t, 10, False))
    if f in FUNCS:
        return max((longest(x, depth + 1) for x in FUNCS[f]), key=lambda t: width(t, 10, False))
    raise ValueError(e)


class Any:
    """stands for everything of CODESYS that the page script touches"""
    def __getattr__(self, n): return Any()
    def __call__(self, *a, **k): return Any()
    def __iter__(self): return iter(())
    def __bool__(self): return False


class Page:
    def __init__(self, name, w, h, *a, **k):
        self.name, self.v, self.n, self.wide = name, Any(), 0, w

    def __getattr__(self, n): return lambda *a, **k: Any()

    def put(self, x, y, w, h, text, var, size, bold, align="LEFT"):
        seen.append((self.name, x, y, w, h, text, var, size, bold, self.wide))
        return Any()

    def text(self, x, y, w, h, text, var=None, size=16, color=None, align="LEFT", bold=False, **k):
        return self.put(x, y, w, h, text, var, size, bold)

    def button(self, x, y, w, h, text, st=None, size=16, var=None, **k):
        return self.put(x, y, w, h, text, var, size, False)

    def goto(self, x, y, w, h, text, page, size=16, **k):
        return self.put(x, y, w, h, text, None, size, False)


def sample(text, var):
    def put(m):
        f = m[0]
        return "%" if f == "%%" else longest(var) if f == "%s" else "88" if f.endswith("d") else "188.8" if f.endswith(".1f") else "1888" if f.endswith(".0f") else "188.88"
    return re.sub(r"%(?:%|[0-9.]*[a-z])", put, text) if var else text


def main(a):
    verbose, a = "-v" in a, [x for x in a if x != "-v"]
    if len(a) < 2:
        raise SystemExit(__doc__)
    st = Path(a[1]).read_text(encoding="utf-8")
    for m in re.finditer(r"^FUNCTION (\w+) : STRING.*?$(.*?)^END_FUNCTION", st, re.S | re.M):
        FUNCS[m[1]] = [x for x in re.findall(rf"\b{m[1]} := (.*?);", m[2], re.S)]
    if len(a) > 2:
        SAMPLES.update(json.loads(Path(a[2]).read_text(encoding="utf-8")))
    g = dict(Page=Page, one=lambda n: None, app=lambda: Any(), InputActionEventType=Any(), KEEP=False, INK="#1f2933", rgb=lambda s: Any())
    exec(compile(Path(a[0]).read_text(encoding="utf-8"), a[0], "exec"), g)
    bad = {}
    for name, x, y, w, h, text, var, size, bold, wide in seen:
        if x < 0 or x + w > wide:
            bad[f"its box ends at {x + w}, the page at {wide}: a Frame would show the whole page smaller"] = f"{name} {x},{y}"
        try:
            t = sample(text, var)
        except ValueError as e:
            bad[f"cannot follow: {e}"] = f"{name} {x},{y}"
            continue
        n = width(t.replace("$B0", "°").replace("$'", "'"), size, bold)
        if verbose:
            print(f"{name} {x},{y} {n:.0f} of {w}: {t}")
        if n > w or size > h:
            bad[f"{n:.0f} pixels in a box of {w}: '{t}'"] = f"{name} {x},{y}"
    for k, v in bad.items():
        print(f"{v}  {k}")
    print(f"{len(seen)} texts, {len(bad)} do not fit" if bad else f"{len(seen)} texts, all fit")
    return 1 if bad or not seen else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
