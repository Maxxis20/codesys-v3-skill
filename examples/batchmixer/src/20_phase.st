// The ONE state model of every phase and of the recipe procedure (ISA-88 / IEC 61512-1, without PAUSING and PAUSED).
// State: 0 IDLE, 1 RUNNING, 2 HOLDING, 3 HELD, 4 RESTARTING, 5 COMPLETE, 6 STOPPING, 7 STOPPED, 8 ABORTING, 9 ABORTED.
// Command: 1 START (IDLE), 2 HOLD (RUNNING, RESTARTING), 3 RESTART (HELD), 4 STOP (RUNNING, HOLDING, HELD, RESTARTING), 5 ABORT (any
// active state), 6 RESET (COMPLETE, STOPPED, ABORTED), 7 ACK, 8 ACCEPT (only while a decision is asked for), 9 new set values (RUNNING; the
// procedure), 10 "the material is in the vessel" and 11 "the scale is wrong" (both only in HELD while the weight question is open). A command that the state does not take is refused and logged; why: 1 wrong state, 2 stock too low, 3 outlet not closed, 4 another
// dose, 5 weight below 150 kg, 6 route busy or no room, 7 vessel not empty, 8 CIP active or its liquid still in the vessel, 9 not clean, 10 a batch is running, 11 cause not
// acknowledged, 12 device fault or not in auto, 13 value out of range, 14 start checks, 15 vessel too full, 16 agitator below 20 %, 17 the weight changed during the hold,
// 18 the weight has not settled or a dosing valve is open, 19 the scale is bad, 20 product of an aborted batch, not released.
// HoldCause: 1 time-out, 2 no flow, 3 weighing fault, 4 device fault, 5 operator, 6 procedure, 7 power loss, 8 interlock or condition lost,
// 9 dry run, 10 over-temperature trip, 11 return blocked, 12 another phase of the batch, 13 other recipes loaded, 14 weight changed, 15 a client has written the steps of the chart.
// A fault never leads to COMPLETE; only the operator's ACCEPT does. RETAIN: state, counters, parameters. After a restart an active phase is HELD.
FUNCTION_BLOCK FB_PHASE
VAR_INPUT
    OpCmd : INT; // operator's command, cleared by the block
    PrCmd : INT; // the same from the procedure
    Src : INT; // number of the phase in the log
    InBatch : BOOL; // a batch owns the phase: the operator may only hold, abort, acknowledge, accept
    StartOk : BOOL; // the phase's own start checks
    StartWhy : INT;
    FaultReq : INT; // the acting logic asks for a hold: its cause, 0 = none
    SelfStop : BOOL; // the acting logic asks for an orderly stop
    WorkDone : BOOL;
    HoldDone : BOOL; // the action of the -ing state is done
    RestartDone : BOOL;
    StopDone : BOOL;
    AbortDone : BOOL;
    Stay : BOOL; // STOPPING and ABORTING go on longer than 10 s, and after a power loss: what is in work is not over yet
    Ask : INT; // the acting logic asks for a decision while RUNNING: 1 under, 2 over tolerance
    CanAccept : BOOL; // in HELD after a fault: what was done may be accepted as it is
    AcceptWhy : INT; // > 0: an ACCEPT is refused now, for this reason
    RestartWhy : INT; // the same for a RESTART
    AskWeight : BOOL; // the weight question is open: only its two answers, STOP and ABORT go
    WeightWhy : INT; // > 0: an answer to it is refused now
    StepNo : INT; // for the view, set by the phase: step of its sequence
    Target : REAL;
    Remain : REAL;
    Undecided : BOOL; // broken off in this pass with the weight question open; the phase sets it, the procedure reads it
    Live : BOOL; // the parameters may change while the phase is active (AGITATE, TEMP); else they are frozen
    Tm : ST_Time;
END_VAR
VAR_INPUT RETAIN
    P1 : REAL; // parameters, meaning by phase
    P2 : REAL;
    P3 : REAL;
    Keep : BOOL; // stay RUNNING when the work is done, until STOP (AGITATE, TEMP in a batch)
    WgHand : REAL; // DOSE, kg: dosed by hand in a hold; part of the actual value
    WgAdd : REAL; // came into the vessel otherwise during a hold, by the operator's word; part of the actual value, not of the valve's
    WgOff : REAL; // the scale was wrong by so much, by the operator's word; not part of the actual value
    WgHeld : REAL; // the two weights of the last weight question: what the dose had, what the scale says
    WgScale : REAL;
    WgOpen : REAL; // dosed by hand by the numbers of the valve, but the scale says otherwise: part of the question
    Used : REAL; // DOSE, kg that this dose took from the raw tank, set at its end
    UsedBy : INT; // where that number comes from: 0 the scale, 1 estimated from the level of the raw tank, 2 estimated from the time that the valves were open, 3 the same, and more has come through a valve that did not shut
    Actual : REAL; // kept, for the batch may close its report in the first pass after a power loss
    NoShut : BOOL; // DOSE: a dosing valve did not shut
    DecOpen : INT; // an entry that the batch report has not taken yet: 1, 2 the answer to the weight question, 3 ACCEPT, 4 broken off without an answer. Kept: a power loss in this very pass lost it
    Reason : INT := 1; // operator's reason for ACCEPT: 1 within customer's limits, 2 corrected by hand, 3 test, 4 other
