// LibPid 1.0: positional PID, error in % of the PV span, output 0..100 %.
// Out = Kp x e + I + D, I += Kp x TS / Ti x e, D on the PV with a filter of Td / 10.
// Priority: TrkOn (TrkVal) > Forced (bad PV in Auto or Cas) > Man (OpOut) > Cas (SpExt) > Auto (OpSp).
// Bumpless: the first cycle in control sets I from the present output; OpOut follows the output whenever Man does not set it; leaving
// Cas copies Sp to OpSp. Anti-windup: no integration while the output is at a limit and the error pushes on.
// It begins with the middle one of the last three measured values and waits until it has them: after the first call, a switch of Sim and a pause in the calls. After a fault of the measurement, and when
// PvStart has ended, it begins at once: with the middle one if there are three, else with the value of that call. What came last counts.
// Behind a fault it goes on from the output that stands there, without a jump; then the P action that was missed comes in, Kp x (error now - error when the fault came), cut to between 0 and Kp x error now,
// with a time of Ti / 10, 5 s at least and 10 s at most. Not after Man, tracking or a switch of Sim during the fault, and not when it began before the controller worked: then only the integral moves the output.
// PvStart: the measurement is not to be trusted yet (Starting of LibAnalog). A controller that would begin keeps its output until it is over, one that works goes on.
// RETAIN: operator mode, set value, manual output, parameters. After a restart Auto starts from output 0 or the tracked value.
FUNCTION_BLOCK LibPid
VAR_INPUT
    Pv : REAL;
    PvBad : BOOL;
    PvStart : BOOL; // the measurement is starting: Starting of the LibAnalog in front
    SpExt : REAL; // the master's set value (Cas)
    TrkOn : BOOL;
    TrkVal : REAL;
    Sim : BOOL; // the PV is a first-order loop-back of the block's own output, 30 s
    OpReset : BOOL; // operator pulses; nothing latches here, so both only acknowledge
    OpAck : BOOL;
    TS : REAL; // 0 = measured; > 0 = seconds since the last call
END_VAR
VAR_INPUT RETAIN
    OpMode : INT := 1; // 1 Man, 2 Auto, 3 Cas
    OpSp : REAL; // set value in Auto
    OpOut : REAL; // manual output, %
    Kp : REAL := 2.0;
    Ti : REAL := 120.0; // s; 0 = no I
    Td : REAL := 0.0; // s
    Dir : BOOL := TRUE; // TRUE direct e = Pv - Sp, FALSE reverse e = Sp - Pv
    PvLo : REAL := 0.0;
    PvHi : REAL := 100.0;
    SpLo : REAL := 10.0;
    SpHi : REAL := 90.0;
    SpRate : REAL := 10.0; // EU per minute; 0 = no ramp
    OutLo : REAL := 0.0; // limits in Auto and Cas
    OutHi : REAL := 100.0;
    BadAct : INT := 1; // 0 hold the output, 1 SafeOut
    SafeOut : REAL := 0.0;
    DevLim : REAL := 10.0; // deviation alarm, % of span
    DevDly : REAL := 60.0; // s
END_VAR
VAR_OUTPUT
    Out : REAL;
    Sp : REAL; // ramped set value in force
    Mode : INT; // 1 Man, 2 Auto, 3 Cas
    Forced : BOOL;
    AtLim : BOOL;
    ParLim : BOOL; // a span or a pair of limits upside down
    Status : WORD; // 1 bad PV, 2 forced, 3 Man, 5 Sim, 6 unacknowledged, 8 tracking, 9 Cas, 10 ParLim, 11 ExtBad
    Err : REAL; // % of span
    Trk : BOOL;
    PvUsed : REAL;
    AlmDev : BOOL; // deviation alarm
    ExtBad : BOOL; // SpExt in Cas, or TrkVal while tracking, is no number: the last set value or output stays
    Unack : BOOL;
