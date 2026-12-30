"""make.py <out file> : the bench sensor.st, the same lines for the three languages"""
import sys

L = ("St", 1), ("Fbd", 2), ("Ld", 3)
HEAD = '''// Made by make.py. Test bench: each controller beside a twin with a plant of its own that nobody disturbs. Many calls in each task cycle, each with a time step of 0.02 s.
// A case: both at rest (or both cold), then the sensors of the first are wrong for some calls, or its P2 trips, or both get a load
TYPE ST_Case :
STRUCT
    GO : BOOL;
    BUSY : BOOL;
    xCold : BOOL; // both start from nothing with the first call of the case; else after 1200 s
    nSens : INT := 6; // which sensors: 1 TE2B, 2 TE1, 4 TE2A
    kFirst : DINT; // call in which it begins. Then:
    nWild : DINT; // calls with rWild too much
    nBad : DINT; // calls with rBad
    nDead : DINT; // the first of them are all wrong, whatever nPer says
    nPer : DINT; // of nPer calls among them the last nPerOk are right
    nPerOk : DINT;
    nAfter : DINT; // the first calls after them, rAfter too much
    rWild : REAL;
    rBad : REAL := 500.0;
    rAfter : REAL;
    nTrip : DINT; // calls with P2 tripped, from the first call of the case
    nTripPer : DINT; // of nTripPer calls among them the last nTripOk are not tripped
    nTripOk : DINT;
    xTwin : BOOL; // the twin trips too
    rTap : REAL; // l/min for both from the first call on
    nEnd : DINT := 10000; // calls of the case
END_STRUCT
END_TYPE

TYPE ST_Res :
STRUCT
    aLo : ARRAY[1..5] OF REAL; // least and greatest difference to the twin: valve 1, valve 2, hot water, heating, set value of the heating
    aHi : ARRAY[1..5] OF REAL;
    aOff : ARRAY[1..2] OF REAL; // s with more than 1 % between the valves
    aSp : ARRAY[1..3] OF REAL; // difference of the set value after 60, 300 and 900 s
    tFlt : REAL := -1.0; // s from the start of the case to the first sensor fault, -1 = none
    nEdge : INT; // changes of the fault
    xShut : BOOL; // both valves were shut in some call of the fault
    xOld : BOOL;
    nShut : INT; // changes of "both valves are shut"
    xShutOld : BOOL;
    tOpen : REAL; // s with valve 2 open in calls in which P2 is tripped
    tOff2 : REAL; // s with more than 2 % between the valves 2
END_STRUCT
END_TYPE

FUNCTION F_Wrong : BOOL // what the sensor nBit reads in call k
VAR_IN_OUT
    C : ST_Case;
END_VAR
VAR_INPUT
    k : DINT;
    nBit : INT;
    rTrue : REAL;
END_VAR
VAR_OUTPUT
    V : REAL;
END_VAR
VAR
    n : DINT;
END_VAR
V := rTrue;
n := k - C.kFirst;
F_Wrong := FALSE;
IF n < 0 OR (INT_TO_WORD(C.nSens) AND INT_TO_WORD(nBit)) = 0 THEN
    RETURN;
END_IF
IF n < C.nWild THEN
    F_Wrong := TRUE;
    V := rTrue + C.rWild;
    RETURN;
END_IF
n := n - C.nWild;
IF n < C.nBad THEN
    F_Wrong := (C.nPer = 0 OR n < C.nDead) OR_ELSE (n - C.nDead) MOD C.nPer < C.nPer - C.nPerOk;
    IF F_Wrong THEN
        V := C.rBad;
    END_IF
    RETURN;
END_IF
n := n - C.nBad;
IF n < C.nAfter THEN
    F_Wrong := TRUE;
    V := rTrue + C.rAfter;
END_IF
END_FUNCTION

FUNCTION F_Cmp : BOOL
VAR_IN_OUT
    Res : ST_Res;
END_VAR
VAR_INPUT
    k : DINT;
    D : ARRAY[1..5] OF REAL;
    xF : BOOL;
    xShut : BOOL;
END_VAR
VAR
    i : INT;
END_VAR
FOR i := 1 TO 5 DO
    Res.aLo[i] := MIN(Res.aLo[i], D[i]);
    Res.aHi[i] := MAX(Res.aHi[i], D[i]);
END_FOR
FOR i := 1 TO 2 DO
    IF ABS(D[i]) > 1.0 THEN
        Res.aOff[i] := Res.aOff[i] + 0.02;
    END_IF
END_FOR
IF ABS(D[2]) > 2.0 THEN
    Res.tOff2 := Res.tOff2 + 0.02;
END_IF
IF k = 3000 THEN
    Res.aSp[1] := D[5];
ELSIF k = 15000 THEN
    Res.aSp[2] := D[5];
ELSIF k = 45000 THEN
    Res.aSp[3] := D[5];
END_IF
IF xF AND Res.tFlt < 0.0 THEN
    Res.tFlt := DINT_TO_REAL(k) * 0.02;
END_IF
IF xF <> Res.xOld THEN
    Res.nEdge := Res.nEdge + 1;
END_IF
Res.xOld := xF;
Res.xShut := Res.xShut OR (xF AND xShut);
IF xShut <> Res.xShutOld THEN
    Res.nShut := Res.nShut + 1;
END_IF
Res.xShutOld := xShut;
END_FUNCTION

FUNCTION F_Trip : BOOL
VAR_IN_OUT
    C : ST_Case;
END_VAR
VAR_INPUT
    k : DINT;
END_VAR
F_Trip := (k >= 0 AND k < C.nTrip) AND_THEN (C.nTripPer = 0 OR_ELSE k MOD C.nTripPer < C.nTripPer - C.nTripOk);
END_FUNCTION

// The sensor block in a task of its own cycle time, in real time: good calls, one wild value, a dead sensor, good calls again
FUNCTION_BLOCK FB_TASK
VAR_INPUT
    GO : BOOL;
    T1 : TIME; // time between the calls, by turns
    T2 : TIME;
    nDead : INT;
END_VAR
VAR_OUTPUT
    Held : REAL; // what is held behind the wild value
    xCame : BOOL; // the fault
    nEnd : INT; // good calls until the fault is gone, 0 = never seen
    tEnd : REAL; // the same in s of real time
END_VAR
VAR
    fbS : FB_SENSOR;
    n : INT;
    t0 : TIME;
    tDead : TIME;
    X : REAL;
END_VAR
VAR_TEMP
    tNow : TIME;
    tD : TIME;
END_VAR
tNow := TIME();
tD := tNow - t0;
IF NOT GO THEN
    n := 0;
    RETURN;
END_IF
IF tD < SEL(n MOD 2 = 0, T1, T2) THEN
    RETURN;
END_IF
t0 := tNow;
n := n + 1;
IF n = 1 THEN
    Held := 0.0;
    xCame := FALSE;
    nEnd := 0;
    tEnd := 0.0;
END_IF
X := 58.5;
IF n = 11 THEN
    X := 18.5;
ELSIF n > 11 AND n <= 11 + nDead THEN
    X := 500.0;
END_IF
fbS(X := X, LOW := -20.0, HIGH := 120.0, DELAY := 2.0, TS := MIN(TIME_TO_REAL(tD) / 1000.0, 1.0));
IF n = 12 THEN
    Held := fbS.Y;
END_IF
IF n = 11 + nDead THEN
    xCame := fbS.FAULT;
    tDead := tNow;
ELSIF n > 11 + nDead THEN
    IF NOT fbS.FAULT THEN
        nEnd := n - 11 - nDead;
        tEnd := TIME_TO_REAL(tNow - tDead) / 1000.0;
        GO := FALSE;
    ELSIF n >= 11 + nDead + SEL(T1 >= T#500MS, 150, 20) THEN
        GO := FALSE;
    END_IF
END_IF
END_FUNCTION_BLOCK

// The sensor block and the delay alone
FUNCTION_BLOCK FB_ALONE
VAR_INPUT
    GO : INT; // 1: rT of the sensor block -1E11 and then a dead sensor for 5 s; 2: the same with the delay; 3: 100 good calls of A, 3 s real time without a call, one of B, one bad
    A : REAL;
    B : REAL;
END_VAR
VAR_OUTPUT
    Q : BOOL;
    Y : REAL;
END_VAR
VAR
    fbS : FB_SENSOR;
    fbD : FB_DELAY;
    p : POINTER TO LREAL;
    k : INT;
    nStep : INT;
    t0 : TIME;
END_VAR
CASE GO OF
1:
    FOR k := 1 TO 200 DO
        fbS(X := 40.0, LOW := -20.0, HIGH := 120.0, DELAY := 2.0, TS := 0.02);
    END_FOR
    p := ADR(fbS.rT);
    p^ := -1.0E11;
    FOR k := 1 TO 250 DO
        fbS(X := 500.0, LOW := -20.0, HIGH := 120.0, DELAY := 2.0, TS := 0.02);
    END_FOR
    Q := fbS.FAULT;
    GO := 0;
2:
    fbD(X := FALSE, DELAY := 2.0, TS := 0.02);
    p := ADR(fbD.rT);
    p^ := -1.0E11;
    FOR k := 1 TO 250 DO
        fbD(X := TRUE, DELAY := 2.0, TS := 0.02);
    END_FOR
    Q := fbD.Q;
    GO := 0;
3:
    IF nStep = 0 THEN
        FOR k := 1 TO 100 DO
            fbS(X := A, LOW := -20.0, HIGH := 120.0, DELAY := 2.0, TS := 0.02);
        END_FOR
        t0 := TIME();
        nStep := 1;
    ELSIF TIME() - t0 > T#3S THEN
        fbS(X := B, LOW := -20.0, HIGH := 120.0, DELAY := 2.0, TS := 1.0);
        fbS(X := 500.0, LOW := -20.0, HIGH := 120.0, DELAY := 2.0, TS := 0.02);
        Y := fbS.Y;
        nStep := 0;
        GO := 0;
    END_IF
END_CASE
END_FUNCTION_BLOCK

// GVL B
{attribute 'qualified_only'}
VAR_GLOBAL
    {attribute 'symbol' := 'readwrite'}
    C : ST_Case;
    {attribute 'symbol' := 'readwrite'}
    Res : ARRAY[1..3] OF ST_Res;
    {attribute 'symbol' := 'readwrite'}
    One : FB_ALONE;
    {attribute 'symbol' := 'readwrite'}
    Task : ARRAY[1..4] OF FB_TASK := [(T1 := T#0S, T2 := T#0S, nDead := 110), (T1 := T#100MS, T2 := T#100MS, nDead := 25), (T1 := T#950MS, T2 := T#1050MS, nDead := 5), (T1 := T#1500MS, T2 := T#1500MS, nDead := 5)];
    N : INT := 1000; // calls in one task cycle
'''
prog = "END_VAR\n\n// GVL Virgin\n// Never called: the picture of a cold start\n{attribute 'qualified_only'}\nVAR_GLOBAL\n    Res : ST_Res;\n" + "".join(f"    V{n} : FB_Dh{n};\n" for n, _ in L)
prog += '''END_VAR

PROGRAM PLC_PRG
VAR
    k : DINT; // call of the case; below 0: on the way to the rest
    j : INT;
    i : INT;
    D : ARRAY[1..5] OF REAL;
END_VAR
B.One();
FOR i := 1 TO 4 DO
    B.Task[i]();
END_FOR
IF B.C.GO THEN
    B.C.GO := FALSE;
    B.C.BUSY := TRUE;
    k := SEL(B.C.xCold, DINT#-60000, DINT#0);
    FOR i := 1 TO 3 DO
        B.Res[i] := Virgin.Res;
    END_FOR
'''
prog += "".join(f"    G.Dh{n} := Virgin.V{n};\n    B.Tw{n} := Virgin.V{n};\n" for n, _ in L)
prog += "END_IF\nFOR j := 1 TO B.N DO\n    IF NOT B.C.BUSY THEN\n        EXIT;\n    END_IF\n"
for n, i in L:
    prog += "".join(f"    G.Dh{n}.BRK{b} := F_Wrong(C := B.C, k := k, nBit := {1 << b}, rTrue := G.Dh{n}.fbPlant.{s}, V => G.Dh{n}.BAD{b});\n" for s, b in (("TE2B", 0), ("TE1", 1), ("TE2A", 2)))
    prog += (f"    G.Dh{n}.SIM_P2_TRIP := F_Trip(C := B.C, k := k);\n    B.Tw{n}.SIM_P2_TRIP := B.C.xTwin AND G.Dh{n}.SIM_P2_TRIP;\n"
             f"    G.Dh{n}.SIM_TAP := SEL(k >= 0, REAL#0.0, B.C.rTap);\n    B.Tw{n}.SIM_TAP := G.Dh{n}.SIM_TAP;\n")
