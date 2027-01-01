// LibAnalog 1.0: one measurement. Value in the priority Sim > bad (hold or substitute) > measured. Limits with on-delay and
// hysteresis, no off-delay; while bad the limits hold and their delays stop. RETAIN: the parameters and Supp.
// The middle one of the last three good signals goes into the filter, always, also with FiltT 0: one wrong reading never comes out. Price: one call later. The three are kept over a pause
// in the calls, not over a fault: behind one Bad stays until three good readings have come, and in the call in which it goes the filter is set to the middle one of the last three. The first two calls after a start show the signal as it is, the filter starts with the third one.
// StartT above 0: after the first call and after a fault the value stands still for so long (after a fault the held one, after a start the first middle one), counted from the first good signal; then the
// filter is set to the mean of the last second. Meanwhile Starting is TRUE: wire it to PvStart of the LibPid behind, else that one begins on the held value and takes the step at the end.
// The limits look at Pv; while StartT runs they look at the middle one of three instead, so a real alarm behind a fault does not wait for it.
// BadDly, DlyHL and DlyHHLL count the time with the cause (LibStand): a signal that chatters does not hold them off.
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
    BadDly : REAL := 0.5; // s, both ways; good again only without a break, and not before the third good call behind a fault, with 0 too
    FiltT : REAL := 2.0; // s, first-order filter; 0 = off, 60 at most
    StartT : REAL := 0.0; // s after a start and after a fault in which the value is not trusted; 0 = off, 60 at most. Above 0 only with Starting wired to PvStart of the controller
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
    Starting : BOOL; // StartT runs
    PvMeas : REAL; // as measured, before the middle one of three and the filter
    Unack : BOOL;
END_VAR
VAR
    fbTs : LibCycle;
    xRepl : BOOL; // a parameter was no number and has been replaced
    fbRst : LibEdge;
    fbAck : LibEdge;
    fbBad : LibStand;
    fbGood : LibDelay;
    fbHH : LibStand;
    fbH : LibStand;
    fbL : LibStand;
    fbLL : LibStand;
    xOor : BOOL;
    nGood : INT; // good signals since the last fault, up to 3, in two copies: in a fault the smaller one counts, else the larger one
    nGood2 : INT;
    rF : LREAL; // filter
    rF1 : LREAL := 1.0E30; // its two values before, 1E30 = none. A value that is held is the middle one of the three: the last value before a sensor fails is often wild
    rF2 : LREAL := 1.0E30;
    rR1 : REAL := 1.0E30; // the last good signal and the one before it, mA; 1E30 = none
    rR2 : REAL := 1.0E30;
    rRun : LREAL := -1.0; // s of StartT, in two copies; -1 = no good signal yet, 1E6 = over. The larger one counts: one written from outside starts nothing
    rRun2 : LREAL := -1.0;
    rSet : LREAL; // the mean of its last second, in two copies, and how many values are in it
    rSet2 : LREAL;
    nSet : INT;
    xMid : BOOL; // the first middle one has gone into the filter, in two copies
    xMid2 : BOOL;
    xGapOld : BOOL; // calls were missing before the last call too, in two copies
    xGapOl2 : BOOL;
    rMeas : REAL; // Pv and PvMeas of the last call. The pins are written at the end and never read back: a client may have written them
    rPv : REAL;
    xInit : BOOL;
    xRan : BOOL; // called before: not the first call after a start
    aOld : ARRAY[1..5] OF BOOL;
END_VAR
VAR RETAIN
    aGood : ARRAY[1..18] OF REAL := [0.0, 4.0, 20.0, 0.0, 100.0, 3.6, 21.0, 0.5, 2.0, 90.0, 80.0, 20.0, 10.0, 1.0, 5.0, 2.0, 0.0, 0.0]; // the last good number of each REAL parameter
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
    tStartT : REAL;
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
    tLeast : LREAL; // what a time must have, for ParLim only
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
    tR1 : REAL;
    tR2 : REAL;
    tRun : LREAL;
    tRun2 : LREAL;
    tSet : LREAL;
    tSet2 : LREAL;
    tMid : REAL; // what goes into the filter: mA, then EU
    xGapNew : BOOL; // a pause just before this call
    xNew : BOOL; // the last call was in a fault
    xThree : BOOL; // three good signals are there
    tGood : INT;
    xFirst : BOOL; // the first middle one is still to come
    xWait : BOOL; // first or second good signal behind a fault: the value stands
    xBegin : BOOL; // from the third one on, up to the call in which Bad goes: the filter is set to the middle one of the last three
    xStart : BOOL; // StartT runs
    xEnd : BOOL; // and ends in this call
    tLook : REAL; // what the limits look at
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
xRepl := NOT LibTake(ADR(StartT), ADR(aGood[18]), ADR(tStartT), 0.0, TRUE) OR xRepl;
fbTs(OVR := tTS);
tCyc := LibSecs(fbTs.TS);
tLeast := LibSecs(fbTs.Least);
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
    OR ABS(tEuHi - tEuLo) < 1.0E-6 OR tBadLo > tBadHi OR tHyst < 0.0 OR LibShort(tDlyHL, tLeast) OR LibShort(tDlyHHLL, tLeast) OR LibShort(tBadDly, tLeast) OR LibShort(tFiltT, tLeast) OR LibShort(tStartT, tLeast) OR tStartT > 60.0 OR tFiltT > 60.0;