END_VAR
VAR
    fbTs : LibCycle;
    xRepl : BOOL; // a parameter was no number and has been replaced
    fbRst : LibEdge;
    fbAck : LibEdge;
    fbDev : LibDelay;
    nModeOld : INT := -1; // the mode of the last call, in three copies; -1 = never called. A new copy says nothing until it is written, so an online change does nothing
    nModeOl2 : INT := -1;
    nModeOl3 : INT := -1;
    xBad : BOOL;
    xBadOld : BOOL;
    rXOld : REAL; // the PV of the last call
    rXOl2 : REAL := 1.0E30; // its second and third copy; 1E30 = not written yet
    rXOl3 : REAL := 1.0E30;
    rLast : REAL; // the output of the last call. The pins are written at the end and never read back: a client may have written them
    rLast2 : REAL := -1.0; // its second and third copy; -1 = not written yet
    rLast3 : REAL := -1.0;
    rOut1 : REAL := -1.0; // the outputs of the two calls before it; -1 = not written yet. An output that is held through a bad PV is the middle one of the three: the last value before a sensor fails is often wild
    rOut2 : REAL := -1.0;
    rPv1 : REAL := 1.0E30; // the PV of the two calls before, 1E30 = there was no good one. PID starts with the middle one of three good values in a row; it waits for them, but not after a fault and after PvStart
    rPv2 : REAL := 1.0E30;
    xWaitOld : BOOL; // the last call waited for them, in two copies: one written from outside does nothing
    xWaitOl2 : BOOL;
    xGapOld : BOOL; // calls were missing before the last call too, in two copies
    xGapOl2 : BOOL;
    xSimOld : BOOL; // Sim in the last call, in two copies: one written from outside hides no switch
    xSimOl2 : BOOL;
    rSimX : LREAL;
    rI : LREAL;
    rI2 : LREAL; // three more copies
    rI3 : LREAL;
    rI4 : LREAL;
    rD : LREAL;
    rSp : LREAL; // the ramp, finer than the pin
    xPid : BOOL;
    xPidOld : BOOL; // PID in the last call, and three more copies
    xPidOl2 : BOOL;
    xPidOl3 : BOOL;
    xPidOl4 : BOOL;
    xDevOld : BOOL;
    xExtOld : BOOL;
    xSoon : BOOL; // a fault of the PV, or PvStart, came last: PID begins without waiting for three values. A pause clears it, and so does PID. In two copies: one written from outside only makes it wait
    xSoon2 : BOOL;
    nNew : INT; // good values still to come behind a fault or a pause: the D part stands still for two of them and starts from the middle one with the third
    rNew1 : REAL := 1.0E30; // the last two of them, 1E30 = none
    rNew2 : REAL := 1.0E30;
    rNew1b : REAL := 1.0E30; // a second copy of each; 1E30 = none, or not written yet
    rNew2b : REAL := 1.0E30;
    rEr1 : REAL := 1.0E30; // the error of the last three calls in which PID worked, 1E30 = none. Their middle one is used, so one that was written from outside does nothing
    rEr2 : REAL := 1.0E30;
    rEr3 : REAL := 1.0E30;
    rEf : REAL := 1.0E30; // the error when the fault came, in two copies; 1E30 = none. When they differ there is none
    rEf2 : REAL := 1.0E30;
    rMiss : LREAL; // the part of the error whose P action is still to come in, in three copies: two that are alike count
    rMiss2 : LREAL;
    rMiss3 : LREAL;
END_VAR
VAR RETAIN
    aGood : ARRAY[1..16] OF REAL := [0.0, 0.0, 0.0, 2.0, 120.0, 0.0, 0.0, 100.0, 10.0, 90.0, 10.0, 0.0, 100.0, 0.0, 10.0, 60.0]; // the last good number of each REAL parameter
