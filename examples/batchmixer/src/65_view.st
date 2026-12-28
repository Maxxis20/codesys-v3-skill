// What the pages show: words for numbers, the lines of recipe, sequence, report and log, the curves of the trend, the report file.
// Only for the unit on the pages (G.U); nothing here acts on a phase but the buttons that hand a command on.

// A number as text with nDec (0 to 3) places
FUNCTION F_R : STRING(20)
VAR_INPUT
    X : REAL;
    nDec : INT;
END_VAR
VAR
    n : DINT;
    f : DINT := 1;
    i : INT;
    sBuf : STRING(20);
END_VAR
IF NOT F_IsNum(ADR(X)) OR_ELSE ABS(X) > 1.0E6 THEN
    F_R := '--';
    RETURN;
END_IF
FOR i := 1 TO nDec DO
    f := f * 10;
END_FOR
n := REAL_TO_DINT(ABS(X) * DINT_TO_REAL(f));
sBuf := DINT_TO_STRING(n / f);
IF nDec > 0 THEN
    sBuf := CONCAT(CONCAT(sBuf, '.'), RIGHT(CONCAT('000', DINT_TO_STRING(n MOD f)), nDec));
END_IF
F_R := SEL(X < 0.0 AND n > 0, sBuf, CONCAT('-', sBuf));
END_FUNCTION

// s as h:mm:ss, or m:ss below an hour
FUNCTION F_Dur : STRING(12)
VAR_INPUT
    Secs : REAL;
END_VAR
VAR
    n : DINT;
    sBuf : STRING(12);
END_VAR
n := REAL_TO_DINT(LIMIT(0.0, F_Num(Secs, 0.0), 1.0E6));
sBuf := CONCAT(':', RIGHT(CONCAT('0', DINT_TO_STRING(n MOD 60)), 2));
IF n < 3600 THEN
    F_Dur := CONCAT(DINT_TO_STRING(n / 60), sBuf);
ELSE
    F_Dur := CONCAT(CONCAT(DINT_TO_STRING(n / 3600), ':'), CONCAT(RIGHT(CONCAT('0', DINT_TO_STRING(n / 60 MOD 60)), 2), sBuf));
END_IF
END_FUNCTION

FUNCTION F_PhText : STRING(30)
VAR_INPUT
    Phase : INT;
END_VAR
IF Phase >= 1 AND Phase <= CFG.nMat THEN
    F_PhText := CONCAT('Dose ', CFG.aMat[Phase].Name);
ELSIF Phase = CFG.phAgitate THEN
    F_PhText := 'Agitate';
ELSIF Phase = CFG.phTemp THEN
    F_PhText := 'Temperature';
ELSIF Phase = CFG.phTransfer THEN
    F_PhText := 'Transfer';
ELSIF Phase = CFG.phCip THEN
    F_PhText := 'Cleaning';
ELSIF Phase = CFG.phProcedure THEN
    F_PhText := 'Batch';
ELSE
    F_PhText := '';
END_IF
END_FUNCTION

FUNCTION F_StateText : STRING(12)
VAR_INPUT
    State : INT;
END_VAR
CASE State OF
    0: F_StateText := 'IDLE';
    1: F_StateText := 'RUNNING';
    2: F_StateText := 'HOLDING';
    3: F_StateText := 'HELD';
    4: F_StateText := 'RESTARTING';
    5: F_StateText := 'COMPLETE';
    6: F_StateText := 'STOPPING';
    7: F_StateText := 'STOPPED';
    8: F_StateText := 'ABORTING';
ELSE
    F_StateText := 'ABORTED';
END_CASE
END_FUNCTION

// colour number (themes.json) of a state
FUNCTION F_StateCol : INT
VAR_INPUT
    State : INT;
END_VAR
CASE State OF
    1, 4: F_StateCol := COL.run;
    2, 3: F_StateCol := COL.warn;
    5: F_StateCol := COL.clean;
    6, 7: F_StateCol := COL.wait_;
    8, 9: F_StateCol := COL.fault;
ELSE
    F_StateCol := COL.off;
END_CASE
END_FUNCTION

FUNCTION F_CauseText : STRING(50)
VAR_INPUT
    Cause : INT;
END_VAR
CASE Cause OF
    1: F_CauseText := 'it takes too long';
    2: F_CauseText := 'no flow';
    3: F_CauseText := 'weighing fault: jump or bad signal';
    4: F_CauseText := 'device fault';
    5: F_CauseText := 'held by the operator';
    6: F_CauseText := 'held by the batch';
    7: F_CauseText := 'power was off';
    8: F_CauseText := 'interlock or condition lost';
    9: F_CauseText := 'pump runs dry';
    10: F_CauseText := 'over-temperature trip';
    11: F_CauseText := 'return blocked';
    12: F_CauseText := 'another phase of the batch is held';
    13: F_CauseText := 'other recipes were loaded';
    14: F_CauseText := 'the weight changed';
    15: F_CauseText := 'a step was changed from outside';
    16: F_CauseText := 'the measured value does not come to rest';
    17: F_CauseText := 'the product tank is full';
ELSE
    F_CauseText := '';
END_CASE
END_FUNCTION

FUNCTION F_CmdText : STRING(12)
VAR_INPUT
    Cmd : INT;
END_VAR
CASE Cmd OF
    1: F_CmdText := 'START';
    2: F_CmdText := 'HOLD';
    3: F_CmdText := 'RESTART';
    4: F_CmdText := 'STOP';
    5: F_CmdText := 'ABORT';
    6: F_CmdText := 'RESET';
    7: F_CmdText := 'ACK';
    8: F_CmdText := 'ACCEPT';
    9: F_CmdText := 'SET VALUES';
ELSE
    F_CmdText := 'ANSWER';
END_CASE
END_FUNCTION

FUNCTION F_WhyText : STRING(60)
VAR_INPUT
    Why : INT;
