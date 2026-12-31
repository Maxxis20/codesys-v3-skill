// The data of one material (materials.json)
TYPE ST_Mat :
STRUCT
    Id : STRING(4);
    Name : STRING(24);
    Pump : BOOL; // a pump at 100 % and 20 % instead of a coarse and a fine valve
    Dens : REAL; // kg/l
    Tank : REAL; // kg
    Start : REAL; // stock of the plant model at a cold start
    Heel : REAL; // kg that stay in the tank
    RateC : REAL; // kg/s coarse
    RateF : REAL; // fine
    PreAct : REAL; // kg before the target at which coarse ends
    InMax : REAL; // highest in-flight mass that is learned
    TolPct : REAL; // tolerance, % of the target or TolMin, the larger
    TolMin : REAL; // kg
    WinC : REAL; // s for the no-flow check
    WinF : REAL;
    Settle : REAL; // s
    Pipe : REAL; // s from the valve to the vessel
    TauC : REAL; // s, time constant of the coarse valve
    TauF : REAL; // of the fine valve
    Band : REAL; // kg that the weight may differ at RESTART: the noise of the scale
END_STRUCT
END_TYPE

// Field signals of one dosing line
TYPE ST_DoseField :
STRUCT
    LtMa : REAL := 4.0; // stock of the raw tank
    CZso : BOOL;
    CZsc : BOOL := TRUE;
    FZso : BOOL;
    FZsc : BOOL := TRUE;
    PRun : BOOL;
    POvl : BOOL := TRUE;
    PSpd : REAL;
END_STRUCT
END_TYPE

// What has left the valves by their numbers, and when the scale shows it: first-order valves, the pipe, the filter of the scale (1 s).
// With it a dose knows how much is still falling at any moment: early in the feed, in the coarse feed, just after the change to the fine one.
FUNCTION_BLOCK FB_FEED
VAR_INPUT
    QC : REAL; // kg/s that the coarse valve is told to give now, 0 = shut
    QF : REAL; // the same for the fine valve or the pump
    TauC : REAL;
    TauF : REAL;
    Pipe : REAL; // s, at most 6
    TS : REAL;
END_VAR
VAR_OUTPUT
    Out : LREAL; // kg that have left the valves; only differences count
    Shown : LREAL; // kg that the scale has shown of it
    Coming : REAL; // kg that the scale will still show, with what a closing valve lets through
END_VAR
VAR
    rC : REAL; // flow behind the valve, kg/s
    rF : REAL;
    aPipe : ARRAY[0..63] OF REAL;
    aShown : ARRAY[0..127] OF LREAL;
    rIn : LREAL; // kg landed
    kP : INT;
    k : INT;
    i : INT;
    q : REAL;
    xBad : BOOL;
END_VAR
xBad := F_FixL(ADR(Out), 0.0, 1.0E9, 0.0) OR F_FixL(ADR(Shown), 0.0, 1.0E9, 0.0) OR F_FixL(ADR(rIn), 0.0, 1.0E9, 0.0);
F_Fix(ADR(rC), 0.0, 100.0, 0.0);
F_Fix(ADR(rF), 0.0, 100.0, 0.0);
FOR i := 0 TO 63 DO
    F_Fix(ADR(aPipe[i]), 0.0, 100.0, 0.0);
END_FOR
FOR i := 0 TO 127 DO
    xBad := F_FixL(ADR(aShown[i]), 0.0, 1.0E9, 0.0) OR xBad;
END_FOR
IF xBad OR Out > 1.0E8 THEN // spoiled from outside, or after years: start again
    Out := 0.0;
    Shown := 0.0;
    rIn := 0.0;
    FOR i := 0 TO 63 DO
        aPipe[i] := 0.0;
    END_FOR
    FOR i := 0 TO 127 DO
        aShown[i] := 0.0;
    END_FOR
END_IF
rC := rC + (QC - rC) * MIN(TS / MAX(TauC, 0.01), 1.0);
rF := rF + (QF - rF) * MIN(TS / MAX(TauF, 0.01), 1.0);
q := (rC + rF) * TS;
kP := (LIMIT(0, kP, 63) + 1) MOD 64;
aPipe[kP] := q;
Out := Out + q;
// one pass more than the pipe: the scale takes the middle one of three readings
rIn := rIn + aPipe[(kP + 64 - LIMIT(0, REAL_TO_INT(Pipe * 10.0), 60) - 1) MOD 64];
Shown := Shown + (rIn - Shown) * (1.0 - EXP(-TS / 1.0));
k := (LIMIT(0, k, 127) + 1) MOD 128;
aShown[k] := Shown;
Coming := LREAL_TO_REAL(Out - Shown) + rC * MAX(TauC - TS, 0.0) + rF * MAX(TauF - TS, 0.0);
METHOD Ago : LREAL // Shown, Secs ago, up to 12 s
VAR_INPUT
    Secs : REAL;
END_VAR
Ago := aShown[(k + 128 - LIMIT(0, REAL_TO_INT(Secs * 10.0), 120)) MOD 128];
END_METHOD
END_FUNCTION_BLOCK

