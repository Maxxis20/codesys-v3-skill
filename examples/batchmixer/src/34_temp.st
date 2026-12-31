// TEMP: P1 set value degC, P2 ramp K/min, P3 soak in minutes. One PI controller (LibPid) in split range: output 0..100 %, 50 % = nothing; U = -100..+100:
// below -5 cooling, above +5 heating, between them both closed. Chart: SEQ_Temp.
// Never heating and cooling together: heating counts as open while the shut-off AND the control valve are open, by command or feedback; each side
// is interlocked on the other in every mode, and a change-over waits until the other side has been closed for 5 s.
// Heating needs the agitator at 20 %. Over-temperature: alarm 5 K above the set value in use; trip at 95 degC, latched, without the controller: heating
// shut, cooling opens when heating is proven closed, the phase holds. NOT a safety function: a real vessel has a limiter of its own.
FUNCTION_BLOCK FB_TEMP
VAR_INPUT
    TtMa : REAL;
    StZso : BOOL;
    StZsc : BOOL;
    HeatFb : REAL;
    CoolFb : REAL;
    AgOk : BOOL; // agitator at 20 % or more
    InBatch : BOOL;
    Owned : BOOL; // a batch works: the devices stay in Auto, also outside of this phase
    Tm : ST_Time;
END_VAR
VAR_IN_OUT
    Evt : FB_EVTS;
END_VAR
VAR_OUTPUT
    Ready : BOOL;
    U : REAL; // -100 cooling .. +100 heating
    HeatOpen : BOOL;
    CoolOpen : BOOL;
    Hot : BOOL; // alarm: 5 K above the set value in use
    Ctl : BOOL; // the controller works
END_VAR
VAR_OUTPUT RETAIN
    Trip : BOOL; // latched; acknowledge the phase below 90 degC
    SpU : REAL := 20.0; // set value in use
    rSoak : LREAL; // s of the soak that count
    xWasDone : BOOL;
END_VAR
VAR_INPUT // blocks with operator pins: as inputs the pages can write them
    Ph : FB_PHASE;
    Tt : LibAnalog := (EuHi := 150.0, Unit := 'degC', FiltT := 0.0, LimHH := 95.0, LimH := 90.0, LimL := 2.0, LimLL := 1.0);
    Tic : LibPid := (Dir := FALSE, SpLo := 0.0, SpHi := 95.0, SpRate := 0.0, SafeOut := 50.0, DevDly := 600.0); // fixed ones; Kp and Ti belong to the operator
    TcvC : FB_CTLVALVE;
    TcvH : FB_CTLVALVE;
    XvSt : LibValve;
END_VAR
VAR
    Seq : SEQ_Temp;
    nSteps : DINT := 1; // the active steps of the chart after its last call, a bit each
    xChart : BOOL; // a client has written them
    OwnC : FB_OWN;
    OwnH : FB_OWN;
    OwnS : FB_OWN;
    fbCSure : FB_SURE; // both control valves and the shut-off by their feedback at the closed position
    fbHSure : FB_SURE;
    fbSSure : FB_SURE;
    n : INT;
    xFree : BOOL; // the controller is let go
    xAim : BOOL; // the pass before tracked with the set value of this start
    rStand : REAL; // the temperature that a wrong reading cannot move
    aHist : ARRAY[0..30] OF REAL; // the vessel temperature of the last 30 s, one each second; the first 3 s after a start in every pass
    kT : INT;
    nT : INT;
    tLook : LREAL := 1.0;
    nStand : INT; // calls in a row in which the reading stood, up to 3
    tFree : LREAL; // s that the controller waits for a reading that stands
    fbHShut : FB_DLY; // heating closed for 1 s: the plug has reached its seat
    fbHOff : FB_DLY; // for 5 s: change-over
    fbCOff : FB_DLY;
    fbIdle : FB_DLY;
    T0 : REAL; // vessel temperature
    nWhy : INT;
    nFault : INT;
    xDev : BOOL;
    xBand : BOOL;
    fbBand : FB_DLY; // in the band at the end of the ramp, for 20 s: one wrong sample would start the soak and throw the integral away
    xUnload : BOOL;
    xHotOld : BOOL;
    rHeat : REAL;
    rCool : REAL;
    xHeatOn : BOOL;
    xHIlk : BOOL;
    rStep : REAL;
    rSpOk : REAL := 20.0;
    nStepOld : INT;
    xTripNew : BOOL;
    xDevOld : BOOL;
    rP2Old : REAL;
    rP3Old : REAL;
    tStep : LREAL; // s in the ramp or in the soak
    tMax : LREAL; // allowed for it
    xNew : BOOL; // the time begins again
