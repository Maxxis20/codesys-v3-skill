// The tick list before START: all must be TRUE
TYPE ST_Checks :
STRUCT
    Rcp : BOOL; // control recipe loaded and within its limits
    Stock : BOOL; // every material: need + 5 % above the heel
    Empty : BOOL; // less than 5 kg in the vessel
    Clean : BOOL;
    Outlet : BOOL; // closed
    Dest : BOOL; // the route is free and the product tank has room for the batch + 5 %
    NoCip : BOOL;
    Dev : BOOL; // no device fault, no trip
    Auto : BOOL; // every device in Auto
    Free : BOOL; // every phase is IDLE
END_STRUCT
END_TYPE

// One step in the report
TYPE ST_RepStep :
STRUCT
    Phase : INT; // 0 = empty
    Done : BOOL;
    Target : REAL;
    Actual : REAL;
    Dur : REAL; // s
    Holds : INT;
    HoldSec : REAL; // s
    Alarms : INT;
    Acts : INT; // operator actions
    Acc : INT; // accepted by the operator out of tolerance or after a fault: the reason; 0 = no
    ByHand : REAL; // kg dosed by hand in a hold, part of Actual
    Added : REAL; // kg added in a hold, by the operator's word; part of Actual, not from the raw tank
    Used : REAL; // kg from the raw tank
    UsedBy : INT; // 0 by the scale, 1 estimated from the level of the tank, 2 from the time that the valves were open, 3 the same, and more has come through a valve that did not shut
    NoShut : BOOL; // a dosing valve did not shut
    ScaleOff : REAL; // kg by which the scale was wrong, by the operator's word; not part of Actual
END_STRUCT
END_TYPE

// An answer of the operator to the weight question, or an ACCEPT
TYPE ST_RepDec :
STRUCT
    MT : LREAL; // model time
    iS : INT; // step of the recipe
    What : INT; // 1 the material is in the vessel, 2 the scale is wrong, 3 accepted, 4 none: broken off, the weight was not verified
    KgHeld : REAL; // what the dose had; ACCEPT: the target
    KgScale : REAL; // what the scale said; ACCEPT: what was accepted
END_STRUCT
END_TYPE

TYPE ST_Report :
STRUCT
    Id : STRING(15); // B20261225-001; empty = none
    Rcp : STRING(20);
    Ver : INT;
    Edited : BOOL; // the control recipe was changed by hand
    Size : REAL;
    Oper : STRING(20);
    Start_ : STRING(19); // wall clock
    End_ : STRING(19);
    tStart : LREAL; // model time
    tEnd : LREAL;
    Result : INT; // 0 runs, 5 complete, 7 stopped, 9 aborted
    Cause : INT; // hold cause behind a stop or an abort
    Mass : REAL; // kg before the transfer
    LateKg : REAL; // material that nobody has ordered came during the batch, at least so much: it may be in the weight of any dose
    nStep : INT;
    aCons : ARRAY[1..CFG.nMat] OF REAL; // kg of each material
    aS : ARRAY[1..12] OF ST_RepStep;
    nDec : INT; // answers given; the first eight are kept
    aD : ARRAY[1..8] OF ST_RepDec;
END_STRUCT
END_TYPE

// The procedure of a batch, on the same state model as the phases. It gives a phase its parameters and commands and looks at its state; what a phase
// does with a hold or a fault is the phase's business. A hold of the procedure holds every phase of the batch, and a phase that holds itself holds the
// procedure. AGITATE and TEMP go on after their work until the TRANSFER. Chart: SEQ_Proc. RETAIN: place, owned phases, parameters, reports.
FUNCTION_BLOCK FB_PROC
VAR_INPUT
    pPh : ARRAY[1..CFG.phTransfer] OF POINTER TO FB_PHASE; // set in every pass
    Chk : ST_Checks;
    Kg : REAL;
    LateKg : REAL; // material that nobody has ordered, 0 = none
    Stamp : STRING(19); // wall clock, 2026-12-25-23:10:11
    Tm : ST_Time;