// DOSE: one material by weight. Equipment (raw tank, valves or pump) and phase in one block; a new material is one more instance (gen.py).
// P1 target kg, P2 tolerance kg (0 = the rule of the material). Chart: SEQ_Dose. Outputs only while RUNNING and in a feeding step.
//
// The weight over a hold (nHold). There is one scale; the block does not guess what a change of the weight during a hold was:
//   1 settling: the valves are shut, the block waits until the weight stands. It expects the last weight before the hold + what was still
//     falling (FB_FEED x the flow that was measured). Within the tolerance of that, up and down, the scale is taken; else the expected weight.
//   2 fixed: WHold is the weight that this dose has. At RESTART the scale must show it within the band of the material.
//   3 question: it did not. HELD until the operator says "the material is in the vessel" (the scale is believed, the difference is booked as added
//     in the hold) or "the scale is wrong" (WHold is believed, a new tare). No time and no restart of the controller answers it.
// Own material by hand in a hold: weighed from the opening of the valve until it is shut and the weight stands, booked as "by hand", and WHold moves
// with it. If the scale and the numbers of the valve do not fit together nothing is booked and the question is open at once, also if the scale shows no
// change at all: a dose and a step of the scale may cancel each other.
// STOP and ABORT: everything shuts at once, but the phase stays STOPPING or ABORTING until the weight stands (6 to 10 s) or, with a dosing valve that does not
// shut, until nothing moves any more. The weight is judged like in a hold; if it is not what the dose must have, or there is no scale, the last sure weight
// is booked and the record says that nobody has verified it. A power loss in between changes nothing.
// What the dose took from the raw tank is its weight; if that is in doubt (xDoubt) the drop of the tank's own level from START to the end; if the level is
// bad too, or the tank was filled meanwhile, the time that the valves were told to be open times their flow. A closed limit that is missing is an alarm and an entry in
// the record (NoShut), never kg: the same doubt, but without a level the scale decides, if it is good.
// RETAIN: tare, weights, feed time, learned in-flight, through the state model the state.
FUNCTION_BLOCK FB_DOSE
VAR_INPUT
    Mat : ST_Mat;
    F : ST_DoseField;
    No : INT; // number of the phase, 1 is the first material
    Other : BOOL; // another dose is active or its valves are not closed
    OutClosed : BOOL; // the vessel's outlet is proven closed
    Cip : BOOL; // cleaning is active
    Soiled : BOOL; // cleaning liquid is in the vessel
    InBatch : BOOL;
    Owned : BOOL; // a batch works: its devices stay in Auto, also those of a phase that is not active
    OpTotRst : BOOL; // operator pulse, cleared by the block
    OpOpenAck : BOOL; // the same: seen, the valve or pump of AlmOpen is not shut
    Tm : ST_Time;
END_VAR
VAR_IN_OUT
    Sc : FB_SCALE;
    Evt : FB_EVTS;
END_VAR
VAR_OUTPUT
    Net : REAL; // kg since the tare, by the scale
    Ready : BOOL; // devices healthy and in Auto
    Shut : BOOL; // nothing can flow: both valves proven closed, or the pump stands
    Tol : REAL; // tolerance in force
    Band : REAL; // kg that the weight may differ at RESTART
    TimeOut : REAL; // s of feeding allowed
    Stock : REAL; // kg in the raw tank
    Settled : BOOL; // valves shut, everything has landed, the weight stands and is good
    AlmOpen : BOOL; // a valve or the pump is not shown shut 10 s after its command: liquid may be flowing. Until it is shown shut
    HandAct : BOOL; // a dose by hand is being weighed
    OutC : BOOL;
    OutF : BOOL;
    OutSpd : REAL;
END_VAR
VAR_OUTPUT RETAIN
    InFl : REAL; // learned in-flight, kg
    InFlUsed : REAL; // the one this dose worked with
    KgEnd : REAL; // kg in the vessel from this dose, at its end
    nPulse : INT;
    rFeed : LREAL; // s of feeding
    Tot : LREAL; // kg from the raw tank since the reset, also by doses that were broken off
    nHold : INT; // see above; 0 = no hold
    WHold : REAL; // kg on the scale that this dose believes
END_VAR
VAR RETAIN
    xTared : BOOL;
    rStart : REAL; // scale at START, until there is a tare
    rTare : REAL;
    rRef : REAL; // last weight before the hold or the power loss
    rExp : REAL; // what was still to come then
    xStill : BOOL; // nothing can have been falling then: the weight had settled long before
    nHand : INT; // 0 no, 1 open, 2 shut and settling
    rHand : REAL; // scale before the valve was opened by hand
    rHandF : LREAL; // Feed.Out then
    rHandC : REAL; // kg since then by the numbers of the valve, with what is still to come
    xBroken : BOOL; // STOP or ABORT has closed the weight of this dose
    xPend : BOOL; // and what it has is not judged yet
    rOpen : REAL; // kg dosed by hand by the numbers of the valve, which the scale does not confirm: the question is open until it is answered
    aGood : ARRAY[1..8] OF REAL; // last good copies
    rTank0 : REAL; // stock of the raw tank at START
    xTank0 : BOOL; // that was a good signal
    rValve : LREAL; // kg since START by the numbers of the valves, while they were told to be open
    xDoubt : BOOL; // the weight does not say what came from the raw tank
    xFill : BOOL; // somebody has filled the raw tank since START: its level says nothing about this dose
    rLate : REAL; // kg that a valve can have let through because it shut late in this hold
    xLeak : BOOL; // a dosing valve did not follow its command to shut, or its closed limit was lost: the weight says whether something flowed, not the time
END_VAR
VAR_INPUT // blocks with operator pins: as inputs the pages can write them
    Ph : FB_PHASE;
    XvC : LibValve := (TravTime := 8.0); // fixed
    XvF : LibValve := (TravTime := 8.0);
    Pmp : FB_VSD := (Ramp := 0.0);