END_VAR
VAR_TEMP // copies for one call: every pin that is a number is read once, checked, and only the copy is used. No client reaches them
    tBtn : BOOL;
    tTS : REAL;
    tOpSp : REAL;
    tOpOut : REAL;
    tKp : REAL;
    tTi : REAL;
    tTd : REAL;
    tPvLo : REAL;
    tPvHi : REAL;
    tSpLo : REAL;
    tSpHi : REAL;
    tSpRate : REAL;
    tOutLo : REAL;
    tOutHi : REAL;
    tSafeOut : REAL;
    tDevLim : REAL;
    tDevDly : REAL;
    tPv : REAL;
    tSpExt : REAL;
    tTrkVal : REAL;
    tCyc : LREAL; // seconds of this call
    tLeast : LREAL; // what a time must have, for ParLim only
    nMode : INT;
    xNum : BOOL; // Pv is a number
    xExtNum : BOOL;
    xTrkNum : BOOL;
    rSpan : REAL; // the parameters in force
    rSpLo : REAL;
    rSpHi : REAL;
    rOutLo : REAL;
    rOutHi : REAL;
    rKp : REAL;
    rTi : REAL;
    rTgt : REAL;
    rStep : REAL;
    xWait : BOOL; // PID is asked for, and three good values in a row are not there yet
    tStart : BOOL;
    xBegin : BOOL; // PID begins in this call
    xThree : BOOL; // three good values in a row
    xBehind : BOOL; // the first call behind a fault or a pause
    xSoonNow : BOOL;
    xDer : BOOL; // the D part works in this call
    tNew1 : REAL;
    tNew2 : REAL;
    xNew1 : BOOL; // they can be measured values
    xNew2 : BOOL;
    tNew : INT;
    tLast : REAL; // output of the last call
    tOut1 : REAL;
    tPv1 : REAL;
    tPv2 : REAL;
    tPvErr : REAL; // the PV that the error is made of
    tErr : REAL; // the block's memory and outputs, for one call
    tOut : REAL;
    tSp : REAL;
    tPvUsed : REAL;
    tXOld : REAL;
    tXOl2 : REAL;
    tXOl3 : REAL;
    tCopy : REAL;
    tSimX : LREAL;
    tInt : LREAL;
    tInt2 : LREAL;
    tInt4 : LREAL;
    tOut2 : REAL;
    tOut3 : REAL;
    nOld : INT; // mode of the last call
    nTrue : INT;
    n1 : INT; // how many copies of the integral say the same as this one, itself included; 0 = no number
    n2 : INT;
    n3 : INT;
    n4 : INT;
    nMost : INT;
    tInt3 : LREAL;
    xWas : BOOL; // PID in the last call
    xN1 : BOOL; // the copies are numbers
    xN2 : BOOL;
    xN3 : BOOL;
    tEf : REAL; // the error when the fault came
    tEr1 : REAL;
    tEr2 : REAL;
    tEr3 : REAL;
    tMiss : LREAL;
    tMis2 : LREAL;
    tMis3 : LREAL;
    xLost : BOOL; // no two copies of it agree
    tDer : LREAL;
    tU : LREAL;
    tRamp : LREAL;
    rBig : LREAL;
    tTrkOn : BOOL;
    tSim : BOOL;
    tDir : BOOL;
    tForced : BOOL;
    tParLim : BOOL;
    tAlmDev : BOOL;
    tExtBad : BOOL;
    tUnack : BOOL;
    tStatus : WORD;
END_VAR
// every pin is read once, here or above its check; the block works on the copies and writes its outputs at the end
tTrkOn := TrkOn;
tSim := Sim;
tDir := Dir;
tForced := Forced;
tParLim := ParLim;
tAlmDev := AlmDev;
tExtBad := ExtBad;
tUnack := Unack;
// a parameter that is no number is replaced by its last good one; ParLim shows it until somebody resets or acknowledges
tPv := Pv;
tSpExt := SpExt;
tTrkVal := TrkVal;
xNum := LibNum(ADR(tPv)); // no number: a bad PV
xExtNum := LibNum(ADR(tSpExt));
xTrkNum := LibNum(ADR(tTrkVal));
xRepl := NOT LibTake(ADR(TS), ADR(aGood[1]), ADR(tTS), 0.0, FALSE) OR xRepl;
xRepl := NOT LibTake(ADR(OpSp), ADR(aGood[2]), ADR(tOpSp), 0.0, FALSE) OR xRepl;
xRepl := NOT LibTake(ADR(OpOut), ADR(aGood[3]), ADR(tOpOut), 0.0, FALSE) OR xRepl;
xRepl := NOT LibTake(ADR(Kp), ADR(aGood[4]), ADR(tKp), 2.0, FALSE) OR xRepl;
xRepl := NOT LibTake(ADR(Ti), ADR(aGood[5]), ADR(tTi), 120.0, FALSE) OR xRepl;
xRepl := NOT LibTake(ADR(Td), ADR(aGood[6]), ADR(tTd), 0.0, FALSE) OR xRepl;
xRepl := NOT LibTake(ADR(PvLo), ADR(aGood[7]), ADR(tPvLo), 0.0, FALSE) OR xRepl;
xRepl := NOT LibTake(ADR(PvHi), ADR(aGood[8]), ADR(tPvHi), 100.0, FALSE) OR xRepl;
xRepl := NOT LibTake(ADR(SpLo), ADR(aGood[9]), ADR(tSpLo), 10.0, TRUE) OR xRepl;
xRepl := NOT LibTake(ADR(SpHi), ADR(aGood[10]), ADR(tSpHi), 90.0, TRUE) OR xRepl;
xRepl := NOT LibTake(ADR(SpRate), ADR(aGood[11]), ADR(tSpRate), 10.0, FALSE) OR xRepl;
xRepl := NOT LibTake(ADR(OutLo), ADR(aGood[12]), ADR(tOutLo), 0.0, FALSE) OR xRepl;
xRepl := NOT LibTake(ADR(OutHi), ADR(aGood[13]), ADR(tOutHi), 100.0, FALSE) OR xRepl;
xRepl := NOT LibTake(ADR(SafeOut), ADR(aGood[14]), ADR(tSafeOut), 0.0, FALSE) OR xRepl;
xRepl := NOT LibTake(ADR(DevLim), ADR(aGood[15]), ADR(tDevLim), 10.0, TRUE) OR xRepl;
xRepl := NOT LibTake(ADR(DevDly), ADR(aGood[16]), ADR(tDevDly), 60.0, TRUE) OR xRepl;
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
nMode := OpMode;
IF nMode < 1 OR nMode > 3 THEN
    nMode := 1;
    OpMode := 1;