END_VAR
CASE Why OF
    1: F_WhyText := 'not in this state';
    2: F_WhyText := 'stock too low';
    3: F_WhyText := 'outlet not closed';
    4: F_WhyText := 'another dose is at work';
    5: F_WhyText := 'weight below 150 kg';
    6: F_WhyText := 'route busy, or no room';
    7: F_WhyText := 'vessel not empty';
    8: F_WhyText := 'cleaning, or its liquid is in the vessel';
    9: F_WhyText := 'not clean';
    10: F_WhyText := 'the batch commands this phase';
    11: F_WhyText := 'acknowledge the cause first';
    12: F_WhyText := 'device fault, or not in auto';
    13: F_WhyText := 'value out of range';
    14: F_WhyText := 'start checks not met';
    15: F_WhyText := 'vessel too full';
    16: F_WhyText := 'agitator below 20 %';
    17: F_WhyText := 'the weight changed during the hold';
    18: F_WhyText := 'weight not settled, or a valve is open';
    19: F_WhyText := 'the scale is bad';
    20: F_WhyText := 'product of an aborted batch: release it';
    21: F_WhyText := 'the first 16 s after a start: wait';
ELSE
    F_WhyText := '';
END_CASE
END_FUNCTION

// the last refused command of a phase
FUNCTION F_RefText : STRING(90)
VAR_INPUT
    Refused : INT;
END_VAR
F_RefText := '';
IF Refused > 0 THEN
    F_RefText := CONCAT(CONCAT(F_CmdText(Refused / 100), ' refused: '), F_WhyText(Refused MOD 100));
END_IF
END_FUNCTION

FUNCTION F_StepText : STRING(40) // step inside a phase, by the numbers of its chart
VAR_INPUT
    Phase : INT;
    Step : INT;
END_VAR
F_StepText := '';
IF Phase >= 1 AND Phase <= CFG.nMat THEN
    CASE Step OF
        1: F_StepText := 'tare';
        2: F_StepText := 'coarse feed';
        3: F_StepText := 'fine feed';
        4: F_StepText := 'settle';
        5: F_StepText := 'check the weight';
        6: F_StepText := 'fine pulse';
        7: F_StepText := 'waits for a decision';
        8: F_StepText := 'held, valves shut';
        9: F_StepText := 'settle again';
        10: F_StepText := 'done';
    END_CASE
ELSIF Phase = CFG.phTemp THEN
    CASE Step OF
        1: F_StepText := 'ramp';
        2: F_StepText := 'soak';
        3: F_StepText := 'held';
        4: F_StepText := 'done';
    END_CASE
ELSIF Phase = CFG.phTransfer THEN
    CASE Step OF
        1: F_StepText := 'waits for the route';
        2: F_StepText := 'open the route';
        3, 4: F_StepText := 'pump out';
        5, 6, 7: F_StepText := 'run on and shut';
        8: F_StepText := 'held';
        9: F_StepText := 'done';
    END_CASE
ELSIF Phase = CFG.phCip THEN
    CASE Step OF
        1: F_StepText := 'waits for the route';
        2: F_StepText := 'pre-rinse';
        3: F_StepText := 'caustic';
        4: F_StepText := 'rinse';
        5: F_StepText := 'acid';
        6: F_StepText := 'final rinse';
        7: F_StepText := 'drain';
        8: F_StepText := 'done';
        9: F_StepText := 'held';
    END_CASE
END_IF
END_FUNCTION

// Where the number of the used raw material comes from
FUNCTION F_ByText : STRING(50)
VAR_INPUT
    Origin : INT;
END_VAR
CASE Origin OF
    1: F_ByText := 'estimated from the tank level';
    2: F_ByText := 'estimated from the valve time';
    3: F_ByText := 'at least, a valve did not shut';
ELSE
    F_ByText := 'by the scale';
END_CASE
END_FUNCTION

// One line of the log in words
FUNCTION F_EvText : STRING(120)
VAR_INPUT
    Src : INT;
    Code : INT;
    Val : REAL;
    Val2 : REAL;
END_VAR
VAR
    n : INT;
    sBuf : STRING(120);
    sTwo : STRING(60);
END_VAR
n := REAL_TO_INT(LIMIT(-30000.0, F_Num(Val, 0.0), 30000.0));
sTwo := CONCAT(CONCAT(F_R(Val, 1), ' kg at the hold, scale '), CONCAT(F_R(Val2, 1), ' kg'));
CASE Code OF
    1: sBuf := F_StateText(n);
    2: sBuf := F_RefText(n);
    3: sBuf := CONCAT('hold: ', F_CauseText(n));
    4: sBuf := 'a change of state took longer than 10 s';
    5: sBuf := 'device taken to manual in a hold';
    6: sBuf := 'manual refused: the device belongs to a running phase';
    7: sBuf := 'open or start by hand refused: interlock';
    8: sBuf := SEL(n / 10 = 1, 'decision of the operator', CONCAT('accepted as it is, reason ', INT_TO_STRING(n MOD 10)));
    9: sBuf := CONCAT('alarm: ', F_CauseText(n));
    10:
        IF n = 0 THEN
            sBuf := 'recipes as delivered: the program has other recipes';
        ELSIF n >= 100 THEN
            sBuf := CONCAT(CONCAT('recipe ', INT_TO_STRING(n / 100)), CONCAT(CONCAT(', step ', INT_TO_STRING(n MOD 100)), ': spoiled value, back to the delivered one'));
        ELSE
            sBuf := CONCAT('recipe: ', F_MsgText(n));
        END_IF
    11: sBuf := 'recipe: taken';
    12: sBuf := 'batch started';
    13: sBuf := CONCAT('batch ended: ', F_StateText(n));
    14: sBuf := 'vessel is clean';
    15: sBuf := 'clean is used up or expired';
    16: sBuf := 'power is back: held';
    17: sBuf := CONCAT(F_R(Val, 2), ' kg by hand, booked');
    18: sBuf := CONCAT(CONCAT(F_R(Val, 1), ' kg by hand not booked, the valve says '), CONCAT(F_R(Val2, 1), ' kg'));
    19: sBuf := CONCAT('weight question: ', sTwo);
    20: sBuf := CONCAT('answer: material is in the vessel. ', sTwo);
    21: sBuf := CONCAT('answer: the scale is wrong. ', sTwo);
    22: sBuf := CONCAT('broken off, the weight is not verified. ', sTwo);
    23: sBuf := CONCAT(CONCAT('product of an aborted batch released for a product tank, ', F_R(Val, 0)), ' kg');
    24: sBuf := 'a dosing valve does not shut';
    25: sBuf := CONCAT(CONCAT(F_R(Val, 1), ' kg used, '), F_ByText(REAL_TO_INT(LIMIT(0.0, F_Num(Val2, 0.0), 3.0))));
    26: sBuf := CONCAT(CONCAT('alarm: material comes that nobody has ordered, ', F_R(Val, 1)), SEL(Val2 > 0.0, ' kg by the scale', ' kg by the level of its tank'));
    27: sBuf := CONCAT(F_R(Val, 1), ' kg came through a valve that shut late: not booked as added');
    28: sBuf := CONCAT(CONCAT('alarm: the vessel is too full, ', F_R(Val, 0)), SEL(Val2 >= 2.0, ' kg, limit 950', ' kg, limit 1000'));
    29: sBuf := 'alarm: valve or pump NOT shut, liquid may be flowing: shut the supply by hand';
    30: sBuf := 'the operator has seen that the valve or pump is not shut';