END_VAR
VAR
    Seq : SEQ_Dose;
    nSteps : DINT := 1; // the active steps of the chart after its last call, a bit each
    xChart : BOOL; // a client has written them
    Feed : FB_FEED;
    Tk : LibAnalog;
    OwnC : FB_OWN;
    OwnF : FB_OWN;
    fbC : FB_SURE; // closed limits
    fbF : FB_SURE;
    xInit : BOOL;
    xFirst : BOOL; // first pass after a start of the controller
    rRate : REAL; // nominal flow of what is commanded, kg/s
    rCtl : REAL; // net weight without the lag of the filter
    rMiss : REAL;
    rWin : REAL;
    tPend : REAL; // s since STOP or ABORT
    tFlow : REAL; // s since the feeding step started
    xFeed : BOOL;
    xWantC : BOOL;
    xWantF : BOOL;
    xDev : BOOL;
    InAuto : BOOL; // the devices that this line has are in Auto
    xIlk : BOOL;
    xNoFlow : BOOL;
    xKgOk : BOOL;
    xDiff : BOOL; // the weight is not what it must be
    xHandOk : BOOL; // the dose may be helped by hand now
    nFault : INT;
    nWhy : INT;
    nStepOld : INT;
    tShut : REAL; // s since nothing can flow any more
    rNow : REAL; // mean of the scale over the settling time
    rBack : REAL;
    rGot : REAL;
    xHandBad : BOOL;
    nHandAll : INT;
    rOutOld : LREAL;
    tLeak : REAL; // s that something flows, or a limit switch is not back, without a command
    tFall : REAL;
    rFall : REAL; // stock 5 s ago
    xRise : BOOL; // it has risen in the last window
    rRise : REAL; // stock before that
    rRiseF : LREAL; // and what the feed had given by then
    rFallF : LREAL;
    xSeen : BOOL;
    xSrc : BOOL; // something is in the raw tank of a pump
    xLow : BOOL;
    xOpenSeen : BOOL; // the operator has acknowledged AlmOpen
    xFall : BOOL; // the stock falls
    xFallOk : BOOL; // the stock of 5 s ago was a good signal
    tLateC : REAL; // s that a valve does not show shut without a command
    tLateF : REAL;
END_VAR
VAR_TEMP
    rErr : REAL;
    xAsk : BOOL;
END_VAR
rGot := 0.0;
xFirst := NOT xInit;
IF xFirst THEN
    xInit := TRUE;
    Tk.Unit := 'kg';
END_IF
Ph.Guard();
// OPC UA serves the flags of the steps too. Others active than after the last call: a client has written them. The chart starts again, the phase is held for it (cause 15)
xChart := Steps() <> nSteps;
IF xChart THEN
    Seq := ChartStart.Dose;
END_IF
F_AnaPins(A := Tk, Hi_ := Mat.Tank * 1.1, Filt := 2.0, HH := Mat.Tank * 1.06, H := Mat.Tank, L := Mat.Tank * 0.06, LL := Mat.Heel, Hy := Mat.Tank * 0.004);
Tk(Raw := F.LtMa, TS := Tm.TS);
Stock := Tk.Pv;
IF xFirst THEN // looked at from now on: with a 0 in it the first window after a power loss said "it does not fall", and STOPPING ended beside an open valve
    tFall := 0.0;
    rFall := Stock;
    xFallOk := NOT Tk.Bad;
END_IF
// what is kept must be a number
Keep(ADR(InFl), 1, 0.0, Mat.InMax);
Keep(ADR(InFlUsed), 2, 0.0, Mat.InMax);
Keep(ADR(KgEnd), 3, -2000.0, 2000.0);
Keep(ADR(WHold), 4, -2000.0, 4000.0);
Keep(ADR(rStart), 5, -2000.0, 4000.0);
Keep(ADR(rTare), 6, -2000.0, 4000.0);
Keep(ADR(rRef), 7, -2000.0, 4000.0);
Keep(ADR(rExp), 8, -200.0, 200.0);
F_Fix(ADR(rOpen), 0.0, 1000.0, 0.0);
F_FixL(ADR(rFeed), 0.0, 1.0E9, 0.0);
F_FixL(ADR(Tot), 0.0, 1.0E10, 0.0);
F_Fix(ADR(Seq.rTime), 0.0, 1.0E9, 0.0);
F_Fix(ADR(tPend), 0.0, 1000.0, 1000.0);
F_Fix(ADR(tFlow), 0.0, 1.0E9, 0.0);
F_Fix(ADR(tShut), 0.0, 1000.0, 0.0);
xHandBad := F_Fix(ADR(rHand), -2000.0, 4000.0, 0.0) OR F_FixL(ADR(rHandF), 0.0, 1.0E9, 0.0) OR xHandBad;
IF nHold < 0 OR nHold > 3 THEN
    nHold := 1; // it looks again; the last weight before the hold is still there
END_IF
F_Fix(ADR(rTank0), -1.0E5, 1.0E5, Stock);
F_FixL(ADR(rValve), 0.0, 1.0E7, 0.0);
F_FixL(ADR(rOutOld), 0.0, 1.0E9, 0.0);
F_Fix(ADR(tLeak), 0.0, 1000.0, 0.0);
F_Fix(ADR(tFall), 0.0, 5.0, 0.0);
F_Fix(ADR(rFall), -1.0E5, 1.0E5, Stock);
F_Fix(ADR(rRise), -1.0E5, 1.0E5, Stock);
F_FixL(ADR(rRiseF), -1.0E9, 1.0E9, Feed.Out);
F_FixL(ADR(rFallF), -1.0E9, 1.0E9, Feed.Out);
F_Fix(ADR(rLate), 0.0, 1000.0, 0.0);
F_Fix(ADR(tLateC), 0.0, 1000.0, 0.0);
F_Fix(ADR(tLateF), 0.0, 1000.0, 0.0);
IF nHand < 0 OR nHand > 2 THEN
    nHand := 0;
END_IF
F_Fix(ADR(rHandC), 0.0, 1000.0, 0.0);

fbC(X := F.CZsc, Stay := NOT XvC.OpenCmd, TS := Tm.TS);
fbF(X := F.FZsc, Stay := NOT XvF.OpenCmd, TS := Tm.TS);
IsShut();
IF Mat.Pump THEN
    xDev := Pmp.M.Fault OR Pmp.M.Tripped;
    InAuto := Pmp.M.OpMode = 2;
    Ready := NOT xDev AND InAuto AND NOT Tk.Bad AND NOT Sc.Wt.Bad;
    Feed(QC := 0.0, QF := SEL(F.PRun AND Pmp.M.RunCmd, 0.0, Mat.RateC * Pmp.Spd / 100.0), TauC := Mat.TauC, TauF := Mat.TauF, Pipe := Mat.Pipe, TS := Tm.TS);