END_VAR
VAR RETAIN
    xSet : BOOL; // the first values of retained pins are set
    xChill : BOOL; // cooling after a trip
    rP1Old : REAL; // set value of the ramp and the soak that are kept; 0 = none
END_VAR
IF NOT xSet THEN
    xSet := TRUE;
    Ph.P1 := 60.0;
    Ph.P2 := 1.0;
    Ph.P3 := 10.0;
    Tic.OpMode := 3;
    Tic.Kp := 10.0;
    Tic.Ti := 400.0;
END_IF
Ph.Guard();
// OPC UA serves the flags of the steps too. Others active than after the last call: a client has written them. The chart starts again, the phase is held for it (cause 15)
xChart := Steps() <> nSteps;
IF xChart THEN
    Seq := ChartStart.Temp;
END_IF
F_Fix(ADR(Seq.rTime), 0.0, 1.0E9, 0.0);
F_FixL(ADR(rSoak), 0.0, 1.0E6, 0.0);
F_FixL(ADR(tStep), 0.0, 1.0E9, 0.0);
F_FixL(ADR(tMax), 0.0, 1.0E9, 1800.0);
F_Fix(ADR(rSpOk), 0.0, 95.0, 20.0);
F_Fix(ADR(rP2Old), 0.0, 1000.0, 0.0);
F_Fix(ADR(rP3Old), 0.0, 1000.0, 0.0);
rP1Old := F_Num(rP1Old, 0.0);
IF Ph.Active THEN // typed while it works: START is not asked again, so the limits hold here
    F_Back(ADR(Ph.P1), Ph.P1, LIMIT(10.0, Ph.P1, 85.0));
    F_Back(ADR(Ph.P2), Ph.P2, LIMIT(0.2, Ph.P2, 2.0));
    F_Back(ADR(Ph.P3), Ph.P3, LIMIT(0.0, Ph.P3, 120.0));
END_IF
IF Ph.State = 1 THEN // another set value is a new ramp and a new soak, also without the command
    IF Ph.P1 <> rP1Old AND rP1Old > 0.0 AND Ph.PrCmd = 0 THEN // PrCmd: a HOLD or an ABORT of the operator stays where it is
        Ph.PrCmd := 9;
    END_IF
    IF Ph.PrCmd = 9 OR rP1Old <= 0.0 THEN // only when it was taken: together with a HOLD of the batch the new one was forgotten
        rP1Old := Ph.P1;
    END_IF
ELSIF Ph.State = 0 THEN // not Active: that is FALSE in the first pass after a power loss
    rP1Old := 0.0;
END_IF
rSpOk := LIMIT(0.0, F_Num(SpU, rSpOk), 95.0);
SpU := rSpOk;
F_AnaPins(A := Tt, Hi_ := 150.0, Filt := 0.0, HH := 95.0, H := 90.0, L := 2.0, LL := 1.0, Hy := 1.0);
Tt(Raw := TtMa, TS := Tm.TS);
T0 := Tt.Pv;
FOR n := 0 TO 30 DO // spoiled from outside
    F_Fix(ADR(aHist[n]), -50.0, 200.0, T0);