END_VAR
VAR_INPUT RETAIN
    OpName : STRING(20) := 'Operator';
END_VAR
VAR_IN_OUT
    Rc : FB_RECIPES;
    Evt : FB_EVTS;
END_VAR
VAR_OUTPUT
    InBatch : BOOL; // the phases belong to the batch
    AllOk : BOOL;
    Wait_ : INT; // phase that does not take its START; its Refused says why
END_VAR
VAR_OUTPUT RETAIN
    iS : INT; // step of the recipe
    nAt : INT; // place in the round of a step
    Rep : ST_Report; // this batch, or the last one
    aHist : ARRAY[0..9] OF ST_Report; // ring of the last ten
    nHist : DINT; // reports so far; the newest is at (nHist - 1) MOD 10
END_VAR
VAR RETAIN
    aOn : ARRAY[1..CFG.phTransfer] OF BOOL; // the batch has started it and not yet put it away
    aP : ARRAY[1..CFG.phTransfer, 1..3] OF REAL;
    sDay : STRING(8);
    nNo : INT;
    rStep : LREAL; // s in the step of the recipe
    rHoldS : LREAL;
    nHolds : INT;
    nAlm : INT; // alarms of all phases of the batch in this step of the recipe, also of those that run on from earlier ones
    aAlmOld : ARRAY[1..CFG.phTransfer] OF INT;
    nAct0 : INT;
    nPAct0 : INT; // the same for the commands to the batch itself
    nCause : INT;
    nRc : INT; // the recipe that the batch works with; the number in the recipe block may be written meanwhile
    kNow : INT; // phase of the step; kept, for other recipes may have been downloaded under the batch
    xWait : BOOL;
END_VAR
VAR_INPUT // blocks with operator pins: as inputs the pages can write them
    Ph : FB_PHASE;
END_VAR
VAR
    Seq : SEQ_Proc;
    nSteps : DINT := 1; // the active steps of the chart after its last call, a bit each
    xChart : BOOL; // a client has written them
    p : POINTER TO FB_PHASE;
    k : INT;
    j : INT;
    xHeld : BOOL;
    xRest : BOOL; // a phase is not running again yet
    xBusy : BOOL; // a phase is not at rest yet
    xIng : BOOL; // one of them is still STOPPING or ABORTING: the report waits for it
    xLost : BOOL;
    xAbort : BOOL;
    xAny : BOOL;
    aSent : ARRAY[1..CFG.phTransfer] OF BOOL;
    xSent : BOOL;
    tWait : LREAL;
    tTry : LREAL;
    xTry : BOOL;
    xBegun : BOOL;
    xBooked : BOOL;
    nOldStep : INT;
    xEnding : BOOL; // the phases of the batch are being put away
    nLook : INT;
    xNoRc : BOOL; // the number of the recipe is spoilt: the batch is held and can only be ended
    xNo : BOOL; // a phase has refused its RESTART
END_VAR
Ph.Guard();
// OPC UA serves the flags of the steps too. Others active than after the last call: a client has written them. The chart starts again, the phase is held for it (cause 15)
xChart := Steps() <> nSteps;
IF xChart THEN
    Seq := ChartStart.Proc;
END_IF
F_FixL(ADR(rStep), 0.0, 1.0E9, 0.0);
F_FixL(ADR(rHoldS), 0.0, 1.0E9, 0.0);
F_FixL(ADR(tWait), 0.0, 1.0E9, 0.0);
F_FixL(ADR(tTry), 0.0, 1.0E9, 0.0);
IF InBatch THEN
    Rep.LateKg := MAX(F_Num(Rep.LateKg, 0.0), LateKg);
END_IF
AllOk := Chk.Rcp AND Chk.Stock AND Chk.Empty AND Chk.Clean AND Chk.Outlet AND Chk.Dest AND Chk.NoCip AND Chk.Dev AND Chk.Auto AND Chk.Free;
IF iS < 1 OR iS > 12 THEN
    iS := 1;