ELSE
    xDev := XvC.Fault OR XvF.Fault;
    InAuto := XvC.OpMode = 2 AND XvF.OpMode = 2;
    Ready := NOT xDev AND InAuto AND NOT Tk.Bad AND NOT Sc.Wt.Bad;
    Feed(QC := SEL(XvC.OpenCmd AND NOT F.CZsc, 0.0, Mat.RateC), QF := SEL(XvF.OpenCmd AND NOT F.FZsc, 0.0, Mat.RateF), TauC := Mat.TauC, TauF := Mat.TauF, Pipe := Mat.Pipe, TS := Tm.TS);
END_IF
rValve := rValve + MAX(Feed.Out - rOutOld, 0.0);
rOutOld := Feed.Out;
Leaks();
xKgOk := Sc.Kg < 1000.0 AND NOT Sc.Wt.Bad; // without a scale nothing says when the vessel is full, by hand neither
xLow := Stock < Mat.Heel + Mat.Tank * SEL(xLow, 0.002, 0.005);
xSrc := NOT (Mat.Pump AND (xLow OR Tk.Bad)); // the pump runs dry on an empty tank, by hand too; a broken level is held at its last good value and says nothing
xIlk := OutClosed AND NOT Cip AND NOT Other AND xKgOk AND xSrc; // Other: two materials at once cannot be told apart on one scale
Tol := SEL(Ph.P2 > 0.0, MAX(Ph.P1 * Mat.TolPct / 100.0, Mat.TolMin), Ph.P2);
Band := MIN(Mat.Band, Tol);

// does the weight stand?
rNow := Sc.Mean(Mat.Settle);
Settled := Shut AND tShut >= Mat.Pipe + 1.0 + Mat.Settle AND Sc.tGood > Mat.Settle AND NOT Sc.Wt.Bad AND Sc.Spread(Mat.Settle) < 0.5;
IF xFirst AND nHand > 0 THEN // power loss while it was dosed by hand: nobody has weighed that to the end
    nHand := 0;
    rOpen := SEL(Ph.State = 3 OR xPend, 0.0, MAX(rHandC, 0.01));
    IF Ph.State = 3 THEN
        OpenQuestion();
    END_IF
END_IF
IF nHand > 0 THEN
    rHandC := MAX(LREAL_TO_REAL(Feed.Shown - rHandF) + Feed.Coming, 0.0);
    HandWeigh();
ELSIF nHold = 1 AND Settled THEN
    WHold := rNow;
    IF ABS(rNow - rRef - rExp) > SEL(xStill, Tol, Band) THEN // more or less than was falling: RESTART will ask
        WHold := rRef + rExp;
    END_IF
    IF NOT xTared THEN // held before the tare: this is the tare, and what comes from now on belongs to the dose
        rTare := WHold;
        xTared := TRUE;
    END_IF
    nHold := 2;
ELSIF nHold = 2 AND Ph.Held AND Ph.HoldCause = 14 AND Settled AND ABS(rNow - WHold) > 2.0 * Band THEN
    OpenQuestion(); // it is held for just that: the question comes without a RESTART
END_IF

// may it start?
nWhy := 0;
IF Cip OR Soiled THEN
    nWhy := 8;
ELSIF Other THEN
    nWhy := 4;
ELSIF NOT OutClosed THEN
    nWhy := 3;
ELSIF NOT Ready OR NOT Shut THEN
    nWhy := 12;
ELSIF Ph.P1 < 5.0 * Mat.TolMin OR Ph.P1 > 1000.0 OR Ph.P2 < 0.0 OR Ph.P2 > Ph.P1 THEN
    nWhy := 13;
ELSIF Sc.Kg + Ph.P1 > 1000.0 THEN
    nWhy := 15;
ELSIF Stock - Mat.Heel < Ph.P1 * 1.05 THEN
    nWhy := 2;
END_IF

// what holds it by itself; in the order of the numbers' weight: a scale that lies comes first
rWin := SEL(Seq.nStep = 2, Mat.WinF, Mat.WinC);
xNoFlow := FALSE;
IF Seq.nStep = 2 OR Seq.nStep = 3 THEN
    IF tFlow >= rWin + 2.5 THEN
        xNoFlow := Sc.Kg - Sc.Ago(rWin) < 0.2 * rWin * rRate;
    END_IF
END_IF
TimeOut := 1.5 * (MAX(Ph.P1 - Mat.PreAct, 0.0) / Mat.RateC + MIN(Ph.P1, Mat.PreAct) / Mat.RateF) + 30.0;
IF Seq.nStep = 1 AND NOT xTared THEN // something came into the vessel between START and the tare
    xDiff := Seq.rTime >= 2.75 AND Sc.Spread(3.0) < 0.5 AND ABS(Sc.Mean(3.0) - rStart) > MAX(Tol, 3.0 * Band);
ELSIF Seq.nStep = 9 THEN // or between RESTART and the feed
    xDiff := Seq.rTime >= Mat.Settle - 0.25 AND ABS(rNow - WHold) > MIN(Tol, 2.0 * Band);
ELSIF Seq.nStep <> 7 THEN // 7: set below, when an ACCEPT met another weight
    xDiff := FALSE;
END_IF
nFault := 0;
IF xChart THEN
    nFault := 15;
ELSIF Sc.Wt.Bad OR Sc.Jump THEN
    nFault := 3;
ELSIF xDev THEN
    nFault := 4;
ELSIF NOT xIlk THEN
    nFault := 8;
ELSIF xDiff THEN
    nFault := 14;
ELSIF xNoFlow THEN
    nFault := 2;
ELSIF rFeed >= TimeOut AND xFeed THEN
    nFault := 1;
ELSIF (Seq.nStep = 1 OR Seq.nStep = 4 OR Seq.nStep = 9) AND Seq.rTime >= 60.0 THEN // the weight does not come to rest. It waited without an end
    nFault := 16;
END_IF

