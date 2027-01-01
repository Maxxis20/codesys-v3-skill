// Seconds since the last call. OVR from 0.001 on: the caller says how many seconds passed (a test that runs faster than real time). A smaller one
// is not taken: it would stop every supervision. 0 in the first call. Measured, it is the true time, also in a task slower than 1 s; a call that comes after more than three and a half
// steps counts 1 s at most, in a slower task one step at most, never more than the true time. The first step that is measured counts 1 s at most, nothing is known about it yet. LibSecs ends it at 30 s.
FUNCTION_BLOCK INTERNAL LibCycle
VAR_INPUT
    OVR : REAL;
END_VAR
VAR_OUTPUT
    TS : LREAL;
    Slow : BOOL; // the given time is less than two thirds of the real one, in two steps one after the other: every delay runs too slowly
    Gap : BOOL; // calls are missing before this one: it is late against the block's own cycle, whatever that is. TRUE in every call of a block whose given time is always too short
END_VAR
VAR
    tNow : TIME;
    tOld : TIME;
    tStep : TIME; // between the two calls before; 0 = not known
    xInit : BOOL;
END_VAR
VAR // behind the others: a test bench lays an image of the older ones over this block
    tStep2 : TIME; // the second copy: a long time written into one of them hides no pause
END_VAR
VAR_OUTPUT
    Least : LREAL; // for ParLim only: the shorter one of this step and the one before, less 5 %. A time below it is shorter than the task; one late call says nothing about that
END_VAR
VAR_TEMP // read once: a client can write the variables above at any moment
    tDiff : TIME;
    tOvr : REAL;
    tReal : LREAL;
    tUsed : TIME;
END_VAR
tOvr := OVR;
IF NOT LibNum(ADR(tOvr)) THEN
    tOvr := 0.0;
END_IF
tNow := TIME();
tReal := 0.0;
tDiff := T#0S;
IF xInit THEN
    tDiff := tNow - tOld;
    tReal := TIME_TO_LREAL(tDiff) / 1000.0;
END_IF
tUsed := MIN(tStep, tStep2);
IF tUsed = T#0S THEN
    tUsed := MAX(tStep, tStep2);
END_IF
Slow := tOvr >= 0.001 AND_THEN 2.0 * MIN(TIME_TO_LREAL(tDiff), TIME_TO_LREAL(tUsed)) > DINT_TO_LREAL(REAL_TO_DINT(MIN(tOvr, 1000.0) * 3000.0)); // the shorter of this step and the one before, in whole ms: calls that are missing once light nothing
IF tOvr >= 0.001 THEN
    Gap := tDiff > T#50MS AND_THEN 2.0 * TIME_TO_LREAL(tDiff) > DINT_TO_LREAL(REAL_TO_DINT(MIN(tOvr, 1000.0) * 7000.0));
ELSE
    Gap := tDiff > T#50MS AND tUsed > T#0S AND 2.0 * TIME_TO_LREAL(tDiff) > 7.0 * TIME_TO_LREAL(tUsed);
END_IF // more than three and a half usual steps, in whole ms: in the middle between two and three missed calls, where no real gap falls. At exactly three steps 1 ms of the clock decided
tStep := tDiff;
tStep2 := tDiff;
IF NOT xInit THEN
    TS := 0.0;
ELSIF tOvr >= 0.001 THEN
    TS := MIN(REAL_TO_LREAL(tOvr), 1.0);
ELSIF Gap THEN
    TS := MIN(tReal, MAX(TIME_TO_LREAL(tUsed) / 1000.0, 1.0));
ELSIF tUsed > T#0S THEN
    TS := tReal;
ELSE
    TS := MIN(tReal, 1.0);
END_IF
Least := TS;
IF tOvr < 0.001 THEN
    IF tUsed > T#0S THEN
        Least := MIN(TS, TIME_TO_LREAL(tUsed) / 1000.0);
    END_IF
    Least := Least * 0.95;
END_IF
tOld := tNow;
xInit := TRUE;
END_FUNCTION_BLOCK