END_IF

// memory that a client has spoiled, no number or outside of what it can ever be: the controller starts again from what is still right
tOut := rLast;
tInt := rI;
tDer := rD;
tSimX := rSimX;
tXOld := rXOld;
tRamp := rSp;
tXOl2 := rXOl2;
tXOl3 := rXOl3;
xN1 := LibNum(ADR(tXOld));
xN2 := LibNum(ADR(tXOl2)) AND_THEN tXOl2 <> 1.0E30;
xN3 := LibNum(ADR(tXOl3)) AND_THEN tXOl3 <> 1.0E30;
IF (xN1 AND xN2) AND_THEN tXOld = tXOl2 THEN
    ;
ELSIF (xN1 AND xN3) AND_THEN tXOld = tXOl3 THEN
    ;
ELSIF (xN2 AND xN3) AND_THEN tXOl2 = tXOl3 THEN
    tXOld := tXOl2;
ELSIF tXOl2 <> 1.0E30 OR tXOl3 <> 1.0E30 THEN // no two agree: the present value, the only one that no client can have written into the memory
    tXOld := 1.0E30; // the check against the span below puts it in
END_IF
tOut2 := rLast2;
tOut3 := rLast3;
xN1 := LibNum(ADR(tOut)) AND_THEN tOut >= 0.0 AND_THEN tOut <= 100.0;
xN2 := LibNum(ADR(tOut2)) AND_THEN tOut2 >= 0.0 AND_THEN tOut2 <= 100.0;
xN3 := LibNum(ADR(tOut3)) AND_THEN tOut3 >= 0.0 AND_THEN tOut3 <= 100.0;
IF (xN1 AND xN2) AND_THEN tOut = tOut2 THEN
    ;
ELSIF (xN1 AND xN3) AND_THEN tOut = tOut3 THEN
    ;
ELSIF (xN2 AND xN3) AND_THEN tOut2 = tOut3 THEN
    tOut := tOut2;
ELSIF NOT xN1 OR nModeOl2 <> -1 OR nModeOl3 <> -1 THEN // at the first call the first copy stands alone
    tOut := LIMIT(0.0, tOpOut, 100.0); // OpOut follows the output in every mode but Man: the last good one
END_IF
tInt2 := rI2;
tInt3 := rI3;
tInt4 := rI4;
// The block writes all copies alike. When they differ, a client wrote some of them: what most of them say is right. No limit for the integral: after Man to Auto with a large error it is rightly far outside of 0 to 100
nOld := nModeOld;
IF nOld <> nModeOl2 AND nOld <> nModeOl3 THEN
    IF nModeOl2 = nModeOl3 AND nModeOl2 <> -1 THEN
        nOld := nModeOl2;
    ELSIF nModeOl2 <> -1 OR nModeOl3 <> -1 THEN // no two agree
        nOld := nMode;
    END_IF
END_IF
nTrue := BOOL_TO_INT(xPidOld) + BOOL_TO_INT(xPidOl2) + BOOL_TO_INT(xPidOl3) + BOOL_TO_INT(xPidOl4);
xWas := nTrue > 2 OR (nTrue = 2 AND nOld >= 2 AND NOT Trk AND NOT tForced); // two against two: what else is known of the last call
n1 := LibVotes(tInt, tInt2, tInt3, tInt4);
n2 := LibVotes(tInt2, tInt, tInt3, tInt4);
n3 := LibVotes(tInt3, tInt, tInt2, tInt4);
n4 := LibVotes(tInt4, tInt, tInt2, tInt3);
nMost := MAX(MAX(n1, n2), MAX(n3, n4));
nTrue := n1 + n2 + n3 + n4;
IF nMost = 0 OR (nMost = 1 AND nTrue > 1) OR nTrue = 8 THEN // no number left, no two agree, or two against two: I is set from the present output, as at a start
    tInt := 0.0;
    xWas := FALSE;