// the weight before a possible hold, and what is still falling; the last one stays when the state is not RUNNING any more
IF Ph.State = 1 AND NOT xFirst THEN // xFirst: after a power loss the kept ones count
    xStill := FALSE;
    IF NOT xTared THEN
        rRef := rStart;
        rExp := 0.0;
    ELSIF Seq.nStep = 7 THEN // the final weight is known; whatever came while the operator thought about it is no part of the dose
        rRef := KgEnd + rTare;
        rExp := 0.0;
        xStill := TRUE;
    ELSE
        rBack := SEL(nFault = 3, 0.0, 0.6); // the scale lies: the weight before that
        rRef := Sc.Ago(rBack);
        // no flow, or too little: only the last seconds say what still comes, not those before the tank was empty
        rExp := Share(rBack, nFault = 2) * (LREAL_TO_REAL(Feed.Shown - Feed.Ago(rBack)) + Feed.Coming);
    END_IF
END_IF

Ph(Src := No, InBatch := InBatch, StartOk := nWhy = 0, StartWhy := nWhy, FaultReq := nFault, SelfStop := FALSE, WorkDone := Seq.nStep = 10,
    HoldDone := Shut, RestartDone := Seq.nStep <> 8 AND Seq.nStep <> 9 AND Seq.nStep <> 0, StopDone := Shut AND NOT xPend, AbortDone := Shut AND NOT xPend, Stay := xPend,
    Ask := SEL(Seq.nStep = 7, 0, SEL(KgEnd > Ph.P1, 1, 2)),
    CanAccept := nHold = 2 AND Settled AND NOT HandAct AND Ph.HoldCause <> 5 AND Ph.HoldCause <> 6 AND Ph.HoldCause <> 7 AND ABS(rNow - WHold) <= Band,
    AcceptWhy := SEL(Ph.State = 1, 0, SEL(Settled, WhyNot(), SEL(ABS(rNow - KgEnd - rTare) > Band, 0, 17))),
    RestartWhy := SEL(nHold >= 2 AND NOT HandAct AND Settled, WhyNot(), SEL(ABS(rNow - WHold) > Band OR rOpen > 0.0, 0, 17)),
    AskWeight := nHold = 3 AND Ph.State = 3, WeightWhy := SEL(Settled, WhyNot(), 0), Live := FALSE, Keep := FALSE, Tm := Tm, Evt := Evt);
IF Ph.Started THEN
    xTared := FALSE;
    rStart := Sc.Kg;
    rTare := Sc.Kg;
    rFeed := 0.0;
    nPulse := 0;
    KgEnd := 0.0;
    InFlUsed := InFl;
    nHold := 0;
    nHand := 0;
    rOpen := 0.0;
    rRef := rStart;
    rExp := 0.0;
    xStill := FALSE;
    rHandC := 0.0;
    xBroken := FALSE;
    xPend := FALSE;
    rTank0 := Stock;
    xTank0 := NOT Tk.Bad;
    rValve := 0.0;
    xDoubt := FALSE;
    xLeak := FALSE;
    xFill := FALSE;
    xRise := FALSE;
    rLate := 0.0;
END_IF
IF Ph.State = 4 AND Ph.Entered AND Ph.HoldCause = 1 THEN
    rFeed := 0.0; // the operator has seen to it: a whole new time-out, or it would be held again at once
END_IF
IF Ph.LastNo = 817 THEN
    xDiff := TRUE; // it holds in the next pass
END_IF
// the weight over the hold
IF Ph.State = 1 THEN
    IF nHold = 2 THEN // the weight that the hold ended with counts, answer included: after a power loss in this pass the old one asked again, and it was booked twice
        rRef := WHold;
        rExp := 0.0;
        xStill := TRUE;
    END_IF
    nHold := 0;
    rLate := 0.0;
ELSIF (Ph.PowerBack OR (Ph.State = 2 AND Ph.Entered)) AND nHold = 0 THEN
    nHold := 1;
ELSIF Ph.WeightDec > 0 THEN // before the RESTART: both can come in one pass
    Ph.WgHeld := WHold;
    Ph.WgScale := rNow;
    Evt.Put2(Tm.MT, No, 19 + Ph.WeightDec, WHold, rNow);
    IF Ph.WeightDec = 1 THEN // the material is in the vessel: the scale counts; of the difference by hand is at most what the valve can have given
        rGot := LIMIT(0.0, rNow - WHold, rOpen);
        rErr := LIMIT(0.0, rNow - WHold - rGot, rLate); // through a valve that shut late: from the raw tank, not added
        IF rErr > 0.0 THEN
            Evt.Put(Tm.MT, No, 27, rErr);
        END_IF
        Ph.WgAdd := Ph.WgAdd + rNow - WHold - rGot - rErr;
    ELSE // the scale is wrong: new tare, the dose goes on by difference; a dose by hand counts by the numbers of the valve
        rGot := rOpen;
        Ph.WgOff := Ph.WgOff + rNow - WHold - rGot;
        rTare := rTare + rNow - WHold - rGot;
    END_IF
    Ph.WgHand := Ph.WgHand + rGot;
    xDoubt := xDoubt OR rOpen > 0.0;
    rOpen := 0.0;
    rLate := 0.0;
    WHold := rNow;
    nHold := 2;
ELSIF Ph.State = 4 AND Ph.Entered THEN
    nHold := 2; // the scale is back at the weight: no question any more
ELSIF Ph.LastNo = 317 THEN // behind the answer: a RESTART in the same pass was still refused for the old question
    OpenQuestion();
END_IF
IF Ph.State <> 6 AND Ph.State <> 8 THEN
    xBroken := FALSE;
END_IF
IF Ph.Entered AND (Ph.State = 6 OR Ph.State = 8) AND NOT xBroken THEN // broken off, once: an ABORT while it is STOPPING changes nothing any more
    xBroken := TRUE;
    tPend := 0.0;
    xPend := TRUE; // does the scale show what the dose has?
    nHold := MAX(nHold, 1);
    IF nHold < 2 THEN
        WHold := rRef + rExp;
    END_IF
    KgEnd := SEL(xTared, 0.0, WHold - rTare);
