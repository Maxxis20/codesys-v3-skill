// One step of the cleaning (cip.json)
TYPE ST_CipStep :
STRUCT
    Medium : INT; // 0 none, 1 water, 2 caustic, 3 acid
    Sup : REAL; // degC
    Secs : REAL; // counted time
    RetMin : REAL; // the time counts while the return is this warm
    CondMax : REAL; // mS/cm at the end, 0 = not asked
    MaxSecs : REAL;
END_STRUCT
END_TYPE

// CIP: cleaning of the vessel. P1 = 1: with the acid step. Chart: SEQ_Cip. A hold stops the supply, the return empties the vessel, the time stands;
// held longer than 10 min the step starts again (contact lost). RETAIN: step and its times, so it goes on after a power loss.
FUNCTION_BLOCK FB_CIP
VAR_INPUT
    SupO : BOOL;
    SupC : BOOL;
    SupRun : BOOL;
    RetOp : BOOL;
    RetCl : BOOL;
    RetRun : BOOL;
    CtMa : REAL;
    TrMa : REAL;
    Kg : REAL;
    KgBad : BOOL;
    OutOpen : BOOL;
    OutShut : BOOL;
    OutFault : BOOL;
    RouteMine : BOOL;
    RouteTrf : BOOL; // the TRANSFER has the outlet
    Soiled : BOOL; // cleaning liquid of a broken off CIP is still in the vessel
    OffSecs : LREAL; // s that the controller was off, once after its start
    ProdShut : BOOL; // both product routes proven closed and not commanded
    DoseOn : BOOL;
    ClockOk : BOOL; // the wall clock is known, so OffSecs has come
    Batch : BOOL; // a batch is active
    Owned : BOOL; // its devices stay in Auto
    Tm : ST_Time;
END_VAR
VAR_IN_OUT
    Evt : FB_EVTS;
END_VAR
VAR_OUTPUT
    RouteReq : BOOL;
    OutWant : BOOL;
    RetShut : BOOL;
    CipOn : BOOL; // cleaning liquid may be about: no dosing
    Ready : BOOL;
    Medium : INT;
    MedT : REAL;
    Finished : BOOL; // pulse: the vessel is clean
END_VAR
VAR_OUTPUT RETAIN
    nAt : INT; // step in work, 1..6, 0 = none yet
    rCnt : LREAL; // s that count
    rIn : LREAL; // s in the step
    rHeldS : LREAL; // s of this hold
END_VAR
VAR_INPUT // blocks with operator pins: as inputs the pages can write them
    Ph : FB_PHASE;
    XvS : LibValve;
    XvR : LibValve;
    PmpS : LibMotor := (MaxStarts := 0, FbTime := 3.0);
    PmpR : LibMotor := (MaxStarts := 0, FbTime := 3.0);
END_VAR
VAR
    Seq : SEQ_Cip;
    nSteps : DINT := 1; // the active steps of the chart after its last call, a bit each
    xChart : BOOL; // a client has written them
    Ct : LibAnalog := (Unit := 'mS/cm', FiltT := 0.0, LimHH := 95.0, LimH := 90.0, LimL := -1.0, LimLL := -2.0, Hyst := 0.1);
    Tr : LibAnalog := (Unit := 'degC', FiltT := 0.0, LimHH := 95.0, LimH := 90.0, LimL := -1.0, LimLL := -2.0);
    fbSo : FB_SURE; // limit switches of supply and return, running feedback of the return pump
    fbSc : FB_SURE;
    fbRo : FB_SURE;
    fbRc : FB_SURE;
    fbRun : FB_SURE;
    OwnVS : FB_OWN;
    OwnVR : FB_OWN;
    OwnPS : FB_OWN;
    OwnPR : FB_OWN;
    Par : ST_CipStep;
    nWhy : INT;
    nFault : INT;
    xDev : BOOL;
    xSup : BOOL;
    xRet : BOOL;
    xDevOld : BOOL;
    xWet : BOOL;
    xRetFree : BOOL; // the return may be opened
    xUnknown : BOOL; // nobody knows how long the controller was off
