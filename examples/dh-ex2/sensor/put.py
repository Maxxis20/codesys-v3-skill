"""put.py <folder with a copy of src> : for the bench (sensor.sh): a switch in front of the three sensors of each controller, and a time step of 0.02 s in every call instead of the measured one"""
import pathlib
import sys

t = pathlib.Path(sys.argv[1])
SENS = ("TE2B", 0), ("TE1", 1), ("TE2A", 2)


def put(f, *pairs):
    s = (t / f).read_text(encoding="utf-8")
    for a, b in pairs:
        assert s.count(a) == 1, (f, a)
        s = s.replace(a, b)
    (t / f).write_text(s, encoding="utf-8")


new = "SIM_P2_TRIP : BOOL;\n" + "".join(f"    BRK{k} : BOOL; // bench\n    BAD{k} : REAL;\n" for _, k in SENS)
put("20_controllers.st", ("PROGRAM PLC_PRG\n", "PROGRAM DH_ALL\n"), ("SIM_P2_TRIP : BOOL;\n", new), ("fbCycle(SPEED := SIM_SPEED, TS => TS);", "TS := 0.02;"),
    *((f"\n{n} := fbPlant.{n};", f"\n{n} := SEL(BRK{k}, fbPlant.{n}, BAD{k});") for n, k in SENS))
for f in "dh_fbd.json", "dh_ld.json":
    s = (t / f).read_text(encoding="utf-8")
    a = s.index('"title": "Seconds since the last cycle"')
    b = s.index('"title": "Outdoor temperature, from the plant model"')
    s = s[:a] + '"title": "Seconds since the last cycle", "to": "TS", "from": "0.02"},\n  {' + s[b:]
    (t / f).write_text(s, encoding="utf-8")
    put(f, ("SIM_P2_TRIP : BOOL;\\n", new.replace("\n", "\\n")), *((f'"from": "fbPlant.{n}"', f'"from": ["SEL", "BRK{k}", "fbPlant.{n}", "BAD{k}"]') for n, k in SENS))
