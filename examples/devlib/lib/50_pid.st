// LibPid 1.0: positional PID, error in % of the PV span, output 0..100 %.
// Out = Kp x e + I + D, I += Kp x TS / Ti x e, D on the PV with a filter of Td / 10.
// Priority: TrkOn (TrkVal) > Forced (bad PV in Auto or Cas) > Man (OpOut) > Cas (SpExt) > Auto (OpSp).
// Bumpless: the first cycle in control sets I from the present output; OpOut follows the output whenever Man does not set it; leaving
// Cas copies Sp to OpSp. Anti-windup: no integration while the output is at a limit and the error pushes on.
// RETAIN: operator mode, set value, manual output, parameters. After a restart Auto starts from output 0 or the tracked value.
FUNCTION_BLOCK LibPid
VAR_INPUT
    Pv : REAL;
    PvBad : BOOL;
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
    nModeOld : INT := -1;
    xInit : BOOL;
    xBad : BOOL;
    xBadOld : BOOL;
    rXOld : REAL; // the PV of the last call
    rLast : REAL; // the output of the last call. The pins are written at the end and never read back: a client may have written them
    rSimX : LREAL;
    rI : LREAL;
    rI2 : LREAL; // its second and third copy
    rI3 : LREAL;
    rD : LREAL;
    rSp : LREAL; // the ramp, finer than the pin
    xPid : BOOL;
    xPidOld : BOOL; // PID in the last call, and its second and third copy
    xPidOl2 : BOOL;
    xPidOl3 : BOOL;
    xDevOld : BOOL;
    xExtOld : BOOL;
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
    tErr : REAL; // the block's memory and outputs, for one call
    tOut : REAL;
    tSp : REAL;
    tPvUsed : REAL;
    tXOld : REAL;
    tSimX : LREAL;
    tInt : LREAL;
    tInt2 : LREAL;
    tInt3 : LREAL;
    xWas : BOOL; // PID in the last call
    xN1 : BOOL; // the copies are numbers
    xN2 : BOOL;
    xN3 : BOOL;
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
IF NOT LibNum(ADR(tOut)) OR_ELSE tOut < 0.0 OR_ELSE tOut > 100.0 THEN
    tOut := LIMIT(0.0, tOpOut, 100.0); // OpOut follows the output in every mode but Man: the last good one
END_IF
tInt2 := rI2;
tInt3 := rI3;
xWas := (xPidOld AND xPidOl2) OR (xPidOld AND xPidOl3) OR (xPidOl2 AND xPidOl3); // two of three: one write does not start the integral again
xN1 := LibNumL(ADR(tInt));
xN2 := LibNumL(ADR(tInt2));
xN3 := LibNumL(ADR(tInt3));
// the block writes all three alike. When they differ, one was written from outside: the two that agree are right. No limit here: after Man to Auto with a large error the integral is rightly far outside of 0 to 100
IF (xN1 AND xN2) AND_THEN tInt = tInt2 THEN
    ;
ELSIF (xN1 AND xN3) AND_THEN tInt = tInt3 THEN
    ;
ELSIF (xN2 AND xN3) AND_THEN tInt2 = tInt3 THEN
    tInt := tInt2;
ELSIF xN1 AND NOT xN2 AND NOT xN3 THEN // what is no number has no vote: one good copy that is left alone is kept
    ;
ELSIF xN2 AND NOT xN1 AND NOT xN3 THEN
    tInt := tInt2;
ELSIF xN3 AND NOT xN1 AND NOT xN2 THEN
    tInt := tInt3;
ELSE
    tInt := 0.0;
    xWas := FALSE; // no two agree: I is set from the present output, as at a start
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
tParLim := xRepl OR (tTS <> 0.0 AND tTS < 0.001) OR tTS > 1.0 OR fbTs.Slow OR tKp < 0.0 OR tOutLo < 0.0 OR tOutHi > 100.0 OR tPvHi - tPvLo < 0.001 OR tSpLo > tSpHi OR tOutLo > tOutHi OR LibShort(tTi, tCyc) OR LibShort(tTd, tCyc) OR LibShort(tDevDly, tCyc) OR tSpRate < 0.0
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

