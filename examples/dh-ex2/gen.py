"""gen.py : writes the three controllers into src/ from vars.st (the same variables for all).
ST: st_body.st. FBD and ladder: the networks below, turned into diagrams by netw.py (cds.sh up does it)."""
import json
import re
from pathlib import Path

HERE = Path(__file__).parent
VARS = (HERE / "vars.st").read_text(encoding="utf-8")

REALS = re.findall(r"^    (\w+) : REAL := ([-\d.]+);", VARS.split("END_VAR")[0], re.M)      # the inputs that a client can write
GUARD = """// Puts the last good number back when a value is none: NaN, infinite, above 2^40, or so near 0 (below about 1E-6) that dividing by it overflows.
// The bits are tested, a NaN is never compared. The value is read once: a client may write it between the check and the copy
FUNCTION F_GOOD : BOOL
VAR_INPUT
    pVal : POINTER TO DWORD; // ADR of the REAL
    pGood : POINTER TO DWORD;
END_VAR
VAR
    dwNow : DWORD;
    dwSize : DWORD;
END_VAR
dwNow := pVal^;
dwSize := dwNow AND DWORD#16#7FFFFFFF;
F_GOOD := dwSize = 0 OR dwSize >= DWORD#16#35800000 AND dwSize < DWORD#16#53800000;
IF F_GOOD THEN
    pGood^ := dwNow;
ELSE
    pVal^ := pGood^;
END_IF
END_FUNCTION

"""


def networks(ld):
    def fb(name, inputs, take=None, out=None):
        return {"fb": name, **({"take": take} if take else {}), "in": inputs, **({"out": out} if out else {})}

    def outside(v, low, high):                               # "not inside": a NaN is inside no range, so it is a sensor fault too; and one in a limit does not restart a delay
        return ["NOT", ["AND", ["GE", v, low], ["LE", v, high]]]
    pi = {"DZ": "0.5", "TS": "TS"}
    # a rung can start with a box, contacts follow: so the comparison first and the enable after it
    armed = outside("TE1", "DHW_LO_LIM", "DHW_HI_LIM")
    armed = ["AND", armed, "xEn1"] if ld else ["AND", "xEn1", armed]
    return [
        ("Seconds since the last cycle", "TS", fb("fbCycle", {"SPEED": "SIM_SPEED"}, "TS")),
        ("Outdoor temperature, from the plant model", "TE2B", "fbPlant.TE2B"),
        ("Hot water temperature", "TE1", "fbPlant.TE1"),
        ("Heating supply temperature", "TE2A", "fbPlant.TE2A"),
        ("Outdoor sensor fault", "TE2B_FAULT", fb("fbTe2b", {"X": "TE2B", "LOW": "-45.0", "HIGH": "50.0", "DELAY": "2.0", "TS": "TS"}, "FAULT", {"Y": "rTout", "LOST": "xLost0"})),
        ("Fallback value without a good one for 2 s", "rOut", ["SEL", "xLost0", "rTout", "TOUT_FALLBACK"]),
        ("Slow filter", "TE2B_F", fb("fbOutFilt", {"X": "rOut", "TAU": "TOUT_FILT_T", "MEAN": "TRUE", "TS": "TS"}, "Y")),
        ("Hot water sensor fault", "TE1_FAULT", fb("fbTe1", {"X": "TE1", "LOW": "-20.0", "HIGH": "120.0", "DELAY": "2.0", "TS": "TS"}, "FAULT", {"Y": "rT1", "LOST": "xLost1"})),
        ("Hot water pump P1", "P1_RUN", "DHW_ENABLE"),
        ("P1 motor protection: alarm only", "P1_FAULT", "SIM_P1_TRIP"),
        ("TC1 enabled", "xEn1", ["AND", "P1_RUN", "!xLost1"]),
        ("TC1: TV1 keeps TE1 at its set value", "TV1",
         fb("fbPI1", {"PV": "rT1", "SP": "DHW_SP", "EN_CTRL": "xEn1", "PBAND": "DHW_PID_P", "TI": "DHW_PID_I", **pi}, "Y")),
        ("Hot water temperature alarm", "DHW_TEMP_ALM", fb("fbAlm1", {"X": armed, "DELAY": "DHW_ALM_DLY", "TS": "TS"}, "Q")),
        ("Heating supply sensor fault", "TE2A_FAULT", fb("fbTe2a", {"X": "TE2A", "LOW": "-20.0", "HIGH": "120.0", "DELAY": "2.0", "TS": "TS"}, "FAULT", {"Y": "rT2", "LOST": "xLost2"})),
        ("Summer stop, heating wins", "SUMMER", fb("fbSummer", {
            "SET": fb("fbSumDly", {"X": ["NOT", ["LE", "TE2B_F", "SUM_STOP"]], "DELAY": "SUM_DLY", "TS": "TS"}, "Q"),
            "RESET1": ["LT", "TE2B_F", "SUM_START"]}, "Q1")),
        ("Heating pump P2", "P2_RUN", ["AND", "HEAT_ENABLE", "!SUMMER"]),
        ("P2 motor protection", "P2_FAULT", "SIM_P2_TRIP"),
        ("Heating curve", "HEAT_SP", fb("fbCurve", {"X": "TE2B_F", "YN20": "CRV_N20", "Y0": "CRV_0", "YP20": "CRV_P20",
                                                    "TSMIN": "TS_MIN", "TSMAX": "TS_MAX"}, "Y")),
        ("P2 tripped for 1 s in all: the integral of TC2 is cleared", "xP2Off", fb("fbP2Dly", {"X": "P2_FAULT", "DELAY": "1.0", "CLEAR": "1.0", "TS": "TS"}, "Q")),
        ("TC2 enabled", "xEn2", ["AND", "P2_RUN", "!xLost2", "!xP2Off"]),
        ("TC2: TV2 keeps TE2A on the curve, a P2 fault shuts it at once", "TV2",
         fb("fbPI2", {"PV": "rT2", "SP": "HEAT_SP", "EN_CTRL": "xEn2", "PBAND": "HEAT_PID_P", "TI": "HEAT_PID_I", **pi, "HOLD": "P2_FAULT"}, "Y")),
        ("Heating supply temperature alarm", "HEAT_TEMP_ALM",
         fb("fbAlm2", {"X": outside("TE2A", "HEAT_LO_LIM", "HEAT_HI_LIM"), "DELAY": "HEAT_ALM_DLY", "TS": "TS"}, "Q")),
        ("Common alarm", "ALARM_SUM",
         ["OR", "TE2B_FAULT", "TE1_FAULT", "DHW_TEMP_ALM", "TE2A_FAULT", "HEAT_TEMP_ALM", "P1_FAULT", "P2_FAULT"]),
        ("Plant model", None, fb("fbPlant", {"TV1": "TV1", "TV2": "TV2", "P1": "P1_RUN", "P2": "P2_RUN", "TOUT": "SIM_TOUT", "TAP": "SIM_TAP",
                                             "P1_TRIP": "SIM_P1_TRIP", "P2_TRIP": "SIM_P2_TRIP", "TS": "TS"}, None, {"P1_ON": "P1_ON", "P2_ON": "P2_ON"})),
    ]


