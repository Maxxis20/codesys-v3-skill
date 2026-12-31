// LibMotor 1.0: direct-on-line motor, one direction. Off / Man / Auto from the operator, Local from the field.
// Priority, the first match sets the command: (1) safety interlock, Tripped or Fault: off; (2) Local: local buttons, process
// interlocks and permissives ignored; (3) Man: OpStart / OpStop; (4) Auto: on while AutoCmd; (5) Off.
// The start limit blocks every start and never stops a running motor. NOT a safety function.
// RETAIN: latches, counters, start history, operator mode and parameters come back after a restart of the PLC.
FUNCTION_BLOCK LibMotor
VAR_INPUT
    AutoCmd : BOOL; // the program's run request
    RunFb : BOOL; // running feedback
    OvlOk : BOOL; // overload relay healthy (NC); no healthy default: not wired = fault 4
    LocRem : BOOL := TRUE; // TRUE remote, FALSE local
    LocStart : BOOL; // local start button
    LocStop : BOOL := TRUE; // local stop button, NC: FALSE = pressed
    ResetIn : BOOL; // reset from the field or a program
    SafIlk1 : BOOL := TRUE; // safety interlocks, TRUE = healthy; they latch Tripped
    SafIlk2 : BOOL := TRUE;
    SafIlk3 : BOOL := TRUE;
    SafIlk4 : BOOL := TRUE;
    PrcIlk1 : BOOL := TRUE; // process interlocks, TRUE = healthy; they stop in Man and Auto, no latch
    PrcIlk2 : BOOL := TRUE;
    PrcIlk3 : BOOL := TRUE;
    PrcIlk4 : BOOL := TRUE;
    Perm1 : BOOL := TRUE; // start permissives; they block a start in Man and Auto only
    Perm2 : BOOL := TRUE;
    Perm3 : BOOL := TRUE;
    Perm4 : BOOL := TRUE;
    Sim : BOOL; // the block simulates its own field side
    OpStart : BOOL; // operator pulses, on the rising edge; the block clears them
    OpStop : BOOL;
    OpSvcDone : BOOL; // service done: clears the since-service counters
    OpReset : BOOL;
    OpAck : BOOL;
    TS : REAL; // 0 = the block measures its cycle time; > 0 = seconds since the last call, from the caller
END_VAR
VAR_INPUT RETAIN
    OpMode : INT; // 0 Off, 1 Man, 2 Auto
    FbTime : REAL := 5.0; // s, feedback after a start, and gone after a stop
    FbLoss : REAL := 1.0; // s, feedback lost while running
    MaxStarts : INT := 6; // starts in the window; 0 = no limit, at most 32
    StartWin : REAL := 3600.0; // s
    MaintHrs : REAL := 4000.0; // h
    MaintStarts : DINT := 10000;
END_VAR
VAR_OUTPUT
    Out : BOOL; // contactor
    Running : BOOL; // the feedback
    StartInh : BOOL; // start limit reached
    Mode : INT; // 0 Off, 1 Man, 2 Auto, 3 Local
    RunHrs : REAL; // total run hours, never reset
    RunHrsSvc : REAL; // since service
    MaintDue : BOOL;
    ParLim : BOOL; // a parameter is outside what the block can do and was limited
    Status : WORD; // 0 on, 1 fault or trip, 2 interlocked, 3 Man, 4 Local, 5 Sim, 6 unacknowledged, 7 maintenance, 8 start limit, 10 ParLim
    RunCmd : BOOL; // the run command, also in Sim (Out is held off then)
    StartWait : REAL; // s until a start is allowed again
    IlkAct : BOOL; // an interlock holds the motor off now
    Unack : BOOL;
END_VAR
VAR_OUTPUT RETAIN
    Fault : BOOL; // latched
    FaultCode : INT; // 1 no feedback after a start, 2 feedback after a stop, 3 feedback lost, 4 overload
    Tripped : BOOL; // safety trip, latched
    FirstOut : INT; // 1..4 SafIlk1..4, 5..8 PrcIlk1..4
    Starts : DINT; // total, never reset
    StartsSvc : DINT; // since service
END_VAR
VAR RETAIN
    aAge : ARRAY[1..32] OF LREAL := [32(1.0E9)]; // s since the last starts, the newest first; standstill is not counted
    rSec : LREAL; // run time, s
    rSecSvc : LREAL;