END_IF
IF xPend THEN // the phase stays STOPPING or ABORTING until the weight stands; without a scale until the level of the tank has come to rest
    tPend := tPend + Tm.TS;
    // a dosing valve that does not shut: not before the scale and the tank stand still
    // after a leak: what came last must have landed, so the time counts from the closing
    // STOPPED and ABORTED say that the weight is final: with a valve that is not shown shut only a person can say so, by the ACK of its alarm
    IF Settled OR (tPend >= 9.7 AND ((Shut AND (NOT xLeak OR tShut >= 9.7)) OR (NOT Shut AND xOpenSeen AND NOT xFall AND (Sc.Wt.Bad OR ABS(Sc.Kg - Sc.Ago(5.0)) < 0.4)))) OR Ph.State = 7 OR Ph.State = 9 THEN
        xPend := FALSE;
        xAsk := nHold = 3 OR rOpen > 0.0 OR NOT Settled;
        IF nHand > 0 THEN // a dose by hand: the same rule as in the hold, and nothing else may have come before it
            rGot := rNow - rHand;
            rErr := LREAL_TO_REAL(Feed.Out - rHandF);
            IF xAsk OR xHandBad OR ABS(rGot - rErr) > Tol OR ABS(rHand - WHold) > Band THEN
                xAsk := TRUE;
                Evt.Put2(Tm.MT, No, 18, rGot, rErr);
            ELSE
                Ph.WgHand := Ph.WgHand + rGot;
                WHold := WHold + rGot;
                Evt.Put2(Tm.MT, No, 17, rGot, rErr);
            END_IF
            nHand := 0;
        ELSE
            xAsk := xAsk OR ABS(rNow - WHold) > Band;
        END_IF
        xDoubt := xDoubt OR nHold = 3 OR rOpen > 0.0 OR NOT Settled OR (xAsk AND NOT xLeak); // a leak explains more weight than expected: the scale that stands still counts
        nHold := 2;
        IF xAsk THEN // without an answer: nothing is booked, both weights go into the record
            Ph.WgHeld := WHold;
            Ph.WgScale := SEL(Settled, Sc.Kg, rNow);
            Ph.Undecided := TRUE;
            Ph.DecOpen := 4;
            Evt.Put2(Tm.MT, No, 22, WHold, Ph.WgScale);
        END_IF
        rOpen := 0.0;
        KgEnd := SEL(xTared, 0.0, WHold - rTare);
    END_IF
ELSIF Ph.Accepted AND nHold = 2 THEN
    KgEnd := WHold - rTare;
END_IF

// weights
Net := SEL(xTared, 0.0, Sc.Kg - rTare);
rRate := 0.0;
IF Seq.nStep = 2 THEN
    rRate := Mat.RateC + SEL(Mat.Pump, Mat.RateF, 0.0);
ELSIF Seq.nStep = 3 OR Seq.nStep = 6 THEN
    rRate := Mat.RateF;
END_IF
rCtl := Net + rRate * SEL(tFlow > 5.0, 0.0, 1.0); // a rising weight shows 1 s late behind its filter of 1 s
rMiss := Ph.P1 - rCtl;

Seq(xGo := Ph.Going, xStop := Ph.State = 2 OR Ph.State = 3, xOff := NOT Ph.Going AND Ph.State <> 2 AND Ph.State <> 3, xTared := xTared,
    xStable := Sc.Spread(3.0) < 0.5, rRest := Mat.Settle, xCoarseDone := rMiss <= Mat.PreAct, xFineDone := rMiss <= InFlUsed,
    xShut := Shut AND tShut >= SEL(Mat.Pump, Mat.Pipe + Mat.Settle / 2.0 - 0.5, 0.0), // from the closing, not from the start of the step: a fine valve that shut 3 s late was weighed too early. The mean goes over Settle / 2; what lands in its first 0.5 s is the last 5 % of the flow
    xLow := KgEnd < Ph.P1 - Tol, xHigh := KgEnd > Ph.P1 + Tol, xPulseLeft := nPulse < 3, TS := Tm.TS);
nSteps := Steps();
Ph.StepNo := Seq.nStep;

IF Seq.nStep <> nStepOld THEN
    IF nStepOld = 1 AND (Seq.nStep = 2 OR Seq.nStep = 3) THEN
        rTare := Sc.Mean(3.0);
        xTared := TRUE;
    ELSIF Seq.nStep = 5 THEN
        KgEnd := Sc.Mean(Mat.Settle / 2.0) - rTare;
    END_IF
    IF Seq.nStep = 6 THEN
        nPulse := nPulse + 1;
    END_IF
    IF Seq.nStep = 10 THEN // learn from a good dose only
        rErr := KgEnd - Ph.P1;
        IF Ph.Holds = 0 AND nPulse = 0 AND ABS(rErr) < 3.0 * Tol THEN
            InFl := LIMIT(0.0, InFl + LIMIT(-0.3, 0.5 * rErr, 0.3), Mat.InMax);
        END_IF
    END_IF
    tFlow := 0.0;
    nStepOld := Seq.nStep;
ELSE
    tFlow := tFlow + Tm.TS;
END_IF

// outputs: only while the state model says RUNNING
xFeed := Ph.State = 1 AND (Seq.nStep = 2 OR Seq.nStep = 3 OR Seq.nStep = 6);
xWantC := xFeed AND Seq.nStep = 2 AND rMiss > Mat.PreAct;
xWantF := xFeed AND (Seq.nStep = 2 OR Seq.nStep = 6 OR rMiss > InFlUsed);
IF xFeed THEN
    rFeed := rFeed + Tm.TS;
END_IF
// by hand in a hold: only when the weight stands and no question is open, so that it can be weighed from the first gram on
xHandOk := NOT Ph.Held OR nHand > 0 OR (nHold = 2 AND Settled);
IF Mat.Pump THEN
    OwnC(Active := Ph.Active OR Owned, Held := Ph.Held AND nHold <> 3, Mode := Pmp.M.OpMode, Want := xWantF OR Pmp.M.OpStart, Healthy := xIlk AND NOT Soiled AND xHandOk, Dev := No * 2 - 1, MT := Tm.MT, Evt := Evt);
    Pmp(SetMode := SEL(OwnC.Lock, 0, OwnC.Q), AutoCmd := xWantF, AutoSpd := SEL(xWantC, 100.0 * Mat.RateF / Mat.RateC, 100.0), RunFb := F.PRun, OvlOk := F.POvl, SpdFb := F.PSpd, Ilk1 := OutClosed,
        Ilk2 := NOT Cip AND NOT Other AND NOT Soiled, Ilk3 := xKgOk AND xSrc, Perm1 := xHandOk, SpdMin := 10.0, Ramp := 0.0, TS := Tm.TS);
    OutC := FALSE;
    OutF := Pmp.Out;
    OutSpd := Pmp.Spd;