END_FOR
F_FixL(ADR(tLook), 0.0, 10.0, 0.0);
tLook := tLook + Tm.TS;
F_FixL(ADR(tFree), 0.0, 1000.0, 0.0);
IF F_InLim(TtMa, 3.6, 21.0) AND tLook >= 0.95 THEN // one a second from the start on: 31 in the first 3 s all came from the same wrong reading
    tLook := 0.0;
    kT := (LIMIT(0, kT, 30) + 1) MOD 31;
    aHist[kT] := T0;
    nT := LIMIT(0, nT, 30) + 1;
END_IF
xTripNew := T0 >= 95.0 AND NOT Trip;
IF xTripNew THEN
    Trip := TRUE;
    Ph.Raise(10); // held for another reason: without this nobody had to acknowledge the trip, and it heated on by itself
    Evt.Put(Tm.MT, CFG.phTemp, 9, 10.0);
END_IF
xDev := TcvC.Fault OR TcvH.Fault OR XvSt.Fault OR Tt.Bad;
Ready := NOT xDev AND NOT Trip AND TcvC.OpMode = 2 AND TcvH.OpMode = 2 AND XvSt.OpMode = 2 AND Tic.OpMode = 3;
nWhy := 0;
IF Ph.P1 < 10.0 OR Ph.P1 > 85.0 OR Ph.P2 < 0.2 OR Ph.P2 > 2.0 OR Ph.P3 < 0.0 OR Ph.P3 > 120.0 THEN
    nWhy := 13;
ELSIF nT < 16 THEN // the first 16 s after a start of the controller: nobody knows yet whether the reading is right
    nWhy := 21;
ELSIF NOT Ready THEN
    nWhy := 12;
ELSIF NOT AgOk THEN
    nWhy := 16;
END_IF
nFault := 0;
IF Trip THEN
    nFault := 10;
ELSIF xChart THEN
    nFault := 15;
ELSIF xDev THEN
    nFault := 4;
ELSIF NOT AgOk AND Ph.State = 1 THEN
    nFault := 8;
ELSIF tStep > tMax AND Ph.State = 1 THEN
    nFault := 1;
ELSIF tFree > 60.0 THEN
    nFault := 16;
END_IF
Ph(Src := CFG.phTemp, InBatch := InBatch, StartOk := nWhy = 0, StartWhy := nWhy, FaultReq := nFault, WorkDone := Seq.nStep = 4 AND xWasDone,
    HoldDone := TRUE, RestartDone := AgOk AND Seq.nStep <> 3 AND Seq.nStep <> 0, StopDone := NOT HeatOpen AND NOT CoolOpen, AbortDone := NOT HeatOpen AND (NOT CoolOpen OR Trip),
    SelfStop := FALSE, Stay := FALSE, Ask := 0, CanAccept := FALSE, AcceptWhy := 0, RestartWhy := SEL(nT < 16, 0, 21), AskWeight := FALSE, WeightWhy := 0, Live := TRUE, Keep := InBatch, Tm := Tm, Evt := Evt);
IF xDev AND NOT xDevOld AND (Ph.State = 2 OR Ph.State = 3) AND Ph.HoldCause <> 4 AND NOT Trip THEN // a fault in a hold: when it is gone the controller must not go on by itself
    Ph.Raise(4);
    Evt.Put(Tm.MT, CFG.phTemp, 3, 4.0);
END_IF
xDevOld := xDev;
IF xTripNew AND NOT Ph.AckNeeded THEN // a HOLD or an ACK in the very same pass
    Ph.Raise(10);
END_IF
IF Trip AND NOT Ph.AckNeeded AND T0 < 90.0 AND NOT Ph.Going THEN
    Trip := FALSE;
END_IF

