// TRUE for a number below about 10^12, FALSE for larger ones, NaN and infinite. The bits are tested, a NaN is never compared
FUNCTION F_FINITE : BOOL
VAR_INPUT
    pVal : POINTER TO ARRAY[0..1] OF DWORD; // ADR of the LREAL
END_VAR
F_FINITE := (pVal^[1] AND DWORD#16#7FF00000) < DWORD#16#42700000;
END_FUNCTION

// The same for a REAL. It gets a copy, not the address: what was checked is what the caller goes on with
FUNCTION F_NUM : BOOL
VAR_INPUT
    X : REAL;
END_VAR
VAR
    pX : POINTER TO DWORD;
END_VAR
pX := ADR(X);
F_NUM := (pX^ AND DWORD#16#7F800000) < DWORD#16#53800000;
END_FUNCTION

// In all blocks here: a client can write inputs and memory at any moment, also in the middle of a call. So each call reads them once into VAR_TEMP, which no client
// reaches, checks those copies and calculates with nothing else. An input that is no number: the block holds its output for this call.

// First-order low-pass. Its memory is LREAL: in REAL the steps of a slow filter in a fast task get smaller than the last digit, and it stops short of its
// input (900 s at 10 ms: 0.09 degC, at 1 ms: 0.9 degC). The first call takes the input as it is, also the first one after its own memory was spoiled.
FUNCTION_BLOCK FB_LAG1
VAR_INPUT
    X : REAL;
    TAU : REAL; // time constant, s
    TS : REAL; // time since the last call, s
END_VAR
VAR_OUTPUT
    Y : REAL;
END_VAR
VAR
    rY : LREAL;
    xInit : BOOL;
END_VAR
VAR_TEMP
    tX : REAL;
    tTau : REAL;
    tTs : REAL;
    tY : LREAL;
END_VAR
tX := X;
tTau := TAU;
tTs := TS;
IF F_NUM(tTs) THEN
    tTs := LIMIT(0.0, tTs, 1.0); // as FB_CYCLE gives it: a wrong one ends no delay
END_IF
tY := rY;
IF NOT F_NUM(tX) OR NOT F_NUM(tTau) OR NOT F_NUM(tTs) THEN
    RETURN;
END_IF
IF NOT xInit OR tTau <= tTs OR NOT F_FINITE(ADR(tY)) THEN
    tY := tX;
    xInit := TRUE;
ELSE
    tY := tY + (tX - tY) * tTs / tTau;
END_IF
rY := tY;
Y := LREAL_TO_REAL(tY);
END_FUNCTION_BLOCK

// On-delay in seconds
FUNCTION_BLOCK FB_DELAY
VAR_INPUT
    X : BOOL;
    DELAY : REAL; // s
    TS : REAL;
END_VAR
VAR_OUTPUT
    Q : BOOL;
END_VAR
VAR
    rT : LREAL; // in REAL an hour of short cycles adds up wrong
END_VAR
VAR_TEMP
    xNow : BOOL;
    tDelay : REAL;
    tTs : REAL;
    tT : LREAL;
END_VAR
xNow := X;
tDelay := DELAY;
tTs := TS;
IF F_NUM(tTs) THEN
    tTs := LIMIT(0.0, tTs, 1.0); // as FB_CYCLE gives it: a wrong one ends no delay
END_IF
tT := rT;
IF NOT F_NUM(tDelay) OR NOT F_NUM(tTs) THEN
    RETURN;
END_IF
IF NOT xNow OR NOT F_FINITE(ADR(tT)) THEN
    tT := 0.0;
ELSIF tT < tDelay THEN
    tT := tT + tTs;
END_IF
rT := tT;
Q := xNow AND tT >= tDelay;
END_FUNCTION_BLOCK

// A measured value with a range. Outside of it, or no number: Y is at once the middle one of the last three good values, because the last one before a sensor
// fails is often wrong already. FAULT comes when that lasts for DELAY, and never from a single call; it goes with the first good value.
// Without any good value since the start there is nothing to go on with: FAULT at once.
FUNCTION_BLOCK FB_SENSOR
VAR_INPUT
    X : REAL;
    LOW : REAL;
    HIGH : REAL;
    DELAY : REAL; // s
    TS : REAL;
END_VAR
VAR_OUTPUT
    Y : REAL;
    FAULT : BOOL;
END_VAR
VAR
    rG1 : REAL; // the last three good values, the newest first
    rG2 : REAL;
    rG3 : REAL;
    xGood : BOOL; // there was a good one
    nBad : INT;
    rT : LREAL;
END_VAR
VAR_TEMP
    tX : REAL;
    tLow : REAL;
    tHigh : REAL;
    tDelay : REAL;
    tTs : REAL;
    t1 : REAL;
    t2 : REAL;
    t3 : REAL;
    x1 : BOOL;
    x2 : BOOL;
    x3 : BOOL;
    tN : INT;
    tT : LREAL;
END_VAR
tX := X;
tLow := LOW;
tHigh := HIGH;
tDelay := DELAY;
tTs := TS;
IF F_NUM(tTs) THEN
    tTs := LIMIT(0.0, tTs, 1.0); // as FB_CYCLE gives it: a wrong one ends no delay
END_IF
IF NOT F_NUM(tLow) OR NOT F_NUM(tHigh) OR NOT F_NUM(tDelay) OR NOT F_NUM(tTs) THEN
    RETURN;
END_IF
t1 := rG1;
t2 := rG2;
t3 := rG3;
IF F_NUM(tX) AND_THEN (tX >= tLow AND tX <= tHigh) THEN
    IF NOT xGood THEN
        t1 := tX;
        t2 := tX;
    END_IF
    rG3 := t2;
    rG2 := t1;
    rG1 := tX;
    xGood := TRUE;
    nBad := 0;
    rT := 0.0;
    Y := tX;
    FAULT := FALSE;
    RETURN;
END_IF
// a kept value that a client spoiled has no say
x1 := F_NUM(t1) AND_THEN (t1 >= tLow AND t1 <= tHigh);
x2 := F_NUM(t2) AND_THEN (t2 >= tLow AND t2 <= tHigh);
x3 := F_NUM(t3) AND_THEN (t3 >= tLow AND t3 <= tHigh);
IF NOT xGood OR NOT (x1 OR x2 OR x3) THEN
    Y := LIMIT(tLow, REAL#0.0, tHigh);
    FAULT := TRUE;
    RETURN;
END_IF
IF NOT x1 THEN
    t1 := SEL(x2, t3, t2);
END_IF
IF NOT x2 THEN
    t2 := t1;
END_IF
IF NOT x3 THEN
    t3 := t2;
END_IF
Y := MAX(MIN(t1, t2), MIN(MAX(t1, t2), t3));
tN := LIMIT(0, nBad, 1) + 1;
tT := rT;
IF NOT F_FINITE(ADR(tT)) THEN
    tT := 0.0;
END_IF
IF tT < tDelay THEN
    tT := tT + tTs;
END_IF
nBad := tN;
rT := tT;
FAULT := tN >= 2 AND tT >= tDelay;
END_FUNCTION_BLOCK

// PI controller, heating direction: the output rises when PV is below SP. Gain = 100 / proportional band.
// At 0 and 100 % the integral does not move further towards the limit (anti wind-up).
FUNCTION_BLOCK FB_PI
VAR_INPUT
    PV : REAL;
    SP : REAL;
    EN_CTRL : BOOL; // FALSE: output 0 %, integral cleared
    PBAND : REAL; // proportional band, degC for 100 %
    TI : REAL; // integral time, s; 0 = P only
    DZ : REAL; // dead band, degC
    TS : REAL;
END_VAR
VAR_OUTPUT
    Y : REAL; // 0...100 %
END_VAR
VAR
    rI : LREAL; // in REAL a small error with a long integral time adds nothing
    rI2 : LREAL; // the same twice more: when they differ, a client wrote one of them, and the two that agree are right
    rI3 : LREAL;
END_VAR
VAR_TEMP
    tPv : REAL;
    tSp : REAL;
    tBand : REAL;
    tTi : REAL;
    tDz : REAL;
    tTs : REAL;
    tInt : LREAL;
    tInt2 : LREAL;
    tInt3 : LREAL;
    xN1 : BOOL; // the copies are numbers
    xN2 : BOOL;
    xN3 : BOOL;
    tOld : REAL;
    rErr : REAL;
    rKp : REAL;
    rU : LREAL;
    rOut : LREAL;
END_VAR
tPv := PV;
tSp := SP;
tBand := PBAND;
tTi := TI;
tDz := DZ;
tTs := TS;
IF F_NUM(tTs) THEN
    tTs := LIMIT(0.0, tTs, 1.0); // as FB_CYCLE gives it: a wrong one ends no delay
END_IF
tInt := rI;
tInt2 := rI2;
tInt3 := rI3;
xN1 := F_FINITE(ADR(tInt));
xN2 := F_FINITE(ADR(tInt2));
xN3 := F_FINITE(ADR(tInt3));
tOld := Y;
IF NOT EN_CTRL THEN
    rI := 0.0;
    rI2 := 0.0;
    rI3 := 0.0;
    Y := 0.0;
    RETURN;
END_IF
IF NOT F_NUM(tPv) OR NOT F_NUM(tSp) OR NOT F_NUM(tBand) OR NOT F_NUM(tTi) OR NOT F_NUM(tDz) OR NOT F_NUM(tTs) THEN
    RETURN;
END_IF
IF tBand <= 0.000001 THEN
    rI := 0.0;
    rI2 := 0.0;
    rI3 := 0.0;
    Y := 0.0;
    RETURN;
END_IF
rErr := tSp - tPv;
IF ABS(rErr) < tDz THEN
    rErr := 0.0;
END_IF
rKp := 100.0 / tBand;
IF (xN1 AND xN2) AND_THEN tInt = tInt2 THEN
    ;
ELSIF (xN1 AND xN3) AND_THEN tInt = tInt3 THEN
    ;
ELSIF (xN2 AND xN3) AND_THEN tInt2 = tInt3 THEN
    tInt := tInt2;
ELSE // no two agree: on from the present output
    IF NOT F_NUM(tOld) THEN
        tOld := 0.0;
    END_IF
    tInt := LIMIT(0.0, tOld, 100.0) - rKp * rErr;
END_IF
// At a limit the integral stands still as long as the error pushes further. It is not set from the limit and P: one bad sample of PV would then leave Y at 0 or 100 % for the time of TI
rU := rKp * rErr + tInt;
IF tTi <= 0.000001 THEN
    tInt := 0.0;
ELSIF NOT (rU >= 100.0 AND rErr > 0.0) AND NOT (rU <= 0.0 AND rErr < 0.0) THEN
    tInt := tInt + REAL_TO_LREAL(rKp * rErr) * tTs / tTi;
END_IF
rOut := LIMIT(0.0, rKp * rErr + tInt, 100.0);
rI := tInt;
rI2 := tInt;
rI3 := tInt;
Y := LREAL_TO_REAL(rOut);

// For a selector or a tuner behind the controller: the integral that keeps Y where it is. Called before the controller in the same pass
METHOD Preset
VAR_INPUT
    I : LREAL;
END_VAR
IF F_FINITE(ADR(I)) THEN
    rI := I;
    rI2 := I;
    rI3 := I;
END_IF
END_METHOD
END_FUNCTION_BLOCK

// Three-point heating curve at -20 / 0 / +20 degC outdoor, end values held outside, then cut to TSMIN ... TSMAX
FUNCTION_BLOCK FB_CURVE3
VAR_INPUT
    X : REAL;
    YN20 : REAL;
    Y0 : REAL;
    YP20 : REAL;
    TSMIN : REAL;
    TSMAX : REAL;
END_VAR
VAR_OUTPUT
    Y : REAL;
END_VAR
VAR_TEMP
    tX : REAL;
    tN20 : REAL;
    t0 : REAL;
    tP20 : REAL;
    tMin : REAL;
    tMax : REAL;
    tY : REAL;
END_VAR
tX := X;
tN20 := YN20;
t0 := Y0;
tP20 := YP20;
tMin := TSMIN;
tMax := TSMAX;
IF NOT F_NUM(tX) OR NOT F_NUM(tN20) OR NOT F_NUM(t0) OR NOT F_NUM(tP20) OR NOT F_NUM(tMin) OR NOT F_NUM(tMax) THEN
    RETURN;
END_IF
tX := LIMIT(-20.0, tX, 20.0);
IF tX < 0.0 THEN
    tY := t0 + (t0 - tN20) * tX / 20.0;
ELSE
    tY := t0 + (tP20 - t0) * tX / 20.0;
END_IF
Y := LIMIT(tMin, tY, tMax);
END_FUNCTION_BLOCK

// Seconds since the last call, 0 at the first call, at most 1. SPEED 10 makes controller and plant run ten times faster (tests).
// Below 1, or when it is no number, it acts as 1: at 0 the time would stand still, and no delayed alarm would ever come
FUNCTION_BLOCK FB_CYCLE
VAR_INPUT
    SPEED : REAL;
END_VAR
VAR_OUTPUT
    TS : REAL;
END_VAR
VAR
    tOld : TIME;
    xInit : BOOL;
END_VAR
VAR_TEMP
    tNow : TIME;
    tSpeed : REAL;
END_VAR
tSpeed := SPEED;
IF NOT F_NUM(tSpeed) THEN
    tSpeed := 1.0;
END_IF
tNow := TIME();
IF xInit THEN
    TS := LIMIT(0.0, MAX(tSpeed, 1.0) * TIME_TO_REAL(tNow - tOld) / 1000.0, 1.0);
END_IF
tOld := tNow;
xInit := TRUE;
END_FUNCTION_BLOCK

// Teaching model of the substation, not calibrated. No I/O: it turns the commands into the three temperatures.
// Hot water exchanger: TE1 -> 8 + 82 v / (v + 3.66 (1 + tap)), cold water 8, primary 90 degC, lag 8 s.
// Heating exchanger: TE2A -> 25 + 70 v / (v + 60), return 25, primary 95 degC, lag 30 s; without P2 it settles at 20.
// P1 is the circulation pump: hot water flows through its exchanger without it.
FUNCTION_BLOCK FB_DH_PLANT
VAR_INPUT
    TV1 : REAL; // valve commands, %
    TV2 : REAL;
    P1 : BOOL; // pump commands
    P2 : BOOL;
    TOUT : REAL; // outdoor temperature, degC
    TAP : REAL; // hot water tapping, l/min
    P1_TRIP : BOOL; // motor protection tripped
    P2_TRIP : BOOL;
    TS : REAL;
END_VAR
VAR_OUTPUT
    TE2B : REAL := -5.0; // the start value of SIM_TOUT: the controller reads it one cycle before the first call, and its filter is slow
    TE1 : REAL;
    TE2A : REAL;
    P1_ON : BOOL;
    P2_ON : BOOL;
END_VAR
VAR
    fbTe1 : FB_LAG1;
    fbTe2 : FB_LAG1;
    rV1 : REAL;
    rV2 : REAL;
    rT2 : REAL;
END_VAR
VAR_TEMP
    tOutside : REAL;
END_VAR
tOutside := TOUT;
IF F_NUM(tOutside) THEN
    TE2B := LIMIT(-50.0, tOutside, 50.0);
END_IF
P1_ON := P1 AND NOT P1_TRIP;
P2_ON := P2 AND NOT P2_TRIP;
rV1 := LIMIT(0.0, TV1, 100.0);
rV2 := LIMIT(0.0, TV2, 100.0);
fbTe1(X := 8.0 + 82.0 * rV1 / (rV1 + 3.66 * (1.0 + LIMIT(0.0, TAP, 30.0))), TAU := 8.0, TS := TS, Y => TE1);
rT2 := 20.0;
IF P2_ON THEN
    rT2 := 25.0 + 70.0 * rV2 / (rV2 + 60.0);
END_IF
fbTe2(X := rT2, TAU := 30.0, TS := TS, Y => TE2A);
END_FUNCTION_BLOCK
