// Test bench: a controller begins without a bump from ONE measured value, and holds ONE output through a fault. What does one wrong value in that very moment cost? The library (from 1.0.10 on: the middle one of three)
// and the textbook law see the wrong value, a second one of the library does not. Each has its own process. 9000 calls, 600 in each cycle of the PLC; the release is in call 1000
FUNCTION_BLOCK FB_PLAINPID // PID with a bumpless start from the last output and the present error, and nothing else
VAR_INPUT
    Pv : REAL;
    Sp : REAL;
    Bad : BOOL;
    Auto : BOOL;
    OutMan : REAL; // in Man and while tracking
    Hold : BOOL; // on Bad: hold, else Safe
    Safe : REAL;
    Cool : BOOL;
    Kp : REAL;
    Ti : REAL;
    Td : REAL;
    Ts_ : REAL := 1.0; // s of a call
END_VAR
VAR_OUTPUT
    Out : REAL;
END_VAR
VAR
    rI : LREAL;
    rD : LREAL;
    rOld : REAL;
    xWas : BOOL;
    xBadOld : BOOL;
    e : LREAL;
    u : LREAL;
END_VAR
e := SEL(Cool, Sp - Pv, Pv - Sp);
IF xBadOld AND NOT Bad THEN
    rOld := Pv;
END_IF
xBadOld := Bad;
IF Td > 0.0 AND NOT Bad THEN
    rD := rD + (Kp * Td * SEL(Cool, rOld - Pv, Pv - rOld) / Ts_ - rD) * Ts_ / (Td / 10.0 + Ts_);
ELSE
    rD := 0.0;
END_IF
rOld := Pv;
IF NOT Auto THEN
    Out := OutMan;
    xWas := FALSE;
ELSIF Bad THEN
    IF NOT Hold THEN
        Out := Safe;
    END_IF
    xWas := FALSE;
ELSE
    IF NOT xWas THEN
        rD := 0.0;
        rI := Out - Kp * e;
    ELSIF NOT (Out >= 100.0 AND e > 0.0) AND NOT (Out <= 0.0 AND e < 0.0) THEN
        rI := rI + Kp / Ti * Ts_ * e;
    END_IF
    u := Kp * e + rI + rD;
    Out := LREAL_TO_REAL(LIMIT(0.0, u, 100.0));
    xWas := TRUE;
END_IF
END_FUNCTION_BLOCK

FUNCTION_BLOCK FB_ROOM // slow: a room, 0.4 K for each %, 2 h, and 60 s for the heater. Fast: a flow, 1 for each %, 5 s and 0.5 s, 0.1 s a call. 45 % hold 21
VAR_INPUT
    Out : REAL;
    Cool : BOOL;
    Fast : BOOL;
    Push : REAL; // at once: a real change
    New : BOOL;
END_VAR
VAR_OUTPUT
    T : LREAL;
END_VAR
VAR
    h : LREAL;
END_VAR
IF New THEN
    T := 21.0;
    h := 45.0;
END_IF
IF Fast THEN
    h := h + (Out - h) * 0.1 / 0.5;
    T := T + ((h - 45.0) * SEL(Cool, 1.0, -1.0) - (T - 21.0)) * 0.1 / 5.0 + Push;
ELSE
    h := h + (Out - h) / 60.0;
    T := T + ((h - 45.0) * SEL(Cool, 0.4, -0.4) - (T - 21.0)) / 7200.0 + Push;
END_IF
END_FUNCTION_BLOCK

FUNCTION_BLOCK FB_SENS // an analog input block that holds its value while the signal is out of range and says "bad" 2 s later, as LibAnalog does
VAR_INPUT
    X : REAL;
    Oor : BOOL;
END_VAR
VAR_OUTPUT
    Pv : REAL;
    Bad : BOOL;
END_VAR
VAR
    nB : INT;
    nG : INT;
END_VAR
IF Oor THEN
    nB := MIN(nB + 1, 1000);
    nG := 0;
    Bad := Bad OR nB > 2;
ELSE
    nB := 0;
    nG := MIN(nG + 1, 1000);
    Bad := Bad AND nG <= 2;
    Pv := X;