// On-delay in seconds. The cycle in which X comes counts as 0 s, so it is never early. Not called = it holds, and so it does when an input is no number.
FUNCTION_BLOCK INTERNAL LibDelay
VAR_INPUT
    X : BOOL;
    DLY : LREAL;
    TS : LREAL;
END_VAR
VAR_OUTPUT
    Q : BOOL;
    ET : LREAL;
END_VAR
VAR
    xOld : BOOL;
END_VAR
VAR_TEMP // read once: a client can write the variables above at any moment
    tDly : LREAL;
    tTs : LREAL;
    tEt : LREAL;
    xNow : BOOL;
END_VAR
tDly := DLY;
tTs := TS;
tEt := ET;
xNow := X;
IF NOT LibNumL(ADR(tDly)) OR NOT LibNumL(ADR(tTs)) THEN
    RETURN;
END_IF
IF NOT xNow OR NOT xOld OR NOT LibNumL(ADR(tEt)) OR_ELSE tEt < 0.0 THEN // memory that is no time: the delay starts again
    tEt := 0.0;
ELSIF tEt < tDly THEN
    tEt := tEt + tTs;
END_IF
xOld := xNow;
ET := tEt;
Q := xNow AND tEt >= tDly - 0.0005;
END_FUNCTION_BLOCK

// The same for a cause that chatters: the seconds WITH the cause are counted. They stand still while it is away and are forgotten when it has been away as long
// as the delay itself, without a break. A cause without a break: as LibDelay, to the call. Rst: forgotten at once. Q only while the cause is there.
FUNCTION_BLOCK INTERNAL LibStand
VAR_INPUT
    X : BOOL;
    Rst : BOOL;
    DLY : LREAL;
    TS : LREAL;
END_VAR
VAR_OUTPUT
    Q : BOOL;
    ET : LREAL; // s with the cause
END_VAR
VAR
    Away : LREAL; // s without it
    xOn : BOOL; // it counts: the first call with the cause was before
END_VAR
VAR_TEMP // read once: a client can write the variables above at any moment
    tDly : LREAL;
    tTs : LREAL;
    tEt : LREAL;
    tAway : LREAL;
    xNow : BOOL;
    xCnt : BOOL;
END_VAR
tDly := DLY;
tTs := TS;
tEt := ET;
tAway := Away;
xNow := X;
IF NOT LibNumL(ADR(tDly)) OR NOT LibNumL(ADR(tTs)) THEN
    RETURN;
END_IF
xCnt := xOn AND NOT Rst;
IF NOT xCnt OR NOT LibNumL(ADR(tEt)) OR_ELSE tEt < 0.0 THEN // memory that is no time: the delay starts again
    tEt := 0.0;
    xCnt := FALSE;
END_IF
IF NOT LibNumL(ADR(tAway)) OR_ELSE tAway < 0.0 THEN
    tAway := 0.0;
END_IF
IF xNow THEN
    tAway := 0.0;
    IF xCnt AND tEt < tDly THEN
        tEt := tEt + tTs;
    END_IF
    xCnt := TRUE;
ELSIF xCnt THEN
    tAway := tAway + tTs;
    IF tAway >= tDly - 0.0005 THEN
        tEt := 0.0;
        tAway := 0.0;
        xCnt := FALSE;
    END_IF
ELSE
    tAway := 0.0;
END_IF
xOn := xCnt;
ET := tEt;
Away := tAway;
Q := xNow AND tEt >= tDly - 0.0005;
END_FUNCTION_BLOCK

// A time that is not 0 (0 = off) and yet shorter than one cycle, or negative
FUNCTION INTERNAL LibShort : BOOL
VAR_INPUT
    T : REAL;
    TS : LREAL;
END_VAR
LibShort := T < 0.0 OR (T > 0.0 AND T < TS);
END_FUNCTION

// Is this REAL a number to calculate with: not NaN, not infinite, and below 2^40 (1.1E12), so that no product here overflows?
// The bits are tested: comparing a NaN can stop a controller
FUNCTION INTERNAL LibNum : BOOL
VAR_INPUT
    pVal : POINTER TO DWORD; // ADR of the REAL
