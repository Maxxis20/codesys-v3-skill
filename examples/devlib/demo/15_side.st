// Test bench: LibPid beside the plain law of a PID, both on the same measurement, the loop closed by the plain one. What the library does against
// spoiled memory must not show in normal running: the two outputs stay the same. 300 s of the loop in passes of 0.1 s, as fast as the PLC can
FUNCTION_BLOCK FB_SIDE
VAR_INPUT
    Go : BOOL; // starts; the block clears it
    Err : REAL; // % that the measurement stands above the set value when Man changes to Auto
    Kase : INT; // 20 s after it: 1 one sample 60 % off; 2 the set value on the other side of the measurement for 10 s; 3 noise of 2 % all the time;
    // 4 the measurement jumps 0.3 s before Man changes to Auto; 5 the same before tracking ends;
    // 6 the measurement jumps in Auto and 0.2 s later 4000 is written into the copies of the integral of the library, one in each of three calls;
    // 7 the same, but three different numbers in one call: no two agree, the controller starts again from its output
    Jump : REAL; // of 4 to 6, %
    Kp : REAL;
    Ti : REAL;
    Td : REAL;
    LastVal : BOOL; // the plain law begins from the last value, as the textbook has it; else from the middle one of three, as the library does
END_VAR
VAR_OUTPUT
    Busy : BOOL;
    Diff : REAL; // largest difference of the outputs, %
    DiffUp : REAL; // most that the output of the block stood above the other one, %
    DiffDn : REAL; // most below it, a negative number
    DiffLate : REAL; // the same without the time of the disturbance and five times the filter of the derivative after it
    OffTime : REAL; // s with more than 0.5 % between them
    OutLib : REAL; // 15 s after the disturbance began
    OutPlain : REAL;
    nHit : INT; // samples that were made wrong, or jumps
    IntPlain : REAL; // the integral of the plain law right after the change to Auto
END_VAR
VAR
    Lib : LibPid;
    nPass : INT;
    x : LREAL; // answer of the process to the output, %
    rI : LREAL;
    rD : LREAL;
    rOut : LREAL;
    rPvOld : LREAL;
    rP1 : REAL; // the last three measurements
    rP2 : REAL;
    rP3 : REAL;
    xAuto : BOOL;
    dwRnd : DWORD;
END_VAR
VAR_TEMP
    k : INT;
    rPv : REAL;
    rSp : REAL;
    e : LREAL;
    rAbs : REAL;
    pI : POINTER TO LREAL;
END_VAR
IF Go THEN
    Go := FALSE;
    Busy := TRUE;
    nPass := 0;
    x := 0.0;
    rI := 0.0;
    rD := 0.0;
    rOut := 40.0;
    rPvOld := 50.0 + Err;
    xAuto := FALSE;
    dwRnd := 12345;
    Diff := 0.0;
    DiffUp := 0.0;
    DiffDn := 0.0;
    DiffLate := 0.0;
    OffTime := 0.0;
    nHit := 0;
END_IF
IF NOT Busy THEN
    RETURN;