END_VAR
VAR_IN_OUT
    Evt : FB_EVTS;
END_VAR
VAR_OUTPUT
    Entered : BOOL; // the state changed in this pass
    Started : BOOL; // START taken in this pass
    NewSet : BOOL; // new set values in this pass
    Accepted : BOOL; // ACCEPT taken in this pass
    Acked : BOOL; // the operator's ACK taken in this pass
    WeightDec : INT; // answer taken in this pass: 1 the material is in the vessel, 2 the scale is wrong
    LastNo : INT; // command refused in this pass x 100 + why, else 0
    Active : BOOL; // not IDLE
    Going : BOOL; // RUNNING or RESTARTING
    Held : BOOL;
    Safe : BOOL; // STOPPING to ABORTED: everything off
    Decision : INT; // 0 none, 1 under, 2 over tolerance, 3 held by a fault
    PowerBack : BOOL;
END_VAR
VAR_OUTPUT RETAIN
    State : INT;
    HoldCause : INT;
    AckNeeded : BOOL;
    PwrHeld : BOOL; // the controller was off in this hold: nothing goes on by itself, not even what a hold keeps running, until RESTART
    DoneFlag : BOOL; // the work is done (COMPLETE, or Keep and done)
    Refused : INT; // the last refused command x 100 + why
    RefCnt : DINT;
    Holds : INT; // since START
    HoldSec : LREAL;
    Alarms : INT;
    OpActs : INT;
    RunSec : LREAL; // since START
    IngAlarm : BOOL; // an -ing state ran into its limit of 10 s
    AccBy : INT; // the work was accepted by the operator as it was: his reason; 0 = no
END_VAR
VAR RETAIN
    aOk : ARRAY[1..3] OF REAL; // last good parameters
END_VAR
VAR
    xInit : BOOL;
    nOld : INT;
    nCmd : INT;
    nPr : INT;
    nOp : INT;
    nWhy : INT;
    k : INT;
    tIng : LREAL;
END_VAR
Started := FALSE;
NewSet := FALSE;
Accepted := FALSE;
Acked := FALSE;
WeightDec := 0;
Undecided := FALSE;
LastNo := 0;
F_FixL(ADR(HoldSec), 0.0, 1.0E9, 0.0);
F_FixL(ADR(RunSec), 0.0, 1.0E9, 0.0);
F_FixL(ADR(tIng), 0.0, 100.0, 0.0);
PowerBack := FALSE;
Guard();
IF State < 0 OR State > 9 THEN
    State := 9;
    AckNeeded := TRUE;
END_IF
nOld := State;
IF NOT xInit THEN // the controller was off
    xInit := TRUE;
    PwrHeld := PwrHeld OR (State >= 1 AND State <= 4);
    IF State = 3 THEN // its cause stays
        Evt.Put(Tm.MT, Src, 16, 0.0);
    END_IF
    IF State = 1 OR State = 2 OR State = 4 THEN
        State := 3;
        HoldCause := 7;
        AckNeeded := TRUE;
        Holds := Holds + 1;
        PowerBack := TRUE;
        Evt.Put(Tm.MT, Src, 16, 0.0);
    ELSIF State = 6 AND NOT Stay THEN
        State := 7;
    ELSIF State = 8 AND NOT Stay THEN
        State := 9;
    END_IF
    PrCmd := 0;
    OpCmd := 0;
END_IF

Decision := 0;
IF State = 1 THEN
    Decision := Ask;
ELSIF State = 3 AND CanAccept AND NOT AskWeight THEN
    Decision := 3;
END_IF

nPr := PrCmd; // taken once and cleared at once: a command that comes while this pass works waits for the next one
IF nPr <> 0 THEN
    PrCmd := 0;
END_IF
nOp := OpCmd;
IF nOp <> 0 THEN
    OpCmd := 0;
