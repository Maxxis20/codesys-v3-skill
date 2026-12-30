// LibAnalog 1.0: one measurement. Value in the priority Sim > bad (hold or substitute) > measured. Limits with on-delay and
// hysteresis, no off-delay; while bad the limits hold and their delays stop. RETAIN: the parameters and Supp.
FUNCTION_BLOCK LibAnalog
VAR_INPUT
    Raw : REAL; // mA
    SimVal : REAL; // value while Sim, EU
    Sim : BOOL;
    OpReset : BOOL; // operator pulses; nothing latches here, so both only acknowledge
    OpAck : BOOL;
    TS : REAL; // 0 = measured; > 0 = seconds since the last call
END_VAR
VAR_INPUT RETAIN
    Supp : BOOL; // hides the annunciated alarms, never the limit states
    RawLo : REAL := 4.0;
    RawHi : REAL := 20.0;
    EuLo : REAL := 0.0;
    EuHi : REAL := 100.0;
    Unit : STRING(8) := '%';
    BadLo : REAL := 3.6; // mA, NAMUR NE 43 failure band
    BadHi : REAL := 21.0;
    BadDly : REAL := 0.5; // s, both ways
    FiltT : REAL := 2.0; // s, first-order filter; 0 = off
    LimHH : REAL := 90.0;
    LimH : REAL := 80.0;
    LimL : REAL := 20.0;
    LimLL : REAL := 10.0;
    Hyst : REAL := 1.0;
    DlyHL : REAL := 5.0; // s
    DlyHHLL : REAL := 2.0; // s
    SubstMode : INT; // on bad: 0 hold the last good value, 1 SubstVal
    SubstVal : REAL;
END_VAR
VAR_OUTPUT
    Pv : REAL;
    Bad : BOOL;
    HH : BOOL; // limit states, for interlocks
    H : BOOL;
    L : BOOL;
    LL : BOOL;
    AlmHH : BOOL; // annunciated alarms
    AlmH : BOOL;
    AlmL : BOOL;
    AlmLL : BOOL;
    AlmBad : BOOL;
    ParLim : BOOL; // limits out of order, or no raw span
    Status : WORD; // 1 bad, 5 Sim, 6 unacknowledged, 8 Supp, 10 ParLim
    PvMeas : REAL; // before the filter
    Unack : BOOL;
END_VAR
VAR
    fbTs : LibCycle;
    xRepl : BOOL; // a parameter was no number and has been replaced
    fbRst : LibEdge;
    fbAck : LibEdge;
    fbBad : LibDelay;
    fbGood : LibDelay;
    fbHH : LibDelay;
    fbH : LibDelay;
    fbL : LibDelay;
    fbLL : LibDelay;
    xOor : BOOL;
    rF : LREAL; // filter
    rF1 : LREAL := 1.0E30; // its two values before, 1E30 = none. A value that is held is the middle one of the three: the last value before a sensor fails is often wild
    rF2 : LREAL := 1.0E30;
    xGapOld : BOOL; // calls were missing before the last call too
    rMeas : REAL; // Pv and PvMeas of the last call. The pins are written at the end and never read back: a client may have written them
    rPv : REAL;
    xInit : BOOL;
    xRan : BOOL; // called before: not the first call after a start
    aOld : ARRAY[1..5] OF BOOL;
END_VAR
VAR RETAIN
    aGood : ARRAY[1..17] OF REAL := [0.0, 4.0, 20.0, 0.0, 100.0, 3.6, 21.0, 0.5, 2.0, 90.0, 80.0, 20.0, 10.0, 1.0, 5.0, 2.0, 0.0]; // the last good number of each REAL parameter