END_VAR
VAR RETAIN
    xSet : BOOL; // the first values of retained pins are set
END_VAR
IF NOT xSet THEN
    xSet := TRUE;
    PmpS.OpMode := 2;
    PmpR.OpMode := 2;
END_IF
Ph.Guard();
// OPC UA serves the flags of the steps too. Others active than after the last call: a client has written them. The chart starts again, the phase is held for it (cause 15)
xChart := Steps() <> nSteps;
IF xChart THEN
    Seq := ChartStart.Cip;
END_IF
F_Fix(ADR(Seq.rTime), 0.0, 1.0E9, 0.0);
F_FixL(ADR(rCnt), 0.0, 1.0E6, 0.0);
F_FixL(ADR(rIn), 0.0, 1.0E6, 0.0);
F_FixL(ADR(rHeldS), 0.0, 1.0E8, 1.0E6); // spoiled: nobody knows how long, so the step again
F_AnaPins(A := Ct, Hi_ := 100.0, Filt := 0.0, HH := 95.0, H := 90.0, L := -1.0, LL := -2.0, Hy := 0.1);
F_AnaPins(A := Tr, Hi_ := 100.0, Filt := 0.0, HH := 95.0, H := 90.0, L := -1.0, LL := -2.0, Hy := 1.0);
Ct(Raw := CtMa, TS := Tm.TS);
Tr(Raw := TrMa, TS := Tm.TS);
fbSo(X := SupO, Stay := XvS.OpenCmd, TS := Tm.TS);
fbSc(X := SupC, Stay := NOT XvS.OpenCmd, TS := Tm.TS);
fbRo(X := RetOp, Stay := XvR.OpenCmd, TS := Tm.TS);
fbRc(X := RetCl, Stay := NOT XvR.OpenCmd, TS := Tm.TS);
fbRun(X := RetRun, Stay := PmpR.RunCmd, TS := Tm.TS);
Finished := FALSE;
xDev := XvS.Fault OR XvR.Fault OR PmpS.Fault OR PmpS.Tripped OR PmpR.Fault OR PmpR.Tripped OR OutFault OR KgBad OR Ct.Bad OR Tr.Bad;
Ready := NOT xDev AND XvS.OpMode = 2 AND XvR.OpMode = 2 AND PmpS.OpMode = 2 AND PmpR.OpMode = 2;
nWhy := 0;
IF Batch THEN
    nWhy := 10;
ELSIF DoseOn THEN
    nWhy := 4;
ELSIF Kg >= 5.0 AND NOT (Soiled AND Kg < 100.0) THEN // the rest of a broken off CIP leaves by the next one; more than that is no rest of a CIP
    nWhy := 7;
ELSIF NOT Ready THEN
    nWhy := 12;
ELSIF Ph.P1 <> 0.0 AND Ph.P1 <> 1.0 THEN
    nWhy := 13;
END_IF
nAt := LIMIT(0, nAt, 6);
Par := CFG.aCip[LIMIT(1, nAt, 6)];
nFault := 0;
IF xChart THEN
    nFault := 15;
ELSIF xDev THEN
    nFault := 4;
ELSIF Kg > 50.0 THEN
    nFault := 11;
ELSIF Ph.State = 1 AND nAt > 0 AND rIn >= Par.MaxSecs THEN
    nFault := 1;
END_IF
xUnknown := Ph.PwrHeld AND NOT ClockOk; // before the call: a RESTART clears PwrHeld
Ph(Src := CFG.phCip, InBatch := FALSE, StartOk := nWhy = 0, StartWhy := nWhy, FaultReq := nFault, WorkDone := Seq.nStep = 8, HoldDone := NOT SupRun AND SupC,
    RestartDone := Seq.nStep >= 1 AND Seq.nStep <= 8, StopDone := NOT SupRun AND NOT RetRun AND SupC AND RetCl, AbortDone := NOT SupRun AND NOT RetRun AND SupC AND RetCl,
    SelfStop := FALSE, Stay := FALSE, Ask := 0, CanAccept := FALSE, AcceptWhy := 0, RestartWhy := 0, AskWeight := FALSE, WeightWhy := 0, Live := FALSE, Keep := FALSE, Tm := Tm, Evt := Evt);