// set value in use: from the actual value to the target; it waits while the vessel lags more than 3 K behind
IF Ph.Started OR Ph.NewSet THEN
    rSoak := 0.0;
    xWasDone := FALSE;
END_IF
IF Ph.Started OR Ph.NewSet OR Ph.State = 4 OR (Ph.State = 1 AND NOT xFree AND Seq.nStep <> 2) THEN // the last: until the reading stands, 15 s after one jump; one that never stands holds the phase after 60 s
    SpU := Stands(); // not from one reading: 10 K too high at the start of a cooling step heated the vessel
    SpU := SEL(ABS(SpU - Ph.P1) <= 1.0, LIMIT(10.0, SpU, 85.0), Ph.P1); // and never from outside of what a step may ask for
ELSIF Ph.State = 1 AND (Seq.nStep = 1 OR Seq.nStep = 4) THEN // 4: it keeps the temperature, and after a hold it has to get back there
    rStep := LIMIT(0.2, Ph.P2, 2.0) / 60.0 * Tm.TS;
    IF Ph.P1 > SpU THEN
        IF T0 >= SpU - 3.0 THEN
            SpU := MIN(SpU + rStep, Ph.P1);
        END_IF
    ELSIF T0 <= SpU + 3.0 THEN
        SpU := MAX(SpU - rStep, Ph.P1);
    END_IF
END_IF
rSpOk := SpU;
xBand := ABS(T0 - Ph.P1) <= 1.0;
fbBand(X := xBand AND SpU = Ph.P1 AND NOT Ph.NewSet, DLY := 20.0, TS := Tm.TS);
Seq(xGo := Ph.Going, xStop := Ph.State = 2 OR Ph.State = 3, xOff := NOT Ph.Going AND Ph.State <> 2 AND Ph.State <> 3, xNew := Ph.NewSet, xInBand := fbBand.Q,
    xSoaked := rSoak >= Ph.P3 * 60.0, xWasDone := xWasDone, TS := Tm.TS);
nSteps := Steps();
xUnload := Seq.nStep = 2 AND nStepOld = 1 AND rSoak = 0.0; // the integral part has carried the ramp: without this the soak starts 2 K too high
xNew := Seq.nStep <> nStepOld OR Ph.NewSet OR Ph.State <> 1 OR Seq.nStep = 4 OR Ph.P2 <> rP2Old OR Ph.P3 <> rP3Old;
IF xNew OR (Seq.nStep = 1 AND NOT xFree) THEN // twice the time that the numbers ask for, and half an hour; until the reading stands the start of the ramp still moves
    tMax := 1800.0 + SEL(Seq.nStep = 2, ABS(Ph.P1 - SpU) / MAX(Ph.P2, 0.2), Ph.P3) * 120.0;
END_IF
tStep := SEL(xNew, tStep + Tm.TS, 0.0); // the wait for a reading that stands counts
rP2Old := Ph.P2;
rP3Old := Ph.P3;
nStepOld := Seq.nStep;
IF Ph.State = 1 AND Seq.nStep = 2 AND xBand THEN
    rSoak := rSoak + Tm.TS;
END_IF
IF Seq.nStep = 4 AND NOT Ph.NewSet THEN // the chart leaves step 4 one pass after the new set values
    xWasDone := TRUE;
END_IF
Ph.StepNo := Seq.nStep;

// controller
Ctl := Ph.State >= 1 AND Ph.State <= 4 AND Ph.HoldCause <> 7 AND Ph.HoldCause <> 10 AND Ph.HoldCause <> 4 AND AgOk AND NOT Tt.Bad AND NOT Trip AND NOT Ph.PwrHeld;
IF Tic.OpMode <> 3 AND NOT Ph.Held AND (Ph.Active OR Owned) THEN // else nothing is written: a mode pressed just now is not lost
    Tic.OpMode := 3;