END_IF
xNoRc := Ph.State <> 0 AND (nRc < 1 OR nRc > CFG.nRcp);
IF nRc < 1 OR nRc > CFG.nRcp THEN
    nRc := 0;
END_IF
IF kNow < 0 OR kNow > CFG.phTransfer THEN
    kNow := 0;
END_IF

// a phase that was brought to IDLE after its work is done with; a hold in the pass between would start it a second time at the RESTART
IF nAt = 4 AND kNow > 0 THEN
    IF aOn[kNow] AND pPh[kNow]^.State = 0 THEN
        aOn[kNow] := FALSE;
    END_IF
END_IF
// how are the phases of the batch?
xEnding := nAt = 5 OR (nAt = 1 AND kNow = CFG.phTransfer);
xHeld := FALSE;
xRest := FALSE;
xBusy := FALSE;
xIng := FALSE;
xLost := FALSE;
xAbort := FALSE;
xAny := FALSE;
xNo := FALSE;
FOR k := 1 TO CFG.phTransfer DO
    IF aOn[k] AND pPh[k]^.Alarms > aAlmOld[k] THEN
        nAlm := LIMIT(0, nAlm, 1000) + MIN(pPh[k]^.Alarms, 1000) - MAX(aAlmOld[k], 0);
    END_IF
    aAlmOld[k] := MAX(pPh[k]^.Alarms, 0);
    IF aOn[k] THEN
        p := pPh[k];
        xAny := TRUE;
        xHeld := xHeld OR p^.State = 2 OR p^.State = 3;
        xRest := xRest OR (p^.State <> 1 AND p^.State <> 5 AND NOT (xEnding AND (p^.State = 0 OR p^.State = 7)));
        xBusy := xBusy OR p^.State = 1 OR p^.State = 2 OR p^.State = 4 OR p^.State = 6 OR p^.State = 8;
        xIng := xIng OR p^.State = 6 OR p^.State = 8;
        xNo := xNo OR (Ph.State = 4 AND aSent[k] AND p^.State = 3); // the weight question: the operator answers it, then RESTART again
        IF p^.DecOpen = 3 THEN
            BookDec(3, p^.P1, p^.Actual);
        ELSIF p^.DecOpen > 0 THEN
            BookDec(p^.DecOpen, p^.WgHeld, p^.WgScale);
        END_IF
        p^.DecOpen := 0; // in the pass in which it is booked: neither lost nor twice
        xAbort := xAbort OR p^.State = 8 OR p^.State = 9;
        // stopped by itself, or not there after a power loss; the one that is just being started or put away is not lost
        xLost := xLost OR ((p^.State = 0 OR p^.State = 6 OR p^.State = 7) AND Seq.nStep = 3 AND k = kNow)
            OR ((p^.State = 0 OR p^.State = 6 OR p^.State = 7) AND k <> kNow AND kNow <> CFG.phTransfer AND Seq.nStep >= 1 AND Seq.nStep <= 4);
    END_IF
END_FOR
IF xAbort AND Ph.State >= 1 AND Ph.State <= 4 THEN
    Ph.PrCmd := 5; // a phase was aborted: the batch too
END_IF

Ph(Src := CFG.phProcedure, InBatch := FALSE, StartOk := AllOk, StartWhy := 14, FaultReq := SEL(Rc.Stale OR xNoRc, SEL(xChart, SEL((Ph.State = 1 AND (xHeld OR xLost OR tWait >= 15.0)) OR xNo, 0, 12), 15), 13), WorkDone := Seq.nStep = 6,
    HoldDone := NOT xBusy, RestartDone := NOT xRest, StopDone := NOT xBusy AND NOT xHeld, AbortDone := NOT xBusy AND NOT xHeld, Stay := xIng, SelfStop := FALSE, Ask := 0, CanAccept := FALSE, AcceptWhy := 0, RestartWhy := 0, AskWeight := FALSE, WeightWhy := 0, Live := FALSE, Keep := FALSE, Tm := Tm, Evt := Evt);