END_VAR
VAR
    fbTs : LibCycle;
    xRepl : BOOL; // a parameter was no number and has been replaced
    fbStart : LibEdge;
    fbStop : LibEdge;
    fbSvc : LibEdge;
    fbRst : LibEdge;
    fbRstIn : LibEdge;
    fbAck : LibEdge;
    fbLoc : LibEdge;
    fbNoOn : LibDelay;
    fbNoOff : LibStand; // these two count the time with the cause: a contact that chatters does not hold them off
    fbLost : LibStand;
    fbCame : LibDelay; // the feedback of this start stands
    fbSim : LibDelay;
    xInit : BOOL;
    xRst : BOOL;
    xSaf : BOOL;
    xPrc : BOOL;
    xPerm : BOOL;
    xFb : BOOL;
    xFbOld : BOOL;
    xCount : BOOL; // a start by command whose feedback has not come yet: only that one is counted. In three copies: two of them are right
    xCoun2 : BOOL;
    xCoun3 : BOOL;
    rGone : LREAL; // s since the command has gone: a contactor that pulls in later than FbTime has started the motor all the same
    xOvl : BOOL;
    xSimFb : BOOL;
    xSimOld : BOOL;
    nModeOld : INT := -1;
    xManRun : BOOL;
    xLocRun : BOOL;
    xWant : BOOL;
    xCmd : BOOL;
    xOutOld : BOOL;
    xSeen : BOOL;
    xStale : BOOL; // the feedback is still that of the run before this start: it may drop once
    xTripNew : BOOL;
    nCode : INT;
    nFo : INT;
    xAlmOld : BOOL;
    xMntOld : BOOL;
END_VAR
VAR RETAIN
    aGood : ARRAY[1..5] OF REAL := [0.0, 5.0, 1.0, 3600.0, 4000.0]; // the last good number of each REAL parameter
END_VAR
VAR_TEMP // copies for one call: every pin that is a number is read once, checked, and only the copy is used. No client reaches them
    tBtn : BOOL;
    tTS : REAL;
    tFbTime : REAL;
    tFbLoss : REAL;
    tStartWin : REAL;
    tMaintHrs : REAL;
    tCyc : LREAL; // seconds of this call
    tLeast : LREAL; // what a time must have, for ParLim only
    tSim : BOOL;
    xInh : BOOL;
    nMode : INT;
    nMax : INT;
    i : INT;
    tAge : LREAL;
    tLast : LREAL; // age of the MaxStarts-th newest start
    tSec : LREAL;
    tSecSvc : LREAL;
    tHrs : REAL;
    tRunFb : BOOL;
    tSafIlk1 : BOOL;
    tSafIlk2 : BOOL;
    tSafIlk3 : BOOL;
    tSafIlk4 : BOOL;
    tPrcIlk1 : BOOL;
    tPrcIlk2 : BOOL;
    tPrcIlk3 : BOOL;
    tPrcIlk4 : BOOL;
    tMaintStarts : DINT;
    tStarts : DINT;
    tStartsSvc : DINT;
    tMaintDue : BOOL;
    tParLim : BOOL;
    tIlkAct : BOOL;
    tUnack : BOOL;
    tFault : BOOL;
    tFaultCode : INT;
    tTripped : BOOL;
    tCount : BOOL;
    tFirstOut : INT;
    tStatus : WORD;