END_IF
Tic.Sim := FALSE; // what is not used here: set in every call as well
Tic.Td := 0.0;
Tic.Dir := FALSE;
Tic.PvLo := 0.0;
Tic.PvHi := 100.0;
Tic.SpLo := 0.0;
Tic.SpHi := 95.0;
Tic.SpRate := 0.0;
Tic.OutLo := 0.0;
Tic.OutHi := 100.0;
Tic.BadAct := 1;
Tic.SafeOut := 50.0;
Tic.DevLim := 10.0;
Tic.DevDly := 600.0;
// The controller works out its integral from the middle one of the readings of three calls: the one in which it is let go and the two before it. So it is let go only when the reading has
// stood in all three: let go in the first good one, it began with a wrong one, and the vessel was up to 13 K off. Until then the output follows the middle one of the last 30 s
rStand := Stands();
nStand := SEL(ABS(T0 - rStand) < 0.001, 0, LIMIT(0, nStand, 2) + 1);
// and not before it has tracked for one pass with the set value of THIS start or restart: with the one before, a cold start began with full cooling
xFree := Ctl AND NOT xUnload AND (xFree OR (xAim AND nStand >= 3));
xAim := Ctl AND (Ph.State = 1 OR Ph.State = 4);
tFree := SEL(Ctl AND Ph.State = 1 AND NOT xFree, 0.0, MIN(tFree + Tm.TS, 1000.0));
Tic(Pv := T0, PvBad := Tt.Bad, PvStart := FALSE, SpExt := SpU, TrkOn := NOT xFree, TrkVal := SEL(Seq.nStep = 2, 50.0 + LIMIT(-40.0, F_Num(Tic.Kp, 0.0) * (SpU - rStand), 40.0), 50.0), TS := Tm.TS); // soak: from 50, no heating and no cooling
U := (Tic.Out - 50.0) * 2.0;
rHeat := LIMIT(0.0, (U - 5.0) / 0.95, 100.0);
rCool := LIMIT(0.0, (-U - 5.0) / 0.95, 100.0);
IF NOT Ctl THEN
    rHeat := 0.0;
    rCool := 0.0;
END_IF
xChill := Trip AND (T0 >= 95.0 OR Tt.Bad OR (xChill AND T0 >= 90.0)); // the trip waits for the operator, the cooling does not go on for that
IF xChill THEN
    rCool := 100.0;
END_IF
fbIdle(X := rHeat <= 0.0, DLY := 60.0, TS := Tm.TS);
xHeatOn := Ctl AND (rHeat > 0.0 OR xHeatOn) AND rCool <= 0.0 AND NOT fbIdle.Q AND NOT Trip;

// devices; cooling first, so that two commands in one pass cannot open both sides
fbHShut(X := NOT HeatOpen, DLY := 1.0, TS := Tm.TS);
fbHOff(X := NOT HeatOpen, DLY := 5.0, TS := Tm.TS);
OwnC(Active := Ph.Active OR Owned, Held := Ph.Held, Mode := TcvC.OpMode, Want := TcvC.ManOpen, Healthy := fbHShut.Q, Dev := CFG.dvCool, MT := Tm.MT, Evt := Evt);
IF Trip OR OwnC.Lock THEN
    TcvC.OpMode := SEL(Trip, OwnC.Q, 2);
END_IF
TcvC(AutoPos := SEL(fbHOff.Q OR Trip, 0.0, rCool), PosFb := CoolFb, Ilk1 := fbHShut.Q, Ilk2 := TRUE, Ilk3 := TRUE, DevLim := 10.0, DevTime := 15.0, TS := Tm.TS);
fbCSure(X := TcvC.PosAct <= 1.0, Stay := TcvC.Pos <= 0.0, TS := Tm.TS);
CoolOpen := TcvC.Pos > 0.0 OR NOT fbCSure.Q;
fbCOff(X := NOT CoolOpen, DLY := 5.0, TS := Tm.TS);
xHIlk := NOT CoolOpen AND AgOk AND NOT Trip AND NOT Tt.Bad;
OwnS(Active := Ph.Active OR Owned, Held := Ph.Held, Mode := XvSt.OpMode, Want := XvSt.OpOpen, Healthy := xHIlk, Dev := CFG.dvSteam, MT := Tm.MT, Evt := Evt);
IF OwnS.Lock THEN
    XvSt.OpMode := OwnS.Q;