ELSE
    sBuf := '';
END_CASE
F_EvText := sBuf;
END_FUNCTION

FUNCTION F_Unit : STRING(6)
VAR_INPUT
    Phase : INT;
END_VAR
IF Phase = CFG.phAgitate THEN
    F_Unit := ' %';
ELSIF Phase = CFG.phTemp THEN
    F_Unit := ' degC';
ELSIF Phase = CFG.phCip THEN
    F_Unit := ' s';
ELSE
    F_Unit := ' kg';
END_IF
END_FUNCTION

FUNCTION F_ParText : STRING(40) // name of parameter n of a phase; empty = it has none
VAR_INPUT
    Phase : INT;
    n : INT;
END_VAR
F_ParText := '';
IF Phase >= 1 AND Phase <= CFG.nMat THEN
    CASE n OF
        1: F_ParText := 'Target, kg';
        2: F_ParText := 'Tolerance, kg (0 = by rule)';
    END_CASE
ELSIF Phase = CFG.phAgitate THEN
    CASE n OF
        1: F_ParText := 'Speed, %';
        2: F_ParText := 'Time, min (0 = goes on)';
    END_CASE
ELSIF Phase = CFG.phTemp THEN
    CASE n OF
        1: F_ParText := 'Set value, degC';
        2: F_ParText := 'Ramp, K/min';
        3: F_ParText := 'Soak, min';
    END_CASE
ELSIF Phase = CFG.phTransfer AND n = 1 THEN
    F_ParText := 'Product tank, 1 or 2';
ELSIF Phase = CFG.phCip AND n = 1 THEN
    F_ParText := 'With acid: 1, without: 0';
END_IF
END_FUNCTION

// colour number of a device: Status of the library blocks, bit 0 on, 1 fault, 2 interlocked, 8 travelling (valves)
FUNCTION F_DevCol : INT
VAR_INPUT
    Status : WORD;
    Valve : BOOL;
END_VAR
IF Status.1 THEN
    F_DevCol := COL.fault;
ELSIF Valve AND Status.8 THEN
    F_DevCol := COL.low;
ELSIF Status.0 THEN
    F_DevCol := COL.run;
ELSE
    F_DevCol := COL.off;
END_IF
END_FUNCTION

FUNCTION F_StepInk : DWORD // letters of a line of the sequence: on the card, on the active or the held step
VAR_INPUT
    Stat : INT;
    nTheme : INT;
END_VAR
F_StepInk := F_Ink(SEL(Stat = 1, SEL(Stat = 3, COL.card, COL.warn), COL.accent), nTheme);
END_FUNCTION

FUNCTION F_MsgText : STRING(60) // answer of the recipe block
VAR_INPUT
    Msg : INT;
END_VAR
CASE Msg OF
    1: F_MsgText := 'Done.';
    2: F_MsgText := 'Refused: a value is out of range.';
    3: F_MsgText := 'Refused: size out of range.';
    4: F_MsgText := 'Refused: a batch is active.';
    5: F_MsgText := 'Refused: needs the recipe manager.';
    6: F_MsgText := 'Refused: no such recipe or step.';
ELSE
    F_MsgText := '';
END_CASE
END_FUNCTION

TYPE ST_Row :
STRUCT
    Phase : INT; // 0 = empty line
    Stat : INT; // 0 waits, 1 active, 2 done, 3 held, 4 broken off
    sName : STRING(30);
    sPar : STRING(60); // parameters in words
    sTgt : STRING(20);
    sAct : STRING(20);
    sDev : STRING(24);
    sDur : STRING(12);
    sHold : STRING(20);
    sCnt : STRING(12); // alarms / operator actions
    sNote : STRING(80);
END_STRUCT
END_TYPE

TYPE ST_LogLine :
STRUCT
    sTime : STRING(12);
    sSrc : STRING(30);
    sText : STRING(120);
END_STRUCT
END_TYPE

FUNCTION_BLOCK FB_VIEW
VAR_INPUT
    OpRep : INT; // report on the page: 0 = this batch, 1 to 10 = the last ones, 1 the newest
    PhCmd : INT; // operator's command to the phase of the active step, handed on and cleared
    Reason : INT := 1; // reason for ACCEPT, see FB_PHASE
    OpEnd : INT; // from the question before an ABORT or a STOP: number of the phase, 8 the batch; + 100 = STOP
END_VAR
VAR_IN_OUT
    U : FB_UNIT;