END_VAR
VAR_TEMP // copies for one call: every pin that is a number is read once, checked, and only the copy is used. No client reaches them
    tBtn : BOOL;
    tTS : REAL;
    tRawLo : REAL;
    tRawHi : REAL;
    tEuLo : REAL;
    tEuHi : REAL;
    tBadLo : REAL;
    tBadHi : REAL;
    tBadDly : REAL;
    tFiltT : REAL;
    tLimHH : REAL;
    tLimH : REAL;
    tLimL : REAL;
    tLimLL : REAL;
    tHyst : REAL;
    tDlyHL : REAL;
    tDlyHHLL : REAL;
    tSubstVal : REAL;
    tRaw : REAL;
    tSimVal : REAL;
    tCyc : LREAL; // seconds of this call
    xNum : BOOL; // Raw is a number
    xSimNum : BOOL;
    rH : REAL; // the limits in force
    rL : REAL;
    rHyst : REAL;
    tMeas : REAL; // the block's memory and outputs, for one call
    tPv : REAL;
    tF : LREAL;
    tF1 : LREAL;
    tF2 : LREAL;
    tSim : BOOL;
    tSupp : BOOL;
    tBad : BOOL;
    tHH : BOOL;
    tH : BOOL;
    tL : BOOL;
    tLL : BOOL;
    tAlmHH : BOOL;
    tAlmH : BOOL;
    tAlmL : BOOL;
    tAlmLL : BOOL;
    tAlmBad : BOOL;
    tParLim : BOOL;
    tUnack : BOOL;
    tStatus : WORD;
    rSpan : LREAL; // what the transmitter can show, in EU
    rTop : LREAL;
    rBot : LREAL;
END_VAR
// every pin is read once, here or above its check; the block works on the copies and writes its outputs at the end
tSim := Sim;
tSupp := Supp;
tBad := Bad;
tHH := HH;
tH := H;
tL := L;
tLL := LL;
tAlmHH := AlmHH;
tAlmH := AlmH;
tAlmL := AlmL;
tAlmLL := AlmLL;
tAlmBad := AlmBad;
tParLim := ParLim;
tUnack := Unack;
// a parameter that is no number is replaced by its last good one; ParLim shows it until somebody resets or acknowledges
tRaw := Raw;
tSimVal := SimVal;
xNum := LibNum(ADR(tRaw));
xSimNum := LibNum(ADR(tSimVal));
xRepl := NOT LibTake(ADR(TS), ADR(aGood[1]), ADR(tTS), 0.0, FALSE) OR xRepl;
xRepl := NOT LibTake(ADR(RawLo), ADR(aGood[2]), ADR(tRawLo), 4.0, FALSE) OR xRepl;
xRepl := NOT LibTake(ADR(RawHi), ADR(aGood[3]), ADR(tRawHi), 20.0, FALSE) OR xRepl;
xRepl := NOT LibTake(ADR(EuLo), ADR(aGood[4]), ADR(tEuLo), 0.0, FALSE) OR xRepl;
xRepl := NOT LibTake(ADR(EuHi), ADR(aGood[5]), ADR(tEuHi), 100.0, FALSE) OR xRepl;
xRepl := NOT LibTake(ADR(BadLo), ADR(aGood[6]), ADR(tBadLo), 3.6, TRUE) OR xRepl;
xRepl := NOT LibTake(ADR(BadHi), ADR(aGood[7]), ADR(tBadHi), 21.0, TRUE) OR xRepl;
xRepl := NOT LibTake(ADR(BadDly), ADR(aGood[8]), ADR(tBadDly), 0.5, TRUE) OR xRepl;
xRepl := NOT LibTake(ADR(FiltT), ADR(aGood[9]), ADR(tFiltT), 2.0, FALSE) OR xRepl;
xRepl := NOT LibTake(ADR(LimHH), ADR(aGood[10]), ADR(tLimHH), 90.0, TRUE) OR xRepl;
xRepl := NOT LibTake(ADR(LimH), ADR(aGood[11]), ADR(tLimH), 80.0, TRUE) OR xRepl;
xRepl := NOT LibTake(ADR(LimL), ADR(aGood[12]), ADR(tLimL), 20.0, TRUE) OR xRepl;
xRepl := NOT LibTake(ADR(LimLL), ADR(aGood[13]), ADR(tLimLL), 10.0, TRUE) OR xRepl;
xRepl := NOT LibTake(ADR(Hyst), ADR(aGood[14]), ADR(tHyst), 1.0, FALSE) OR xRepl;
xRepl := NOT LibTake(ADR(DlyHL), ADR(aGood[15]), ADR(tDlyHL), 5.0, TRUE) OR xRepl;
xRepl := NOT LibTake(ADR(DlyHHLL), ADR(aGood[16]), ADR(tDlyHHLL), 2.0, TRUE) OR xRepl;
xRepl := NOT LibTake(ADR(SubstVal), ADR(aGood[17]), ADR(tSubstVal), 0.0, FALSE) OR xRepl;
fbTs(OVR := tTS);
tCyc := LibSecs(fbTs.TS);
tBtn := OpReset; // cleared only when it was seen: a press that comes just after this look is still there in the next call
IF tBtn THEN
    OpReset := FALSE;