END_IF
F_VlvPins(V := XvSt, Trav := 15.0);
XvSt(AutoCmd := xHeatOn AND fbCOff.Q, ZSO := StZso, ZSC := StZsc, Ilk1 := NOT CoolOpen, Ilk2 := AgOk, Ilk3 := NOT Trip, Ilk4 := NOT Tt.Bad, TS := Tm.TS);
OwnH(Active := Ph.Active OR Owned, Held := Ph.Held, Mode := TcvH.OpMode, Want := TcvH.ManOpen, Healthy := xHIlk, Dev := CFG.dvHeat, MT := Tm.MT, Evt := Evt);
IF OwnH.Lock THEN
    TcvH.OpMode := OwnH.Q;
END_IF
TcvH(AutoPos := SEL(xHeatOn AND fbCOff.Q, 0.0, rHeat), PosFb := HeatFb, Ilk1 := NOT CoolOpen, Ilk2 := AgOk, Ilk3 := NOT Trip AND NOT Tt.Bad, DevLim := 10.0, DevTime := 15.0, TS := Tm.TS);
fbHSure(X := TcvH.PosAct <= 1.0, Stay := TcvH.Pos <= 0.0, TS := Tm.TS);
fbSSure(X := StZsc, Stay := NOT XvSt.OpenCmd, TS := Tm.TS);
HeatOpen := (XvSt.OpenCmd OR NOT fbSSure.Q) AND (TcvH.Pos > 0.0 OR NOT fbHSure.Q);

Hot := Ph.State >= 1 AND Ph.State <= 4 AND T0 > SpU + 5.0;
IF Hot AND NOT xHotOld THEN
    Ph.Warn();
    Evt.Put(Tm.MT, CFG.phTemp, 9, 20.0);
END_IF
xHotOld := Hot;
Ph.Target := Ph.P1;
Ph.Actual := T0;
Ph.Remain := LREAL_TO_REAL(MAX(Ph.P3 * 60.0 - rSoak, 0.0));

METHOD PRIVATE Stands : REAL // the vessel temperature that a wrong reading of up to 10 s cannot move: this one if it lies near the middle one of the last 30 s, else that one
VAR
    aS : ARRAY[0..30] OF REAL;
    n : INT;
    i : INT;
    j : INT;
    tX : REAL;
END_VAR
IF nT < 1 THEN // no reading yet
    Stands := T0;
    RETURN;
END_IF
n := LIMIT(1, nT, 31);
FOR i := 0 TO n - 1 DO // sorted while it is copied
    tX := aHist[(LIMIT(0, kT, 30) + 31 - i) MOD 31];
    j := i;
    WHILE j > 0 AND_THEN aS[j - 1] > tX DO
        aS[j] := aS[j - 1];
        j := j - 1;
    END_WHILE
    aS[j] := tX;
END_FOR
Stands := aS[n / 2];
IF ABS(T0 - Stands) <= 1.0 THEN
    Stands := T0;
END_IF
END_METHOD

METHOD PRIVATE Steps : DINT // the active steps of the chart as one number, a bit each
Steps := BOOL_TO_DINT(Seq.Idle._x)
    + 2 * BOOL_TO_DINT(Seq.Ramp._x)
    + 4 * BOOL_TO_DINT(Seq.Soak._x)
    + 8 * BOOL_TO_DINT(Seq.Holding._x)
    + 16 * BOOL_TO_DINT(Seq.Finished._x);
END_METHOD
END_FUNCTION_BLOCK