END_VAR
VAR_OUTPUT
    aRcp : ARRAY[1..12] OF ST_Row; // the control recipe with the progress of the batch
    aRep : ARRAY[1..12] OF ST_Row; // the steps of the report on the page
    aList : ARRAY[1..10] OF STRING(100); // the last ten
    aNote : ARRAY[1..8] OF STRING(120); // answers in the report
    aLog : ARRAY[1..20] OF ST_LogLine;
    H : ST_Report; // head of the report on the page
    Name : STRING(20); // of the control recipe
    nStep : INT;
    EdPhase : INT; // phase of the step in the editor, 0 = none
    PhAct : INT; // phase of the active step, 0 = none
    PhState : INT;
    PhAsk : INT; // it asks for a decision: 1 under, 2 over tolerance, 3 held by a fault, 4 the weight question
    sPhase : STRING(80); // name and step inside of it
    sCause : STRING(100);
    sRef : STRING(100); // the last refused command of the step, or of the batch
    sTgt : STRING(20);
    sAct : STRING(20);
    sRem : STRING(20);
    sExtra : STRING(80); // in-flight and tolerance of a dose, set value of the ramp
    sAsk : STRING(160); // the question in words
    sHeld : STRING(20); // weight question: the two weights and their difference
    sScale : STRING(20);
    sDiff : STRING(20);
    BatchSec : REAL; // since START; after the end how long the batch took
    nAsk : INT; // number of the open questions of the unit
    nTop : INT; // for the lamp in the header: 0 nothing, 1 a question, 2 material that nobody ordered, 3 a valve is not shut, 4 the vessel is too full
    sTop : STRING(60);
    xOpen : BOOL; // a dosing valve or pump is not shut
    AskPh : INT; // the phase that asks, also outside of a batch
    MstVer : INT; // version of the master behind the control recipe
    sTot : STRING(80); // totals of the raw materials
    aFlow : ARRAY[1..CFG.nMat] OF BOOL; // something flows there
    xTrf : BOOL;
    xRet : BOOL;
    nPhase : INT; // 0 to 29, moves the flow marks
    AgPhase : INT; // angle of the agitator, 0 to 7
END_VAR
VAR
    aZero : ARRAY[1..12] OF ST_Row;
    aPend : ARRAY[1..20] OF INT; // commands on their way to a phase
    i : INT;
    k : INT;
    n : DINT;
    p : POINTER TO FB_PHASE;
    q : POINTER TO FB_PHASE;
    tOld : TIME;
    rTurn : REAL;
    rDiff : REAL;
    sBuf : STRING(60);
END_VAR
// commands at once, the texts five times a second
PhAct := 0;
IF U.Proc.InBatch AND U.Proc.kNow >= 1 AND U.Proc.kNow <= CFG.phTransfer THEN
    PhAct := U.Proc.kNow;
END_IF
IF AskPh > 0 AND AskPh <= CFG.phTransfer AND PhAct = 0 THEN
    PhAct := AskPh;
END_IF
k := PhCmd; // taken once; it waits here until its phase has taken the one before
IF k <> 0 THEN
    PhCmd := 0;
    IF PhAct > 0 THEN
        Send(PhAct, k);
    END_IF
END_IF
k := OpEnd;
IF k <> 0 THEN
    OpEnd := 0;
    Send(k MOD 100, SEL(k > 100, 5, 4));
END_IF
FOR i := 1 TO 20 DO
    IF aPend[i] <> 0 THEN
        q := 0;
        IF i = CFG.phProcedure THEN
            q := ADR(U.Proc.Ph);
        ELSIF i = CFG.phCip THEN
            q := ADR(U.Cip.Ph);
        ELSIF i <= CFG.phTransfer THEN
            q := U.apPh[i];
        END_IF
        IF q = 0 THEN
            aPend[i] := 0;
        ELSIF q^.OpCmd = 0 THEN
            IF aPend[i] = 8 THEN
                q^.Reason := Reason;
            END_IF
            q^.OpCmd := aPend[i];
            aPend[i] := 0;
        END_IF
    END_IF
END_FOR
IF U.nCall = 0 OR_ELSE TIME() - tOld < T#200MS THEN // before the first pass of the unit its pointers are empty
    RETURN;
END_IF
tOld := TIME();
nPhase := (nPhase + 6) MOD 30;
rTurn := rTurn + LIMIT(0.0, F_Num(U.Agi.Spd, 0.0), 100.0) / 60.0;
IF rTurn >= 8.0 THEN
    rTurn := rTurn - 8.0;
END_IF
AgPhase := LIMIT(0, TRUNC_INT(rTurn), 7);

// who asks
nAsk := 0;
AskPh := 0;
FOR i := 1 TO CFG.nMat DO
    q := U.apPh[i];
    IF q <> 0 THEN
        IF q^.Decision > 0 OR q^.AskWeight THEN
            nAsk := nAsk + 1;
            AskPh := i;
        END_IF
    END_IF
END_FOR

// what flows
sTot := '';
FOR i := 1 TO CFG.nMat DO
    aFlow[i] := NOT U.apDose[i]^.Shut;
    sTot := CONCAT(sTot, CONCAT(CONCAT(CFG.aMat[i].Id, ' '), CONCAT(F_R(LREAL_TO_REAL(U.apDose[i]^.Tot), 1), ' kg  ')));
END_FOR
xTrf := U.Trf.Pmp.Running AND U.XvOut.Opened;
xRet := U.Cip.PmpR.Running AND U.Cip.XvR.Opened AND U.XvOut.Opened;
MstVer := 0;
IF U.Rcp.nCtl >= 1 AND U.Rcp.nCtl <= CFG.nRcp THEN
    MstVer := U.Rcp.aVer[U.Rcp.nCtl];
END_IF

// control recipe and progress
aRcp := aZero;
Name := '';
nStep := 0;
IF U.Rcp.nCtl >= 1 AND U.Rcp.nCtl <= CFG.nRcp THEN
    Name := CFG.aRcp[U.Rcp.nCtl].Name;
    nStep := MIN(CFG.aRcp[U.Rcp.nCtl].nStep, 12);
    FOR i := 1 TO nStep DO
        aRcp[i].Phase := CFG.aRcp[U.Rcp.nCtl].aS[i].Phase;
        ParText(aRcp[i], U.Rcp.aC[i, 1], U.Rcp.aC[i, 2], U.Rcp.aC[i, 3]);
    END_FOR
END_IF
IF U.Rcp.Stale THEN // the recipes of the program are others: only what the batch itself knows of its steps
    Name := U.Proc.Rep.Rcp;
    nStep := MIN(U.Proc.Rep.nStep, 12);
    aRcp := aZero;
