// TRANSFER: P1 destination, 1 or 2. Waits for the route, opens outlet and route valve, starts the pump 5 s after both are open, pumps to less than 5 kg
// and 20 s on. The product of an aborted or stopped batch needs a release of its own, for there is no way but to a product tank. Dry run: the weight falls less than 15 kg in 15 s. Hold: pump off, then the valves. Chart: SEQ_Transfer.
FUNCTION_BLOCK FB_TRANSFER
VAR_INPUT
    F1o : BOOL; // limit switches of the route valves
    F1c : BOOL;
    F2o : BOOL;
    F2c : BOOL;
    PmpRun : BOOL;
    L1Ma : REAL;
    L2Ma : REAL;
    Kg : REAL;
    KgBad : BOOL;
    OutOpen : BOOL; // the outlet is proven open
    OutShut : BOOL;
    OutFault : BOOL;
    RouteMine : BOOL;
    RetShut : BOOL; // the CIP return is proven closed and not commanded
    Soiled : BOOL; // cleaning liquid in the vessel: nothing goes to a product tank
    CipOn : BOOL;
    CipBusy : BOOL; // a CIP is at work: the TRANSFER may wait for the route
    DoseOn : BOOL;
    Reject : BOOL; // product of a batch that was broken off is in the vessel
    OpRelease : BOOL; // operator: it may go to a product tank; cleared by the block
    InBatch : BOOL;
    Owned : BOOL; // a batch works: the devices stay in Auto, also outside of this phase
    Tm : ST_Time;
END_VAR
VAR_IN_OUT
    Evt : FB_EVTS;
END_VAR
VAR_OUTPUT
    RouteReq : BOOL;
    OutWant : BOOL; // open the vessel's outlet
    Waiting : BOOL; // route busy
    Ready : BOOL;
    Shut : BOOL; // both route valves closed and not commanded
    Room1 : REAL; // kg that still fit
    Room2 : REAL;
END_VAR
VAR_INPUT // blocks with operator pins: as inputs the pages can write them
    Ph : FB_PHASE;
    XvP1 : LibValve;
    XvP2 : LibValve;
    Pmp : LibMotor := (MaxStarts := 0, FbTime := 3.0);
END_VAR
VAR
    Seq : SEQ_Transfer;
    nSteps : DINT := 1; // the active steps of the chart after its last call, a bit each
    xChart : BOOL; // a client has written them
    L1 : LibAnalog := (EuHi := 3300.0, Unit := 'kg', LimHH := 2950.0, LimH := 2800.0, LimL := -10.0, LimLL := -20.0, Hyst := 10.0);
    L2 : LibAnalog := (EuHi := 3300.0, Unit := 'kg', LimHH := 2950.0, LimH := 2800.0, LimL := -10.0, LimLL := -20.0, Hyst := 10.0);
    fb1o : FB_SURE; // limit switches of the route valves
    fb1c : FB_SURE;
    fb2o : FB_SURE;
    fb2c : FB_SURE;
    Own1 : FB_OWN;
    Own2 : FB_OWN;
    OwnP : FB_OWN;
    nWhy : INT;
    nFault : INT;
    xFull1 : BOOL; // the product tank is at its high-high level, or nobody knows
    xFull2 : BOOL;
    xOpen : BOOL;
    xDev : BOOL;
    rOld : REAL;
    tWin : LREAL;
    xDry : BOOL;
    tDry : LREAL; // s that the pump stays locked after a dry run
    xAuto : BOOL;
    tIdle : LREAL; // s in a pumping step without the pump
    xRouteOpen : BOOL;
    xLock : BOOL;
END_VAR
VAR_OUTPUT RETAIN
    Released : BOOL;
END_VAR
VAR RETAIN
    xSet : BOOL; // the first values of retained pins are set
END_VAR
IF NOT xSet THEN
    xSet := TRUE;
    Ph.P1 := 1.0;
    Pmp.OpMode := 2;
END_IF
Ph.Guard();
// OPC UA serves the flags of the steps too. Others active than after the last call: a client has written them. The chart starts again, the phase is held for it (cause 15)
xChart := Steps() <> nSteps;
IF xChart THEN
    Seq := ChartStart.Transfer;
END_IF
IF OpRelease THEN
    OpRelease := FALSE;
    IF Reject AND NOT Released THEN
        Released := TRUE;
        Evt.Put(Tm.MT, CFG.phTransfer, 23, Kg);
    END_IF