IF xDev AND NOT xDevOld AND (Ph.State = 2 OR Ph.State = 3) AND Ph.HoldCause <> 4 THEN // a fault in a hold: when it is gone the return must not start by itself
    Ph.Raise(4);
    Evt.Put(Tm.MT, CFG.phCip, 3, 4.0);
END_IF
xDevOld := xDev;
IF Ph.Started THEN
    nAt := 0;
    rCnt := 0.0;
    rIn := 0.0;
    rHeldS := 0.0;
END_IF
IF Ph.PwrHeld THEN // else it began after the start of the controller
    rHeldS := rHeldS + MAX(OffSecs, 0.0);
END_IF
IF Ph.State = 2 OR Ph.State = 3 THEN
    rHeldS := rHeldS + Tm.TS;
ELSIF Ph.State = 4 AND Ph.Entered THEN
    IF rHeldS > 600.0 OR xUnknown OR rIn >= Par.MaxSecs THEN // contact lost, or it ran into its limit: the step again
        rCnt := 0.0;
        rIn := 0.0;
    END_IF
    rHeldS := 0.0;
END_IF
Seq(xGo := Ph.Going, xStop := Ph.State = 2 OR Ph.State = 3, xOff := NOT Ph.Going AND Ph.State <> 2 AND Ph.State <> 3, xRoute := RouteMine, nAt := nAt, xAcid := Ph.P1 = 1.0,
    TS := Tm.TS, xDone := Ph.State = 1 AND (Par.Medium > 0 OR Kg < 5.0) AND rCnt >= Par.Secs AND (Par.CondMax <= 0.0 OR Ct.Pv < Par.CondMax));
nSteps := Steps();
IF Seq.nStep >= 2 AND Seq.nStep <= 7 AND Seq.nStep - 1 <> nAt THEN
    nAt := Seq.nStep - 1;
    rCnt := 0.0;
    rIn := 0.0;
    Par := CFG.aCip[nAt];
ELSIF Ph.State = 1 AND Seq.nStep >= 2 AND Seq.nStep <= 7 THEN
    rIn := rIn + Tm.TS;
    IF (Par.Medium = 0 OR SupRun) AND Tr.Pv >= Par.RetMin AND RetRun THEN
        rCnt := rCnt + Tm.TS;
    END_IF
END_IF
Finished := Ph.Entered AND Ph.State = 5; // not the step of the chart: a HOLD in that very pass took the clean vessel away again
Ph.StepNo := Seq.nStep;
RouteReq := (Ph.State >= 1 AND Ph.State <= 4) OR Ph.State = 6 OR Ph.State = 8;

xRet := RouteMine AND ((Ph.Going AND Seq.nStep >= 2 AND Seq.nStep <= 7) OR ((Ph.State = 2 OR Ph.State = 3) AND Ph.HoldCause <> 7 AND Ph.HoldCause <> 4 AND NOT Ph.PwrHeld AND Kg > 1.0));
xSup := Ph.State = 1 AND RouteMine AND Seq.nStep >= 2 AND Seq.nStep <= 6 AND fbRun.Q;
OutWant := xRet;
Medium := SEL(Ph.State = 1 AND Seq.nStep >= 2 AND Seq.nStep <= 6, 0, Par.Medium);
MedT := Par.Sup;
xRetFree := NOT Batch AND NOT RouteTrf AND (Ph.Active OR Soiled OR Kg < 5.0); // else it is product that would leave through the return
OwnVR(Active := Ph.Active OR Owned, Held := Ph.Held, Mode := XvR.OpMode, Want := XvR.OpOpen, Healthy := ProdShut AND xRetFree, Dev := CFG.dvCipRet, MT := Tm.MT, Evt := Evt);
IF OwnVR.Lock THEN
    XvR.OpMode := OwnVR.Q;