ELSIF n1 = nMost THEN // also one good copy that is left alone
    ;
ELSIF n2 = nMost THEN
    tInt := tInt2;
ELSIF n3 = nMost THEN
    tInt := tInt3;
ELSE
    tInt := tInt4;
END_IF
IF NOT LibNumL(ADR(tDer)) THEN
    tDer := 0.0;
END_IF
IF NOT LibNumL(ADR(tSimX)) OR_ELSE tSimX < 0.0 OR_ELSE tSimX > 100.0 THEN
    tSimX := tOut;
END_IF
IF NOT LibNum(ADR(tXOld)) THEN
    tXOld := tPvLo;
    IF xNum THEN
        tXOld := tPv;
    END_IF
END_IF
tPvUsed := tXOld;
IF NOT LibNumL(ADR(tRamp)) THEN
    tRamp := tOpSp;
    IF nMode = 3 AND xExtNum THEN
        tRamp := tSpExt;
    END_IF
END_IF
tSp := LREAL_TO_REAL(tRamp);

// parameters: limited and shown
rKp := MAX(tKp, 0.0); // the direction is Dir; a negative gain acts as 0
tParLim := xRepl OR (tTS <> 0.0 AND tTS < 0.001) OR tTS > 1.0 OR fbTs.Slow OR tKp < 0.0 OR tOutLo < 0.0 OR tOutHi > 100.0 OR tPvHi - tPvLo < 0.001 OR tSpLo > tSpHi OR tOutLo > tOutHi OR LibShort(tTi, tLeast) OR LibShort(tTd, tLeast) OR LibShort(tDevDly, tLeast) OR tSpRate < 0.0
    OR tDevLim < 0.0 OR tSafeOut < 0.0 OR tSafeOut > 100.0;
rTi := SEL(tTi > 0.0, 0.0, MAX(tTi, LREAL_TO_REAL(tCyc))); // below one cycle: one cycle; below 0: no I
rSpan := SEL(tPvHi - tPvLo < 0.001, tPvHi - tPvLo, 100.0);
rSpLo := SEL(tSpLo > tSpHi, tSpLo, tPvLo);
rSpHi := SEL(tSpLo > tSpHi, tSpHi, tPvLo + rSpan);
rOutLo := SEL(tOutLo > tOutHi, LIMIT(0.0, tOutLo, 100.0), 0.0);
rOutHi := SEL(tOutLo > tOutHi, LIMIT(0.0, tOutHi, 100.0), 100.0);
IF ABS(tXOld - tPvLo) > 100.0 * rSpan THEN // far away from the span: no PV of the last call
    tXOld := SEL(xNum, tPvLo, tPv);
    tPvUsed := tXOld;
END_IF

IF nMode <> nOld THEN
    IF nOld = 3 THEN
        tOpSp := tSp;
        OpSp := tOpSp;
    END_IF
END_IF
nModeOld := nMode;
nModeOl2 := nMode;
nModeOl3 := nMode;
Mode := nMode;

// PV, or in Sim the loop-back, with the sign that makes the loop stable
IF tSim THEN
    tSimX := tSimX + (tOut - tSimX) * tCyc / 30.0;
    tPvUsed := tPvLo + LREAL_TO_REAL(SEL(tDir, tSimX, 100.0 - tSimX)) * rSpan / 100.0;
ELSE
    tSimX := tOut;
    IF xNum THEN
        tPvUsed := tPv;
    END_IF
END_IF
xBad := (PvBad OR NOT xNum) AND NOT tSim;
xSoonNow := xSoon AND xSoon2;
xBehind := FALSE;
IF fbTs.Gap AND NOT (xGapOld AND xGapOl2) THEN // the way since the last call, of any length, is no movement of one cycle. Not for a block that is always called too late: it would have no derivative
    xBehind := TRUE;
    xSoonNow := FALSE;
END_IF
IF xBadOld AND NOT xBad THEN // healed: the step of the value is no movement for the derivative
    xBehind := TRUE;
END_IF
tStart := PvStart AND NOT tSim;
IF xBad OR xBadOld OR tStart THEN
    xSoonNow := TRUE;