IF nMode <> nModeOld THEN
    IF nModeOld = 3 THEN
        tOpSp := tSp;
        OpSp := tOpSp;
    END_IF
    nModeOld := nMode;
END_IF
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
IF xBadOld AND NOT xBad THEN // healed: the step of the value is no movement for the derivative
    tXOld := tPvUsed;
END_IF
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
IF NOT xInit THEN
    tRamp := rTgt;
    tXOld := tPvUsed;
    xInit := TRUE;
ELSIF tSpRate > 0.0 THEN
    tRamp := LIMIT(tRamp - rStep, REAL_TO_LREAL(rTgt), tRamp + rStep);
ELSE
    tRamp := rTgt;
END_IF
tSp := LREAL_TO_REAL(tRamp);

tErr := (tPvUsed - tSp) / rSpan * SEL(tDir, -100.0, 100.0);
// what the derivative can be at this gain. Outside of it somebody has written it, or the gain was much larger before
rBig := REAL_TO_LREAL(rKp) * MAX(ABS(tErr), REAL#100.0);
IF ABS(tDer) > 20.0 * rBig THEN
    tDer := 0.0;
END_IF
IF tTd > 0.0 AND NOT xBad THEN
    IF tCyc > 0.0 THEN
        tDer := tDer + (REAL_TO_LREAL(rKp) * tTd * (tPvUsed - tXOld) / rSpan * SEL(tDir, -100.0, 100.0) / tCyc - tDer) * tCyc / (tTd / 10.0 + tCyc);
    END_IF
ELSE
    tDer := 0.0;
END_IF
tXOld := tPvUsed;

// output by priority
Trk := tTrkOn;
tForced := xBad AND nMode >= 2 AND NOT tTrkOn;
xPid := nMode >= 2 AND NOT tTrkOn AND NOT tForced;
IF tTrkOn THEN
    tU := tOut;
    IF xTrkNum THEN
        tU := LIMIT(0.0, tTrkVal, 100.0);
    END_IF
ELSIF tForced THEN
    tU := SEL(BadAct = 1, tOut, LIMIT(0.0, tSafeOut, 100.0));
ELSIF NOT xPid THEN
    IF tOpOut < 0.0 OR tOpOut > 100.0 THEN
        tOpOut := LIMIT(0.0, tOpOut, 100.0);
        OpOut := tOpOut;
    END_IF
    tU := tOpOut;
ELSE
    IF NOT xWas THEN
        tDer := 0.0; // the derivative starts here: a jump of the measurement just before would else go into the integral with the wrong sign and stay there for the time of Ti
        tInt := LIMIT(rOutLo, tOut, rOutHi) - REAL_TO_LREAL(rKp) * tErr; // from inside the limits: else the output waits at the limit until the integral has made up the gap
    ELSIF rTi > 0.0 AND NOT (tOut >= rOutHi - 0.0001 AND tErr > 0.0) AND NOT (tOut <= rOutLo + 0.0001 AND tErr < 0.0) THEN
        tInt := tInt + rKp * tCyc / rTi * tErr;
    END_IF
    tU := LIMIT(rOutLo, REAL_TO_LREAL(rKp) * tErr + tInt + tDer, rOutHi);
END_IF
xPidOld := xPid;
xPidOl2 := xPid;
xPidOl3 := xPid;
AtLim := xPid AND (tU >= rOutHi - 0.0001 OR tU <= rOutLo + 0.0001);
IF LibNumL(ADR(tU)) THEN // the last look before it is the output
    tOut := LREAL_TO_REAL(tU);
END_IF
rLast := tOut;
Out := tOut;
Sp := tSp;
Err := tErr;
PvUsed := tPvUsed;
rXOld := tXOld;
rSimX := tSimX;
rI := tInt;
rI2 := tInt;
rI3 := tInt;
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