END_IF
END_FUNCTION_BLOCK

FUNCTION_BLOCK FB_START
VAR_INPUT
    Go : BOOL;
    Rel : INT; // 1 Man to Auto, 2 end of tracking, 3 a bad value is good again, output held, 4 the same with a safe output of 30 %, 5 the first call after a restart, in Auto
    Away : INT; // passes in Man, tracking or bad before the release
    From_ : INT; // first pass with the wrong value, counted from the release: 0 = the release call, -1 the call before
    Len : INT; // passes with the wrong value
    Size : REAL; // K
    Shift : REAL; // the room really moves by so many K while the controller is away
    Ramp : REAL; // it really moves by so many K in each of the 20 passes around the release
    Noise : REAL; // K, up and down
    SpStep : REAL; // K, one pass after the release
    Td : REAL;
    Cool : BOOL;
    Start_ : REAL := 45.0; // output in Man and tracking
    Again : BOOL; // a second wrong value, in the release call
    Sens : BOOL; // with a LibAnalog in front that holds its value (SubstMode 0, FiltT 0); the plain law has FB_SENS. Rel 3 only: the signal breaks
    Fast : BOOL;
    Spoil : INT; // one write into a memory of the block: 1 rPv1, 2 rPv2 just before the release; 3 rOut1, 4 rOut2 just before the fault; 5 rF1, 6 rF2 of the analog block just before the break; 11 to 16 the same with NaN
END_VAR
VAR_OUTPUT
    Busy : BOOL;
    LibUp : REAL; // most that the output stood above the twin's, %, from the release on
    LibDn : REAL;
    LibSecs : REAL; // s with more than 5 % between them, from the release on
    LibKUp : REAL; // of the room, K, also while the output is held
    LibKDn : REAL;
    RestUp : REAL; // LibUp and LibDn without the passes in which the wrong value stands
    RestDn : REAL;
    PlUp : REAL; // the same for the plain law
    PlDn : REAL;
    PlSecs : REAL;
    PlKUp : REAL;
    PlKDn : REAL;
    LibStep : REAL; // largest step of the output in the ten passes from the release on
    OutAway : REAL; // output of the block under test in the pass before the release
    nWrong : INT;
    nHit : INT; // values written into a memory
    OutEnd : REAL;
END_VAR
VAR
    Lib : LibPid;
    Twin : LibPid;
    ALib : LibAnalog;
    ATwin : LibAnalog;
    Plain : FB_PLAINPID;
    PNew : FB_PLAINPID;
    senP : FB_SENS;
    rmL : FB_ROOM;
    rmT : FB_ROOM;
    rmP : FB_ROOM;
    n : INT;
    dwRnd : DWORD := 4711;
    rL : REAL; // output of the block under test
    rT : REAL; // and of its twin
    rOldL : REAL;
    pL : REAL; // measured values
    pT : REAL;
    pP : REAL;
    xL : BOOL; // bad
    xT : BOOL;
    xP : BOOL;
END_VAR
VAR_TEMP
    k : INT;
    xAway : BOOL;
    xAuto : BOOL;
    xBreak : BOOL;
    xWrong : BOOL;
    rN : REAL;
    rSp : REAL;
    rPu : REAL;
    rTs : REAL;
    rKp : REAL;
    rTi : REAL;
    d : REAL;
    pReal : POINTER TO DWORD; // by the bits
    pLong : POINTER TO LWORD;
END_VAR
IF Go THEN
    Go := FALSE;
    Busy := TRUE;
    n := 0;
    dwRnd := 4711;
    LibUp := 0.0;
    LibDn := 0.0;
    LibSecs := 0.0;
    LibKUp := 0.0;
    LibKDn := 0.0;
    RestUp := 0.0;
    RestDn := 0.0;
    PlUp := 0.0;
    PlDn := 0.0;
    PlSecs := 0.0;
    PlKUp := 0.0;
    PlKDn := 0.0;
    LibStep := 0.0;
    nWrong := 0;
    nHit := 0;