END_IF
IF U.Proc.Ph.State <> 0 THEN
    FOR i := 1 TO 12 DO
        IF U.Proc.Rep.aS[i].Phase > 0 THEN
            RepText(aRcp[i], U.Proc.Rep.aS[i]);
        ELSIF i = U.Proc.iS AND U.Proc.InBatch THEN
            aRcp[i].Phase := U.Proc.kNow;
            aRcp[i].sName := F_PhText(U.Proc.kNow);
            aRcp[i].Stat := SEL(U.Proc.Ph.State = 2 OR U.Proc.Ph.State = 3, 1, 3);
        END_IF
    END_FOR
END_IF
EdPhase := 0;
IF U.Rcp.EdStep >= 1 AND U.Rcp.EdStep <= 12 THEN
    EdPhase := aRcp[U.Rcp.EdStep].Phase;
END_IF

// the active step
PhState := 0;
PhAsk := 0;
sPhase := '';
sCause := '';
sRef := '';
sTgt := '';
sAct := '';
sRem := '';
sExtra := '';
sAsk := '';
sHeld := '';
sScale := '';
sDiff := '';
IF U.Proc.Ph.State = 3 AND U.Proc.Ph.HoldCause <> 12 THEN // 12: a phase holds it, and says why itself
    sCause := CONCAT('Batch: ', F_CauseText(U.Proc.Ph.HoldCause));
END_IF
sTop := SEL(nAsk > 0, 'nothing to decide', 'the operator must decide');
nTop := SEL(nAsk > 0, 0, 1);
IF U.Late.Alarm THEN
    nTop := 2;
    sTop := CONCAT(CONCAT('Material comes: ', F_R(U.Late.Kg, 1)), ' kg');
END_IF
xOpen := FALSE;
FOR i := 1 TO CFG.nMat DO
    IF U.apDose[i] <> 0 AND_THEN U.apDose[i]^.AlmOpen THEN
        xOpen := TRUE;
        nTop := 3;
        sTop := CONCAT(CONCAT('Line ', INT_TO_STRING(i)), ': valve NOT shut');
    END_IF
END_FOR
IF U.Full.Alarm THEN
    nTop := 4;
    sTop := CONCAT(CONCAT('VESSEL TOO FULL: ', F_R(U.Sc.Kg, 0)), ' kg');
END_IF
IF sCause = '' AND U.Late.Alarm THEN
    sCause := CONCAT(CONCAT('Material comes that nobody has ordered: ', F_R(U.Late.Kg, 1)), ' kg');
END_IF
sRef := F_RefText(U.Proc.Ph.Refused);
IF PhAct > 0 THEN
    p := U.apPh[PhAct];
    IF p <> 0 THEN
        PhState := p^.State;
        PhAsk := SEL(p^.AskWeight, p^.Decision, 4);
        sPhase := F_PhText(PhAct);
        sBuf := F_StepText(PhAct, p^.StepNo);
        IF sBuf <> '' THEN
            sPhase := CONCAT(CONCAT(sPhase, ': '), sBuf);
        END_IF
        IF p^.Held AND p^.HoldCause <> 6 THEN
            sCause := CONCAT(CONCAT(F_PhText(PhAct), ': '), F_CauseText(p^.HoldCause));
        END_IF
        IF p^.Refused > 0 AND PhState <> 1 THEN
            sRef := F_RefText(p^.Refused);
        END_IF
        ValText(PhAct, p^.Target, sTgt);
        ValText(PhAct, p^.Actual, sAct);
        IF PhAct = CFG.phTemp THEN
            sRem := CONCAT(F_Dur(LREAL_TO_REAL(U.Temp.rSoak)), ' soak');
            sExtra := CONCAT('set value in use ', CONCAT(F_R(U.Temp.SpU, 1), ' degC'));
        ELSE
            ValText(PhAct, p^.Remain, sRem);
        END_IF
        IF PhAct <= CFG.nMat THEN
            sExtra := CONCAT(CONCAT('in-flight ', F_R(U.apDose[PhAct]^.InFlUsed, 2)), CONCAT(' kg, tolerance ', CONCAT(F_R(U.apDose[PhAct]^.Tol, 2), ' kg')));
        END_IF
        IF p^.AskWeight THEN
            sCause := CONCAT(CONCAT(F_PhText(PhAct), ': '), F_CauseText(14));
        END_IF
        CASE PhAsk OF
            1: sAsk := 'The dose is under its tolerance after three fine pulses.';
            2: sAsk := 'The dose is over its tolerance.';
            3: sAsk := 'The dose is held by a fault. It can be accepted with the weight that it has.';
            4:
                IF p^.WgOpen > 0.0 THEN
                    sAsk := CONCAT(CONCAT('By hand the valve gave ', F_R(p^.WgOpen, 1)), ' kg, the scale disagrees. What is true?');
                ELSE
                    sAsk := 'The weight is not the one at the hold. What is true?';
                END_IF
                sHeld := CONCAT(F_R(p^.WgHeld, 2), ' kg');
                sScale := CONCAT(F_R(U.Sc.Kg, 2), ' kg');
                rDiff := U.Sc.Kg - p^.WgHeld;
                sDiff := CONCAT(CONCAT(SEL(rDiff > 0.0, '', '+'), F_R(rDiff, 2)), ' kg');
        END_CASE
    END_IF
END_IF
BatchSec := 0.0;
IF U.Proc.InBatch THEN
    BatchSec := LREAL_TO_REAL(U.Proc.Tm.MT - U.Proc.Rep.tStart);
ELSIF U.Proc.Rep.tEnd > U.Proc.Rep.tStart THEN
    BatchSec := LREAL_TO_REAL(U.Proc.Rep.tEnd - U.Proc.Rep.tStart);
END_IF

IF nTop = 4 THEN // before every other cause
    sCause := sTop;
ELSIF nTop = 3 THEN
    sCause := CONCAT(sTop, ', liquid may be flowing: shut the supply by hand');
END_IF

// the report on the page
OpRep := LIMIT(0, OpRep, 10);
IF OpRep > U.Proc.nHist THEN
    OpRep := 0;
END_IF
IF OpRep = 0 THEN
    H := U.Proc.Rep;
ELSE
    H := U.Proc.aHist[(U.Proc.nHist - OpRep) MOD 10];