END_VAR
LibNum := (pVal^ AND DWORD#16#7F800000) < DWORD#16#53800000;
END_FUNCTION

// The same for an LREAL: memory of a block, which a client can write too
FUNCTION INTERNAL LibNumL : BOOL
VAR_INPUT
    pVal : POINTER TO ARRAY[0..1] OF DWORD; // ADR of the LREAL
END_VAR
LibNumL := (pVal^[1] AND DWORD#16#7FF00000) < DWORD#16#42700000;
END_FUNCTION

// how many of four copies of a number say the same as the first one, itself included; 0 = the first one is no number
FUNCTION INTERNAL LibVotes : INT
VAR_INPUT
    rOne : LREAL;
    rB : LREAL;
    rC : LREAL;
    rD : LREAL;
END_VAR
LibVotes := 0;
IF LibNumL(ADR(rOne)) THEN
    LibVotes := 1;
    IF LibNumL(ADR(rB)) AND_THEN rB = rOne THEN
        LibVotes := LibVotes + 1;
    END_IF
    IF LibNumL(ADR(rC)) AND_THEN rC = rOne THEN
        LibVotes := LibVotes + 1;
    END_IF
    IF LibNumL(ADR(rD)) AND_THEN rD = rOne THEN
        LibVotes := LibVotes + 1;
    END_IF
END_IF
END_FUNCTION

// the middle one of three: one wrong value among them does nothing
FUNCTION INTERNAL LibMid : LREAL
VAR_INPUT
    rA : LREAL;
    rB : LREAL;
    rC : LREAL;
END_VAR
LibMid := MAX(MIN(rA, rB), MIN(MAX(rA, rB), rC));
END_FUNCTION

// Takes a parameter over for this call. The pin is read ONCE, that copy is checked, and the block calculates with nothing but the copy (pUse, a VAR_TEMP that
// no client can reach): a client may write the pin at any moment, also between a check and the use. No number: the last good one is taken and put back
// into the pin. xLim, for a limit or a delay: one that is only too large to calculate with, but a number, becomes 1E12 with its sign. A limit that
// somebody has parked at 1E30 stays out of reach, its old value does not come back. FALSE = the pin was changed
FUNCTION INTERNAL LibTake : BOOL
VAR_INPUT
    pVal : POINTER TO DWORD; // ADR of the pin
    pGood : POINTER TO DWORD; // ADR of its last good value, retained
    pUse : POINTER TO DWORD; // ADR of the copy for this call
    Dflt : REAL; // the pin's start value, for a last good value that is spoiled as well
    xLim : BOOL;
END_VAR
VAR
    dwNow : DWORD;
    pDflt : POINTER TO DWORD;
END_VAR
dwNow := pVal^;
LibTake := LibNum(ADR(dwNow));
IF NOT LibTake THEN
    IF xLim AND (dwNow AND DWORD#16#7F800000) <> DWORD#16#7F800000 THEN
        dwNow := (dwNow AND DWORD#16#80000000) OR DWORD#16#5368D4A5;
    ELSE
        dwNow := pGood^;
        IF NOT LibNum(ADR(dwNow)) THEN
            pDflt := ADR(Dflt);
            dwNow := pDflt^;
        END_IF
    END_IF
    pVal^ := dwNow;
END_IF
pGood^ := dwNow;
pUse^ := dwNow;
END_FUNCTION

// The seconds of this call, taken out of LibCycle: 0 when somebody wrote something impossible into it, 30 at most (beyond it the loop-back of LibPid in Sim would swing)
FUNCTION INTERNAL LibSecs : LREAL
VAR_INPUT
    TS : LREAL;
END_VAR
LibSecs := 0.0;
IF LibNumL(ADR(TS)) THEN
    LibSecs := LIMIT(0.0, TS, 30.0);
END_IF
END_FUNCTION

// Rising edge of a button or an operator pulse. A signal that is there in the first call is not an edge.
FUNCTION_BLOCK INTERNAL LibEdge
VAR_INPUT
    X : BOOL;
END_VAR
VAR_OUTPUT
    Q : BOOL;
END_VAR
VAR
    xOld : BOOL := TRUE;
END_VAR
Q := X AND NOT xOld;
xOld := X;
END_FUNCTION_BLOCK
