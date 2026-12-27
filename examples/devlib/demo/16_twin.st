// Test bench: two LibPid with the same measurement, the loop closed by the second one. Into the first one a value that is NO NUMBER for the library
// is written (NaN, infinite, or beyond 1.1E12), once, 0.2 s after a jump of the measurement. 300 s of the loop in passes of 0.1 s, as fast as the PLC can
FUNCTION_BLOCK FB_TWIN
VAR_INPUT
    Go : BOOL; // starts; the block clears it
    Place : INT; // 1 to 3 one copy of the integral; 4 the output it remembers; 5 the pin Out; 6 copies 1 and 2; 7 copies 1 and 3; 8 copies 2 and 3; 9 all four; 10 to 12 FALSE into one copy of the memory of the mode
    Kind : INT; // 1 NaN, 2 infinite, 3 minus infinite, 4 2E12, 5 -2E12
    Jump : REAL; // of the measurement 25 s after the start, %
    Jump2 : REAL; // a second one in the pass of the write, %
    Ti : REAL;
    Td : REAL;
END_VAR
VAR_OUTPUT
    Busy : BOOL;
    Diff : REAL; // largest difference of the two outputs from the write on, %
    DiffUp : REAL; // most that the output of the block stood above the other one, %
    DiffDn : REAL; // most below it, a negative number
    OffTime : REAL; // seconds in which they were more than 0.05 % apart
    OutBefore : REAL; // of the second one, in the pass before the write
    OutRight : REAL; // of the second one, in the pass of the write
    OutLib : REAL; // of the first one, in the same pass
    nHit : INT; // numbers written
    nBad : INT; // passes in which the first output was no number, or outside of 0 to 100
END_VAR
VAR
    Lib : LibPid;
    Twin : LibPid;
    nPass : INT;
    x : LREAL; // answer of the process to the output, %
END_VAR
VAR_TEMP
    k : INT;
    rPv : REAL;
    rOut : REAL;
    rAbs : REAL;
    pBits : POINTER TO DWORD;
    pFlag : POINTER TO BOOL;
END_VAR
IF Go THEN
    Go := FALSE;
    Busy := TRUE;
    nPass := 0;
    x := 0.0;
    Diff := 0.0;
    DiffUp := 0.0;
    DiffDn := 0.0;
    OffTime := 0.0;
    nHit := 0;
    nBad := 0;
END_IF
IF NOT Busy THEN
    RETURN;