END_IF
fbRst(X := tBtn);
tBtn := OpAck;
IF tBtn THEN
    OpAck := FALSE;
END_IF
fbAck(X := tBtn);
IF fbRst.Q OR fbAck.Q THEN
    tUnack := FALSE;
    xRepl := FALSE;
END_IF
// parameters: limited and shown. HH and LL act as given, H never above HH, L never below LL; a delay below 0 acts as 0
tParLim := xRepl OR (tTS <> 0.0 AND tTS < 0.001) OR tTS > 1.0 OR fbTs.Slow OR (tSim AND NOT xSimNum) OR NOT (tLimLL <= tLimL AND tLimL <= tLimH AND tLimH <= tLimHH) OR ABS(tRawHi - tRawLo) < 1.0E-6
    OR ABS(tEuHi - tEuLo) < 1.0E-6 OR tBadLo > tBadHi OR tHyst < 0.0 OR LibShort(tDlyHL, tCyc) OR LibShort(tDlyHHLL, tCyc) OR LibShort(tBadDly, tCyc) OR LibShort(tFiltT, tCyc);
rH := MIN(tLimH, tLimHH);
rL := MAX(tLimL, tLimLL);
rHyst := MAX(tHyst, 0.0);

// quality, delayed both ways; but bad in the first call after a start is bad at once: there is no good value to hold
// a value that is no number (NaN, infinite) is bad. Its bits are tested: comparing it can stop a controller
xOor := TRUE;
IF xNum THEN
    xOor := tRaw < tBadLo OR tRaw > tBadHi;
END_IF
fbBad(X := xOor AND NOT tSim, DLY := tBadDly, TS := tCyc);
fbGood(X := NOT xOor, DLY := tBadDly, TS := tCyc);
tBad := NOT tSim AND ((tBad AND NOT fbGood.Q) OR fbBad.Q OR (xOor AND NOT xRan));
xRan := TRUE;

// memory that a client has spoiled: the filter starts again from the measurement, or from the value last shown
tF := rF;
tPv := rPv;
tMeas := rMeas;
IF NOT LibNumL(ADR(tF)) THEN
    tF := tEuLo;
    IF LibNum(ADR(tPv)) THEN
        tF := tPv;
    END_IF
    xInit := FALSE;
END_IF
IF NOT LibNum(ADR(tMeas)) THEN
    tMeas := LREAL_TO_REAL(tF);
END_IF

// a number, but further away than the transmitter can show: limited while the signal is bad, and the filter starts again from the first good measurement
IF ABS(tRawHi - tRawLo) >= 1.0E-6 THEN
    rSpan := ABS(REAL_TO_LREAL(tEuHi) - tEuLo);
    rTop := tEuLo + (REAL_TO_LREAL(tBadHi) - tRawLo) * (REAL_TO_LREAL(tEuHi) - tEuLo) / (REAL_TO_LREAL(tRawHi) - tRawLo);
    rBot := tEuLo + (REAL_TO_LREAL(tBadLo) - tRawLo) * (REAL_TO_LREAL(tEuHi) - tEuLo) / (REAL_TO_LREAL(tRawHi) - tRawLo);
    IF tF < MIN(rTop, rBot) - rSpan OR tF > MAX(rTop, rBot) + rSpan THEN
        xInit := FALSE;
        tF := LIMIT(MIN(rTop, rBot), tF, MAX(rTop, rBot));
    END_IF
END_IF

