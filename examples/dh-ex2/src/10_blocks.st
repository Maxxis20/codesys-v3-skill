// TRUE for a number, FALSE for NaN and infinite. The bits are tested, a NaN is never compared
FUNCTION F_FINITE : BOOL
VAR_INPUT
    pVal : POINTER TO DWORD; // ADR of the REAL
END_VAR
F_FINITE := (pVal^ AND DWORD#16#7F800000) <> DWORD#16#7F800000;
END_FUNCTION

// First-order low-pass. The first call takes the input as it is, also the first one after its own memory was spoiled (a client can write it).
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
    xInit : BOOL;
END_VAR
IF NOT xInit OR TAU <= TS OR NOT F_FINITE(ADR(Y)) THEN
    Y := X;
    xInit := TRUE;
ELSE
    Y := Y + (X - Y) * TS / TAU;
END_IF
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
    rT : REAL;
END_VAR
IF NOT X OR NOT F_FINITE(ADR(rT)) THEN
    rT := 0.0;
ELSIF rT < DELAY THEN
    rT := rT + TS;
END_IF
Q := X AND rT >= DELAY;
END_FUNCTION_BLOCK

// PI controller, heating direction: the output rises when PV is below SP. Gain = 100 / proportional band.
// The integral is held inside the output range (anti wind-up).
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
    rErr : REAL;
    rKp : REAL;
    rI : REAL;
    rU : REAL;
END_VAR
IF NOT F_FINITE(ADR(rI)) THEN
    rI := 0.0; // spoiled from outside: the loop starts again
END_IF
IF NOT EN_CTRL OR PBAND <= 0.0 THEN
    rI := 0.0;
    Y := 0.0;
    RETURN;
END_IF
rErr := SP - PV;
IF ABS(rErr) < DZ THEN
    rErr := 0.0;
END_IF
rKp := 100.0 / PBAND;
IF TI > 0.0 THEN
    rI := rI + rKp * rErr * TS / TI;
ELSE
    rI := 0.0;
END_IF
rU := rKp * rErr + rI;
Y := LIMIT(0.0, rU, 100.0);
rI := rI + Y - rU;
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
VAR
    rX : REAL;
END_VAR
rX := LIMIT(-20.0, X, 20.0);
IF rX < 0.0 THEN
    Y := Y0 + (Y0 - YN20) * rX / 20.0;
ELSE
    Y := Y0 + (YP20 - Y0) * rX / 20.0;
END_IF
Y := LIMIT(TSMIN, Y, TSMAX);
END_FUNCTION_BLOCK

// Seconds since the last call, 0 at the first call, at most 1. SPEED 10 makes controller and plant run ten times faster (tests).
// Below 1 it acts as 1: at 0 the time would stand still, and no delayed alarm would ever come
FUNCTION_BLOCK FB_CYCLE
VAR_INPUT
    SPEED : REAL;
END_VAR
VAR_OUTPUT
    TS : REAL;
END_VAR
VAR
    tOld : TIME;
    tNow : TIME;
    xInit : BOOL;
END_VAR
tNow := TIME();
IF xInit THEN
    TS := LIMIT(0.0, MAX(SPEED, 1.0) * TIME_TO_REAL(tNow - tOld) / 1000.0, 1.0);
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
TE2B := LIMIT(-50.0, TOUT, 50.0);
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