END_IF
IF tSim <> xSimOld OR tSim <> xSimOl2 THEN // the other source: it waits for three values of that one
    xSoonNow := FALSE;
END_IF
// behind a fault and behind a pause one wrong value must not become the start of the derivative
xDer := TRUE;
tNew := LIMIT(0, nNew, 3);
tNew1 := rNew1;
tNew2 := rNew2;
tCopy := rNew1b;
IF tCopy <> 1.0E30 AND tCopy <> tNew1 THEN // the block writes both alike: one of them was written from outside, and nothing says which
    tNew1 := 1.0E30;
END_IF
tCopy := rNew2b;
IF tCopy <> 1.0E30 AND tCopy <> tNew2 THEN
    tNew2 := 1.0E30;
END_IF
IF xBehind THEN
    tNew := 3;
END_IF
IF tNew > 0 AND NOT xBad THEN
    tNew := tNew - 1;
    IF tNew > 0 THEN
        xDer := FALSE;
    ELSE
        // one that is no number, or as far away from the span as no last PV can be, was written from outside: the other one stands for it, for both the present value
        tXOld := tPvUsed;
        xNew1 := LibNum(ADR(tNew1)) AND_THEN ABS(tNew1 - tPvLo) <= 100.0 * rSpan;
        xNew2 := LibNum(ADR(tNew2)) AND_THEN ABS(tNew2 - tPvLo) <= 100.0 * rSpan;
        IF xNew1 AND xNew2 THEN
            tXOld := LREAL_TO_REAL(LibMid(tPvUsed, tNew1, tNew2));
        ELSIF xNew1 THEN
            tXOld := tNew1;
        ELSIF xNew2 THEN
            tXOld := tNew2;
        END_IF
    END_IF
    tNew2 := tNew1;
    tNew1 := tPvUsed;
END_IF
IF tNew = 0 THEN
    tNew1 := 1.0E30;
    tNew2 := 1.0E30;
END_IF
nNew := tNew;
rNew1 := tNew1;
rNew2 := tNew2;
rNew1b := tNew1;
rNew2b := tNew2;
xGapOld := fbTs.Gap;
xGapOl2 := fbTs.Gap;
xBadOld := xBad;

// set value: limits, ramp
IF tOpSp < rSpLo OR tOpSp > rSpHi THEN // the pin is written only when it changes: a set value entered during this call is not lost
    tOpSp := LIMIT(rSpLo, tOpSp, rSpHi);
    OpSp := tOpSp;
END_IF
IF nMode <> 3 THEN
    rTgt := tOpSp;
ELSIF xExtNum THEN
    rTgt := tSpExt;
ELSE
    rTgt := tSp;
END_IF
rTgt := LIMIT(rSpLo, rTgt, rSpHi);
IF tRamp < tPvLo - rSpan OR tRamp > tPvLo + 2.0 * rSpan THEN // far outside of the span, whatever the limits are (one may be parked at 1E12): written from outside. From 1E11 the ramp would come back in years
    tRamp := rTgt;
END_IF // inside the span, after the limits were tightened: it goes to the new limit on the ramp, without a step
rStep := tSpRate / 60.0 * LREAL_TO_REAL(tCyc);
IF nOld = -1 THEN // the first call
    tRamp := rTgt;
    tXOld := tPvUsed;
ELSIF tSpRate > 0.0 THEN
    tRamp := LIMIT(tRamp - rStep, REAL_TO_LREAL(rTgt), tRamp + rStep);
ELSE
    tRamp := rTgt;
END_IF
tSp := LREAL_TO_REAL(tRamp);

// what is known of the fault, and what is still to come in behind it
tEf := rEf;
tCopy := rEf2;
IF NOT LibNum(ADR(tEf)) OR_ELSE NOT LibNum(ADR(tCopy)) OR_ELSE tEf <> tCopy THEN
    tEf := 1.0E30;
END_IF
tMiss := rMiss;
tMis2 := rMiss2;
tMis3 := rMiss3;
xN1 := LibNumL(ADR(tMiss));
xN2 := LibNumL(ADR(tMis2));
xN3 := LibNumL(ADR(tMis3));
xLost := FALSE;
IF (xN1 AND xN2) AND_THEN tMiss = tMis2 THEN
    ;
ELSIF (xN1 AND xN3) AND_THEN tMiss = tMis3 THEN
    ;
ELSIF (xN2 AND xN3) AND_THEN tMis2 = tMis3 THEN
    tMiss := tMis2;
ELSE
    tMiss := 0.0;
    xLost := TRUE;