prog += "    DH_ALL();\n" + "".join(f"    B.Tw{n}();\n" for n, _ in L) + "    IF k >= 0 THEN\n"
for n, i in L:
    g, w = f"G.Dh{n}", f"B.Tw{n}"
    prog += "".join(f"        D[{m}] := {g}.{v} - {w}.{v};\n" for m, v in enumerate(("TV1", "TV2", "fbPlant.TE1", "fbPlant.TE2A", "HEAT_SP"), 1))
    prog += f"        F_Cmp(Res := B.Res[{i}], k := k, D := D, xF := {g}.TE1_FAULT OR {g}.TE2A_FAULT OR {g}.TE2B_FAULT, xShut := {g}.TV1 = 0.0 AND {g}.TV2 = 0.0);\n"
    prog += f"        IF {g}.SIM_P2_TRIP AND {g}.TV2 > 0.0 THEN\n            B.Res[{i}].tOpen := B.Res[{i}].tOpen + 0.02;\n        END_IF\n"
prog += "    END_IF\n    k := k + 1;\n    B.C.BUSY := k < B.C.nEnd;\nEND_FOR\nEND_PROGRAM\n"
open(sys.argv[1], "w", encoding="utf-8").write(HEAD + "".join(f"    {{attribute 'symbol' := 'readwrite'}}\n    Tw{n} : FB_Dh{n};\n" for n, _ in L) + prog)