IF Ph.Acked THEN // the operator acknowledges the batch: that goes for its phases too
    FOR k := 1 TO CFG.phTransfer DO
        IF aOn[k] AND pPh[k]^.AckNeeded THEN
            pPh[k]^.PrCmd := 7;
        END_IF
    END_FOR
END_IF
InBatch := (Ph.State >= 1 AND Ph.State <= 4) OR Ph.State = 6 OR Ph.State = 8;
IF Ph.Entered THEN
    FOR k := 1 TO CFG.phTransfer DO
        aSent[k] := FALSE;
    END_FOR
    tTry := 0.0;
    tWait := 0.0;
END_IF
tTry := tTry + Tm.TS;
xTry := tTry >= 1.0; // what was refused is tried again each second, not in each pass
IF xTry THEN
    tTry := 0.0;
END_IF

IF Ph.Started THEN
    iS := 1;
    nAt := 1;
    nRc := LIMIT(1, Rc.nCtl, CFG.nRcp); // the start checks have seen a recipe
    kNow := CFG.aRcp[nRc].aS[1].Phase;
    xWait := CFG.aRcp[nRc].aS[1].Wait;
    nCause := 0;
    NewReport();
    NewStep();
END_IF

// the round of a step
xBegun := FALSE;
IF Seq.nStep = 2 AND kNow > 0 THEN
    xBegun := aOn[kNow] AND pPh[kNow]^.State = 1 AND xSent;
END_IF
xBooked := FALSE;
IF Seq.nStep = 4 AND kNow > 0 THEN
    xBooked := NOT aOn[kNow] OR pPh[kNow]^.State = 1; // a keeper goes on
END_IF
Seq(xGo := Ph.State = 1, xStop := Ph.State >= 2 AND Ph.State <= 4, xOff := Ph.State = 0 OR Ph.State > 4, xReady := Seq.nStep = 1 AND IsReady(), xBegun := xBegun,
    xWorked := Seq.nStep = 3 AND IsWorked(), xBooked := xBooked, xLast := iS >= CFG.aRcp[LIMIT(1, nRc, CFG.nRcp)].nStep, xAllOff := Seq.nStep = 5 AND NOT xAny, nAt := nAt);
nSteps := Steps();
IF Seq.nStep <> nOldStep THEN
    IF Seq.nStep = 1 AND nOldStep = 4 THEN // the next step of the recipe
        iS := MIN(iS + 1, 12);
        kNow := CFG.aRcp[LIMIT(1, nRc, CFG.nRcp)].aS[iS].Phase;
        xWait := CFG.aRcp[LIMIT(1, nRc, CFG.nRcp)].aS[iS].Wait;
        NewStep();
    ELSIF Seq.nStep = 4 AND nOldStep = 3 THEN
        BookStep(TRUE);
    END_IF
    IF Seq.nStep = 2 THEN
        xSent := FALSE;
        tTry := 1.0;
        xTry := TRUE;
        nAct0 := 0;
    END_IF
    tWait := 0.0;
    nOldStep := Seq.nStep;
END_IF
IF Seq.nStep >= 1 AND Seq.nStep <= 5 THEN
    nAt := Seq.nStep;
END_IF
Ph.StepNo := Seq.nStep;

