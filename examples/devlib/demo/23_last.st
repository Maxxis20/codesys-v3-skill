// Test bench: two LibPid with the same settings, each with its own loop. Into the first one a client writes a possible number into the memory of the last measured value, in one gap between two calls
// in Auto. Up to 2.0.0 that was one number, and one write near the span put the output at a limit for seconds. As fast as the PLC can; the pin TS gives the step
FUNCTION_BLOCK FB_LAST
VAR_INPUT
    Go : BOOL; // starts; the block clears it
    Copy : INT; // 0 nothing is written; 1, 2, 3 that copy; 12, 13, 23 two of them; 32 Val into copy 2 and -Val into copy 3
    Val : REAL;
    Td : REAL;
    Cyc : REAL := 0.1; // s between two calls, 0.1 to 1
    Cool : BOOL;
    Moving : BOOL; // a load of 15 % comes 5 s before the write; else the loop is steady at 35 %, for heating
END_VAR
VAR_OUTPUT
    Busy : BOOL;
    AtLim : REAL; // s in which the output of the block was at 0 or 100 % and the other one was not
    DiffUp : REAL; // most that its output stood above the other one, %
    DiffDn : REAL;
    PvOff : REAL; // largest distance of its process from the set value, less that of the other one, %
    nHit : INT; // copies written
END_VAR
VAR
    Lib : LibPid;
    Twin : LibPid;
    Fresh : LibPid; // never called
    n : INT;
    x : LREAL;
    y : LREAL;
    rFarL : REAL;
    rFarT : REAL;
END_VAR
VAR_TEMP
    k : INT;
    rLoad : LREAL;
    rDif : REAL;
    pReal : POINTER TO REAL;
END_VAR
VAR CONSTANT
    HITCALL : INT := 100; // the call of the write
END_VAR
IF Go THEN
    Go := FALSE;
    Busy := TRUE;
    Lib := Fresh;
    Twin := Fresh;
    n := 0;
    x := 50.0;
    y := 50.0;
    AtLim := 0.0;
    DiffUp := 0.0;
    DiffDn := 0.0;
    PvOff := 0.0;
    rFarL := 0.0;
    rFarT := 0.0;
    nHit := 0;
END_IF
IF NOT Busy THEN
    RETURN;
END_IF
FOR k := 1 TO 200 DO
    n := n + 1;
    IF n = HITCALL THEN
        IF Copy = 1 OR Copy = 12 OR Copy = 13 THEN
            pReal := ADR(Lib.rXOld);
            pReal^ := Val;
            nHit := nHit + 1;
        END_IF
        // NEW-2.0.1 begin: the other copies are not in an older library
        IF Copy = 2 OR Copy = 12 OR Copy = 23 OR Copy = 32 THEN
            pReal := ADR(Lib.rXOl2);
            pReal^ := Val;
            nHit := nHit + 1;
        END_IF
        IF Copy = 3 OR Copy = 13 OR Copy = 23 OR Copy = 32 THEN
            pReal := ADR(Lib.rXOl3);
            pReal^ := SEL(Copy = 32, Val, -Val);
            nHit := nHit + 1;
        END_IF
        // NEW-2.0.1 end
    END_IF
    LastCall(C := Lib, rPv := LREAL_TO_REAL(x), rTd := Td, rTs := Cyc, xCool := Cool, xMan := n <= 5, rOut := SEL(Moving, REAL#35.0, REAL#50.0));
    LastCall(C := Twin, rPv := LREAL_TO_REAL(y), rTd := Td, rTs := Cyc, xCool := Cool, xMan := n <= 5, rOut := SEL(Moving, REAL#35.0, REAL#50.0));
    IF n >= HITCALL THEN
        rDif := Lib.Out - Twin.Out;
        DiffUp := MAX(DiffUp, rDif);
        DiffDn := MIN(DiffDn, rDif);
        IF (Lib.Out >= 99.99 OR Lib.Out <= 0.01) AND Twin.Out > 0.01 AND Twin.Out < 99.99 THEN
            AtLim := AtLim + Cyc;
        END_IF
        rFarL := MAX(rFarL, LREAL_TO_REAL(ABS(x - 50.0)));
        rFarT := MAX(rFarT, LREAL_TO_REAL(ABS(y - 50.0)));
        PvOff := rFarL - rFarT;
    END_IF
    rLoad := SEL(NOT Moving OR INT_TO_REAL(n) >= INT_TO_REAL(HITCALL) - 5.0 / Cyc, 0.0, 15.0);
    x := x + (SEL(Cool, Lib.Out, 100.0 - Lib.Out) + rLoad - x) * (1.0 - EXP(-REAL_TO_LREAL(Cyc) / 60.0));
    y := y + (SEL(Cool, Twin.Out, 100.0 - Twin.Out) + rLoad - y) * (1.0 - EXP(-REAL_TO_LREAL(Cyc) / 60.0));
    IF INT_TO_REAL(n - HITCALL) * Cyc >= 200.0 THEN
        Busy := FALSE;
        RETURN;
    END_IF
END_FOR
END_FUNCTION_BLOCK

FUNCTION LastCall : BOOL
VAR_IN_OUT
    C : LibPid;
END_VAR
VAR_INPUT
    rPv : REAL;
    rTd : REAL;
    rTs : REAL;
    xCool : BOOL;
    xMan : BOOL;
    rOut : REAL; // of a heating loop
END_VAR
C.SpLo := 0.0;
C.SpHi := 100.0;
C.SpRate := 0.0;
C.Dir := xCool;
C.Kp := 4.0;
C.Ti := 120.0;
C.Td := rTd;
C.OpSp := 50.0;
C.OpMode := SEL(xMan, 2, 1);
IF xMan THEN
    C.OpOut := SEL(xCool, rOut, 100.0 - rOut);
END_IF
C(Pv := rPv, PvBad := FALSE, TrkOn := FALSE, Sim := FALSE, TS := rTs);
LastCall := TRUE;
END_FUNCTION

// GVL Lasts
{attribute 'qualified_only'}
{attribute 'symbol' := 'readwrite'}
VAR_GLOBAL
    T : ARRAY[1..8] OF FB_LAST;
END_VAR
