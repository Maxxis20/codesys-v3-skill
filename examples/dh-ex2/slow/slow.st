// Test bench for the blocks of src/10_blocks.st alone, at real cycle times: a slow block is called many times in one task cycle, so hours pass in seconds.
// Not part of the example: a project of its own (slow.sh)
FUNCTION_BLOCK FB_SLOW
VAR_INPUT
    TS : REAL; // the cycle time under test, s
    X0 : REAL; // the filter goes from X0 to X1
    X1 : REAL;
    TAU : REAL := 900.0;
    SECS : REAL; // plant time to run
    DELAY : REAL := 3600.0;
    TI : REAL := 3600.0;
    GO : BOOL;
END_VAR
VAR_OUTPUT
    DONE : BOOL;
    Y : REAL; // the filter
    TDLY : LREAL; // when the delay came, s
    I0 : LREAL; // output of the PI controller at the start and after one TI, %
    I1 : LREAL;
END_VAR
VAR
    fbLag : FB_LAG1;
    fbDly : FB_DELAY;
    fbPi : FB_PI;
    nCall : LINT;
    k : DINT;
    xDly : BOOL;
END_VAR
IF NOT GO THEN
    nCall := 0;
    DONE := FALSE;
    xDly := FALSE;
    TDLY := 0.0;
    fbLag(X := X0, TAU := 0.0, TS := TS, Y => Y);
    fbDly(X := FALSE, DELAY := DELAY, TS := TS);
    fbPi(PV := 0.0, SP := 0.5, EN_CTRL := FALSE, PBAND := 100.0, TI := TI, DZ := 0.1, TS := TS);
    FOR k := 1 TO 140 DO // the integral starts at 70 %; a step counts 1 s at most
        fbPi(PV := 0.0, SP := 0.5, EN_CTRL := TRUE, PBAND := 100.0, TI := 1.0, DZ := 0.1, TS := 1.0, Y => Y);
    END_FOR
    I0 := Y;
    Y := X0;
    RETURN;
END_IF
FOR k := 1 TO 10000 DO
    IF LINT_TO_LREAL(nCall) * TS >= SECS THEN
        DONE := TRUE;
        EXIT;
    END_IF
    nCall := nCall + 1;
    fbLag(X := X1, TAU := TAU, TS := TS, Y => Y);
    fbDly(X := TRUE, DELAY := DELAY, TS := TS);
    IF fbDly.Q AND NOT xDly THEN
        xDly := TRUE;
        TDLY := LINT_TO_LREAL(nCall) * TS;
    END_IF
    IF LINT_TO_LREAL(nCall) * TS <= TI THEN
        fbPi(PV := 0.0, SP := 0.5, EN_CTRL := TRUE, PBAND := 100.0, TI := TI, DZ := 0.1, TS := TS);
        I1 := fbPi.Y;
    END_IF
END_FOR
END_FUNCTION_BLOCK

// The PI controller beside the plain law (at a limit the integral stands still), both on one loop that the plain one closes. One sample of the measurement is wrong
FUNCTION_BLOCK FB_SIDE
VAR_INPUT
    OFF : REAL; // K that this sample is off
    SPOIL : BOOL; // instead of it: 4000 written into the integral of the block, as a client could
    HOLD : INT; // instead of both: calls with HOLD, 0.1 s each
    WR : INT; // in the third of them: so many copies of the integral written, each with another number; 4: PV is no number in all of them
    PBAND : REAL;
    TI : REAL;
    GO : BOOL; // the block clears it
END_VAR
VAR_OUTPUT
    BUSY : BOOL;
    DIFF : REAL; // largest difference of the two outputs, %
    Y0 : REAL; // output before the sample
    YA : REAL; // the block and the plain law 1 s after it
    YB : REAL;
    YH : REAL; // highest output during the hold
END_VAR
VAR
    fbPi : FB_PI;
    n : DINT;
    x : LREAL;
    rI : LREAL;
    rOut : LREAL;
END_VAR
VAR_TEMP
    k : DINT;
    e : LREAL;
    rPv : REAL;
    pI : POINTER TO LREAL;
    xHold : BOOL;
    rPvB : REAL; // what the block gets
    pN : POINTER TO DWORD;
END_VAR
IF GO THEN
    GO := FALSE;
    BUSY := TRUE;
    YH := 0.0;
    DIFF := 0.0;
    n := 0;
    x := 0.0;
    rI := 0.0;
    rOut := 0.0;
    fbPi(PV := 0.0, SP := 0.0, EN_CTRL := FALSE, PBAND := PBAND, TI := TI, DZ := 0.5, TS := 0.1);
END_IF
FOR k := 1 TO 1000 DO
    IF NOT BUSY THEN
        EXIT;
    END_IF
    n := n + 1;
    x := x + (rOut - x) * 0.1 / 30.0;
    rPv := LREAL_TO_REAL(28.0 + 0.6 * x);
    IF n = 12000 THEN // after 20 min
        Y0 := LREAL_TO_REAL(rOut);
        IF SPOIL THEN
            pI := ADR(fbPi.rI);
            pI^ := 4000.0;
        ELSE
            rPv := rPv + OFF;
        END_IF
    END_IF
    xHold := n >= 12000 AND n < 12000 + HOLD;
    rPvB := rPv;
    IF xHold AND WR = 4 THEN
        pN := ADR(rPvB);
        pN^ := 16#7FC00000;
    END_IF
    IF n = 12002 AND HOLD > 0 AND WR >= 1 AND WR <= 3 THEN
        pI := ADR(fbPi.rI);
        pI^ := 4000.0;
        IF WR >= 2 THEN
            pI := ADR(fbPi.rI2);
            pI^ := -300.0;
        END_IF
        IF WR >= 3 THEN
            pI := ADR(fbPi.rI3);
            pI^ := 70.0;
        END_IF
    END_IF
    fbPi(PV := rPvB, SP := 58.0, EN_CTRL := TRUE, PBAND := PBAND, TI := TI, DZ := 0.5, TS := 0.1, HOLD := xHold);
    IF xHold THEN
        YH := MAX(YH, fbPi.Y);
    END_IF
    e := REAL#58.0 - rPv;
    IF ABS(e) < 0.5 THEN
        e := 0.0;
    END_IF
    rOut := 100.0 / PBAND * e + rI;
    IF NOT xHold AND NOT (rOut >= 100.0 AND e > 0.0) AND NOT (rOut <= 0.0 AND e < 0.0) THEN
        rI := rI + 100.0 / PBAND * e * 0.1 / TI;
    END_IF
    rOut := SEL(xHold, LIMIT(0.0, 100.0 / PBAND * e + rI, 100.0), 0.0);
    DIFF := MAX(DIFF, ABS(fbPi.Y - LREAL_TO_REAL(rOut)));
    IF n = 12010 THEN
        YA := fbPi.Y;
        YB := LREAL_TO_REAL(rOut);
    END_IF
    IF n >= 24000 THEN
        BUSY := FALSE;
    END_IF
END_FOR
END_FUNCTION_BLOCK

// GVL G
{attribute 'qualified_only'}
VAR_GLOBAL
    {attribute 'symbol' := 'readwrite'}
    Slow : ARRAY[1..3] OF FB_SLOW;
    {attribute 'symbol' := 'readwrite'}
    Side : FB_SIDE;
END_VAR

PROGRAM PLC_PRG
VAR
    i : INT;
END_VAR
FOR i := 1 TO 3 DO
    G.Slow[i]();
END_FOR
G.Side();
END_PROGRAM