// commands by the state of the procedure
Wait_ := 0;
CASE Ph.State OF
    0:
        PutAway(TRUE);
    1:
        CASE Seq.nStep OF
            1:
                IF kNow = CFG.phTransfer THEN // agitator and temperature control end here
                    Rep.Mass := Kg;
                    PutAway(FALSE);
                END_IF
            2:
                DoBegin();
            4:
                IF aOn[kNow] AND pPh[kNow]^.State = 5 THEN
                    pPh[kNow]^.PrCmd := 6;
                ELSIF aOn[kNow] AND pPh[kNow]^.State = 0 THEN
                    aOn[kNow] := FALSE;
                END_IF
            5:
                PutAway(FALSE);
        END_CASE
    2, 3: // 3: a RESTART that did not come through leaves phases running
        FOR k := 1 TO CFG.phTransfer DO
            IF aOn[k] AND (pPh[k]^.State = 1 OR pPh[k]^.State = 4) THEN
                pPh[k]^.PrCmd := 2;
            END_IF
        END_FOR
    4:
        FOR k := 1 TO CFG.phTransfer DO
            p := pPh[k];
            IF aOn[k] THEN
                IF p^.State = 3 AND NOT aSent[k] THEN
                    p^.PrCmd := 3;
                    aSent[k] := TRUE;
                ELSIF p^.State = 7 AND NOT xEnding THEN
                    p^.PrCmd := SEL(p^.AckNeeded, 6, 7);
                ELSIF p^.State = 0 AND xTry AND NOT xEnding THEN
                    p^.PrCmd := 1;
                END_IF
            END_IF
        END_FOR
    6, 8:
        FOR k := 1 TO CFG.phTransfer DO
            IF aOn[k] AND pPh[k]^.State >= 1 AND pPh[k]^.State <= 4 THEN
                pPh[k]^.PrCmd := SEL(Ph.State = 8, 4, 5);
            ELSIF aOn[k] AND pPh[k]^.State = 6 AND Ph.State = 8 THEN
                pPh[k]^.PrCmd := 5;
            END_IF
        END_FOR
END_CASE
// the parameters of an owned phase are the recipe's, whatever was typed into its panel
FOR k := 1 TO CFG.phTransfer DO
    IF aOn[k] THEN
        FOR j := 1 TO 3 DO // spoiled from outside: the phase still has the good one
            IF NOT F_IsNum(ADR(aP[k, j])) OR_ELSE ABS(aP[k, j]) > 1.0E9 THEN
                aP[k, j] := SEL(j = 1, SEL(j = 2, pPh[k]^.P3, pPh[k]^.P2), pPh[k]^.P1);
            END_IF
        END_FOR
        pPh[k]^.P1 := F_Num(aP[k, 1], 0.0);
        pPh[k]^.P2 := F_Num(aP[k, 2], 0.0);
        pPh[k]^.P3 := F_Num(aP[k, 3], 0.0);
    ELSE
        FOR j := 1 TO 3 DO
            F_Fix(ADR(aP[k, j]), -1.0E9, 1.0E9, 0.0);
        END_FOR
    END_IF
END_FOR

// the record
IF Ph.State >= 1 AND Ph.State <= 4 THEN
    rStep := rStep + Tm.TS;
    IF Ph.State = 2 OR Ph.State = 3 THEN
        rHoldS := rHoldS + Tm.TS;
    END_IF
END_IF
IF Ph.Entered AND Ph.State = 2 THEN
    nHolds := nHolds + 1;
END_IF
IF Ph.PowerBack THEN
    nHolds := nHolds + 1;
END_IF
IF Ph.State = 2 OR Ph.State = 3 THEN // what stood behind the hold, for the report
    nCause := Ph.HoldCause;
    IF nCause = 12 THEN
        FOR k := 1 TO CFG.phTransfer DO
            IF aOn[k] AND pPh[k]^.HoldCause > 0 AND pPh[k]^.HoldCause <> 6 THEN
                nCause := pPh[k]^.HoldCause;
            END_IF
        END_FOR
    END_IF
ELSIF Ph.State = 1 THEN
    nCause := 0;
END_IF
IF Ph.Entered AND (Ph.State = 5 OR Ph.State = 7 OR Ph.State = 9) THEN
    CloseReport();
END_IF
Ph.Target := INT_TO_REAL(Rep.nStep);
Ph.Actual := INT_TO_REAL(iS);
Ph.Remain := Ph.Target - Ph.Actual;
CleanRep(Rep);
IF nHist < 0 OR nHist > 2000000000 THEN // written from outside: with a negative one the file got the same report again and again
    nHist := 0;
END_IF
IF Rep.nDec < 0 OR Rep.nDec > 1000 THEN
    Rep.nDec := 0;