END_VAR
// every pin is read once, here or above its check; the block works on the copies and writes its outputs at the end
tRunFb := RunFb;
tSafIlk1 := SafIlk1;
tSafIlk2 := SafIlk2;
tSafIlk3 := SafIlk3;
tSafIlk4 := SafIlk4;
tPrcIlk1 := PrcIlk1;
tPrcIlk2 := PrcIlk2;
tPrcIlk3 := PrcIlk3;
tPrcIlk4 := PrcIlk4;
tMaintStarts := MaintStarts;
tStarts := Starts;
tStartsSvc := StartsSvc;
tMaintDue := MaintDue;
tParLim := ParLim;
tIlkAct := IlkAct;
tUnack := Unack;
tFault := Fault;
tFaultCode := FaultCode;
tTripped := Tripped;
tFirstOut := FirstOut;
// a parameter that is no number is replaced by its last good one; ParLim shows it until somebody resets or acknowledges
xRepl := NOT LibTake(ADR(TS), ADR(aGood[1]), ADR(tTS), 0.0, FALSE) OR xRepl;
xRepl := NOT LibTake(ADR(FbTime), ADR(aGood[2]), ADR(tFbTime), 5.0, TRUE) OR xRepl;
xRepl := NOT LibTake(ADR(FbLoss), ADR(aGood[3]), ADR(tFbLoss), 1.0, TRUE) OR xRepl;
xRepl := NOT LibTake(ADR(StartWin), ADR(aGood[4]), ADR(tStartWin), 3600.0, TRUE) OR xRepl;
xRepl := NOT LibTake(ADR(MaintHrs), ADR(aGood[5]), ADR(tMaintHrs), 4000.0, TRUE) OR xRepl;
fbTs(OVR := tTS);
tCyc := LibSecs(fbTs.TS);
tLeast := LibSecs(fbTs.Least);
tBtn := OpStart; // cleared only when it was seen: a press that comes just after this look is still there in the next call
IF tBtn THEN
    OpStart := FALSE;
END_IF
fbStart(X := tBtn);
tBtn := OpStop;
IF tBtn THEN
    OpStop := FALSE;
END_IF
fbStop(X := tBtn);
tBtn := OpSvcDone;
IF tBtn THEN
    OpSvcDone := FALSE;
END_IF
fbSvc(X := tBtn);
tBtn := OpReset;
IF tBtn THEN
    OpReset := FALSE;
END_IF
fbRst(X := tBtn);
fbRstIn(X := ResetIn);
tBtn := OpAck;
IF tBtn THEN
    OpAck := FALSE;
END_IF
fbAck(X := tBtn);
fbLoc(X := LocStart);
xRst := fbRst.Q OR fbRstIn.Q;
IF xRst OR fbAck.Q THEN
    tUnack := FALSE;
    xRepl := FALSE;
END_IF

// parameters: limited and shown
nMode := MaxStarts;
nMax := LIMIT(0, nMode, 32);
tParLim := xRepl OR (tTS <> 0.0 AND tTS < 0.001) OR tTS > 1.0 OR fbTs.Slow OR nMax <> nMode OR tFbTime < tLeast OR tFbLoss < tLeast OR (nMax > 0 AND tStartWin < tLeast) OR tStartWin < 0.0 OR tMaintHrs < 0.0 OR tMaintStarts < 0; // too short a time acts as one cycle
tSim := Sim;
nMode := OpMode;
IF nMode < 0 OR nMode > 2 THEN
    nMode := 0;
    OpMode := 0;
END_IF

xSaf := tSafIlk1 AND tSafIlk2 AND tSafIlk3 AND tSafIlk4;
xPrc := tPrcIlk1 AND tPrcIlk2 AND tPrcIlk3 AND tPrcIlk4;
xPerm := Perm1 AND Perm2 AND Perm3 AND Perm4;

// the field side, or its simulation: the feedback follows the command after 1 s
fbSim(X := tSim AND xCmd <> xSimFb, DLY := 1.0, TS := tCyc);
IF fbSim.Q THEN
    xSimFb := xCmd;
END_IF
IF tSim THEN
    xFb := xSimFb;
    xOvl := TRUE;
ELSE
    xSimFb := tRunFb;
    xFb := tRunFb;
    xOvl := OvlOk;
END_IF
IF tSim <> xSimOld THEN // the other field side: supervise as after a start
    xSeen := FALSE;
    xStale := FALSE;
    xSimOld := tSim;
END_IF
IF NOT xInit THEN // a feedback already there in the first cycle is not a start
    xFbOld := xFb;
    xInit := TRUE;
END_IF

// mode; to Man or Local the run state is kept
nMode := SEL(LocRem, 3, nMode);
Mode := nMode;
IF nMode <> nModeOld THEN
    IF nMode = 1 THEN
        xManRun := xCmd;
    ELSIF nMode = 3 THEN
        xLocRun := xCmd;
    END_IF
    nModeOld := nMode;
END_IF