END_IF
Released := Released AND Reject;
xLock := Reject AND NOT Released;
F_Fix(ADR(Seq.rTime), 0.0, 1.0E9, 0.0);
F_Fix(ADR(rOld), -1.0E5, 1.0E5, 0.0);
F_FixL(ADR(tWin), 0.0, 1.0E6, 0.0);
F_AnaPins(A := L1, Hi_ := 3300.0, Filt := 2.0, HH := 2950.0, H := 2800.0, L := -10.0, LL := -20.0, Hy := 10.0);
F_AnaPins(A := L2, Hi_ := 3300.0, Filt := 2.0, HH := 2950.0, H := 2800.0, L := -10.0, LL := -20.0, Hy := 10.0);
L1(Raw := L1Ma, TS := Tm.TS);
L2(Raw := L2Ma, TS := Tm.TS);
xFull1 := L1.AlmHH OR L1.Bad;
xFull2 := L2.AlmHH OR L2.Bad;
Room1 := 3000.0 - L1.Pv;
Room2 := 3000.0 - L2.Pv;
xDev := XvP1.Fault OR XvP2.Fault OR Pmp.Fault OR Pmp.Tripped OR OutFault OR KgBad OR L1.Bad OR L2.Bad;
Ready := NOT xDev AND XvP1.OpMode = 2 AND XvP2.OpMode = 2 AND Pmp.OpMode = 2;
nWhy := 0;
IF Ph.P1 <> 1.0 AND Ph.P1 <> 2.0 THEN
    nWhy := 13;
ELSIF (Soiled OR NOT RetShut) AND NOT CipBusy THEN // return valve open by hand: the product would go there
    nWhy := 8;
ELSIF xLock THEN
    nWhy := 20;
ELSIF DoseOn THEN
    nWhy := 4;
ELSIF NOT Ready THEN
    nWhy := 12;
ELSIF SEL(Ph.P1 = 1.0, Room2, Room1) < Kg * 1.05 THEN
    nWhy := 6;
END_IF
fb1o(X := F1o, Stay := XvP1.OpenCmd, TS := Tm.TS);
fb2o(X := F2o, Stay := XvP2.OpenCmd, TS := Tm.TS);
fb1c(X := F1c, Stay := NOT XvP1.OpenCmd, TS := Tm.TS);
fb2c(X := F2c, Stay := NOT XvP2.OpenCmd, TS := Tm.TS);
xRouteOpen := SEL(Ph.P1 = 1.0, fb2o.Q, fb1o.Q);
// dry run: looked at every 15 s of pumping, by hand and in a hold too; there the vessel may not be empty either. It stands for 3 s: the pump is off by then
tDry := MAX(tDry - Tm.TS, 0.0);
xDry := FALSE;
xAuto := Ph.Going AND (Seq.nStep = 4 OR Seq.nStep = 5);
IF PmpRun AND Seq.nStep <> 5 THEN
    tWin := tWin + Tm.TS;
    IF tWin >= 15.0 THEN
        xDry := Kg > rOld - 15.0 AND (Kg >= 5.0 OR NOT xAuto);
        IF xDry THEN
            tDry := 3.0;
        END_IF
        rOld := Kg;
        tWin := 0.0;
    END_IF
ELSE
    rOld := Kg;
    tWin := 0.0;
END_IF
F_FixL(ADR(tDry), 0.0, 3.0, 0.0);
F_FixL(ADR(tIdle), 0.0, 1.0E6, 0.0);
tIdle := SEL((Seq.nStep = 4 OR Seq.nStep = 5) AND NOT PmpRun, 0.0, tIdle + Tm.TS);
nFault := 0;
IF xChart THEN
    nFault := 15;
ELSIF xDev THEN
    nFault := SEL(KgBad, 4, 3);
ELSIF xDry AND xAuto THEN
    nFault := 9;
ELSIF DoseOn THEN
    nFault := 8;
ELSIF NOT RetShut AND Seq.nStep >= 3 AND Seq.nStep <= 5 THEN // in step 2 the return of a CIP that has just ended may still be closing
    nFault := 8;
ELSIF Seq.nStep >= 2 AND Seq.nStep <= 5 AND SEL(Ph.P1 = 1.0, xFull2, xFull1) THEN // somebody else fills it too
    nFault := 17;
ELSIF tIdle >= 10.0 OR (Seq.nStep = 2 AND Seq.rTime >= 20.0) THEN // a valve does not open: 8 s of travel and a reserve
    nFault := 1;
END_IF
Ph(Src := CFG.phTransfer, InBatch := InBatch, StartOk := nWhy = 0, StartWhy := nWhy, FaultReq := nFault, WorkDone := Seq.nStep = 9, HoldDone := NOT PmpRun AND OutShut,
    RestartDone := (Seq.nStep >= 3 AND Seq.nStep <= 6) OR Seq.nStep = 9, StopDone := NOT PmpRun AND OutShut, AbortDone := NOT PmpRun AND OutShut, SelfStop := FALSE, Stay := FALSE, Ask := 0, CanAccept := FALSE, AcceptWhy := 0, RestartWhy := 0, AskWeight := FALSE, WeightWhy := 0, Live := FALSE, Keep := FALSE, Tm := Tm, Evt := Evt);
