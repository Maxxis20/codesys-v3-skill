// AGITATE: P1 speed %, P2 time in minutes at that speed (0: the work is done at speed; without a batch it then runs until STOP).
// Runs only with 150 kg or more in the vessel, stops below 130 kg (impeller covered). A hold keeps the speed, unless the agitator is the cause.
FUNCTION_BLOCK FB_AGITATE
VAR_INPUT
    RunFb : BOOL;
    Ovl : BOOL;
    SpdFb : REAL;
    Kg : REAL;
    KgBad : BOOL;
    InBatch : BOOL;
    Owned : BOOL; // a batch works: the agitator stays in Auto, also before its phase
    Tm : ST_Time;
END_VAR
VAR_IN_OUT
    Evt : FB_EVTS;
END_VAR
VAR_OUTPUT
    Ok20 : BOOL; // it turns at 20 % or more: the vessel may be heated
    Ready : BOOL;
    Spd : REAL; // feedback, always a number
END_VAR
VAR_OUTPUT RETAIN
    rAt : LREAL; // s at speed
END_VAR
VAR_INPUT // blocks with operator pins: as inputs the pages can write them
    Ph : FB_PHASE;
    Ag : FB_VSD := (Ramp := 20.0);
END_VAR
VAR
    Own : FB_OWN;
    nWhy : INT;
    xRun : BOOL;
    xAt : BOOL;
    xDevOld : BOOL;
    fbSlow : FB_DLY; // below 20 % for 1 s: as long as the library waits for a running feedback that is lost
    tSlow : LREAL; // s without reaching the speed
END_VAR
VAR RETAIN
    xSet : BOOL; // the first values of retained pins are set
    rP1Old : REAL; // speed that rAt belongs to; 0 = none
END_VAR
IF NOT xSet THEN
    xSet := TRUE;
    Ph.P1 := 60.0;
END_IF
Ph.Guard();
F_FixL(ADR(rAt), 0.0, 1.0E9, 0.0);
F_FixL(ADR(tSlow), 0.0, 1.0E9, 0.0);
rP1Old := F_Num(rP1Old, 0.0);
Spd := F_Num(SpdFb, 0.0);
Ready := NOT Ag.M.Fault AND NOT Ag.M.Tripped AND Ag.M.OpMode = 2 AND NOT KgBad;
nWhy := 0;
IF Ph.P1 < 10.0 OR Ph.P1 > 100.0 OR Ph.P2 < 0.0 OR Ph.P2 > 120.0 THEN
    nWhy := 13;
ELSIF NOT Ready THEN
    nWhy := 12;
ELSIF Kg < 150.0 THEN
    nWhy := 5;
END_IF
xAt := Ag.M.Running AND ABS(Spd - LIMIT(10.0, Ph.P1, 100.0)) < 3.0;
Ph(Src := CFG.phAgitate, InBatch := InBatch, StartOk := nWhy = 0, StartWhy := nWhy, FaultReq := SEL(Ag.M.Fault OR Ag.M.Tripped OR KgBad, SEL(tSlow >= 60.0, 0, 1), SEL(KgBad, 4, 3)),
    SelfStop := Kg < 130.0, WorkDone := xAt AND rAt >= Ph.P2 * 60.0 AND (InBatch OR Ph.P2 > 0.0), HoldDone := TRUE, RestartDone := Ag.M.Running,
    StopDone := NOT Ag.M.Running, AbortDone := NOT Ag.M.Running, Stay := FALSE, Ask := 0, CanAccept := FALSE, AcceptWhy := 0, RestartWhy := 0, AskWeight := FALSE, WeightWhy := 0, Live := TRUE, Keep := InBatch, Tm := Tm, Evt := Evt);
IF (Ag.M.Fault OR Ag.M.Tripped) AND NOT xDevOld AND (Ph.State = 2 OR Ph.State = 3) AND Ph.HoldCause <> 4 THEN // a fault in a hold: its reset must not start the agitator
    Ph.Raise(4);
    Evt.Put(Tm.MT, CFG.phAgitate, 3, 4.0);
END_IF
xDevOld := Ag.M.Fault OR Ag.M.Tripped;
IF Ph.State = 1 AND NOT xAt THEN
    tSlow := tSlow + Tm.TS;
ELSE
    tSlow := 0.0;
END_IF
IF Ph.Started OR Ph.NewSet OR (Ph.State = 1 AND rP1Old > 0.0 AND Ph.P1 <> rP1Old) THEN // P2 is the time at this speed: another one typed, another time
    rAt := 0.0;
ELSIF Ph.State = 1 AND xAt THEN
    rAt := rAt + Tm.TS;
END_IF
IF Ph.State = 1 THEN
    rP1Old := Ph.P1;
ELSIF Ph.State = 0 THEN
    rP1Old := 0.0;
END_IF
xRun := Ph.Going OR ((Ph.State = 2 OR Ph.State = 3) AND Ph.HoldCause <> 3 AND Ph.HoldCause <> 4 AND Ph.HoldCause <> 7 AND Ph.HoldCause <> 8 AND NOT Ph.PwrHeld);
Own(Active := Ph.Active OR Owned, Held := Ph.Held, Mode := Ag.M.OpMode, Want := Ag.M.OpStart, Healthy := Kg >= 130.0 AND NOT KgBad, Dev := CFG.dvAg, MT := Tm.MT, Evt := Evt);
Ag(SetMode := SEL(Own.Lock, 0, Own.Q), AutoCmd := xRun, AutoSpd := Ph.P1, RunFb := RunFb, OvlOk := Ovl, SpdFb := Spd, Ilk1 := Kg >= 130.0, Ilk2 := NOT KgBad, Ilk3 := TRUE, Perm1 := Kg >= 150.0, SpdMin := 10.0, Ramp := 20.0, TS := Tm.TS);
fbSlow(X := NOT (Ag.M.Running AND Spd >= 20.0), DLY := 1.0, TS := Tm.TS);
IF NOT fbSlow.X THEN
    Ok20 := TRUE;
ELSIF fbSlow.Q OR NOT Ag.M.RunCmd THEN // a feedback that is missing for less than 1 s holds no phase and costs no integral
    Ok20 := FALSE;
END_IF
Ph.StepNo := SEL(Ph.State = 1, 0, SEL(xAt, 1, 2)); // 1 to speed, 2 at speed
Ph.Target := Ph.P1;
Ph.Actual := Spd;
Ph.Remain := LREAL_TO_REAL(MAX(Ph.P2 * 60.0 - rAt, 0.0));
END_FUNCTION_BLOCK
