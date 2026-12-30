// Seconds since the last call. OVR from 0.001 on: the caller says how many seconds passed (a test that runs faster than real time). A smaller one
// is not taken: it would stop every supervision. 0 in the first call, never more than 1 s.
FUNCTION_BLOCK INTERNAL LibCycle
VAR_INPUT
    OVR : REAL;
END_VAR
VAR_OUTPUT
    TS : LREAL;
    Slow : BOOL; // the given time is less than half of the real one: every delay runs too slowly
    Gap : BOOL; // calls are missing before this one. The real time counts, TS ends at 1 s. TRUE in every call of a block whose given time is always too short, or that is called less than once a second
END_VAR
VAR
    tNow : TIME;
    tOld : TIME;
    tStep : TIME; // between the two calls before; 0 = not known
    xInit : BOOL;
END_VAR
VAR_TEMP // read once: a client can write the variables above at any moment
    tDiff : TIME;
    tOvr : REAL;
    tReal : LREAL;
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
Slow := tOvr >= 0.001 AND tOvr < 0.5 * tReal;
Gap := Slow OR (tOvr < 0.001 AND (tDiff > T#1S OR (tDiff > T#50MS AND tStep > T#0S AND tDiff / 3 > tStep))); // measured: more than three times the step before
tStep := tDiff;
IF NOT xInit THEN
    TS := 0.0;
ELSIF tOvr >= 0.001 THEN
    TS := MIN(REAL_TO_LREAL(tOvr), 1.0);
ELSE
    TS := MIN(tReal, 1.0);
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

// The seconds of this call, taken out of LibCycle: 0 when somebody wrote something impossible into it
FUNCTION INTERNAL LibSecs : LREAL
VAR_INPUT
    TS : LREAL;
END_VAR
LibSecs := 0.0;
IF LibNumL(ADR(TS)) THEN
    LibSecs := LIMIT(0.0, TS, 1.0);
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