ELSE
    OwnC(Active := Ph.Active OR Owned, Held := Ph.Held AND nHold <> 3, Mode := XvC.OpMode, Want := xWantC OR XvC.OpOpen, Healthy := xIlk AND NOT Soiled AND xHandOk, Dev := No * 2 - 1, MT := Tm.MT, Evt := Evt);
    IF OwnC.Lock THEN
        XvC.OpMode := OwnC.Q;
    END_IF
    OwnF(Active := Ph.Active OR Owned, Held := Ph.Held AND nHold <> 3, Mode := XvF.OpMode, Want := xWantF OR XvF.OpOpen, Healthy := xIlk AND NOT Soiled AND xHandOk, Dev := No * 2, MT := Tm.MT, Evt := Evt);
    IF OwnF.Lock THEN
        XvF.OpMode := OwnF.Q;
    END_IF
    F_VlvPins(V := XvC, Trav := 8.0);
    F_VlvPins(V := XvF, Trav := 8.0);
    XvC(AutoCmd := xWantC, ZSO := F.CZso, ZSC := F.CZsc, Ilk1 := OutClosed, Ilk2 := NOT Cip AND NOT Other AND NOT Soiled, Ilk3 := xKgOk, Ilk4 := xHandOk, TS := Tm.TS);
    XvF(AutoCmd := xWantF, ZSO := F.FZso, ZSC := F.FZsc, Ilk1 := OutClosed, Ilk2 := NOT Cip AND NOT Other AND NOT Soiled, Ilk3 := xKgOk, Ilk4 := xHandOk, TS := Tm.TS);
    OutC := XvC.Out;
    OutF := XvF.Out;
    OutSpd := 0.0;
END_IF
IsShut(); // with the commands of this pass: the outlet is called after the doses
IF Ph.Held AND nHand = 0 AND nHold = 2 AND Settled AND NOT Shut THEN // opened by hand in this pass, nothing has flowed yet
    nHand := 1;
    rHand := rNow;
    rHandF := Feed.Out;
    rHandC := 0.0;
    xHandBad := FALSE;
END_IF
tShut := SEL(Shut, 0.0, MIN(tShut + Tm.TS, 1000.0));
HandAct := nHand > 0;
Ph.WgOpen := rOpen;
Ph.Target := Ph.P1;
IF Ph.State = 0 OR Ph.State >= 5 THEN
    Ph.Actual := KgEnd; // the final weight only when it is final
ELSIF nHold >= 2 THEN
    Ph.Actual := WHold - rTare;
ELSE
    Ph.Actual := Net;
END_IF
Ph.Remain := MAX(Ph.P1 - Ph.Actual, 0.0);
IF Ph.Entered AND (Ph.State = 5 OR Ph.State = 7 OR Ph.State = 9) THEN
    Ph.UsedBy := 0;
    Ph.Used := MAX(KgEnd - Ph.WgAdd, 0.0);
    IF xDoubt OR xLeak THEN
        IF xTank0 AND NOT Tk.Bad AND NOT xFill AND rTank0 - Stock > -3.0 THEN // it rose: somebody has filled it
            Ph.UsedBy := 1;
            Ph.Used := MAX(rTank0 - Stock, 0.0);
        ELSIF NOT xDoubt THEN // a leak or a lost limit, and the scale is good: all that came since the tare, also what an operator has booked as added
            Ph.Used := SEL(Settled AND xTared, Ph.Used, MAX(rNow - rTare, 0.0));
        ELSE // what a valve let through that was told to be shut is not in it, nobody has measured it: NoShut is in the record
            Ph.UsedBy := SEL(xLeak, 2, 3);
            Ph.Used := LREAL_TO_REAL(rValve);
        END_IF
        Evt.Put2(Tm.MT, No, 25, Ph.Used, INT_TO_REAL(Ph.UsedBy));
    END_IF
    Tot := Tot + Ph.Used;
END_IF
IF OpTotRst THEN
    OpTotRst := FALSE;
    Tot := 0.0;
END_IF

METHOD PRIVATE Steps : DINT // the active steps of the chart as one number, a bit each
Steps := BOOL_TO_DINT(Seq.Idle._x)
    + 2 * BOOL_TO_DINT(Seq.Tare._x)
    + 4 * BOOL_TO_DINT(Seq.Coarse._x)
    + 8 * BOOL_TO_DINT(Seq.Fine._x)
    + 16 * BOOL_TO_DINT(Seq.Settle._x)
    + 32 * BOOL_TO_DINT(Seq.Verify._x)
    + 64 * BOOL_TO_DINT(Seq.Pulse._x)
    + 128 * BOOL_TO_DINT(Seq.Decide._x)
    + 256 * BOOL_TO_DINT(Seq.Holding._x)
    + 512 * BOOL_TO_DINT(Seq.Resettle._x)
    + 1024 * BOOL_TO_DINT(Seq.Finished._x);
END_METHOD

METHOD PRIVATE Leaks // a dosing valve or the pump that does not follow its command to shut
VAR
    xC : BOOL;
    xF : BOOL;
END_VAR
xC := NOT Mat.Pump AND NOT F.CZsc AND NOT XvC.OpenCmd;
xF := SEL(Mat.Pump, NOT F.FZsc AND NOT XvF.OpenCmd, F.PRun AND NOT Pmp.M.RunCmd);
tLeak := SEL(xC OR xF, 0.0, MIN(tLeak + Tm.TS, 1000.0));
// in every state, also with no dose at work
xSeen := OpOpenAck;
IF xSeen THEN
    OpOpenAck := FALSE;