END_IF
FOR k := 1 TO 300 DO
    nPass := nPass + 1;
    x := x + (Twin.Out - 40.0 - x) * 0.1 / 30.0;
    IF nPass = 1 THEN
        x := 0.0;
    END_IF
    rPv := LREAL_TO_REAL(50.0 + x);
    IF nPass >= 250 THEN
        rPv := rPv + Jump;
    END_IF
    IF nPass >= 252 THEN
        rPv := rPv + Jump2;
    END_IF
    IF nPass = 252 THEN
        OutBefore := Twin.Out;
        IF Place = 1 OR Place = 6 OR Place = 7 OR Place = 9 THEN
            NoNumL(ADR(Lib.rI), Kind);
            nHit := nHit + 1;
        END_IF
        IF Place = 2 OR Place = 6 OR Place = 8 OR Place = 9 THEN
            NoNumL(ADR(Lib.rI2), Kind);
            nHit := nHit + 1;
        END_IF
        IF Place = 3 OR Place = 7 OR Place = 8 OR Place = 9 THEN
            NoNumL(ADR(Lib.rI3), Kind);
            nHit := nHit + 1;
        END_IF
        IF Place = 9 THEN
            NoNumL(ADR(Lib.rI4), Kind);
            nHit := nHit + 1;
        END_IF
        IF Place = 4 THEN
            NoNumR(ADR(Lib.rLast), Kind);
            nHit := nHit + 1;
        ELSIF Place = 5 THEN
            NoNumR(ADR(Lib.Out), Kind);
            nHit := nHit + 1;
        ELSIF Place >= 10 AND Place <= 12 THEN
            pFlag := ADR(Lib.xPidOld);
            IF Place = 11 THEN
                pFlag := ADR(Lib.xPidOl2);
            ELSIF Place = 12 THEN
                pFlag := ADR(Lib.xPidOl3);
            END_IF
            pFlag^ := FALSE;
            nHit := nHit + 1;
        END_IF
    END_IF
    CallPid(Lib, rPv, Ti, Td, nPass);
    CallPid(Twin, rPv, Ti, Td, nPass);
    IF nPass = 252 THEN
        OutRight := Twin.Out;
        OutLib := Lib.Out;
    END_IF
    IF nPass > 50 THEN
        rOut := Lib.Out;
        pBits := ADR(rOut);
        IF (pBits^ AND DWORD#16#7F800000) >= DWORD#16#53800000 THEN
            nBad := nBad + 1;
        ELSE
            nBad := nBad + BOOL_TO_INT(rOut < 0.0 OR rOut > 100.0);
            rAbs := ABS(rOut - Twin.Out);
            Diff := MAX(Diff, rAbs);
            DiffUp := MAX(DiffUp, rOut - Twin.Out);
            DiffDn := MIN(DiffDn, rOut - Twin.Out);
            IF rAbs > 0.05 THEN
                OffTime := OffTime + 0.1;
            END_IF
        END_IF
    END_IF
    IF nPass >= 3000 THEN
        Busy := FALSE;
        RETURN;
    END_IF
END_FOR
END_FUNCTION_BLOCK

// one call of a controller of the pair: Man at 40 % for 5 s, then Auto; set value 50, reverse action, Kp 2
FUNCTION CallPid : BOOL
VAR_IN_OUT
    C : LibPid;
END_VAR
VAR_INPUT
    rPv : REAL;
    rTi : REAL;
    rTd : REAL;
    nNow : INT;
END_VAR
C.PvLo := 0.0;
C.PvHi := 100.0;
C.SpLo := 0.0;
C.SpHi := 100.0;
C.OutLo := 0.0;
C.OutHi := 100.0;
C.SpRate := 0.0;
C.Dir := FALSE;
C.Kp := 2.0;
C.Ti := rTi;
C.Td := rTd;
C.OpSp := 50.0;
C.OpMode := SEL(nNow > 50, 1, 2);
IF nNow <= 50 THEN
    C.OpOut := 40.0;
END_IF
C(Pv := rPv, PvBad := FALSE, TrkOn := FALSE, Sim := FALSE, TS := 0.1);
CallPid := TRUE;
END_FUNCTION

// the five values, by their bits: 1 NaN, 2 infinite, 3 minus infinite, 4 2E12, 5 -2E12
FUNCTION NoNumL : BOOL
VAR_INPUT
    pVal : POINTER TO LWORD; // ADR of an LREAL
    nKind : INT;
END_VAR
CASE nKind OF
    1: pVal^ := LWORD#16#7FF8000000000000;
    2: pVal^ := LWORD#16#7FF0000000000000;
    3: pVal^ := LWORD#16#FFF0000000000000;
    4: pVal^ := LWORD#16#427D1A94A2000000;
    5: pVal^ := LWORD#16#C27D1A94A2000000;
END_CASE
NoNumL := TRUE;
END_FUNCTION

FUNCTION NoNumR : BOOL
VAR_INPUT
    pVal : POINTER TO DWORD; // ADR of a REAL
    nKind : INT;
END_VAR
CASE nKind OF
    1: pVal^ := DWORD#16#7FC00000;
    2: pVal^ := DWORD#16#7F800000;
    3: pVal^ := DWORD#16#FF800000;
    4: pVal^ := DWORD#16#53E8D4A5;
    5: pVal^ := DWORD#16#D3E8D4A5;
END_CASE
NoNumR := TRUE;
END_FUNCTION

// GVL Twins
{attribute 'qualified_only'}
{attribute 'symbol' := 'readwrite'}
VAR_GLOBAL
    T : ARRAY[1..5] OF FB_TWIN; // one for each kind of value: they run at the same time
END_VAR