END_IF
aRep := aZero;
FOR i := 1 TO 12 DO
    IF H.aS[i].Phase > 0 THEN
        RepText(aRep[i], H.aS[i]);
    END_IF
END_FOR
FOR i := 1 TO 8 DO
    aNote[i] := '';
    IF i <= H.nDec THEN
        sBuf := CONCAT(CONCAT('Step ', INT_TO_STRING(H.aD[i].iS)), SEL(H.aD[i].What = 3, ': dose ', ': target '));
        aNote[i] := CONCAT(CONCAT(sBuf, F_R(H.aD[i].KgHeld, 2)), CONCAT(SEL(H.aD[i].What = 3, ' kg at the hold, scale ', ' kg, there are '), CONCAT(F_R(H.aD[i].KgScale, 2), ' kg. ')));
        CASE H.aD[i].What OF
            1: aNote[i] := CONCAT(aNote[i], 'Operator: the material is in the vessel');
            2: aNote[i] := CONCAT(aNote[i], 'Operator: the scale is wrong');
            3: aNote[i] := CONCAT(aNote[i], 'Operator: accepted');
            4: aNote[i] := CONCAT(aNote[i], 'Broken off, weight not verified');
        END_CASE
    END_IF
END_FOR
k := MAX(MIN(H.nDec, 8), 0); // behind the answers: raw material that the scale could not tell
IF H.LateKg > 0.0 AND k < 8 THEN
    k := k + 1;
    aNote[k] := CONCAT(CONCAT('At least ', F_R(H.LateKg, 1)), ' kg came that nobody ordered: the weights of all doses are in doubt');
END_IF
FOR i := 1 TO 12 DO
    IF H.aS[i].UsedBy > 0 AND k < 8 THEN
        k := k + 1;
        aNote[k] := CONCAT(CONCAT(CONCAT('Step ', INT_TO_STRING(i)), CONCAT(': ', F_R(H.aS[i].Used, 1))), CONCAT(' kg of raw material, ', F_ByText(H.aS[i].UsedBy)));
        IF H.aS[i].NoShut THEN
            aNote[k] := CONCAT(aNote[k], '. A dosing valve did not shut');
        END_IF
    END_IF
END_FOR
FOR i := 1 TO 10 DO
    aList[i] := '';
    n := U.Proc.nHist - i;
    IF n >= 0 THEN
        k := DINT_TO_INT(n MOD 10);
        aList[i] := CONCAT(CONCAT(U.Proc.aHist[k].Id, '  '), CONCAT(U.Proc.aHist[k].Rcp, CONCAT('  ', F_StateText(U.Proc.aHist[k].Result))));
    END_IF
END_FOR

// the log, the newest first
FOR i := 1 TO 20 DO
    aLog[i].sTime := '';
    aLog[i].sSrc := '';
    aLog[i].sText := '';
    n := U.Evt.N - i;
    IF n >= 0 THEN
        k := DINT_TO_INT(n MOD 200);
        aLog[i].sTime := F_Dur(LREAL_TO_REAL(U.Evt.aMT[k]));
        aLog[i].sSrc := SEL(U.Evt.aSrc[k] >= 100, F_PhText(U.Evt.aSrc[k]), CFG.aDev[LIMIT(1, U.Evt.aSrc[k] - 100, CFG.nDev)]);
        aLog[i].sText := F_EvText(U.Evt.aSrc[k], U.Evt.aCode[k], U.Evt.aVal[k], U.Evt.aVal2[k]);
    END_IF
END_FOR

METHOD PRIVATE Send // an ABORT that waits is not replaced by anything, a STOP or a HOLD only by a STOP, a HOLD or an ABORT
VAR_INPUT
    N : INT; // phase
    C : INT; // command
END_VAR
IF N >= 1 AND N <= 20 THEN
    IF aPend[N] <> 5 AND (C = 2 OR C = 4 OR C = 5 OR (aPend[N] <> 2 AND aPend[N] <> 4)) THEN
        aPend[N] := C;
    END_IF
END_IF
END_METHOD

METHOD PRIVATE ParText // the parameters of a step in words
VAR_IN_OUT
    Row : ST_Row;
END_VAR
VAR_INPUT
    P1 : REAL;
    P2 : REAL;
    P3 : REAL;
END_VAR
Row.sName := F_PhText(Row.Phase);
IF Row.Phase <= CFG.nMat THEN
    Row.sPar := CONCAT(F_R(P1, 1), ' kg');
    IF P2 > 0.0 THEN
        Row.sPar := CONCAT(Row.sPar, CONCAT(', tolerance ', CONCAT(F_R(P2, 2), ' kg')));
    END_IF
ELSIF Row.Phase = CFG.phAgitate THEN
    Row.sPar := CONCAT(F_R(P1, 0), CONCAT(' %', SEL(P2 > 0.0, ', goes on', CONCAT(', ', CONCAT(F_R(P2, 0), ' min')))));
ELSIF Row.Phase = CFG.phTemp THEN
    Row.sPar := CONCAT(CONCAT(F_R(P1, 0), ' degC, '), CONCAT(F_R(P2, 1), ' K/min'));
    IF P3 > 0.0 THEN
        Row.sPar := CONCAT(Row.sPar, CONCAT(', soak ', CONCAT(F_R(P3, 0), ' min')));
    END_IF
ELSE
    Row.sPar := CONCAT('to product tank ', F_R(P1, 0));
END_IF
END_METHOD

METHOD PRIVATE ValText // a target or an actual value with its unit
VAR_INPUT
    Phase : INT;
    X : REAL;
END_VAR
VAR_IN_OUT
    sOut : STRING(20);
END_VAR
IF Phase <= CFG.nMat THEN
    sOut := CONCAT(F_R(X, 2), ' kg');
ELSIF Phase = CFG.phAgitate THEN
    sOut := CONCAT(F_R(X, 0), ' %');
ELSIF Phase = CFG.phTemp THEN
    sOut := CONCAT(F_R(X, 1), ' degC');
ELSE
    sOut := CONCAT(F_R(X, 0), ' kg');
END_IF
END_METHOD

METHOD PRIVATE RepText
VAR_IN_OUT
    Row : ST_Row;
    R1 : ST_RepStep;