END_IF
IF tLeak < 10.0 THEN
    AlmOpen := FALSE;
    xOpenSeen := FALSE;
ELSIF NOT AlmOpen THEN
    AlmOpen := TRUE;
    Evt.Put(Tm.MT, No, 29, 0.0);
ELSIF xSeen AND NOT xOpenSeen THEN
    xOpenSeen := TRUE;
    Evt.Put(Tm.MT, No, 30, 0.0);
END_IF
IF tLeak >= 6.0 AND Ph.State >= 1 AND Ph.State <= 8 AND Ph.State <> 5 AND Ph.State <> 7 THEN // a coarse valve needs 3 s
    IF NOT Ph.NoShut THEN
        Ph.NoShut := TRUE;
        Evt.Put(Tm.MT, No, 24, 0.0);
    END_IF
    xLeak := TRUE;
END_IF
tFall := tFall + Tm.TS;
IF tFall >= 4.95 THEN
    xFall := NOT Tk.Bad AND rFall - Stock > 1.0;
    IF xRise AND NOT Tk.Bad THEN // it is still there a window later: filled, and no spike of the signal
        xFill := xFill OR Stock - rRise + LREAL_TO_REAL(Feed.Out - rRiseF) > MAX(Mat.Tank * 0.001, 1.0);
        xRise := FALSE;
    END_IF
    IF NOT xRise AND xFallOk AND NOT Tk.Bad AND Stock - rFall > MAX(Mat.Tank * 0.001, 1.0) THEN
        xRise := TRUE;
        rRise := rFall;
        rRiseF := rFallF;
    END_IF
    xFallOk := NOT Tk.Bad;
    rFall := Stock;
    rFallF := Feed.Out;
    tFall := 0.0;
END_IF
IF Tk.Bad THEN
    xFallOk := FALSE;
END_IF
// a valve that shuts, but late: what it can have let through longer than a good one, which takes three times its time constant
tLateC := SEL(xC, 0.0, MIN(tLateC + Tm.TS, 1000.0));
tLateF := SEL(xF, 0.0, MIN(tLateF + Tm.TS, 1000.0));
IF (Ph.State = 2 OR Ph.State = 3) AND NOT Mat.Pump THEN
    rLate := MIN(rLate + SEL(tLateC > 3.0 * Mat.TauC, 0.0, Mat.RateC * Tm.TS) + SEL(tLateF > 3.0 * Mat.TauF, 0.0, Mat.RateF * Tm.TS), 1000.0);
END_IF
END_METHOD

METHOD PRIVATE HandWeigh // a dose by hand: from the opening until the valve is shut and the weight stands
VAR
    rCalc : REAL;
END_VAR
IF Sc.Jump OR Sc.Wt.Bad THEN
    xHandBad := TRUE;
END_IF
IF NOT Ph.Held THEN // STOP and ABORT book it by the numbers of the valve, see above
    RETURN;
END_IF
nHand := SEL(Shut, 1, 2);
IF nHand = 2 AND Settled THEN
    rGot := rNow - rHand;
    rCalc := LREAL_TO_REAL(Feed.Out - rHandF);
    IF NOT xHandBad AND ABS(rGot - rCalc) <= Tol THEN
        Ph.WgHand := Ph.WgHand + rGot;
        WHold := WHold + rGot;
        Evt.Put2(Tm.MT, No, 17, rGot, rCalc);
    ELSE
        Evt.Put2(Tm.MT, No, 18, rGot, rCalc);
        rOpen := MAX(rCalc, 0.01);
        OpenQuestion();
    END_IF
    nHand := 0;
    nHandAll := nHandAll + 1;
END_IF
END_METHOD

METHOD PRIVATE OpenQuestion
IF nHold <> 3 THEN
    Evt.Put2(Tm.MT, No, 19, WHold, rNow);
END_IF
nHold := 3;
Ph.WgHeld := WHold;
Ph.WgScale := rNow;
END_METHOD

METHOD PRIVATE Share : REAL // measured flow / flow by the numbers of the valves over the last seconds; Secs: so long ago
VAR_INPUT
    Secs : REAL;
    Recent : BOOL; // look at the last 1 to 3 s only
END_VAR
VAR
    rL : REAL;
    rM : REAL;
END_VAR
rL := SEL(Recent, MAX(Mat.WinC, Mat.WinF), 1.0); // 1 s: what came longer ago still hangs in the filter of the scale
rM := LREAL_TO_REAL(Feed.Ago(Secs) - Feed.Ago(Secs + rL));
IF Recent AND rM < 2.0 * Mat.Band THEN // a small flow drowns in the noise of 1 s
    rL := 3.0;
    rM := LREAL_TO_REAL(Feed.Ago(Secs) - Feed.Ago(Secs + rL));
END_IF
Share := 1.0;
IF rM >= SEL(Recent, 2.0 * Mat.Band, 0.05) THEN
    Share := LIMIT(0.0, (Sc.Ago(Secs) - Sc.Ago(Secs + rL)) / rM, 1.2);
END_IF
END_METHOD

METHOD PRIVATE WhyNot : INT // the weight cannot be used now: the scale is bad, or it has not settled
WhyNot := SEL(Sc.Wt.Bad OR Sc.tGood <= Mat.Settle, 18, 19);
END_METHOD

METHOD PRIVATE Keep // no number, or an impossible one: the last good one comes back
VAR_INPUT
    pX : POINTER TO REAL;
    n : INT;
    LoLim : REAL;
    HiLim : REAL;
END_VAR
F_Fix(ADR(aGood[n]), LoLim, HiLim, MAX(LoLim, 0.0));
F_Fix(pX, LoLim, HiLim, aGood[n]);
aGood[n] := pX^;
END_METHOD

METHOD IsShut
IF Mat.Pump THEN
    Shut := NOT F.PRun AND NOT Pmp.M.RunCmd;
ELSE
    Shut := fbC.Q AND fbF.Q AND NOT XvC.OpenCmd AND NOT XvF.OpenCmd;
END_IF
END_METHOD
END_FUNCTION_BLOCK