tStartT := MIN(tStartT, 60.0); // time in which nobody controls: a wrong number in it, or a client's, must not hold the value for ever
tFiltT := MIN(tFiltT, 60.0); // the same: 1E9 would freeze the value
rH := MIN(tLimH, tLimHH);
rL := MAX(tLimL, tLimLL);
rHyst := MAX(tHyst, 0.0);

// quality, delayed both ways; but bad in the first call after a start is bad at once: there is no good value to hold
// a value that is no number (NaN, infinite) is bad. Its bits are tested: comparing it can stop a controller
xNew := xOor AND tBad; // the last call was in a fault
xOor := TRUE;
IF xNum THEN
    xOor := tRaw < tBadLo OR tRaw > tBadHi;
END_IF
fbBad(X := xOor AND NOT tSim, Rst := tSim, DLY := tBadDly, TS := tCyc);
fbGood(X := NOT xOor, DLY := tBadDly, TS := tCyc);
xFirst := NOT xMid AND NOT xMid2;
IF tBad THEN // one write into one of the two does nothing
    tGood := MIN(nGood, nGood2);
ELSE
    tGood := MAX(nGood, nGood2);
END_IF
xWait := NOT xOor AND xMid AND xMid2 AND tGood < 2;
xBegin := NOT xOor AND (tGood = 2 OR (tGood > 2 AND tBad)); // in each of these calls, not only in the last: Sim or a client can end Bad before BadDly is over
tBad := NOT tSim AND ((tBad AND NOT (fbGood.Q AND tGood >= 2)) OR fbBad.Q OR (xOor AND NOT xRan) OR xWait); // it goes with the third good signal since the fault at the earliest
IF xOor AND (tBad OR tSim) THEN // nothing from before a fault goes into a middle one behind it
    tGood := 0;
    rR1 := 1.0E30;
    rR2 := 1.0E30;
END_IF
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

// StartT: from the first good signal after a start or a fault. Calls out of range do not count
xGapNew := fbTs.Gap AND NOT (xGapOld AND xGapOl2); // not for a block that is always called too late
xGapOld := fbTs.Gap;
xGapOl2 := fbTs.Gap;
tRun := rRun;
tRun2 := rRun2;
IF NOT LibNumL(ADR(tRun)) THEN
    tRun := 1.0E6;
    IF LibNumL(ADR(tRun2)) THEN
        tRun := tRun2;
    END_IF
ELSIF LibNumL(ADR(tRun2)) THEN
    tRun := MAX(tRun, tRun2);
END_IF
IF NOT xOor THEN
    tGood := LIMIT(0, tGood, 2) + 1;
    IF tStartT <= 0.0 THEN
        tRun := 1.0E6;
    ELSIF xNew OR tRun < 0.0 THEN
        tRun := 0.0;
        nSet := 0;
    ELSIF tRun < 1.0E6 THEN
        tRun := tRun + tCyc;
    END_IF
END_IF
nGood := tGood;
nGood2 := tGood;
xStart := tStartT > 0.0 AND tRun < 1.0E6;
xEnd := xStart AND NOT xOor AND tGood >= 3 AND tRun >= tStartT - 0.0005;

// the middle one of the last three good signals
tR1 := rR1;
tR2 := rR2;
xThree := LibNum(ADR(tR1)) AND LibNum(ADR(tR2));
tMid := tRaw;
IF NOT xOor THEN
    IF xThree THEN
        tMid := LREAL_TO_REAL(LibMid(tRaw, tR1, tR2));
        xMid := TRUE;
        xMid2 := TRUE;
    END_IF
    tR2 := tR1;
    tR1 := tRaw;
