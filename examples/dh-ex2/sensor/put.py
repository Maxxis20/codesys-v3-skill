"""put.py <folder with a copy of src> : a switch BRK in front of the sensors TE1 and TE2A of the three controllers, for the bench (sensor.sh)"""
import pathlib
import sys

t = pathlib.Path(sys.argv[1])


def put(f, *pairs):
    s = (t / f).read_text(encoding="utf-8")
    for a, b in pairs:
        assert s.count(a) == 1, (f, a)
        s = s.replace(a, b)
    (t / f).write_text(s, encoding="utf-8")


new = "SIM_P2_TRIP : BOOL;\n    BRK : BOOL; // bench\n    BAD1 : REAL;\n    BAD2 : REAL;\n"
put("20_controllers.st", ("PROGRAM PLC_PRG\n", "PROGRAM DH_ALL\n"), ("SIM_P2_TRIP : BOOL;\n", new),
    ("\nTE1 := fbPlant.TE1;", "\nTE1 := SEL(BRK, fbPlant.TE1, BAD1);"), ("\nTE2A := fbPlant.TE2A;", "\nTE2A := SEL(BRK, fbPlant.TE2A, BAD2);"))
for f in "dh_fbd.json", "dh_ld.json":
    put(f, ("SIM_P2_TRIP : BOOL;\\n", new.replace("\n", "\\n")), ('"from": "fbPlant.TE1"', '"from": ["SEL", "BRK", "fbPlant.TE1", "BAD1"]'),
        ('"from": "fbPlant.TE2A"', '"from": ["SEL", "BRK", "fbPlant.TE2A", "BAD2"]'))