END_IF
F_VlvPins(V := XvR, Trav := 15.0);
XvR(AutoCmd := xRet, ZSO := RetOp, ZSC := RetCl, Ilk1 := ProdShut, Ilk2 := xRetFree, TS := Tm.TS);
RetShut := fbRc.Q AND NOT XvR.OpenCmd;
xWet := Ph.Going OR (Kg > 1.0 AND NOT KgBad); // a cleaning runs it with little in the vessel; by hand an empty one runs it dry
OwnPR(Active := Ph.Active OR Owned, Held := Ph.Held, Mode := PmpR.OpMode, Want := PmpR.OpStart, Healthy := OutOpen AND fbRo.Q AND xWet, Dev := CFG.dvCipRetPump, MT := Tm.MT, Evt := Evt);
IF OwnPR.Lock THEN
    PmpR.OpMode := OwnPR.Q;
END_IF
F_MotPins(M := PmpR);
PmpR(AutoCmd := xRet, RunFb := RetRun, OvlOk := TRUE, PrcIlk1 := OutOpen AND fbRo.Q, PrcIlk2 := xWet, TS := Tm.TS);
OwnVS(Active := Ph.Active OR Owned, Held := Ph.Held, Mode := XvS.OpMode, Want := XvS.OpOpen, Healthy := NOT DoseOn AND NOT Batch AND NOT RouteTrf AND ProdShut, Dev := CFG.dvCipSup, MT := Tm.MT, Evt := Evt);
IF OwnVS.Lock THEN
    XvS.OpMode := OwnVS.Q;
END_IF
F_VlvPins(V := XvS, Trav := 15.0);
XvS(AutoCmd := xSup, ZSO := SupO, ZSC := SupC, Ilk1 := NOT DoseOn, Ilk2 := NOT Batch, Ilk3 := NOT RouteTrf, Ilk4 := ProdShut, TS := Tm.TS);
OwnPS(Active := Ph.Active OR Owned, Held := Ph.Held, Mode := PmpS.OpMode, Want := PmpS.OpStart, Healthy := fbSo.Q AND Kg < 50.0 AND NOT KgBad, Dev := CFG.dvCipSupPump, MT := Tm.MT, Evt := Evt);
IF OwnPS.Lock THEN
    PmpS.OpMode := OwnPS.Q;
END_IF
F_MotPins(M := PmpS);
PmpS(AutoCmd := xSup, RunFb := SupRun, OvlOk := TRUE, PrcIlk1 := fbSo.Q, PrcIlk2 := Kg < 50.0 AND NOT KgBad, TS := Tm.TS);
CipOn := (Ph.Active AND Ph.State <> 5) OR NOT fbSc.Q OR XvS.OpenCmd OR NOT RetShut;
Ph.Target := Par.Secs;
Ph.Actual := LREAL_TO_REAL(rCnt);
Ph.Remain := LREAL_TO_REAL(MAX(Par.Secs - rCnt, 0.0));

METHOD PRIVATE Steps : DINT // the active steps of the chart as one number, a bit each
Steps := BOOL_TO_DINT(Seq.Idle._x)
    + 2 * BOOL_TO_DINT(Seq.WaitRoute._x)
    + 4 * BOOL_TO_DINT(Seq.PreRinse._x)
    + 8 * BOOL_TO_DINT(Seq.Caustic._x)
    + 16 * BOOL_TO_DINT(Seq.Rinse._x)
    + 32 * BOOL_TO_DINT(Seq.Acid._x)
    + 64 * BOOL_TO_DINT(Seq.FinalRinse._x)
    + 128 * BOOL_TO_DINT(Seq.Drain._x)
    + 256 * BOOL_TO_DINT(Seq.Finished._x)
    + 512 * BOOL_TO_DINT(Seq.Holding._x);
END_METHOD
END_FUNCTION_BLOCK