Seq(xGo := Ph.Going, xStop := Ph.State = 2 OR Ph.State = 3, xOff := NOT Ph.Going AND Ph.State <> 2 AND Ph.State <> 3, xRoute := RouteMine, xOpened := OutOpen AND xRouteOpen,
    xEmpty := Kg < 5.0, xPmpOff := NOT PmpRun, xShut := OutShut AND Shut, TS := Tm.TS);
nSteps := Steps();
Ph.StepNo := Seq.nStep;
RouteReq := Ph.State >= 1 AND Ph.State <= 4 OR Ph.State = 6 OR Ph.State = 8;
Waiting := Seq.nStep = 1 AND NOT RouteMine;

xOpen := RouteMine AND ((Ph.Going AND Seq.nStep >= 2 AND Seq.nStep <= 5) OR (Ph.State = 2 AND PmpRun)); // on a hold the valves wait for the pump
OutWant := xOpen;
Own1(Active := Ph.Active OR Owned, Held := Ph.Held, Mode := XvP1.OpMode, Want := XvP1.OpOpen, Healthy := NOT xFull1 AND RetShut AND NOT Soiled AND NOT xLock, Dev := CFG.dvRoute1, MT := Tm.MT, Evt := Evt);
IF Own1.Lock THEN
    XvP1.OpMode := Own1.Q;
END_IF
Own2(Active := Ph.Active OR Owned, Held := Ph.Held, Mode := XvP2.OpMode, Want := XvP2.OpOpen, Healthy := NOT xFull2 AND RetShut AND NOT Soiled AND NOT xLock, Dev := CFG.dvRoute2, MT := Tm.MT, Evt := Evt);
IF Own2.Lock THEN
    XvP2.OpMode := Own2.Q;
END_IF
F_VlvPins(V := XvP1, Trav := 15.0);
F_VlvPins(V := XvP2, Trav := 15.0);
XvP1(AutoCmd := xOpen AND Ph.P1 = 1.0, ZSO := F1o, ZSC := F1c, Ilk1 := RetShut, Ilk2 := NOT Soiled AND NOT xLock, Ilk3 := NOT xFull1, TS := Tm.TS);
XvP2(AutoCmd := xOpen AND Ph.P1 = 2.0, ZSO := F2o, ZSC := F2c, Ilk1 := RetShut, Ilk2 := NOT Soiled AND NOT xLock, Ilk3 := NOT xFull2, TS := Tm.TS);
Shut := fb1c.Q AND fb2c.Q AND NOT XvP1.OpenCmd AND NOT XvP2.OpenCmd;
OwnP(Active := Ph.Active OR Owned, Held := Ph.Held, Mode := Pmp.OpMode, Want := Pmp.OpStart, Healthy := OutOpen AND (fb1o.Q OR fb2o.Q) AND tDry <= 0.0 AND (fb1c.Q OR NOT xFull1) AND (fb2c.Q OR NOT xFull2), Dev := CFG.dvPump, MT := Tm.MT, Evt := Evt);
IF OwnP.Lock THEN
    Pmp.OpMode := OwnP.Q;
END_IF
F_MotPins(M := Pmp);
Pmp(AutoCmd := Ph.State = 1 AND (Seq.nStep = 4 OR Seq.nStep = 5), RunFb := PmpRun, OvlOk := TRUE, PrcIlk1 := OutOpen AND (fb1o.Q OR fb2o.Q), PrcIlk2 := tDry <= 0.0, PrcIlk3 := (fb1c.Q OR NOT xFull1) AND (fb2c.Q OR NOT xFull2), TS := Tm.TS);
Ph.Target := 5.0;
Ph.Actual := Kg;
Ph.Remain := MAX(Kg - 5.0, 0.0);

METHOD PRIVATE Steps : DINT // the active steps of the chart as one number, a bit each
Steps := BOOL_TO_DINT(Seq.Idle._x)
    + 2 * BOOL_TO_DINT(Seq.WaitRoute._x)
    + 4 * BOOL_TO_DINT(Seq.Open._x)
    + 8 * BOOL_TO_DINT(Seq.PumpDelay._x)
    + 16 * BOOL_TO_DINT(Seq.Pumping._x)
    + 32 * BOOL_TO_DINT(Seq.RunOn._x)
    + 64 * BOOL_TO_DINT(Seq.Shutting._x)
    + 128 * BOOL_TO_DINT(Seq.PumpOff._x)
    + 256 * BOOL_TO_DINT(Seq.Holding._x)
    + 512 * BOOL_TO_DINT(Seq.Finished._x);
END_METHOD
END_FUNCTION_BLOCK
