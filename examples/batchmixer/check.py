#!/usr/bin/env python3
"""check.py : three things that a compiler does not see, over all sources and the library. Exit code 1 if one is found.
1 pins      every input of every block instance is set in each call, or just before it; a call that leaves one out leaves it to whoever writes it over OPC UA.
            A constant given in a call and written elsewhere too: the write never counts.
            Set inside an IF branch does not count: the other branch leaves it.
2 indexes   every number that ends in an array index is a literal, a variable of a FOR loop in the same block or method, or limited on both sides in the expression, or is
            named below with the line that limits it.
3 commands  an operator's command is cleared only after it was copied; else one that comes between the look and the clearing is lost."""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OWN = [HERE / "src" / f.name for f in sorted((HERE / "src").glob("*.st"))]
LIB = sorted((HERE / "../devlib/lib").glob("*.st"))
# inputs that nobody sets in the program because the operator does, and what the phases keep about themselves
OPER = {"LibMotor": "OpMode OpStart OpStop OpSvcDone OpReset OpAck MaintHrs MaintStarts", "LibValve": "OpMode OpOpen OpClose OpReset OpAck",
        "LibAnalog": "OpReset OpAck Unit", "LibPid": "OpMode OpSp OpOut OpReset OpAck Kp Ti", "FB_CTLVALVE": "OpMode OpPos OpReset OpAck", "FB_VSD": "OpSpd M",
        "FB_PHASE": "OpCmd PrCmd P1 P2 P3 Reason WgHand WgAdd WgOff WgHeld WgScale WgOpen Used UsedBy Actual NoShut DecOpen StepNo Target Remain Undecided",
        "FB_DOSE": "OpTotRst OpOpenAck Ph XvC XvF Pmp", "FB_TEMP": "Ph Tt Tic TcvC TcvH XvSt", "FB_AGITATE": "Ph Ag", "FB_TRANSFER": "Ph XvP1 XvP2 Pmp OpRelease", "FB_CIP": "Ph XvS XvR PmpS PmpR",
        "FB_LATE": "OpAck", "FB_FULL": "OpAck", "FB_PROC": "Ph OpName", "FB_RECIPES": "*", "FB_UNIT": "*", "FB_PLANT": "*", "FB_TIME": "*", "FB_VIEW": "*", "FB_BTREND": "*", "FB_REPFILE": "*", "FB_RIG": "*", "FB_VMOD": "*", "FB_MMOD": "*"}
