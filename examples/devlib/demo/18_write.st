// Test bench: two LibPid with the same settings, each with its own loop. Into the first one a client writes POSSIBLE values, in one gap between two calls: what does that cost?
// 600 s of the loop in passes of 0.1 s, as fast as the PLC can. The set value is 50, from pass 600 on it may be another one, with a ramp of 10 per minute
FUNCTION_BLOCK FB_WRITE
VAR_INPUT
    Go : BOOL; // starts; the block clears it
    What : INT; // 1 "it was in Cas" and 2 "never called" (up to 1.0.8 that was a flag of its own, xInit) in the middle of a ramp; 3 the remembered output 90, during a bad measurement; 4 "was not in Auto", two of the copies 1 to 3, behind a jump; 5 "was in Auto", two copies, before Man goes to Auto; 6 one copy of the integral 4000 and two no number, behind a jump; 7 nothing; 8 4000 into two of the copies 1 to 3 of the integral, behind a jump
    Copy : INT := 1; // which copy, or which one stays as it is
END_VAR
VAR_OUTPUT
    Busy : BOOL;
    DiffUp : REAL; // most that the output of the block stood above the other one, %
    DiffDn : REAL; // most below it, a negative number
    Off1 : REAL; // s in which they were more than 1 % apart
    SpUp : REAL; // the same for the set value in force
    SpDn : REAL;
    EndDiff : REAL; // of the outputs after 600 s, %
    EndSp : REAL; // of the operator's set values after 600 s
    OutBefore : REAL; // of the second one, in the pass before the write
    nHit : INT; // values written
END_VAR
VAR
    Lib : LibPid;
    Twin : LibPid;
    nPass : INT;
    nAt : INT; // pass of the write
    x : LREAL; // answer of the process of the first one to its output, %
    y : LREAL; // of the second one
END_VAR
VAR_TEMP
    k : INT;
    rPv : REAL;
    rPv2 : REAL;
    rDif : REAL;
    pInt : POINTER TO INT;
    pReal : POINTER TO REAL;
END_VAR
IF Go THEN
    Go := FALSE;
    Busy := TRUE;
    nPass := 0;
    x := 0.0;
    y := 0.0;
    DiffUp := 0.0;
    DiffDn := 0.0;
    Off1 := 0.0;
    SpUp := 0.0;
    SpDn := 0.0;
    nHit := 0;
    nAt := SEL(What = 1, SEL(What = 2, SEL(What = 3, 602, 700), 620), 800);
END_IF
IF NOT Busy THEN
    RETURN;