END_VAR
Row.Phase := R1.Phase;
Row.sName := F_PhText(R1.Phase);
Row.Stat := SEL(R1.Done, 4, 2);
ValText(R1.Phase, R1.Target, Row.sTgt);
ValText(R1.Phase, R1.Actual, Row.sAct);
Row.sDev := '';
IF R1.Phase <= CFG.nMat AND R1.Target > 0.0 THEN
    Row.sDev := CONCAT(SEL(R1.Actual > R1.Target, '', '+'), F_R(R1.Actual - R1.Target, 2));
    Row.sDev := CONCAT(Row.sDev, CONCAT(' kg, ', CONCAT(F_R((R1.Actual - R1.Target) / R1.Target * 100.0, 2), ' %')));
ELSIF R1.Phase = CFG.phTemp THEN
    Row.sDev := CONCAT(CONCAT(SEL(R1.Actual > R1.Target, '', '+'), F_R(R1.Actual - R1.Target, 1)), ' K');
ELSIF R1.Phase = CFG.phTransfer THEN
    Row.sTgt := '';
END_IF
Row.sDur := F_Dur(R1.Dur);
Row.sHold := SEL(R1.Holds > 0, '', CONCAT(INT_TO_STRING(R1.Holds), CONCAT(' x, ', F_Dur(R1.HoldSec))));
Row.sCnt := CONCAT(INT_TO_STRING(R1.Alarms), CONCAT(' / ', INT_TO_STRING(R1.Acts)));
Row.sNote := '';
IF ABS(R1.ByHand) > 0.004 THEN
    Row.sNote := CONCAT(F_R(R1.ByHand, 1), ' kg by hand');
END_IF
IF ABS(R1.Added) > 0.004 THEN
    Row.sNote := CONCAT(Row.sNote, CONCAT(SEL(Row.sNote = '', ', ', ''), CONCAT(F_R(R1.Added, 1), ' kg added in a hold')));
END_IF
IF ABS(R1.ScaleOff) > 0.004 THEN
    Row.sNote := CONCAT(Row.sNote, CONCAT(SEL(Row.sNote = '', ', ', ''), CONCAT(F_R(R1.ScaleOff, 1), ' kg scale error')));
END_IF
IF R1.Acc > 0 THEN
    Row.sNote := CONCAT(Row.sNote, CONCAT(SEL(Row.sNote = '', ', ', ''), 'accepted'));
END_IF
IF R1.Phase = CFG.phAgitate AND R1.Done AND R1.Dur < 5.0 THEN // the recipe did not wait for its speed
    Row.sAct := '';
    Row.sNote := 'started, goes on during the next steps';
END_IF
END_METHOD
END_FUNCTION_BLOCK

// Weight, temperature and set value since the START of the batch, in time of the plant. 121 points; when they are full every second one goes and the
// distance doubles, so the whole batch is always on the page. The record is kept over a restart; the points of the drawing are made from it again.
FUNCTION_BLOCK FB_BTREND
VAR_INPUT
    On : BOOL; // a batch is active
    tStart : LREAL; // its START, model time
    MT : LREAL;
    Kg : REAL;
    T : REAL; // degC
    SpT : REAL; // degC
END_VAR
VAR_OUTPUT
    Span : REAL := 600.0; // s that the width of the chart covers
    pKg : POINTER TO ARRAY[0..120] OF VisuElems.VisuElemBase.VisuStructPoint; // full height 1000 kg; what the page draws
    pT : POINTER TO ARRAY[0..120] OF VisuElems.VisuElemBase.VisuStructPoint; // full height 100 degC
    pSp : POINTER TO ARRAY[0..120] OF VisuElems.VisuElemBase.VisuStructPoint;
END_VAR
VAR
    aP : ARRAY[1..3] OF ARRAY[0..120] OF VisuElems.VisuElemBase.VisuStructPoint;
    i : INT;
    j : INT;
    k : INT;
    xInit : BOOL;
    xNew : BOOL;
END_VAR
VAR RETAIN
    aV : ARRAY[1..3, 0..120] OF REAL;
    n : INT;
    rDt : LREAL; // s between two points
    t0 : LREAL;
END_VAR
VAR CONSTANT
    X0 : INT := 90; // the chart on the page: left edge, lower edge, width, height
    Y0 : INT := 820;
    W : INT := 1430;
    HGT : REAL := 680.0;
END_VAR
pKg := ADR(aP[1]);
pT := ADR(aP[2]);
pSp := ADR(aP[3]);
xNew := NOT xInit;
xInit := TRUE;
F_FixL(ADR(rDt), 0.0, 1.0E7, 0.0);
F_FixL(ADR(t0), -1.0, 1.0E10, -1.0);
IF On AND (tStart <> t0 OR rDt < 5.0 OR MT < t0 + (n - 1) * rDt) THEN // the last: the clock was set back by a cold start
    t0 := tStart;
    n := 0;
    rDt := 5.0;
END_IF
IF n < 0 OR n > 121 THEN
    n := 0;
END_IF
IF n = 121 AND On AND MT >= t0 + n * rDt THEN // full; the next point is due at the new distance
    FOR i := 0 TO 60 DO
        FOR j := 1 TO 3 DO
            aV[j, i] := aV[j, i * 2];
        END_FOR
    END_FOR
    n := 61;
    rDt := rDt * 2.0;
    xNew := TRUE;
END_IF
IF On AND n < 121 AND MT >= t0 + n * rDt THEN
    aV[1, n] := F_Num(Kg, 0.0) / 1000.0;
    aV[2, n] := F_Num(T, 0.0) / 100.0;
    aV[3, n] := F_Num(SpT, 0.0) / 100.0;
    n := n + 1;
    xNew := TRUE;
END_IF
IF xNew THEN
    Span := LREAL_TO_REAL(MAX(rDt, 5.0) * 120.0);
    FOR j := 1 TO 3 DO
        FOR i := 0 TO 120 DO
            k := MIN(i, MAX(n - 1, 0)); // the points that are still to come lie on the last one
            F_Fix(ADR(aV[j, k]), -10.0, 10.0, 0.0);
            aP[j][i].iX := X0 + DINT_TO_INT(INT_TO_DINT(k) * W / 120);
            aP[j][i].iY := Y0 - REAL_TO_INT(LIMIT(0.0, aV[j, k], 1.0) * HGT);
        END_FOR
    END_FOR