END_IF

// out of range: from the first such call on, also while BadDly runs, the middle one of the last three filtered values is held
tF1 := rF1;
tF2 := rF2;
IF xWait THEN
    ; // the value stands
ELSIF NOT xOor THEN
    tF2 := tF1;
    tF1 := tF;
    IF NOT xInit OR xGapNew OR xFirst OR xBegin THEN // nothing is behind the filter yet, or it is from before a pause in the calls or before a fault
        tF1 := 1.0E30;
        tF2 := 1.0E30;
    END_IF
ELSIF LibNumL(ADR(tF1)) AND LibNumL(ADR(tF2)) THEN
    tF := LibMid(tF, tF1, tF2);
    tF1 := tF;
    tF2 := tF;
END_IF

// scaling; the filter takes good values only
IF ABS(tRawHi - tRawLo) < 1.0E-6 THEN
    tMeas := tEuLo;
    tMid := tEuLo;
ELSIF xNum THEN
    tMeas := tEuLo + (tRaw - tRawLo) * (tEuHi - tEuLo) / (tRawHi - tRawLo);
    tMid := tEuLo + (tMid - tRawLo) * (tEuHi - tEuLo) / (tRawHi - tRawLo);
END_IF
IF ABS(tMeas) < 0.0001 * ABS(tEuHi - tEuLo) / 100.0 THEN // no -0.0 on a page
    tMeas := 0.0;
END_IF
IF NOT xOor AND NOT xWait THEN
    IF ABS(tMid) < 0.0001 * ABS(tEuHi - tEuLo) / 100.0 THEN
        tMid := 0.0;
    END_IF
    IF xStart AND tGood >= 3 AND tRun > tStartT - 0.9995 THEN // the last second of StartT
        tSet := rSet;
        tSet2 := rSet2;
        IF nSet < 1 OR NOT LibNumL(ADR(tSet)) OR NOT LibNumL(ADR(tSet2)) OR_ELSE tSet <> tSet2 THEN // the first one, or a client has written one copy: from here on
            nSet := 0;
            tSet := tMid;
        END_IF
        nSet := LIMIT(1, nSet + 1, 10000);
        tSet := tSet + (tMid - tSet) / nSet;
        rSet := tSet;
        rSet2 := tSet;
    END_IF
    IF xEnd THEN
        tF := tSet;
        tF1 := 1.0E30; // the held value is not one of the last three
        tF2 := 1.0E30;
        tRun := 1.0E6;
        xStart := FALSE;
    ELSIF NOT xInit OR xFirst OR ((xBegin OR tFiltT <= 0.001) AND NOT xStart) THEN
        tF := tMid;
    ELSIF NOT xStart THEN
        tF := tF + (tMid - tF) * (1.0 - EXP(-tCyc / tFiltT)); // 63.2 % after FiltT
    END_IF
    xInit := TRUE;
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
rR1 := tR1;
rR2 := tR2;
rRun := tRun;
rRun2 := tRun;
rMeas := tMeas;
rPv := tPv;
PvMeas := tMeas;
Pv := tPv;

// limits: set after the delay, clear past the hysteresis; then the delay is forgotten too
tLook := tPv;
IF xStart AND NOT tSim AND NOT xOor AND tGood >= 3 THEN
    tLook := tMid;
END_IF
IF NOT tBad THEN
    fbHH(X := tLook > tLimHH, Rst := tHH AND tLook < tLimHH - rHyst, DLY := tDlyHHLL, TS := tCyc);
    fbH(X := tLook > rH, Rst := tH AND tLook < rH - rHyst, DLY := tDlyHL, TS := tCyc);
    fbL(X := tLook < rL, Rst := tL AND tLook > rL + rHyst, DLY := tDlyHL, TS := tCyc);
    fbLL(X := tLook < tLimLL, Rst := tLL AND tLook > tLimLL + rHyst, DLY := tDlyHHLL, TS := tCyc);
    tHH := fbHH.Q OR (tHH AND tLook >= tLimHH - rHyst);
    tH := fbH.Q OR (tH AND tLook >= rH - rHyst);
    tL := fbL.Q OR (tL AND tLook <= rL + rHyst);
    tLL := fbLL.Q OR (tLL AND tLook <= tLimLL + rHyst);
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
Starting := xStart AND NOT tSim;
Unack := tUnack;
Status := tStatus;
END_FUNCTION_BLOCK