END_IF
FOR k := 1 TO 300 DO
    nPass := nPass + 1;
    x := x + (rOut - 40.0 - x) * 0.1 / 30.0;
    rPv := LREAL_TO_REAL(50.0 + Err + x);
    rSp := 50.0;
    IF Kase = 1 AND nPass = 250 THEN
        rPv := rPv - SEL(Err > 0.0, REAL#-60.0, REAL#60.0);
        nHit := nHit + 1;
    ELSIF Kase = 2 AND nPass >= 250 AND nPass < 350 THEN
        rSp := SEL(Err > 0.0, REAL#0.0, REAL#100.0);
    ELSIF Kase = 3 THEN
        dwRnd := dwRnd * 1103515245 + 12345;
        rPv := rPv + DWORD_TO_REAL(SHR(dwRnd, 16) AND 16#7FFF) / 8192.0 - 2.0;
    END_IF
    IF (Kase = 6 OR Kase = 7) AND nPass >= 250 THEN
        rPv := rPv + Jump;
        IF Kase = 7 AND nPass = 252 THEN
            pI := ADR(Lib.rI2);
            pI^ := 3000.0;
            pI := ADR(Lib.rI3);
            pI^ := 2000.0;
        END_IF
        IF nPass = 252 OR (Kase = 6 AND nPass >= 253 AND nPass <= 255) THEN
            pI := ADR(Lib.rI);
            IF nPass = 253 THEN
                pI := ADR(Lib.rI2);
            ELSIF nPass = 254 THEN
                pI := ADR(Lib.rI3);
            ELSIF nPass = 255 THEN
                pI := ADR(Lib.rI4);
            END_IF
            pI^ := 4000.0;
            nHit := nHit + 1;
        END_IF
    ELSIF (Kase = 4 OR Kase = 5) AND nPass >= 48 THEN
        rPv := rPv + Jump;
        nHit := nHit + BOOL_TO_INT(nPass = 48);
    END_IF
    // the library
    Lib.PvLo := 0.0;
    Lib.PvHi := 100.0;
    Lib.SpLo := 0.0;
    Lib.SpHi := 100.0;
    Lib.OutLo := 0.0;
    Lib.OutHi := 100.0;
    Lib.SpRate := 0.0;
    Lib.Dir := FALSE;
    Lib.Kp := Kp;
    Lib.Ti := Ti;
    Lib.Td := Td;
    Lib.OpSp := rSp;
    Lib.OpMode := SEL(nPass > 50 OR Kase = 5, 1, 2);
    IF nPass <= 50 THEN
        Lib.OpOut := 40.0;
    END_IF
    Lib(Pv := rPv, PvBad := FALSE, TrkOn := Kase = 5 AND nPass <= 50, TrkVal := 40.0, Sim := FALSE, TS := 0.1);
    // the plain law: no guard, no limit but that of the output
    e := rSp - rPv;
    IF Td > 0.0 THEN
        rD := rD + (-Kp * Td * (rPv - rPvOld) / 0.1 - rD) * 0.1 / (Td / 10.0 + 0.1);
    ELSE
        rD := 0.0;
    END_IF
    rPvOld := rPv;
    rP3 := rP2;
    rP2 := rP1;
    rP1 := rPv;
    IF nPass > 50 THEN
        IF NOT xAuto THEN
            rD := 0.0; // a jump of the measurement just before must not go into the integral
            IF NOT LastVal THEN // from then on both are the plain law with the raw value
                rPvOld := MAX(MIN(rP1, rP2), MIN(MAX(rP1, rP2), rP3));
            END_IF
            e := rSp - rPvOld;
            rI := rOut - Kp * e;
            IntPlain := LREAL_TO_REAL(rI);
        ELSIF Ti > 0.0 AND NOT (rOut >= 99.9999 AND e > 0.0) AND NOT (rOut <= 0.0001 AND e < 0.0) THEN
            rI := rI + Kp * 0.1 / Ti * e;
        END_IF
        xAuto := TRUE;
        rOut := LIMIT(0.0, Kp * e + rI + rD, 100.0);
    END_IF
    IF nPass > 10 THEN // the first passes: the derivative of the library starts with its first measurement
        rAbs := ABS(Lib.Out - LREAL_TO_REAL(rOut));
        Diff := MAX(Diff, rAbs);
        OffTime := OffTime + SEL(rAbs > 0.5, REAL#0.0, 0.1);
        DiffUp := MAX(DiffUp, Lib.Out - LREAL_TO_REAL(rOut));
        DiffDn := MIN(DiffDn, Lib.Out - LREAL_TO_REAL(rOut));
        IF nPass < 250 OR nPass >= 350 + REAL_TO_INT(5.0 * Td) THEN
            DiffLate := MAX(DiffLate, rAbs);
        END_IF
    END_IF
    IF nPass = 400 THEN
        OutLib := Lib.Out;
        OutPlain := LREAL_TO_REAL(rOut);
    END_IF
    IF nPass >= 3000 THEN
        Busy := FALSE;
        RETURN;
    END_IF
END_FOR
END_FUNCTION_BLOCK

// GVL Bench
{attribute 'qualified_only'}
{attribute 'symbol' := 'readwrite'}
VAR_GLOBAL
    Side : FB_SIDE;
END_VAR