(HERE / "src/20_controllers.st").write_text(
    "// Generated by gen.py. The controller in Structured Text\nFUNCTION_BLOCK FB_DhSt\n" + VARS + (HERE / "st_body.st").read_text() + "END_FUNCTION_BLOCK\n\n"
    "// GVL G\n{attribute 'qualified_only'}\nVAR_GLOBAL\n    {attribute 'symbol' := 'readwrite'}\n    DhSt : FB_DhSt;\n"
    "    {attribute 'symbol' := 'readwrite'}\n    DhFbd : FB_DhFbd;\n    {attribute 'symbol' := 'readwrite'}\n    DhLd : FB_DhLd;\nEND_VAR\n\n"
    + GUARD +
    "// All three controllers in one task, each with its own plant. Before them every REAL input that is no number goes back to its last good value: one NaN\n"
    "// in a set value would act in every cycle until somebody writes a number. One written after that check is caught by the blocks. Take these lines along when you copy a controller\nPROGRAM PLC_PRG\nVAR\n"
    + f"    aGood : ARRAY[1..3, 1..{len(REALS)}] OF REAL := [{', '.join([v for _, v in REALS] * 3)}]; // vars.st, in its order\n" + "END_VAR\n"
    + "".join(f"F_GOOD(ADR(G.{g}.{n}), ADR(aGood[{i}, {k}]));\n" for i, g in enumerate(("DhSt", "DhFbd", "DhLd"), 1) for k, (n, _) in enumerate(REALS, 1))
    + "G.DhSt();\nG.DhFbd();\nG.DhLd();\nEND_PROGRAM\n")
for lang in ("fbd", "ld"):
    nets = [{"title": t, "to": to, "from": e} if to else {"title": t, "call": e} for t, to, e in networks(lang == "ld")]
    (HERE / f"src/dh_{lang}.json").write_text(json.dumps(
        {"comment": "Generated by gen.py", "pou": f"FB_Dh{lang.capitalize()}", "type": "functionBlock", "lang": lang, "vars": VARS.strip(), "networks": nets}, indent=1) + "\n")