// trips and faults; the feedback is judged against the command of the last cycle
xTripNew := NOT xSaf AND NOT tTripped;
tTripped := tTripped OR NOT xSaf;
xStale := xStale AND xFb AND xCmd;
fbCame(X := xCmd AND xFb AND NOT xStale, DLY := 0.3, TS := tCyc); // one call of feedback does not end the supervision of the start: it must stand for 0.3 s
xSeen := xCmd AND (xSeen OR fbCame.Q);
fbNoOn(X := xCmd AND NOT xSeen, DLY := MAX(tFbTime, tCyc), TS := tCyc); // from the start on, whatever an old feedback does
xSeen := xSeen OR (fbNoOn.Q AND xFb);
fbLost(X := xCmd AND NOT xFb AND xSeen, Rst := NOT xSeen, DLY := MAX(tFbLoss, tCyc), TS := tCyc);
fbNoOff(X := xFb AND NOT xCmd, Rst := xCmd, DLY := MAX(tFbTime, tCyc), TS := tCyc); // every command forgets it: motors that coast are started again and again
nCode := 0;
IF NOT xOvl THEN
    nCode := 4;
ELSIF fbNoOn.Q AND NOT xFb THEN
    nCode := 1;
ELSIF fbNoOff.Q THEN
    nCode := 2;
ELSIF fbLost.Q THEN
    nCode := 3;
END_IF
IF nCode > 0 AND NOT tFault THEN
    tFault := TRUE;
    tFaultCode := nCode;
END_IF

// a reset clears only what has no cause left
IF xRst THEN
    IF xSaf THEN
        tTripped := FALSE;
    END_IF
    IF nCode = 4 OR nCode = 2 THEN
        tFaultCode := nCode; // what keeps the fault now
    ELSIF NOT (tFaultCode = 2 AND xFb) THEN
        IF tFault THEN // the supervision starts again
            fbNoOff(X := FALSE, Rst := TRUE, DLY := MAX(tFbTime, tCyc), TS := tCyc);
        END_IF
        tFault := FALSE;
        tFaultCode := 0;
    END_IF
    IF xSaf AND xPrc THEN
        tFirstOut := 0;
    END_IF
END_IF

// start limit: refused while the MaxStarts-th newest start is inside the window. An age of 1E9 s is no start at all, however long the window is
tLast := 1.0E9;
FOR i := 1 TO 32 DO
    tAge := aAge[i];
    IF NOT LibNumL(ADR(tAge)) OR_ELSE tAge < 0.0 THEN // spoiled from outside: counts as a start just now, rather too few starts than too many
        tAge := 0.0;
    END_IF
    IF tAge < 1.0E9 THEN
        tAge := tAge + tCyc;
    END_IF
    aAge[i] := tAge;
    IF i = nMax THEN
        tLast := tAge;
    END_IF
END_FOR
xInh := nMax > 0 AND tLast < 1.0E9 AND tLast < tStartWin;
StartWait := 0.0;
StartInh := xInh;
IF xInh THEN
    StartWait := LREAL_TO_REAL(tStartWin - tLast);
END_IF

// run requests of Local and Man; a stop wins over a start
IF nMode = 3 THEN
    xLocRun := (xLocRun OR fbLoc.Q) AND LocStop;
END_IF
IF nMode = 1 THEN
    xManRun := (xManRun OR fbStart.Q) AND NOT fbStop.Q AND xPrc;
END_IF
IF tTripped OR tFault THEN
    xManRun := FALSE;
    xLocRun := FALSE;
END_IF
CASE nMode OF
    1: xWant := xManRun;
    2: xWant := AutoCmd AND xPrc;
    3: xWant := xLocRun;
ELSE
    xWant := FALSE;
END_CASE
xWant := xWant AND NOT tTripped AND NOT tFault;
IF xWant AND (NOT xCmd OR (NOT tSim AND NOT xOutOld)) AND (xInh OR (nMode <> 3 AND NOT xPerm)) THEN // a start is refused; Sim off while running is one as well, for the contactor pulls in then
    xWant := FALSE;
    xManRun := FALSE;
    xLocRun := FALSE;
END_IF

// first-out: what stopped the motor, or a safety trip while it stood; the lowest number of one cycle
nFo := 0;
IF NOT tSafIlk1 THEN
    nFo := 1;
ELSIF NOT tSafIlk2 THEN
    nFo := 2;
ELSIF NOT tSafIlk3 THEN
    nFo := 3;
ELSIF NOT tSafIlk4 THEN
    nFo := 4;