END_IF
nLook := (LIMIT(0, nLook, 9) + 1) MOD 10; // the kept reports one after the other
CleanRep(aHist[nLook]);

METHOD PRIVATE Steps : DINT // the active steps of the chart as one number, a bit each
Steps := BOOL_TO_DINT(Seq.Idle._x)
    + 2 * BOOL_TO_DINT(Seq.Prepare._x)
    + 4 * BOOL_TO_DINT(Seq.Starting._x)
    + 8 * BOOL_TO_DINT(Seq.Work._x)
    + 16 * BOOL_TO_DINT(Seq.Book._x)
    + 32 * BOOL_TO_DINT(Seq.Ending._x)
    + 64 * BOOL_TO_DINT(Seq.Finished._x)
    + 128 * BOOL_TO_DINT(Seq.Holding._x);
END_METHOD

METHOD PRIVATE CleanRep // what is no number in a report becomes 0
VAR_IN_OUT
    R1 : ST_Report;
END_VAR
VAR
    m : INT;
END_VAR
F_Fix(ADR(R1.Size), 0.0, 1.0E5, 0.0);
F_Fix(ADR(R1.Mass), -1.0E5, 1.0E5, 0.0);
F_Fix(ADR(R1.LateKg), 0.0, 1.0E5, 0.0);
F_FixL(ADR(R1.tStart), 0.0, 1.0E10, 0.0);
F_FixL(ADR(R1.tEnd), 0.0, 1.0E10, 0.0);
FOR m := 1 TO CFG.nMat DO
    F_Fix(ADR(R1.aCons[m]), -1.0E5, 1.0E5, 0.0);
END_FOR
FOR m := 1 TO 12 DO
    F_Fix(ADR(R1.aS[m].Target), -1.0E5, 1.0E5, 0.0);
    F_Fix(ADR(R1.aS[m].Actual), -1.0E5, 1.0E5, 0.0);
    F_Fix(ADR(R1.aS[m].Dur), 0.0, 1.0E9, 0.0);
    F_Fix(ADR(R1.aS[m].HoldSec), 0.0, 1.0E9, 0.0);
    F_Fix(ADR(R1.aS[m].ByHand), -1.0E5, 1.0E5, 0.0);
    F_Fix(ADR(R1.aS[m].Added), -1.0E5, 1.0E5, 0.0);
    F_Fix(ADR(R1.aS[m].ScaleOff), -1.0E5, 1.0E5, 0.0);
    F_Fix(ADR(R1.aS[m].Used), 0.0, 1.0E5, 0.0);
END_FOR
FOR m := 1 TO 8 DO
    F_FixL(ADR(R1.aD[m].MT), 0.0, 1.0E10, 0.0);
    F_Fix(ADR(R1.aD[m].KgHeld), -1.0E5, 1.0E5, 0.0);
    F_Fix(ADR(R1.aD[m].KgScale), -1.0E5, 1.0E5, 0.0);
END_FOR
END_METHOD

METHOD PRIVATE IsReady : BOOL // the phase of the step is free or is a keeper that runs
IsReady := FALSE;
IF kNow > 0 THEN
    IF kNow = CFG.phTransfer THEN
        IsReady := NOT xAny AND pPh[kNow]^.State = 0;
    ELSE
        IsReady := (aOn[kNow] AND pPh[kNow]^.State = 1) OR (NOT aOn[kNow] AND pPh[kNow]^.State = 0);
    END_IF
END_IF
END_METHOD

METHOD PRIVATE IsWorked : BOOL
IsWorked := FALSE;
IF kNow > 0 THEN
    IsWorked := NOT xWait OR pPh[kNow]^.State = 5 OR (pPh[kNow]^.State = 1 AND pPh[kNow]^.DoneFlag);
END_IF
END_METHOD

METHOD PRIVATE DoBegin // START, or new set values for a keeper; again each second while it is refused
VAR
    q : POINTER TO FB_PHASE;
    m : INT;
