// LibValve 1.0: on / off valve, single solenoid with spring return, two limit switches, Man / Auto.
// Priority: interlock or Fault -> fail position; Man; Auto. Interlocks do not latch: Auto follows AutoCmd again, Man waits for the
// operator. Faults latch. NOT a safety function. RETAIN: latches, operator mode and parameters.
FUNCTION_BLOCK LibValve
VAR_INPUT
    AutoCmd : BOOL; // the program's open request
    ZSO : BOOL; // open limit switch
    ZSC : BOOL; // closed limit switch
    Ilk1 : BOOL := TRUE; // interlocks to the fail position, TRUE = healthy
    Ilk2 : BOOL := TRUE;
    Ilk3 : BOOL := TRUE;
    Ilk4 : BOOL := TRUE;
    ResetIn : BOOL;
    Sim : BOOL; // the limit switches follow the command after 5 s
    OpOpen : BOOL; // operator pulses, on the rising edge; the block clears them
    OpClose : BOOL;
    OpReset : BOOL;
    OpAck : BOOL;
    TS : REAL; // 0 = measured; > 0 = seconds since the last call
END_VAR
VAR_INPUT RETAIN
    OpMode : INT := 2; // 1 Man, 2 Auto
    FailPos : BOOL; // FALSE fail closed, TRUE fail open
    TravTime : REAL := 15.0; // s, travel supervision, about twice the stroke
END_VAR
VAR_OUTPUT
    Out : BOOL; // solenoid, energised = away from FailPos
    Opened : BOOL;
    Closed : BOOL;
    Mode : INT; // 1 Man, 2 Auto
    ParLim : BOOL;
    Status : WORD; // 0 open, 1 fault, 2 interlocked, 3 Man, 5 Sim, 6 unacknowledged, 8 travelling, 10 ParLim
    OpenCmd : BOOL; // commanded position, TRUE = open, also in Sim
    Travel : BOOL; // neither limit made
    IlkAct : BOOL;
    Unack : BOOL;
END_VAR
VAR_OUTPUT RETAIN
    Fault : BOOL;
    FaultCode : INT; // 1 not opened, 2 not closed, 3 both limits, 4 left its end position
    FirstOut : INT; // 1..4
END_VAR
VAR
    fbTs : LibCycle;
    xRepl : BOOL; // a parameter was no number and has been replaced
    fbOpen : LibEdge;
    fbClose : LibEdge;
    fbRst : LibEdge;
    fbRstIn : LibEdge;
    fbAck : LibEdge;
    fbSim : LibDelay;
    fbTrav : LibDelay;
    fbLeft : LibStand; // these two count the time with the cause: a switch that chatters does not hold them off
    fbBoth : LibStand;
    fbCame : LibDelay; // the end position stands
    xInit : BOOL;
    xRst : BOOL;
    xIlk : BOOL;
    xO : BOOL;
    xC : BOOL;
    xAt : BOOL;
    xReached : BOOL;
    xCmdOld : BOOL;
    xSimOld : BOOL;
    xManOpen : BOOL;
    xReq : BOOL;
    nModeOld : INT := -1;
    nCode : INT;
    nFo : INT;
    xFltOld : BOOL;
END_VAR
VAR RETAIN
    aGood : ARRAY[1..2] OF REAL := [0.0, 15.0]; // the last good number of each REAL parameter
END_VAR
VAR_TEMP // copies for one call: every pin that is a number is read once, checked, and only the copy is used. No client reaches them
    tBtn : BOOL;
    tTS : REAL;
    tTravTime : REAL;
    tCyc : LREAL; // seconds of this call
    tLeast : LREAL; // what a time must have, for ParLim only
    tIlk1 : BOOL;
    tIlk2 : BOOL;
    tIlk3 : BOOL;
    tIlk4 : BOOL;
    tSim : BOOL;
    tOpMode : INT;
    tFailPos : BOOL;
    tOpened : BOOL;
    tMode : INT;
    tParLim : BOOL;
    tOpenCmd : BOOL;
    tTravel : BOOL;
    tIlkAct : BOOL;
    tUnack : BOOL;
    tFault : BOOL;
    tFaultCode : INT;
    tFirstOut : INT;
    tStatus : WORD;
END_VAR
// every pin is read once, here or above its check; the block works on the copies and writes its outputs at the end
tIlk1 := Ilk1;
tIlk2 := Ilk2;
tIlk3 := Ilk3;
tIlk4 := Ilk4;
tSim := Sim;
tOpMode := OpMode;
tFailPos := FailPos;
tOpened := Opened;
tMode := Mode;
tParLim := ParLim;
tOpenCmd := OpenCmd;
tTravel := Travel;
tIlkAct := IlkAct;
tUnack := Unack;
tFault := Fault;
tFaultCode := FaultCode;
tFirstOut := FirstOut;
// a parameter that is no number is replaced by its last good one; ParLim shows it until somebody resets or acknowledges
xRepl := NOT LibTake(ADR(TS), ADR(aGood[1]), ADR(tTS), 0.0, FALSE) OR xRepl;
xRepl := NOT LibTake(ADR(TravTime), ADR(aGood[2]), ADR(tTravTime), 15.0, TRUE) OR xRepl;
fbTs(OVR := tTS);
tCyc := LibSecs(fbTs.TS);
tLeast := LibSecs(fbTs.Least);
tBtn := OpOpen; // cleared only when it was seen: a press that comes just after this look is still there in the next call
IF tBtn THEN
    OpOpen := FALSE;
END_IF
fbOpen(X := tBtn);
tBtn := OpClose;
IF tBtn THEN
    OpClose := FALSE;