ELSIF nMode <> 3 THEN
    IF NOT tPrcIlk1 THEN
        nFo := 5;
    ELSIF NOT tPrcIlk2 THEN
        nFo := 6;
    ELSIF NOT tPrcIlk3 THEN
        nFo := 7;
    ELSIF NOT tPrcIlk4 THEN
        nFo := 8;
    END_IF
END_IF
IF tFirstOut = 0 AND ((xCmd AND NOT xWant) OR xTripNew) THEN
    tFirstOut := nFo;
END_IF

IF xWant AND NOT xCmd THEN // a start
    tFirstOut := 0;
    xStale := xFb;
END_IF
xCmd := xWant;
RunCmd := xCmd;
IF xCmd AND NOT tSim AND NOT xOutOld THEN // the contactor pulls in: a start for the history. One in Sim is none, but Sim off while running is one
    FOR i := 32 TO 2 BY -1 DO
        aAge[i] := aAge[i - 1];
    END_FOR
    aAge[1] := 0.0;
    xCount := TRUE;
    xCoun2 := TRUE;
    xCoun3 := TRUE;
END_IF
tCount := (xCount AND xCoun2) OR (xCount AND xCoun3) OR (xCoun2 AND xCoun3);
IF xCmd OR NOT LibNumL(ADR(rGone)) THEN
    rGone := 0.0;
ELSE
    rGone := MIN(rGone + tCyc, 1000.0);
    IF rGone > 10.0 THEN
        tCount := FALSE;
    END_IF
END_IF
xOutOld := xCmd AND NOT tSim;
Out := xOutOld;
Running := xFb;
tIlkAct := tTripped OR NOT xSaf OR ((nMode = 1 OR nMode = 2) AND NOT xPrc);

// counters, frozen in Sim. Spoiled from outside: go on from the hours last shown
tSec := rSec;
IF NOT LibNumL(ADR(tSec)) THEN
    tSec := 0.0;
    tHrs := RunHrs;
    IF LibNum(ADR(tHrs)) THEN
        tSec := tHrs * 3600.0;
    END_IF
END_IF
tSecSvc := rSecSvc;
IF NOT LibNumL(ADR(tSecSvc)) THEN
    tSecSvc := 0.0;
    tHrs := RunHrsSvc;
    IF LibNum(ADR(tHrs)) THEN
        tSecSvc := tHrs * 3600.0;
    END_IF
END_IF
IF NOT tSim THEN
    IF xFb AND NOT xFbOld AND tCount THEN // a feedback that was missing for a moment is no start
        tCount := FALSE;
        tStarts := tStarts + 1;
        tStartsSvc := tStartsSvc + 1;
    END_IF
    IF xFb THEN
        tSec := tSec + tCyc;
        tSecSvc := tSecSvc + tCyc;
    END_IF
END_IF
xFbOld := xFb;
xCount := tCount;
xCoun2 := tCount;
xCoun3 := tCount;
IF fbSvc.Q THEN
    tSecSvc := 0.0;
    tStartsSvc := 0;
END_IF
rSec := tSec;
rSecSvc := tSecSvc;
RunHrs := LREAL_TO_REAL(tSec / 3600.0);
RunHrsSvc := LREAL_TO_REAL(tSecSvc / 3600.0);
tMaintDue := tSecSvc >= REAL_TO_LREAL(tMaintHrs) * 3600.0 OR tStartsSvc >= tMaintStarts;
Starts := tStarts;
StartsSvc := tStartsSvc;

IF ((tTripped OR tFault) AND NOT xAlmOld) OR (tMaintDue AND NOT xMntOld) THEN
    tUnack := TRUE;
END_IF
xAlmOld := tTripped OR tFault;
xMntOld := tMaintDue;

tStatus := 0;
tStatus.0 := xFb;
tStatus.1 := tFault OR tTripped;
tStatus.2 := tIlkAct;
tStatus.3 := nMode = 1;
tStatus.4 := nMode = 3;
tStatus.5 := tSim;
tStatus.6 := tUnack;
tStatus.7 := tMaintDue;
tStatus.8 := xInh;
tStatus.10 := tParLim;
MaintDue := tMaintDue;
ParLim := tParLim;
IlkAct := tIlkAct;
Unack := tUnack;
Fault := tFault;
FaultCode := tFaultCode;
Tripped := tTripped;
FirstOut := tFirstOut;
Status := tStatus;
END_FUNCTION_BLOCK