END_VAR
IF kNow = 0 THEN
    RETURN;
END_IF
q := pPh[kNow];
IF aOn[kNow] AND q^.State = 1 AND NOT xSent AND (kNow = CFG.phAgitate OR kNow = CFG.phTemp) THEN
    nAct0 := q^.OpActs;
    FOR m := 1 TO 3 DO
        aP[kNow, m] := Rc.aC[iS, m];
    END_FOR
    q^.PrCmd := 9;
    xSent := TRUE;
ELSIF q^.State = 0 AND xTry THEN
    FOR m := 1 TO 3 DO
        aP[kNow, m] := Rc.aC[iS, m];
    END_FOR
    aOn[kNow] := TRUE;
    q^.PrCmd := 1;
    xSent := TRUE;
ELSIF aOn[kNow] AND q^.State = 1 THEN
    xSent := TRUE; // it came back from a hold in the middle of this
END_IF
IF q^.State = 0 THEN
    tWait := tWait + Tm.TS;
    Wait_ := SEL(tWait > 1.5, 0, kNow);
END_IF
END_METHOD

METHOD PRIVATE PutAway // stop what still runs and bring it to IDLE
VAR_INPUT
    Ack : BOOL; // the operator has reset the batch: that acknowledges its phases
END_VAR
VAR
    q : POINTER TO FB_PHASE;
    m : INT;
END_VAR
FOR m := 1 TO CFG.phTransfer DO
    IF aOn[m] THEN
        q := pPh[m];
        CASE q^.State OF
            0:
                aOn[m] := FALSE;
            1:
                q^.PrCmd := 4;
            2, 3, 4:
                IF Ack THEN
                    q^.PrCmd := 5;
                END_IF
            5, 7, 9:
                IF NOT q^.AckNeeded THEN
                    q^.PrCmd := 6;
                ELSIF Ack THEN
                    q^.PrCmd := 7;
                ELSE
                    tWait := tWait + Tm.TS; // its cause waits for the operator: after 15 s the batch holds
                END_IF
        END_CASE
    END_IF
END_FOR
END_METHOD

METHOD PRIVATE NewStep
rStep := 0.0;
rHoldS := 0.0;
nHolds := 0;
nAct0 := 0;
nPAct0 := Ph.OpActs;
END_METHOD

METHOD PRIVATE NewReport
VAR
    m : INT;
    sNow : STRING(8);
    rZero : ST_RepStep;
    rNoDec : ST_RepDec;
    xTwice : BOOL;
    nTry : INT;
END_VAR
sNow := CONCAT(CONCAT(MID(Stamp, 4, 1), MID(Stamp, 2, 6)), MID(Stamp, 2, 9));
IF sNow > sDay THEN // sDay: the latest day that ever had a batch
    sDay := sNow;
    nNo := 0;
ELSIF sNow < sDay THEN // the clock was set back: that day may have had batches. No day had more than there were in all
    nNo := DINT_TO_INT(MAX(nHist, INT_TO_DINT(nNo)) MOD 9999);
END_IF
nTry := 0;
REPEAT // a clock that was set back: no number of the last ten twice
    nNo := nNo MOD 9999 + 1;
    nTry := nTry + 1;
    Rep.Id := CONCAT(CONCAT(CONCAT('B', sNow), '-'), RIGHT(CONCAT('00', INT_TO_STRING(nNo)), SEL(nNo > 999, 3, 4)));
    xTwice := FALSE;
    FOR m := 0 TO 9 DO
        xTwice := xTwice OR aHist[m].Id = Rep.Id;
    END_FOR
UNTIL NOT xTwice OR nTry > 10
END_REPEAT
Rep.Rcp := CFG.aRcp[nRc].Name;
Rep.Ver := Rc.CtlVer;
Rep.Edited := Rc.Edited;
Rep.Size := Rc.CtlSize;
Rep.Oper := OpName;
Rep.Start_ := Stamp;
Rep.End_ := '';
Rep.tStart := Tm.MT;
Rep.tEnd := 0.0;
Rep.Result := 0;
Rep.Cause := 0;
Rep.Mass := 0.0;
Rep.LateKg := 0.0;
Rep.nStep := CFG.aRcp[nRc].nStep;
FOR m := 1 TO CFG.nMat DO
    Rep.aCons[m] := 0.0;