END_IF
IF NOT Busy THEN
    RETURN;
END_IF
rTs := SEL(Fast, 1.0, 0.1);
rKp := SEL(Fast, 20.0, 1.0);
rTi := SEL(Fast, 400.0, 5.0);
FOR k := 1 TO 600 DO
    n := n + 1;
    xAway := n >= 1000 - Away AND n < 1000 AND Rel <= 4;
    xAuto := n > 60 AND NOT (xAway AND Rel <= 2);
    rPu := SEL(n = 1000 - Away / 2, REAL#0.0, Shift) + SEL(n > 990 AND n <= 1010, REAL#0.0, Ramp);
    rmL(Out := SEL(n = 1, rL, REAL#45.0), Cool := Cool, Fast := Fast, Push := rPu, New := n = 1);
    rmT(Out := SEL(n = 1, rT, REAL#45.0), Cool := Cool, Fast := Fast, Push := rPu, New := n = 1);
    rmP(Out := SEL(n = 1, Plain.Out, REAL#45.0), Cool := Cool, Fast := Fast, Push := rPu, New := n = 1);
    dwRnd := dwRnd * 1103515245 + 12345;
    rN := Noise * (DWORD_TO_REAL(SHR(dwRnd, 16) AND 16#7FFF) / 16384.0 - 1.0);
    xWrong := (n >= 1000 + From_ AND n < 1000 + From_ + Len) OR (Again AND n = 1000);
    nWrong := nWrong + BOOL_TO_INT(xWrong);
    pL := LREAL_TO_REAL(rmL.T) + rN + SEL(xWrong, REAL#0.0, Size);
    pT := LREAL_TO_REAL(rmT.T) + rN;
    pP := LREAL_TO_REAL(rmP.T) + rN + SEL(xWrong, REAL#0.0, Size);
    xL := xAway AND Rel >= 3;
    xT := xL;
    xP := xL;
    IF Sens THEN
        IF n = 1000 - Away AND (Spoil MOD 10 = 5 OR Spoil MOD 10 = 6) THEN
            pLong := SEL(Spoil MOD 10 = 5, ADR(ALib.rF2), ADR(ALib.rF1));
            pLong^ := SEL(Spoil > 10, LWORD#16#4056800000000000, LWORD#16#7FF8000000000000);
            nHit := nHit + 1;
        END_IF
        xBreak := xL;
        senP(X := pP, Oor := xBreak);
        pP := senP.Pv;
        xP := senP.Bad;
        ALib.FiltT := 0.0;
        ALib.SubstMode := 0;
        ATwin.FiltT := 0.0;
        ATwin.SubstMode := 0;
        ALib(Raw := SEL(xBreak, 4.0 + pL * 0.16, REAL#0.0), Sim := FALSE, TS := 1.0);
        ATwin(Raw := SEL(xBreak, 4.0 + pT * 0.16, REAL#0.0), Sim := FALSE, TS := 1.0);
        pL := ALib.Pv;
        xL := ALib.Bad;
        pT := ATwin.Pv;
        xT := ATwin.Bad;
    END_IF
    rSp := SEL(n > 1000, REAL#21.0, 21.0 + SpStep);
    IF n = 1000 AND (Spoil = 1 OR Spoil = 2 OR Spoil = 11 OR Spoil = 12) OR n = 1000 - Away AND (Spoil = 3 OR Spoil = 4 OR Spoil = 13 OR Spoil = 14) THEN
        pReal := ADR(Lib.rPv1);
        CASE Spoil MOD 10 OF
            2:
                pReal := ADR(Lib.rPv2);
            3:
                pReal := ADR(Lib.rOut1);
            4:
                pReal := ADR(Lib.rOut2);
        END_CASE
        pReal^ := SEL(Spoil > 10, DWORD#16#42B40000, DWORD#16#7FC00000); // 90, or NaN
        nHit := nHit + 1;
    END_IF
    IF Rel = 5 AND n = 1000 THEN // the memory of a block as after a start of the PLC
        Lib := Starts.Fresh;
        Twin := Starts.Fresh;
        Plain := PNew;
    END_IF
    CallS(C := Lib, rPv := pL, xBad := xL, rSp := rSp, xAway := xAway, nRel := Rel, nNow := n, rTd := Td, xCool := Cool, rOut := Start_, rKp := rKp, rTi := rTi, rTs := rTs);
    CallS(C := Twin, rPv := pT, xBad := xT, rSp := rSp, xAway := xAway, nRel := Rel, nNow := n, rTd := Td, xCool := Cool, rOut := Start_, rKp := rKp, rTi := rTi, rTs := rTs);
    rL := Lib.Out;
    rT := Twin.Out;
    Plain(Pv := pP, Sp := rSp, Bad := xP, Auto := xAuto, OutMan := SEL(n > 60, REAL#45.0, Start_), Hold := Rel <> 4, Safe := 30.0, Cool := Cool, Kp := rKp, Ti := rTi, Td := Td, Ts_ := rTs);
    IF n = 999 THEN
        OutAway := rL;
    END_IF
    IF n >= 1000 THEN
        d := rL - rT;
        LibUp := MAX(LibUp, d);
        LibDn := MIN(LibDn, d);
        LibSecs := LibSecs + SEL(ABS(d) > 5.0, REAL#0.0, rTs);
        IF NOT xWrong THEN
            RestUp := MAX(RestUp, d);
            RestDn := MIN(RestDn, d);
        END_IF
        d := Plain.Out - rT;
        PlUp := MAX(PlUp, d);
        PlDn := MIN(PlDn, d);
        PlSecs := PlSecs + SEL(ABS(d) > 5.0, REAL#0.0, rTs);
        IF n < 1010 THEN
            LibStep := MAX(LibStep, ABS(rL - rOldL));
        END_IF
    END_IF
    IF n > 60 THEN // also while an output is held
        d := LREAL_TO_REAL(rmL.T - rmT.T);
        LibKUp := MAX(LibKUp, d);
        LibKDn := MIN(LibKDn, d);
        d := LREAL_TO_REAL(rmP.T - rmT.T);
        PlKUp := MAX(PlKUp, d);
        PlKDn := MIN(PlKDn, d);
    END_IF
    rOldL := rL;
    IF n >= 9000 THEN
        OutEnd := rT;
        Busy := FALSE;
        RETURN;
    END_IF
END_FOR
END_FUNCTION_BLOCK

FUNCTION CallS : BOOL // one call of a library controller: 60 passes Man at 45 %, then Auto
VAR_IN_OUT
    C : LibPid;
END_VAR
VAR_INPUT
    rPv : REAL;
    xBad : BOOL;
    rSp : REAL;
    xAway : BOOL;
    nRel : INT;
    nNow : INT;
    rTd : REAL;
    xCool : BOOL;
    rOut : REAL;
    rKp : REAL;
    rTi : REAL;
    rTs : REAL;
END_VAR
C.PvLo := 0.0;
C.PvHi := 100.0;
C.SpLo := 0.0;
C.SpHi := 100.0;
C.OutLo := 0.0;
C.OutHi := 100.0;
C.SpRate := 0.0;
C.Dir := xCool;
C.Kp := rKp;
C.Ti := rTi;
C.Td := rTd;
C.OpSp := rSp;
C.BadAct := SEL(nRel = 4, 0, 1);
C.SafeOut := 30.0;
C.OpMode := SEL(nNow <= 60 OR (xAway AND nRel = 1), 2, 1);
IF nNow <= 60 THEN
    C.OpOut := 45.0;
ELSIF xAway AND nRel = 1 THEN
    C.OpOut := rOut;
END_IF
C(Pv := rPv, PvBad := xBad, TrkOn := xAway AND nRel = 2, TrkVal := rOut, Sim := FALSE, TS := rTs);
CallS := TRUE;
END_FUNCTION

// GVL Starts
{attribute 'qualified_only'}
{attribute 'symbol' := 'readwrite'}
VAR_GLOBAL
    T : ARRAY[1..2] OF FB_START;
    Fresh : LibPid; // never called: the memory of a block as after a start of the PLC
END_VAR