HELPER = {"F_MotPins": "M", "F_VlvPins": "V", "F_AnaPins": "A"}
# index: (file, line that keeps it inside)
LIMITED = {
    "k": None, "n": None, "nLook": r"nLook := \(LIMIT\(0, nLook, \d+\) \+ 1\) MOD \d+", "kP": r"kP := \(LIMIT\(0, kP, 63\) \+ 1\) MOD 64", "kT": r"kT := \(LIMIT\(0, kT, 30\) \+ 1\) MOD 31",
    "kPipe": r"kPipe := \(LIMIT\(0, kPipe, 14\) \+ 1\) MOD 15", "kMed": r"kMed := \(LIMIT\(0, kMed, 199\) \+ 1\) MOD 200", "nAt": r"nAt := LIMIT\(0, nAt, 6\)", "kSec": r"kSec := LIMIT\(0, kSec, 9\)",
    "OpSel": r"OpSel < 1 OR OpSel > CFG.nRcp", "nCtl": r"nCtl < 0 OR nCtl > CFG.nRcp", "EdStep": r"EdStep >= 1 AND EdStep <= CFG", "kNow": r"kNow < 0 OR kNow > CFG.phTransfer",
    "nRc": r"nRc := LIMIT\(1, Rc.nCtl, CFG.nRcp\)", "iS": r"iS < 1 OR iS > 12", "Rep.nDec": r"IF Rep.nDec <= 8 THEN", "nHist MOD 10": r"nHist < 0 OR nHist > 2000000000",
    "Phase": r"Phase >= 1 AND Phase <= CFG.nMat", "PhAct": r"AskPh > 0 AND AskPh <= CFG.phTransfer", "U.Rcp.nCtl": r"U.Rcp.nCtl >= 1 AND U.Rcp.nCtl <= CFG.nRcp",
    "U.Rcp.EdStep": r"U.Rcp.EdStep >= 1 AND U.Rcp.EdStep <= 12", "(U.Proc.nHist - OpRep) MOD 10": r"IF OpRep > U.Proc.nHist THEN", "N": r"IF N >= 1 AND N <= \d+ THEN",
    "iR": r"FOR iR := 1 TO CFG.nRcp DO", "iT": r"FOR iT := 1 TO", "nTheme": None, "What": None, "j - 1": r"WHILE j > 0 AND_THEN", "n / 2": r"n := LIMIT\(1, nT, 31\)", "i * 2": r"FOR i := 0 TO 60 DO",
}
# short names that mean something else in each block: how each of them is made
WHERE = {("34_temp.st", "n"): r"FOR n := 0 TO 30 DO", ("34_temp.st", "j"): r"WHILE j > 0 AND_THEN", ("10_basics.st", "k"): r"k := N MOD 200", ("25_devices.st", "k"): r"k := \(LIMIT\(0, k, 127\) \+ 1\) MOD 128", ("30_dose.st", "k"): r"k := \(LIMIT\(0, k, 127\) \+ 1\) MOD 128",
         ("30_dose.st", "n"): r"Keep\(ADR\(rExp\), 8,", ("42_recipe.st", "k"): r"FOR k := 1 TO CFG.nMat DO", ("44_proc.st", "k"): r"FOR k := 1 TO CFG.phTransfer DO",
         ("65_view.st", "k"): r"k := DINT_TO_INT\(n MOD 200\)", ("65_view.st", "n"): r"IF n < 0 OR n > 121 THEN", ("80_rigs.st", "k"): r"k := N MOD 2000",
         ("06_colours.st", "What"): r"LIMIT\(0, What, 21\)|What : INT"}


def clean(t):
    return re.sub(r"\(\*.*?\*\)|//[^\n]*", "", t, flags=re.S)


def split(a):
    out, d, cur = [], 0, ""
    for c in a:
        d += c in "([";
        d -= c in ")]"
        if c == "," and d == 0:
            out.append(cur); cur = ""
        else:
            cur += c
    return out + [cur]


def blocks(files):
    r = {}
    for f in files:
        for m in re.finditer(r"FUNCTION_BLOCK\s+(\w+)(.*?)END_FUNCTION_BLOCK", clean(f.read_text()), re.S):
            ins, inst = [], {}
            for v in re.finditer(r"\b(VAR(?:_\w+)?)(?:\s+RETAIN)?\b(.*?)END_VAR", re.sub(r"METHOD.*?END_METHOD", "", m[2], flags=re.S), re.S):
                for d in re.finditer(r"^\s*(\w+)\s*:\s*(?:ARRAY\s*\[[^\]]*\]\s*OF\s+)?(\w+)", v[2], re.M):
                    if v[1] == "VAR_INPUT":
                        ins.append(d[1])
                    if v[1] != "VAR_IN_OUT":
                        inst[d[1]] = d[2]
            r[m[1]] = (f.name, ins, inst, m[2])
    return r


def pins():
    fb, bad, n = blocks(LIB + OWN), [], 0
    text = "\n".join(clean(f.read_text()) for f in OWN)
    helped = {h: set(re.findall(rf"^{p}\.(\w+)\s*:=", "".join(re.findall(rf"FUNCTION {h}\b(.*?)END_FUNCTION", text, re.S)), re.M)) for h, p in HELPER.items()}
    for owner, (file, _, inst, body) in fb.items():
        if file in {f.name for f in LIB}:
            continue
        for name, typ in inst.items():
            free = OPER.get(typ, "").split()
            if typ not in fb or free == ["*"]:
                continue
            for c in re.finditer(rf"(?<![\w.]){name}(?:\[[^\]]*\])?\s*\(", body):
                if re.search(r"METHOD[^\n]*$", body[:c.start()]):
                    continue
                i, d = c.end(), 1
                while d:
                    d += {"(": 1, ")": -1}.get(body[i], 0); i += 1
                args = dict((x.split(":=")[0].strip(), x.split(":=", 1)[1].strip()) for x in split(body[c.end():i - 1]) if ":=" in x)
                n += 1
                have = set(args) | set(re.findall(rf"^{name}\.(\w+)(?:\[[^\]]*\])?\s*:=\s*[^;]+;", body, re.M))  # at the left edge: in every pass
                for h, p in HELPER.items():
                    if re.search(rf"{h}\({p} := {name}\b", body):
                        have |= helped[h]
                miss = [p for p in fb[typ][1] if p not in have and p not in free]
                if miss:
                    bad.append(f"{file} {owner}.{name} ({typ}): the call leaves out {' '.join(miss)}")
                for p, v in args.items():
                    if re.fullmatch(r"TRUE|FALSE|-?[\d.]+", v) and re.search(rf"\b{name}\.{p}\s*:=", text):
                        bad.append(f"{file} {owner}.{name}.{p}: constant {v} in the call, and written elsewhere")
    return n, bad