END_IF
FOR k := 1 TO 300 DO
    nPass := nPass + 1;
    IF nPass > 1 THEN
        x := x + (Lib.Out - 40.0 - x) * 0.1 / 30.0;
        y := y + (Twin.Out - 40.0 - y) * 0.1 / 30.0;
    END_IF
    rPv := LREAL_TO_REAL(50.0 + x);
    rPv2 := LREAL_TO_REAL(50.0 + y);
    IF (What = 4 OR What = 6 OR What = 8) AND nPass >= 600 THEN
        rPv := rPv - 10.0;
        rPv2 := rPv2 - 10.0;
    END_IF
    IF nPass = nAt THEN
        OutBefore := Twin.Out;
        CASE What OF
            1:
                pInt := SEL(Copy = 2, SEL(Copy = 3, ADR(Lib.nModeOld), ADR(Lib.nModeOl3)), ADR(Lib.nModeOl2));
                pInt^ := 3;
                nHit := 1;
            2:
                pInt := SEL(Copy = 2, SEL(Copy = 3, ADR(Lib.nModeOld), ADR(Lib.nModeOl3)), ADR(Lib.nModeOl2));
                pInt^ := -1;
                nHit := 1;
            3:
                pReal := SEL(Copy = 2, SEL(Copy = 3, ADR(Lib.rLast), ADR(Lib.rLast3)), ADR(Lib.rLast2));
                pReal^ := 90.0;
                nHit := 1;
            4, 5:
                IF Copy <> 1 THEN
                    Flag(ADR(Lib.xPidOld), What = 5);
                END_IF
                IF Copy <> 2 THEN
                    Flag(ADR(Lib.xPidOl2), What = 5);
                END_IF
                IF Copy <> 3 THEN
                    Flag(ADR(Lib.xPidOl3), What = 5);
                END_IF
                nHit := 2;
            6:
                Num(ADR(Lib.rI), Copy = 1);
                Num(ADR(Lib.rI2), Copy = 2);
                Num(ADR(Lib.rI3), Copy = 3);
                nHit := 3;
            8:
                IF Copy <> 1 THEN
                    Num(ADR(Lib.rI), TRUE);
                END_IF
                IF Copy <> 2 THEN
                    Num(ADR(Lib.rI2), TRUE);
                END_IF
                IF Copy <> 3 THEN
                    Num(ADR(Lib.rI3), TRUE);
                END_IF
                nHit := 2;
        END_CASE
    END_IF
    CallW(Lib, rPv, What, nPass);
    CallW(Twin, rPv2, What, nPass);
    IF nPass > 50 THEN
        rDif := Lib.Out - Twin.Out;
        DiffUp := MAX(DiffUp, rDif);
        DiffDn := MIN(DiffDn, rDif);
        IF ABS(rDif) > 1.0 THEN
            Off1 := Off1 + 0.1;
        END_IF
        EndDiff := rDif;
        SpUp := MAX(SpUp, Lib.Sp - Twin.Sp);
        SpDn := MIN(SpDn, Lib.Sp - Twin.Sp);
        EndSp := Lib.OpSp - Twin.OpSp;
    END_IF
    IF nPass >= 6000 THEN
        Busy := FALSE;
        RETURN;
    END_IF
END_FOR
METHOD PRIVATE Flag
VAR_INPUT
    pB : POINTER TO BOOL;
    xVal : BOOL;
END_VAR
pB^ := xVal;
END_METHOD
METHOD PRIVATE Num // 4000, or NaN
VAR_INPUT
    pL : POINTER TO LWORD; // ADR of an LREAL
    xOne : BOOL;
END_VAR
pL^ := SEL(xOne, LWORD#16#7FF8000000000000, LWORD#16#40AF400000000000);
END_METHOD
END_FUNCTION_BLOCK

// one call of a controller of the pair: Man for 5 s, then Auto; reverse action, Kp 2, Ti 120; Td 10 where the measurement jumps
FUNCTION CallW : BOOL
VAR_IN_OUT
    C : LibPid;
END_VAR
VAR_INPUT
    rPv : REAL;
    nWhat : INT;
    nNow : INT;
END_VAR
C.PvLo := 0.0;
C.PvHi := 100.0;
C.SpLo := 0.0;
C.SpHi := 100.0;
C.OutLo := 0.0;
C.OutHi := 100.0;
C.Dir := FALSE;
C.BadAct := 0;
C.Kp := 2.0;
C.Ti := 120.0;
C.Td := SEL(nWhat = 4 OR nWhat = 6 OR nWhat = 8, 0.0, 10.0);
C.SpRate := SEL(nWhat <= 2, 0.0, 10.0);
IF nNow = 1 THEN
    C.OpSp := 50.0;
ELSIF nNow = 600 AND nWhat <= 2 THEN // once, as an operator does
    C.OpSp := 70.0;
END_IF
C.OpMode := SEL(nNow <= 50 OR (nWhat = 5 AND nNow >= 300 AND nNow < 602), 2, 1);
IF nNow <= 50 THEN
    C.OpOut := 40.0;
ELSIF nWhat = 5 AND nNow < 602 THEN // by hand to another output, so that the loop leaves its set value
    C.OpOut := 80.0;
END_IF
C(Pv := rPv, PvBad := nWhat = 3 AND nNow >= 600 AND nNow < 1600, TrkOn := FALSE, Sim := FALSE, TS := 0.1);
CallW := TRUE;
END_FUNCTION

// GVL Writes
{attribute 'qualified_only'}
{attribute 'symbol' := 'readwrite'}
VAR_GLOBAL
    T : ARRAY[1..7] OF FB_WRITE;
END_VAR