// out of range: from the first such call on, also while BadDly runs, the middle one of the last three good values is held
tF1 := rF1;
tF2 := rF2;
IF NOT xOor THEN
    tF2 := tF1;
    tF1 := tF;
    IF NOT xInit OR (fbTs.Gap AND NOT xGapOld) THEN // nothing is behind the filter yet, or it is from before a pause in the calls
        tF1 := 1.0E30;
        tF2 := 1.0E30;
    END_IF
ELSIF LibNumL(ADR(tF1)) AND LibNumL(ADR(tF2)) THEN
    tF := LibMid(tF, tF1, tF2);
    tF1 := tF;
    tF2 := tF;
END_IF

xGapOld := fbTs.Gap;

// scaling; the filter takes good values only
IF ABS(tRawHi - tRawLo) < 1.0E-6 THEN
    tMeas := tEuLo;
ELSIF xNum THEN
    tMeas := tEuLo + (tRaw - tRawLo) * (tEuHi - tEuLo) / (tRawHi - tRawLo);
END_IF
IF ABS(tMeas) < 0.0001 * ABS(tEuHi - tEuLo) / 100.0 THEN // no -0.0 on a page
    tMeas := 0.0;
END_IF
IF NOT xOor THEN
    IF NOT xInit OR tFiltT <= 0.001 THEN
        tF := tMeas;
        xInit := TRUE;
    ELSE
        tF := tF + (tMeas - tF) * (1.0 - EXP(-tCyc / tFiltT)); // 63.2 % after FiltT
    END_IF
END_IF
IF tSim THEN
    IF xSimNum THEN
        tPv := tSimVal;
    END_IF
ELSIF tBad AND SubstMode = 1 THEN
    tPv := tSubstVal;
ELSE
    tPv := LREAL_TO_REAL(tF); // while bad: the last good value
END_IF
IF NOT LibNum(ADR(tPv)) THEN // the last look before it is an output
    tPv := tEuLo;
END_IF
rF := tF;
rF1 := tF1;
rF2 := tF2;
rMeas := tMeas;
rPv := tPv;
PvMeas := tMeas;
Pv := tPv;

// limits: set after the delay without a break, clear past the hysteresis
IF NOT tBad THEN
    fbHH(X := tPv > tLimHH, DLY := tDlyHHLL, TS := tCyc);
    fbH(X := tPv > rH, DLY := tDlyHL, TS := tCyc);
    fbL(X := tPv < rL, DLY := tDlyHL, TS := tCyc);
    fbLL(X := tPv < tLimLL, DLY := tDlyHHLL, TS := tCyc);
    tHH := fbHH.Q OR (tHH AND tPv >= tLimHH - rHyst);
    tH := fbH.Q OR (tH AND tPv >= rH - rHyst);
    tL := fbL.Q OR (tL AND tPv <= rL + rHyst);
    tLL := fbLL.Q OR (tLL AND tPv <= tLimLL + rHyst);
END_IF
tAlmHH := tHH AND NOT tSupp;
tAlmH := tH AND NOT tSupp;
tAlmL := tL AND NOT tSupp;
tAlmLL := tLL AND NOT tSupp;
tAlmBad := tBad AND NOT tSupp;
IF (tAlmHH AND NOT aOld[1]) OR (tAlmH AND NOT aOld[2]) OR (tAlmL AND NOT aOld[3]) OR (tAlmLL AND NOT aOld[4]) OR (tAlmBad AND NOT aOld[5]) THEN
    tUnack := TRUE;
END_IF
aOld[1] := tAlmHH;
aOld[2] := tAlmH;
aOld[3] := tAlmL;
aOld[4] := tAlmLL;
aOld[5] := tAlmBad;

tStatus := 0;
tStatus.1 := tBad;
tStatus.5 := tSim;
tStatus.6 := tUnack;
tStatus.8 := tSupp;
tStatus.10 := tParLim;
Bad := tBad;
HH := tHH;
H := tH;
L := tL;
LL := tLL;
AlmHH := tAlmHH;
AlmH := tAlmH;
AlmL := tAlmL;
AlmLL := tAlmLL;
AlmBad := tAlmBad;
ParLim := tParLim;
Unack := tUnack;
Status := tStatus;
END_FUNCTION_BLOCK