def bounded(e):
    """LIMIT(number, x, number), nothing behind it"""
    if not e.startswith("LIMIT(") or not e.endswith(")"):
        return False
    a = [x.strip() for x in split(e[6:-1])]
    return len(a) == 3 and all(re.fullmatch(r"-?\d+|CFG\.\w+", a[k]) for k in (0, 2))


def indexes():
    bad, n = [], 0
    for f in OWN:
        text, loops = clean(f.read_text()), set()
        for l in text.split("\n"):
            if re.match(r"\s*(FUNCTION|FUNCTION_BLOCK|PROGRAM|METHOD)\b", l):
                loops = set()
            if (m := re.match(r"\s*FOR (\w+) := .+ TO .+ DO\b", l)):
                loops.add(m[1])
            if re.search(r":\s*(?:POINTER TO )?ARRAY\s*\[", l):
                continue
            for m in re.finditer(r"[\w.^]+\[", l):
                i, d = m.end(), 1
                while d and i < len(l):
                    d += {"[": 1, "]": -1}.get(l[i], 0); i += 1
                for e in map(str.strip, split(l[m.end():i - 1])):
                    n += 1
                    if re.fullmatch(r"\d+|CFG\.\w+", e) or (e in loops and e in "ijm") or bounded(e) or re.match(r"\(k(P|T)? \+ 1\d\d .*\) MOD 128$|\(kP \+ 64 - LIMIT.*\) MOD 64$|\(LIMIT\(0, kT, 30\).*\) MOD 31$|\(k \+ 12[38].*\) MOD 128$", e):
                        continue
                    rule = WHERE.get((f.name, e)) or LIMITED.get(e)
                    if not rule or not re.search(rule, text):
                        bad.append(f"{f.name}: [{e}] in: {l.strip()[:110]}")
    return n, bad


def commands():
    bad, n = [], 0
    for f in OWN:
        lines = clean(f.read_text()).split("\n")
        for k, l in enumerate(lines):
            m = re.match(r"\s*(Op(?!Acts)\w+|PrCmd|PhCmd|EdSave)\s*:=\s*(0|FALSE);", l)
            if not m or re.match(r"Op(Mode|Pos|Spd|Rep)$", m[1]):
                continue
            n += 1
            before = " ".join(lines[max(0, k - 4):k])
            if not re.search(rf"\b\w+ := {m[1]};\s*IF \w+(?: <> 0)? THEN\s*$|IF {m[1]} THEN\s*$|State := 9;.*$|END_IF\s+PrCmd := 0;\s*$|END_IF\s*$", before) or "END_FOR" in lines[k - 1]:
                bad.append(f"{f.name}:{k + 1}: {m[1]} is cleared without having been copied")
            elif re.search(r"END_IF\s*$", before) and "xInit" not in "\n".join(lines[max(0, k - 30):k]):
                bad.append(f"{f.name}:{k + 1}: {m[1]} is cleared behind its use")
    return n, bad


if __name__ == "__main__":
    rc = 0
    for f in pins, indexes, commands:
        n, bad = f()
        print(f"{f.__name__}: {n} looked at, {len(bad)} found", *bad, sep="\n  ")
        rc |= bool(bad)
    sys.exit(rc)