END_IF

tLast := tOut;
tPv1 := rPv1;
tPv2 := rPv2;
IF fbTs.Gap AND NOT (xWaitOld AND xWaitOl2) THEN // not called for a while: these two are from before the pause. Not while it waits: a block that is always called too late would never begin
    tPv1 := 1.0E30;
    tPv2 := 1.0E30;
END_IF
IF tSim <> xSimOld OR tSim <> xSimOl2 THEN // these two are from the other source
    tPv1 := 1.0E30;
    tPv2 := 1.0E30;
    tEf := 1.0E30; // and so are the errors
    rEr1 := 1.0E30;
    rEr2 := 1.0E30;
    rEr3 := 1.0E30;
END_IF
xSimOld := tSim;
xSimOl2 := tSim;
xBegin := nMode >= 2 AND NOT tTrkOn AND NOT xBad AND NOT xWas;
xThree := LibNum(ADR(tPv1)) AND LibNum(ADR(tPv2));
xWait := xBegin AND (tStart OR NOT (xThree OR xSoonNow));
xBegin := xBegin AND NOT xWait;
xWaitOld := xWait;
xWaitOl2 := xWait;
tPvErr := tPvUsed;
IF xBegin AND xThree THEN
    tPvErr := LREAL_TO_REAL(LibMid(tPvUsed, tPv1, tPv2));
END_IF
rPv2 := tPv1;
rPv1 := tPvUsed;
IF xBad OR tStart THEN
    rPv1 := 1.0E30;
    rPv2 := 1.0E30;