END_IF
FOR k := 1 TO 2 DO
    nCmd := SEL(k = 2, nPr, nOp);
    IF nCmd <> 0 THEN
        nWhy := 0;
        IF k = 2 AND InBatch AND (nCmd = 1 OR nCmd = 3 OR nCmd = 4 OR nCmd = 6) THEN
            nWhy := 10;
        ELSE
            CASE nCmd OF
                1:
                    IF State <> 0 THEN
                        nWhy := 1;
                    ELSIF NOT StartOk THEN
                        nWhy := StartWhy;
                    ELSE
                        State := 1;
                        Started := TRUE;
                        PwrHeld := FALSE;
                        HoldCause := 0;
                        AckNeeded := FALSE;
                        DoneFlag := FALSE;
                        AccBy := 0;
                        WgHand := 0.0;
                        WgAdd := 0.0;
                        WgOff := 0.0;
                        WgHeld := 0.0;
                        WgScale := 0.0;
                        Used := 0.0;
                        UsedBy := 0;
                        NoShut := FALSE;
                        DecOpen := 0;
                        IngAlarm := FALSE;
                        Holds := 0;
                        HoldSec := 0.0;
                        Alarms := 0;
                        OpActs := 0;
                        RunSec := 0.0;
                    END_IF
                2:
                    IF State = 1 OR State = 4 THEN
                        State := 2;
                        HoldCause := SEL(k = 2, 6, 5);
                    ELSE
                        nWhy := 1;
                    END_IF
                3:
                    IF State <> 3 THEN
                        nWhy := 1;
                    ELSIF RestartWhy > 0 THEN
                        nWhy := RestartWhy;
                    ELSE
                        State := 4;
                        AckNeeded := FALSE;
                        PwrHeld := FALSE;
                    END_IF
                4:
                    IF State >= 1 AND State <= 4 THEN
                        State := 6;
                    ELSE
                        nWhy := 1;
                    END_IF
                5:
                    IF State >= 1 AND State <= 6 AND State <> 5 THEN
                        State := 8;
                        AckNeeded := TRUE;
                    ELSE
                        nWhy := 1;
                    END_IF
                6:
                    IF State <> 5 AND State <> 7 AND State <> 9 THEN
                        nWhy := 1;
                    ELSIF AckNeeded THEN
                        nWhy := 11;
                    ELSE
                        State := 0;
                        HoldCause := 0;
                        DoneFlag := FALSE;
                    END_IF
                7:
                    AckNeeded := FALSE;
                    IngAlarm := FALSE;
                    Acked := Acked OR k = 2;
                8:
                    IF Decision = 0 THEN
                        nWhy := 1;
                    ELSIF AcceptWhy > 0 THEN
                        nWhy := AcceptWhy;
                    ELSE
                        State := 5;
                        Accepted := TRUE;
                        DecOpen := 3;
                        AccBy := MAX(Reason, 1);
                        AckNeeded := FALSE;
                        DoneFlag := TRUE;
                        Evt.Put(Tm.MT, Src, 8, INT_TO_REAL(10 + Reason));
                    END_IF
                9:
                    IF State = 1 THEN
                        NewSet := TRUE;
                        DoneFlag := FALSE;
                    ELSE
                        nWhy := 1;
                    END_IF
                10, 11:
                    IF State <> 3 OR NOT AskWeight OR WeightDec > 0 THEN
                        nWhy := 1;
                    ELSIF WeightWhy > 0 THEN
                        nWhy := WeightWhy;
                    ELSE
                        WeightDec := nCmd - 9;
                        DecOpen := WeightDec;
                    END_IF
            ELSE
                nWhy := 1;
            END_CASE
        END_IF
        IF nWhy > 0 THEN
            Refused := LIMIT(0, nCmd, 99) * 100 + nWhy;
            LastNo := Refused;
            RefCnt := RefCnt + 1;
            Evt.Put(Tm.MT, Src, 2, INT_TO_REAL(Refused));
        ELSIF k = 2 AND nCmd <> 1 THEN
            OpActs := OpActs + 1;
        END_IF
    END_IF
END_FOR

// what the phase itself asks for; a fault goes before "done"
IF (State = 1 OR State = 4) AND FaultReq > 0 AND NOT Started THEN
    State := 2;
    HoldCause := FaultReq;
    AckNeeded := TRUE;
    Alarms := Alarms + 1;
    Evt.Put(Tm.MT, Src, 3, INT_TO_REAL(FaultReq));
ELSIF State = 1 AND SelfStop AND NOT Started THEN
    State := 6;
    HoldCause := 8;
    AckNeeded := TRUE;
    Alarms := Alarms + 1;
    Evt.Put(Tm.MT, Src, 3, 8.0);