END_FOR
FOR m := 1 TO 12 DO
    Rep.aS[m] := rZero;
END_FOR
Rep.nDec := 0;
nAlm := 0;
FOR m := 1 TO 8 DO
    Rep.aD[m] := rNoDec;
END_FOR
Evt.Put(Tm.MT, CFG.phProcedure, 12, INT_TO_REAL(nNo));
END_METHOD

METHOD PRIVATE BookStep // the step into the report
VAR_INPUT
    Done : BOOL;
END_VAR
VAR
    q : POINTER TO FB_PHASE;
END_VAR
IF kNow = 0 THEN
    RETURN;
END_IF
q := pPh[kNow];
Rep.aS[iS].Phase := kNow;
Rep.aS[iS].Done := Done;
Rep.aS[iS].Target := F_Num(aP[kNow, 1], 0.0);
Rep.aS[iS].Actual := SEL(q^.State = 0, q^.Actual, 0.0); // IDLE: it never took its START, the value is an old one
Rep.aS[iS].Acc := SEL(q^.State = 0, q^.AccBy, 0);
Rep.aS[iS].Dur := LREAL_TO_REAL(rStep);
Rep.aS[iS].Holds := nHolds;
Rep.aS[iS].HoldSec := LREAL_TO_REAL(rHoldS);
Rep.aS[iS].Alarms := nAlm;
nAlm := 0; // here and not at the next step: one that comes in between belongs to that
Rep.aS[iS].Acts := MAX(q^.OpActs - nAct0, 0) + MAX(Ph.OpActs - nPAct0, 0);
IF kNow <= CFG.nMat AND q^.State <> 0 THEN
    Rep.aS[iS].ByHand := q^.WgHand;
    Rep.aS[iS].Added := q^.WgAdd;
    Rep.aS[iS].ScaleOff := q^.WgOff;
    Rep.aS[iS].Used := q^.Used;
    Rep.aS[iS].UsedBy := q^.UsedBy;
    Rep.aS[iS].NoShut := q^.NoShut;
    Rep.aCons[kNow] := Rep.aCons[kNow] + q^.Used;
END_IF
END_METHOD

METHOD PRIVATE BookDec
VAR_INPUT
    What : INT;
    KgHeld : REAL;
    KgScale : REAL;
END_VAR
IF Rep.nDec < 0 OR Rep.nDec > 1000 THEN
    Rep.nDec := 0;
END_IF
Rep.nDec := Rep.nDec + 1;
IF Rep.nDec <= 8 THEN
    Rep.aD[Rep.nDec].MT := Tm.MT;
    Rep.aD[Rep.nDec].iS := iS;
    Rep.aD[Rep.nDec].What := What;
    Rep.aD[Rep.nDec].KgHeld := KgHeld;
    Rep.aD[Rep.nDec].KgScale := KgScale;
END_IF
END_METHOD

METHOD PRIVATE CloseReport
IF Ph.State <> 5 AND nAt >= 2 AND nAt <= 3 AND kNow > 0 THEN
    IF aOn[kNow] THEN
        BookStep(FALSE); // what was in work when it ended
    END_IF
END_IF
Rep.End_ := Stamp;
Rep.tEnd := Tm.MT;
Rep.Result := Ph.State;
Rep.Cause := SEL(Ph.State = 5, SEL(nCause = 0, nCause, 5), 0);
IF nHist < 0 OR nHist > 2000000000 THEN
    nHist := 0;
END_IF
aHist[nHist MOD 10] := Rep;
nHist := nHist + 1;
Evt.Put(Tm.MT, CFG.phProcedure, 13, INT_TO_REAL(Ph.State));
END_METHOD
END_FUNCTION_BLOCK