END_IF
tErr := (tPvErr - tSp) / rSpan * SEL(tDir, -100.0, 100.0);
// what the derivative can be at this gain. Outside of it somebody has written it, or the gain was much larger before
rBig := REAL_TO_LREAL(rKp) * MAX(ABS(tErr), REAL#100.0);
IF ABS(tDer) > 20.0 * rBig THEN
    tDer := 0.0;
END_IF
IF tTd > 0.0 AND NOT xBad THEN
    IF tCyc > 0.0 AND xDer THEN
        tDer := tDer + (REAL_TO_LREAL(rKp) * tTd * (tPvUsed - tXOld) / rSpan * SEL(tDir, -100.0, 100.0) / tCyc - tDer) * tCyc / (tTd / 10.0 + tCyc);
    END_IF
ELSE
    tDer := 0.0;
END_IF
tXOld := tPvErr;

// output by priority
Trk := tTrkOn;
tForced := xBad AND nMode >= 2 AND NOT tTrkOn;
xPid := nMode >= 2 AND NOT tTrkOn AND NOT tForced AND NOT xWait;
IF ABS(tMiss) > MAX(ABS(tErr), REAL#100.0) THEN // more than an error can be: written from outside
    tMiss := 0.0;
    xLost := TRUE;
END_IF
IF nMode < 2 OR tTrkOn THEN // the output is somebody else's: nothing was missed
    tEf := 1.0E30;
ELSIF tForced AND xWas THEN // the fault comes: the error whose P action is in the output now. What had not come in yet behind the last fault is not in it
    tEr1 := rEr1;
    tEr2 := rEr2;
    tEr3 := rEr3;
    tEf := 1.0E30;
    IF LibNum(ADR(tEr1)) AND LibNum(ADR(tEr2)) AND LibNum(ADR(tEr3)) THEN
        tEf := LREAL_TO_REAL(LibMid(tEr1, tEr2, tEr3) - tMiss);
    END_IF
END_IF
IF NOT xPid THEN
    tMiss := 0.0;
END_IF
IF tTrkOn THEN
    tU := tOut;
    IF xTrkNum THEN
        tU := LIMIT(0.0, tTrkVal, 100.0);
    END_IF
ELSIF tForced THEN
    tU := LIMIT(0.0, tSafeOut, 100.0);
    IF BadAct <> 1 THEN
        tU := tOut;
        tOut1 := rOut1;
        tOut2 := rOut2;
        IF xWas AND LibNum(ADR(tOut1)) AND LibNum(ADR(tOut2)) AND_THEN tOut1 >= 0.0 AND_THEN tOut2 >= 0.0 AND_THEN tOut1 <= 100.0 AND_THEN tOut2 <= 100.0 THEN // the first call of the hold
            tU := LibMid(tOut, tOut1, tOut2);
        END_IF
    END_IF
ELSIF xWait THEN
    tU := tOut; // while the measurement starts, and for two calls after a start, a pause or a switch of Sim
ELSIF NOT xPid THEN
    IF tOpOut < 0.0 OR tOpOut > 100.0 THEN
        tOpOut := LIMIT(0.0, tOpOut, 100.0);
        OpOut := tOpOut;
    END_IF
    tU := tOpOut;
ELSE
    IF NOT xWas THEN
        tDer := 0.0; // the derivative starts here: a jump of the measurement just before would else go into the integral with the wrong sign and stay there for the time of Ti
        tMiss := 0.0;
        IF LibNum(ADR(tEf)) THEN // behind a fault: toward the set value only, and no further than the whole P action
            tMiss := REAL_TO_LREAL(tErr) - tEf;
            tMiss := LIMIT(MIN(REAL_TO_LREAL(tErr), 0.0), tMiss, MAX(REAL_TO_LREAL(tErr), 0.0));
        END_IF
        tEf := 1.0E30;
        tInt := LIMIT(rOutLo, tOut, rOutHi) - REAL_TO_LREAL(rKp) * (tErr - tMiss); // from inside the limits: else the output waits at the limit until the integral has made up the gap
        rEr1 := tErr;
        rEr2 := tErr;
    ELSIF xLost THEN // it goes on from the present output
        tInt := LIMIT(rOutLo, tOut, rOutHi) - REAL_TO_LREAL(rKp) * tErr - tDer;
    ELSIF rTi > 0.0 AND NOT (tOut >= rOutHi - 0.0001 AND tErr > 0.0) AND NOT (tOut <= rOutLo + 0.0001 AND tErr < 0.0) THEN
        tInt := tInt + rKp * tCyc / rTi * tErr;
    END_IF
    IF xWas THEN
        tMiss := tMiss * EXP(-tCyc / LIMIT(5.0, REAL_TO_LREAL(rTi) / 10.0, 10.0));
        IF ABS(tMiss) < 1.0E-6 THEN
            tMiss := 0.0;
        END_IF
    END_IF
    rEr3 := rEr2;
    rEr2 := rEr1;
    rEr1 := tErr;
    tU := LIMIT(rOutLo, REAL_TO_LREAL(rKp) * (tErr - tMiss) + tInt + tDer, rOutHi);
END_IF
rEf := tEf;
rEf2 := tEf;
rMiss := tMiss;
rMiss2 := tMiss;
rMiss3 := tMiss;
xSoon := xSoonNow AND NOT xPid;
xSoon2 := xSoon;
xPidOld := xPid;
xPidOl2 := xPid;
xPidOl3 := xPid;
xPidOl4 := xPid;
AtLim := xPid AND (tU >= rOutHi - 0.0001 OR tU <= rOutLo + 0.0001);
IF LibNumL(ADR(tU)) THEN // the last look before it is the output
    tOut := LREAL_TO_REAL(tU);
END_IF
rOut2 := rOut1;
rOut1 := tLast;
rLast := tOut;
rLast2 := tOut;
rLast3 := tOut;
Out := tOut;
Sp := tSp;
Err := tErr;
PvUsed := tPvUsed;
rXOld := tXOld;
rXOl2 := tXOld;
rXOl3 := tXOld;
rSimX := tSimX;
rI := tInt;
rI2 := tInt;
rI3 := tInt;
rI4 := tInt;
rD := tDer;
rSp := tRamp;
IF nMode <> 1 OR tTrkOn THEN
    OpOut := tOut;
END_IF

fbDev(X := xPid AND ABS(tErr) > tDevLim, DLY := tDevDly, TS := tCyc);
tAlmDev := fbDev.Q;
tExtBad := (tTrkOn AND NOT xTrkNum) OR (nMode = 3 AND NOT tTrkOn AND NOT xExtNum);
IF (tAlmDev AND NOT xDevOld) OR (tExtBad AND NOT xExtOld) THEN
    tUnack := TRUE;
END_IF
xDevOld := tAlmDev;
xExtOld := tExtBad;

tStatus := 0;
tStatus.1 := xBad;
tStatus.2 := tForced;
tStatus.3 := nMode = 1;
tStatus.5 := tSim;
tStatus.6 := tUnack;
tStatus.8 := tTrkOn;
tStatus.9 := nMode = 3;
tStatus.10 := tParLim;
tStatus.11 := tExtBad;
Forced := tForced;
ParLim := tParLim;
AlmDev := tAlmDev;
ExtBad := tExtBad;
Unack := tUnack;
Status := tStatus;
END_FUNCTION_BLOCK