ELSIF State = 1 AND WorkDone AND NOT Started AND NOT NewSet THEN
    DoneFlag := TRUE;
    IF NOT Keep THEN
        State := 5;
    END_IF
END_IF

// the -ing states end when their action is done, or after 10 s with an alarm
IF State = nOld AND (State = 2 OR State = 4 OR State = 6 OR State = 8) THEN
    tIng := MIN(tIng + Tm.TS, 50.0); // it stays there: started again, its alarm came every 100 s
    IF tIng >= 9.9995 AND tIng < 9.9995 + Tm.TS THEN // once
        IngAlarm := TRUE;
        Alarms := Alarms + 1;
        AckNeeded := AckNeeded OR State <> 4;
        Evt.Put(Tm.MT, Src, 4, INT_TO_REAL(State));
    END_IF
    CASE State OF
        2:
            IF HoldDone OR tIng >= 9.9995 THEN
                State := 3;
            END_IF
        4:
            IF RestartDone THEN
                State := 1;
                HoldCause := 0;
            ELSIF tIng >= 9.9995 THEN // it did not come back: held again, never on by itself
                State := 3;
                HoldCause := 8;
                AckNeeded := TRUE;
            END_IF
        6:
            IF StopDone OR (tIng >= 9.9995 AND NOT Stay) THEN
                State := 7;
            END_IF
        8:
            IF AbortDone OR (tIng >= 9.9995 AND NOT Stay) THEN
                State := 9;
            END_IF
    END_CASE
ELSE
    tIng := 0.0;
END_IF
Entered := State <> nOld;
IF Entered THEN
    Evt.Put(Tm.MT, Src, 1, INT_TO_REAL(State));
    IF State = 2 THEN
        Holds := Holds + 1;
    END_IF
END_IF
Active := State <> 0;
Going := State = 1 OR State = 4;
Held := State = 3;
Safe := State >= 6;
IF State >= 1 AND State <= 4 THEN
    RunSec := RunSec + Tm.TS;
    IF State = 2 OR State = 3 THEN
        HoldSec := HoldSec + Tm.TS;
    END_IF
END_IF
// Counts an alarm that does not hold the phase; the phase logs it itself
METHOD Warn
Alarms := Alarms + 1;
END_METHOD
// A fault that comes while the phase does not run: it wants to be acknowledged, and if the phase is held, its cause counts from now on. The phase
// logs it itself. RUNNING and RESTARTING take their faults from FaultReq
METHOD Raise
VAR_INPUT
    N : INT;
END_VAR
IF State = 2 OR State = 3 THEN
    HoldCause := N;
END_IF
IF State <> 1 AND State <> 4 THEN
    AckNeeded := TRUE;
    Alarms := Alarms + 1;
END_IF
END_METHOD
// Parameters that are no number go back to the last good one; frozen ones too. A phase calls it before it looks at P1 to P3.
METHOD Guard
VAR
    t1 : REAL;
    t2 : REAL;
    t3 : REAL;
END_VAR
t1 := P1;
t2 := P2;
t3 := P3;
IF State = 0 OR Live THEN
    aOk[1] := F_Num(t1, aOk[1]);
    aOk[2] := F_Num(t2, aOk[2]);
    aOk[3] := F_Num(t3, aOk[3]);
END_IF
F_Fix(ADR(aOk[1]), -1.0E9, 1.0E9, 0.0);
F_Fix(ADR(aOk[2]), -1.0E9, 1.0E9, 0.0);
F_Fix(ADR(aOk[3]), -1.0E9, 1.0E9, 0.0);
F_Fix(ADR(WgHand), -1.0E5, 1.0E5, 0.0);
F_Fix(ADR(WgAdd), -1.0E5, 1.0E5, 0.0);
F_Fix(ADR(WgOff), -1.0E5, 1.0E5, 0.0);
F_Fix(ADR(WgHeld), -1.0E5, 1.0E5, 0.0);
F_Fix(ADR(WgScale), -1.0E5, 1.0E5, 0.0);
F_Fix(ADR(WgOpen), -1.0E5, 1.0E5, 0.0);
F_Fix(ADR(Used), 0.0, 1.0E5, 0.0);
IF DecOpen < 0 OR DecOpen > 4 OR State = 0 THEN // put away: an answer from a run without a batch belongs into no later report
    DecOpen := 0;
END_IF
F_Back(ADR(P1), t1, aOk[1]);
F_Back(ADR(P2), t2, aOk[2]);
F_Back(ADR(P3), t3, aOk[3]);
END_METHOD
END_FUNCTION_BLOCK