END_IF
END_FUNCTION_BLOCK

// Every finished batch goes to the file batch_reports.csv in the folder of the controller (PlcLogic): one line for the batch, one for each step and for
// each answer of the operator, fields parted by ; . One batch is written in one call, some ms. The last ten are kept in the controller anyway; after a
// write error it tries again every 10 s. RETAIN: how many are written.
FUNCTION_BLOCK FB_REPFILE
VAR_INPUT
    Enable : BOOL := TRUE;
END_VAR
VAR_IN_OUT
    Proc : FB_PROC;
END_VAR
VAR_OUTPUT
    Err : BOOL; // the last try failed
    ErrId : UDINT;
END_VAR
VAR_OUTPUT RETAIN
    nDone : DINT; // reports written
END_VAR
VAR
    hFile : SysFile.SysTypes.RTS_IEC_HANDLE;
    nRes : SysFile.SysTypes.RTS_IEC_RESULT;
    nClose : SysFile.SysTypes.RTS_IEC_RESULT;
    tErr : TIME;
    k : INT;
    i : INT;
    L : STRING(250);
END_VAR
IF nDone < 0 OR nDone > Proc.nHist OR Proc.nHist - nDone > 10 THEN // another project, or longer than the ring
    nDone := MAX(Proc.nHist - 10, 0);
END_IF
IF NOT Enable OR Proc.nHist = nDone OR (Err AND TIME() - tErr < T#10S) THEN
    RETURN;
END_IF
k := DINT_TO_INT(nDone MOD 10);
Err := FALSE;
hFile := SysFile.SysFileOpen('batch_reports.csv', SysFile.ACCESS_MODE.AM_APPEND_PLUS, ADR(nRes));
IF nRes <> 0 THEN
    Err := TRUE;
ELSE
    L := CONCAT(Proc.aHist[k].Id, ';batch');
    AddF(Proc.aHist[k].Rcp);
    AddF(INT_TO_STRING(Proc.aHist[k].Ver));
    AddF(F_R(Proc.aHist[k].Size, 1));
    AddF(Proc.aHist[k].Oper);
    AddF(Proc.aHist[k].Start_);
    AddF(Proc.aHist[k].End_);
    AddF(F_R(LREAL_TO_REAL(Proc.aHist[k].tEnd - Proc.aHist[k].tStart), 0));
    AddF(F_StateText(Proc.aHist[k].Result));
    AddF(F_CauseText(Proc.aHist[k].Cause));
    AddF(F_R(Proc.aHist[k].Mass, 1));
    AddF(F_R(Proc.aHist[k].LateKg, 1));
    Send();
    FOR i := 1 TO 12 DO
        IF Proc.aHist[k].aS[i].Phase > 0 THEN
            L := CONCAT(Proc.aHist[k].Id, ';step');
            AddF(INT_TO_STRING(i));
            AddF(F_PhText(Proc.aHist[k].aS[i].Phase));
            AddF(SEL(Proc.aHist[k].aS[i].Done, 'broken off', SEL(Proc.aHist[k].aS[i].Acc > 0, 'done', 'accepted')));
            AddF(F_R(Proc.aHist[k].aS[i].Target, 2));
            AddF(F_R(Proc.aHist[k].aS[i].Actual, 2));
            AddF(F_R(Proc.aHist[k].aS[i].ByHand, 2));
            AddF(F_R(Proc.aHist[k].aS[i].Added, 2));
            AddF(F_R(Proc.aHist[k].aS[i].ScaleOff, 2));
            AddF(F_R(Proc.aHist[k].aS[i].Dur, 0));
            AddF(INT_TO_STRING(Proc.aHist[k].aS[i].Holds));
            AddF(F_R(Proc.aHist[k].aS[i].HoldSec, 0));
            AddF(INT_TO_STRING(Proc.aHist[k].aS[i].Alarms));
            AddF(INT_TO_STRING(Proc.aHist[k].aS[i].Acts));
            AddF(F_R(Proc.aHist[k].aS[i].Used, 1));
            AddF(SEL(Proc.aHist[k].aS[i].Phase <= CFG.nMat, '', F_ByText(Proc.aHist[k].aS[i].UsedBy)));
            AddF(SEL(Proc.aHist[k].aS[i].NoShut, '', 'a dosing valve did not shut'));
            Send();
        END_IF
    END_FOR
    FOR i := 1 TO MIN(Proc.aHist[k].nDec, 8) DO
        L := CONCAT(Proc.aHist[k].Id, ';answer');
        AddF(INT_TO_STRING(Proc.aHist[k].aD[i].iS));
        CASE Proc.aHist[k].aD[i].What OF
            1: AddF('the material is in the vessel');
            2: AddF('the scale is wrong');
            3: AddF('accepted');
        ELSE
            AddF('broken off, weight not verified');
        END_CASE
        AddF(F_R(Proc.aHist[k].aD[i].KgHeld, 2));
        AddF(F_R(Proc.aHist[k].aD[i].KgScale, 2));
        Send();
    END_FOR
    nClose := SysFile.SysFileClose(hFile);
    IF nClose <> 0 THEN // what was still in a buffer did not reach the disk
        Err := TRUE;
        nRes := nClose;
    END_IF
END_IF
IF Err THEN // the whole batch again later: lines may be there twice
    ErrId := nRes;
    tErr := TIME();
ELSE
    nDone := nDone + 1;
END_IF
METHOD PRIVATE AddF
VAR_INPUT
    X : STRING(60);
END_VAR
L := CONCAT(CONCAT(L, ';'), X);
END_METHOD
METHOD PRIVATE Send
VAR
    nLen : ULINT;
    nOut : ULINT;
END_VAR
L := CONCAT(L, '$R$N');
nLen := INT_TO_ULINT(LEN(L));
nOut := SysFile.SysFileWrite(hFile, ADR(L), nLen, ADR(nRes));
IF nRes <> 0 OR nOut <> nLen THEN
    Err := TRUE;
END_IF
END_METHOD
END_FUNCTION_BLOCK