END_IF
fbClose(X := tBtn);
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
xRst := fbRst.Q OR fbRstIn.Q;
IF xRst OR fbAck.Q THEN
    tUnack := FALSE;
    xRepl := FALSE;
END_IF
tParLim := xRepl OR (tTS <> 0.0 AND tTS < 0.001) OR tTS > 1.0 OR fbTs.Slow OR tTravTime < tLeast;
IF tOpMode < 1 OR tOpMode > 2 THEN
    tOpMode := 2;
    OpMode := 2;
END_IF
IF NOT xInit THEN // it starts at the fail position
    tOpenCmd := tFailPos;
    xCmdOld := tFailPos;
    xManOpen := tFailPos;
    xInit := TRUE;
END_IF
xIlk := tIlk1 AND tIlk2 AND tIlk3 AND tIlk4;

// a new command, or Sim on or off, starts the travel again: both timers see one cycle without their condition
IF tOpenCmd <> xCmdOld OR tSim <> xSimOld THEN
    xReached := FALSE;
    fbCame(X := FALSE, DLY := 0.3, TS := tCyc);
    fbTrav(X := FALSE, DLY := MAX(tTravTime, tCyc), TS := tCyc);
    fbSim(X := FALSE, DLY := 5.0, TS := tCyc);
    xCmdOld := tOpenCmd;
    xSimOld := tSim;
END_IF
fbSim(X := tSim, DLY := 5.0, TS := tCyc);
xO := SEL(tSim, ZSO, tOpenCmd AND fbSim.Q);
xC := SEL(tSim, ZSC, NOT tOpenCmd AND fbSim.Q);

IF tOpMode <> nModeOld THEN // Auto -> Man keeps the position
    IF tOpMode = 1 THEN
        xManOpen := tOpenCmd;
    END_IF
    nModeOld := tOpMode;
END_IF
tMode := tOpMode;

// supervision of the command of the last cycle
xAt := SEL(tOpenCmd, xC, xO);
fbCame(X := xAt, DLY := 0.3, TS := tCyc); // one call of the limit switch does not end the supervision of the travel: it must stand for 0.3 s
xReached := xReached OR fbCame.Q;
fbTrav(X := NOT xReached, DLY := MAX(tTravTime, tCyc), TS := tCyc);
xReached := xReached OR (fbTrav.Q AND xAt); // there when the time ends: in time
fbLeft(X := xReached AND NOT xAt, Rst := NOT xReached, DLY := 2.0, TS := tCyc);
fbBoth(X := xO AND xC, Rst := FALSE, DLY := 1.0, TS := tCyc);
nCode := 0;
IF fbBoth.Q THEN
    nCode := 3;
ELSIF fbTrav.Q AND NOT xAt THEN
    nCode := SEL(tOpenCmd, 2, 1);
ELSIF fbLeft.Q THEN
    nCode := 4;
END_IF
IF nCode > 0 AND NOT tFault THEN
    tFault := TRUE;
    tFaultCode := nCode;
END_IF
IF xRst THEN
    IF NOT (tFaultCode = 3 AND xO AND xC) THEN
        IF tFault THEN // the supervision starts again
            fbTrav(X := FALSE, DLY := MAX(tTravTime, tCyc), TS := tCyc);
            fbLeft(X := FALSE, Rst := TRUE, DLY := 2.0, TS := tCyc);
            fbBoth(X := FALSE, Rst := TRUE, DLY := 1.0, TS := tCyc);
        END_IF
        tFault := FALSE;
        tFaultCode := 0;
    END_IF
    IF xIlk THEN
        tFirstOut := 0;
    END_IF
END_IF

IF tOpMode = 1 THEN
    xManOpen := (xManOpen OR fbOpen.Q) AND NOT fbClose.Q;
    xReq := xManOpen;
ELSE
    xReq := AutoCmd;
END_IF
nFo := 0;
IF NOT tIlk1 THEN
    nFo := 1;
ELSIF NOT tIlk2 THEN
    nFo := 2;
ELSIF NOT tIlk3 THEN
    nFo := 3;
ELSIF NOT tIlk4 THEN
    nFo := 4;
END_IF
IF NOT xIlk OR tFault THEN
    IF tFirstOut = 0 AND (xReq <> tFailPos OR tOpenCmd <> tFailPos) THEN
        tFirstOut := nFo;
    END_IF
    xManOpen := tFailPos;
    tOpenCmd := tFailPos;
ELSE
    IF xReq <> tOpenCmd AND xReq <> tFailPos THEN // the next command away from the fail position
        tFirstOut := 0;
    END_IF
    tOpenCmd := xReq;
END_IF
Out := tOpenCmd <> tFailPos AND NOT tSim;
tOpened := xO AND NOT xC;
Closed := xC AND NOT xO;
tTravel := NOT xO AND NOT xC;
tIlkAct := NOT xIlk;
IF tFault AND NOT xFltOld THEN
    tUnack := TRUE;
END_IF
xFltOld := tFault;

tStatus := 0;
tStatus.0 := tOpened;
tStatus.1 := tFault;
tStatus.2 := tIlkAct;
tStatus.3 := tMode = 1;
tStatus.5 := tSim;
tStatus.6 := tUnack;
tStatus.8 := tTravel;
tStatus.10 := tParLim;
Opened := tOpened;
Mode := tMode;
ParLim := tParLim;
OpenCmd := tOpenCmd;
Travel := tTravel;
IlkAct := tIlkAct;
Unack := tUnack;
Fault := tFault;
FaultCode := tFaultCode;
FirstOut := tFirstOut;
Status := tStatus;
END_FUNCTION_BLOCK
