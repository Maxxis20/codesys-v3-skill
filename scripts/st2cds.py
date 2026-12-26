#!/usr/bin/env python3
"""st2cds.py <source folder> <out folder> : IEC text files -> objects.json, step and network descriptions -> PLCopenXML

*.st holds any number of
  PROGRAM | FUNCTION_BLOCK | FUNCTION name ... END_PROGRAM | END_FUNCTION_BLOCK | END_FUNCTION
      inside, after the body:  METHOD ... END_METHOD   and   ACTION name: ... END_ACTION
  TYPE name : ... END_TYPE        (one type per TYPE block)
  VAR_GLOBAL ... END_VAR          (one block per list, named by a line  // GVL name  above it)
These keywords stand at the start of a line. Pragmas and comments directly above an object belong to it.
*.json with "steps" is an SFC (sfc.py), with "networks" FBD or ladder (netw.py)."""
import json
import pathlib
import re
import subprocess
import sys

NAME = r"[A-Za-z_]\w*"
MOD = r"(?:(?:PUBLIC|PRIVATE|PROTECTED|INTERNAL|FINAL|ABSTRACT)\s+)*"
START = re.compile(r"(PROGRAM|FUNCTION_BLOCK|FUNCTION|TYPE|VAR_GLOBAL)\b", re.I)
END = {"PROGRAM": "END_PROGRAM", "FUNCTION_BLOCK": "END_FUNCTION_BLOCK", "FUNCTION": "END_FUNCTION",
       "TYPE": "END_TYPE", "VAR_GLOBAL": "END_VAR"}
GVLNAME = re.compile(rf"\s*//\s*GVL\s+({NAME})\s*$", re.I)
HIDE = re.compile(r"//[^\n]*|\(\*.*?\*\)|/\*.*?\*/|'(?:\$.|[^'$\n])*'|\"(?:\$.|[^\"$\n])*\"", re.S)


def mask(t):
    """Comments and strings blanked, same length: keywords are looked for here. Nested comments are not supported."""
    return HIDE.sub(lambda m: re.sub(r"[^\n]", " ", m.group()), t)


def split_body(lines, ml, where):
    """Declaration = up to the last END_VAR before the first statement; the rest is the body."""
    end, invar = 0, False
    for k, m in enumerate(ml[1:], 1):
        w = m.strip()
        if not invar and re.match(r"VAR(_\w+)?\b", w, re.I):
            invar = True
        elif not invar and w and not w.startswith("{"):
            break
        if invar and re.search(r"\bEND_VAR\b", w, re.I):
            invar, end = False, k
    if invar:
        raise SystemExit(f"{where}: VAR without END_VAR")
    return "\n".join(lines[:end + 1]).rstrip(), "\n".join(lines[end + 1:]).strip("\n").rstrip()


def returns(line):
    m = re.search(r":\s*([^;]+?)\s*;?\s*$", line)
    return m.group(1) if m else None


def objects(text, src):
    text = text.lstrip("\ufeff").replace("\r\n", "\n")
    lines, ml = text.split("\n"), mask(text).split("\n")
    out, i, lead = [], 0, 0

    def find_end(a, b, word):
        for k in range(a, b):
            if re.match(word + r"\b", ml[k].strip(), re.I):
                return k
        raise SystemExit(f"{src}:{a + 1}: no {word}")

    while i < len(lines):
        m = START.match(ml[i])
        if not m:
            if ml[i].strip() and not ml[i].lstrip().startswith("{"):
                raise SystemExit(f"{src}:{i + 1}: text outside an object: {lines[i].strip()[:60]}")
            if not lines[i].strip():
                lead = i + 1
            i += 1
            continue
        kw = m.group(1).upper()
        j, head = find_end(i, len(lines), END[kw]), lines[lead:i]
        if kw == "VAR_GLOBAL":
            names = [x.group(1) for x in map(GVLNAME.match, head) if x]
            if len(names) != 1:
                raise SystemExit(f"{src}:{i + 1}: VAR_GLOBAL needs one line  // GVL name  directly above it")
            decl = [h for h in head if not GVLNAME.match(h)] + lines[i:j + 1]
            out.append(dict(kind="GVL", name=names[0], decl="\n".join(decl)))
        elif kw == "TYPE":
            nm = re.match(rf"TYPE\s+{MOD}({NAME})", " ".join(ml[i:j + 1]), re.I).group(1)
            out.append(dict(kind="DUT", name=nm, decl="\n".join(head + lines[i:j + 1])))
        else:
            kids, a, first = [], i + 1, j
            while a < j:
                y = re.match(rf"(METHOD|ACTION)\s+{MOD}({NAME})", ml[a], re.I)
                if not y:
                    if first < j and ml[a].strip():
                        raise SystemExit(f"{src}:{a + 1}: statements after the first METHOD or ACTION")
                    a += 1
                    continue
                k2 = y.group(1).upper()
                b = find_end(a, j, "END_" + k2)
                first = min(first, a)
                if k2 == "ACTION":
                    d, st = "", "\n".join(lines[a + 1:b]).strip("\n")
                else:
                    d, st = split_body(lines[a:b], ml[a:b], f"{src}: {y.group(2)}")
                kids.append(dict(kind=k2, name=y.group(2), decl=d, body=st, returns=returns(ml[a]) if k2 == "METHOD" else None))
                a = b + 1
            nm = re.match(rf"{kw}\s+{MOD}({NAME})", ml[i], re.I).group(1)
            d, st = split_body(lines[i:first], ml[i:first], f"{src}: {nm}")
            out.append(dict(kind=kw, name=nm, decl="\n".join(head + [d]), body=st, children=kids,
                            returns=returns(ml[i]) if kw == "FUNCTION" else None))
        i = lead = j + 1
    return out


def tool(name):
    here = pathlib.Path(__file__).resolve().parent
    for p in (here / name,):
        if p.exists():
            return p
    raise SystemExit(f"{name} is missing")


def main(src, out):
    src, out = pathlib.Path(src), pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    objs = [o for f in sorted(src.glob("*.st")) for o in objects(f.read_text(encoding="utf-8"), f.name)]
    names = [o["name"].lower() for o in objs]
    for f in sorted(src.glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        t = tool("sfc.py" if "steps" in d else "netw.py")
        subprocess.run([sys.executable, str(t), str(f), "--target", "codesys", "-o", str(out / (d["pou"] + ".xml"))], check=True)
        names.append(d["pou"].lower())
    twice = sorted({n for n in names if names.count(n) > 1})
    if twice:
        raise SystemExit("the same name twice: " + ", ".join(twice))
    if not names:
        raise SystemExit(f"no sources in {src}")
    (out / "objects.json").write_text(json.dumps(objs, indent=1), encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
