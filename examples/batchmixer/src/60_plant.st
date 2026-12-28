// The plant model: tanks, valves, pumps, vessel, load cells, jacket, transfer, CIP skid. All faults for the tests are inputs of it.
// Time step 0.1 s. Not part of a real plant: there the field signals come from the I/O.

// What the program sends out
TYPE ST_Cmd :
STRUCT
    C : ARRAY[1..CFG.nMat] OF BOOL; // coarse valves
    F : ARRAY[1..CFG.nMat] OF BOOL; // fine valves, or the dosing pump
    Spd : ARRAY[1..CFG.nMat] OF REAL; // speed of the dosing pump
    Ag : BOOL;
    AgSpd : REAL;
    Steam : BOOL; // steam shut-off
    Heat : REAL; // %
    Cool : REAL; // %
    Outlet : BOOL;
    P1 : BOOL; // routes
    P2 : BOOL;
    Pump : BOOL; // transfer pump
    CSup : BOOL; // CIP supply valve
    CPmp : BOOL; // supply pump
    CRet : BOOL; // return valve
    CRPmp : BOOL; // return pump
    Medium : INT; // for the CIP skid: 0 none, 1 water, 2 caustic, 3 acid
    MedT : REAL; // set value of the supply temperature
END_STRUCT
END_TYPE

// What comes from the field
TYPE ST_Field :
STRUCT
    D : ARRAY[1..CFG.nMat] OF ST_DoseField;
    WtMa : REAL := 4.0; // load cells
    TtMa : REAL := 4.0; // vessel temperature 0..150 degC
    CtMa : REAL := 4.0; // conductivity of the CIP return 0..100 mS/cm
    TrMa : REAL := 4.0; // temperature of the CIP return 0..100 degC
    L1Ma : REAL := 4.0; // product tanks 0..3300 kg
    L2Ma : REAL := 4.0;
    AgRun : BOOL;
    AgOvl : BOOL := TRUE;
    AgSpd : REAL;
    StZso : BOOL;
    StZsc : BOOL := TRUE;
    HeatPos : REAL;
    CoolPos : REAL;
    OutZso : BOOL;
    OutZsc : BOOL := TRUE;
    P1Zso : BOOL;
    P1Zsc : BOOL := TRUE;
    P2Zso : BOOL;
    P2Zsc : BOOL := TRUE;
    PmpRun : BOOL;
    SupZso : BOOL;
    SupZsc : BOOL := TRUE;
    SupRun : BOOL;
    RetZso : BOOL;
    RetZsc : BOOL := TRUE;
    RetRun : BOOL;
END_STRUCT
END_TYPE

// An on / off valve: first order, limit switches at 5 % and 95 %
FUNCTION_BLOCK FB_VMOD
VAR_INPUT
    Q : BOOL;
    Tau : REAL := 0.7; // s
    Stuck : INT; // fault: 0 none, 1 closed, 2 open, 3 at StuckPos
    StuckPos : REAL := 0.3;
    LostZsc : BOOL; // fault: the closed limit switch gives no signal, whatever the valve does
    Block : REAL := 1.0; // fault: share of the flow that still passes, the switches say nothing about it
    TS : REAL;
END_VAR
VAR_OUTPUT
    Pass : REAL; // share of the nominal flow
    Zso : BOOL;
    Zsc : BOOL := TRUE;
END_VAR
VAR_OUTPUT RETAIN // the plant does not stop with the controller
    Pos : REAL; // 0..1
END_VAR
CASE Stuck OF
    1: Pos := 0.0;
    2: Pos := 1.0;
    3: Pos := StuckPos;
ELSE
    Pos := Pos + (SEL(Q, 0.0, 1.0) - Pos) * MIN(TS / Tau, 1.0);
END_CASE
Zso := Pos > 0.95;
Zsc := Pos < 0.05 AND NOT LostZsc;
Pass := SEL(Pos < 0.02, Pos, 0.0) * Block; // the plug sits tight below 2 %
END_FUNCTION_BLOCK

// A motor: runs 0.5 s after its contactor
FUNCTION_BLOCK FB_MMOD
VAR_INPUT
    Q : BOOL;
    Trip : BOOL; // fault: overload relay
    TS : REAL;
END_VAR
VAR_OUTPUT
    Run : BOOL;
    Ovl : BOOL := TRUE;
END_VAR
VAR
    fbOn : FB_DLY;
    fbOff : FB_DLY;
END_VAR
fbOn(X := Q AND NOT Trip, DLY := 0.5, TS := TS);
fbOff(X := NOT Q, DLY := 0.5, TS := TS);
Run := ((Run AND NOT fbOff.Q) OR fbOn.Q) AND NOT Trip;
Ovl := NOT Trip;
END_FUNCTION_BLOCK

FUNCTION_BLOCK FB_PLANT
VAR_INPUT
    Cmd : ST_Cmd;
    WJump : REAL; // fault: kg added to the load cells
    AgTrip : BOOL; // fault: agitator overload
    AgShare : REAL := 1.0; // fault: share of its speed that the agitator reaches
    PmpDry : BOOL; // fault: the transfer pump runs and moves nothing
    RetBlock : BOOL; // fault: CIP return blocked
    Disturb : REAL; // kW taken from the vessel
    WtBreak : BOOL; // fault: wire of the load cells
    WtNaN : BOOL; // fault: the input card gives no number
    LtBreak : BOOL; // fault: wires of the levels of the raw tanks
    LpBreak : BOOL; // fault: wires of the levels of the product tanks
    TtBreak : BOOL; // fault: wire of the vessel temperature
    TtAdd : REAL; // fault: K added to its signal
    AgMute : BOOL; // fault: running and speed feedback of the agitator are missing, it turns
    Blip : DWORD; // fault: field signals that show the opposite, a bit each; see the end of the block
    Quiet : BOOL; // no noise
    Seed : UDINT := 12345;
    TS : REAL;
END_VAR
VAR_OUTPUT
    F : ST_Field;
END_VAR
VAR_OUTPUT RETAIN // a real plant keeps its content when the controller stops
    aStock : ARRAY[1..CFG.nMat] OF LREAL; // kg
    Mass : LREAL; // content of the vessel, kg
    aPipe : ARRAY[1..CFG.nMat, 0..14] OF REAL; // 1.5 s on the way
    kPipe : INT;
    Tv : LREAL := 20.0; // degC
    Tank1 : LREAL; // product tanks, kg
    Tank2 : LREAL;
    xFilled : BOOL;
END_VAR
VAR_OUTPUT
    Qh : REAL; // kW
    Qc : REAL;
    nBoth : DINT; // passes in which steam and cooling water flowed together: must stay 0
    aDosed : ARRAY[1..CFG.nMat] OF LREAL; // kg landed, since the cold start
    QOut : REAL; // kg/s
    QSup : REAL;
    QRet : REAL;
END_VAR
VAR
    VC : ARRAY[1..CFG.nMat] OF FB_VMOD;
    VF : ARRAY[1..CFG.nMat] OF FB_VMOD;
    PD : ARRAY[1..CFG.nMat] OF FB_MMOD;
    VSt : FB_VMOD;
    VOut : FB_VMOD;
    VP1 : FB_VMOD;
    VP2 : FB_VMOD;
    VSup : FB_VMOD;
    VRet : FB_VMOD;
    MAg : FB_MMOD;
    MPmp : FB_MMOD;
    MSup : FB_MMOD;
    MRet : FB_MMOD;
    HeatStuck : INT; // fault of the heating control valve: 0 none, 1 closed, 2 open
    HeatV : REAL; // valve positions behind their actuators, 0..1
    CoolV : REAL;
    JHeat : LREAL; // the jacket follows the valves in 60 s
    JCool : LREAL;
    TSens : LREAL := 20.0; // the sensor in 15 s
    AgV : REAL; // speed, %
    rA : LREAL;
    aMed : ARRAY[0..199] OF REAL; // 20 s of return pipe
    aMedT : ARRAY[0..199] OF REAL;
    kMed : INT;
    Cond : LREAL := 0.1; // mS/cm at the sensor
    SupT : LREAL := 20.0;
    RetT : LREAL := 20.0;
    i : INT;
    q : REAL;
    rIn : LREAL;
    rNoise : REAL;
    nNaN : DWORD := 16#7FC00000;
    pNaN : POINTER TO REAL;
END_VAR
VAR CONSTANT
    aCond : ARRAY[0..3] OF REAL := [0.1, 0.1, 75.0, 50.0];
END_VAR
IF NOT xFilled THEN
    xFilled := TRUE;
    FOR i := 1 TO CFG.nMat DO
        aStock[i] := CFG.aMat[i].Start;
    END_FOR
END_IF
// agitator, ramp by the converter
MAg(Q := Cmd.Ag, Trip := AgTrip, TS := TS);
AgV := SEL(MAg.Run, MAX(AgV - 50.0 * TS, 0.0), Cmd.AgSpd * AgShare);
F.AgRun := MAg.Run AND NOT AgMute;
F.AgOvl := MAg.Ovl;
F.AgSpd := SEL(AgMute, AgV, 0.0);

// dosing: what leaves the valve lands 1.5 s later
kPipe := (LIMIT(0, kPipe, 14) + 1) MOD 15; // written from outside, it must stay a place of the array
FOR i := 1 TO CFG.nMat DO
    IF CFG.aMat[i].Pump THEN
        PD[i](Q := Cmd.F[i], TS := TS);
        VC[i].Block := MAX(VC[i].Block, 0.0);
        q := SEL(PD[i].Run, 0.0, CFG.aMat[i].RateC * Cmd.Spd[i] / 100.0) * VC[i].Block;
        F.D[i].PRun := PD[i].Run;
        F.D[i].POvl := PD[i].Ovl;
        F.D[i].PSpd := SEL(PD[i].Run, 0.0, Cmd.Spd[i]);
    ELSE
        VC[i](Q := Cmd.C[i], Tau := 1.0, TS := TS);
        VF[i](Q := Cmd.F[i], Tau := 0.5, TS := TS);
        q := CFG.aMat[i].RateC * VC[i].Pass + CFG.aMat[i].RateF * VF[i].Pass;
        F.D[i].CZso := VC[i].Zso;
        F.D[i].CZsc := VC[i].Zsc;
        F.D[i].FZso := VF[i].Zso;
        F.D[i].FZsc := VF[i].Zsc;
    END_IF
    IF aStock[i] <= CFG.aMat[i].Heel THEN
        q := 0.0;
    END_IF
    q := q * (1.0 + 0.03 * Gauss()) * TS; // kg in this pass
    aStock[i] := aStock[i] - q;
    rIn := aPipe[i, kPipe];
    aPipe[i, kPipe] := q;
    IF Mass + rIn > 0.001 THEN // it comes at 20 degC
        Tv := (Tv * Mass + 20.0 * rIn) / (Mass + rIn);
    END_IF
    Mass := Mass + rIn;
    aDosed[i] := aDosed[i] + rIn;
    F.D[i].LtMa := SEL(LtBreak, LREAL_TO_REAL(4.0 + 16.0 * aStock[i] / (CFG.aMat[i].Tank * 1.1)), 0.0);
END_FOR

// jacket and vessel
VSt(Q := Cmd.Steam, TS := TS);
CASE HeatStuck OF
    1: HeatV := 0.0;
    2: HeatV := 1.0;
ELSE
    HeatV := HeatV + (Cmd.Heat / 100.0 - HeatV) * TS / 2.0;
END_CASE
CoolV := CoolV + (Cmd.Cool / 100.0 - CoolV) * TS / 2.0;
IF VSt.Pass * HeatV > 0.01 AND CoolV > 0.01 THEN
    nBoth := nBoth + 1;
END_IF
JHeat := JHeat + (VSt.Pass * HeatV - JHeat) * TS / 60.0;
JCool := JCool + (CoolV - JCool) * TS / 60.0;
rA := 0.4 + 0.6 * AgV / 100.0;
Qh := LREAL_TO_REAL(JHeat * 1.2 * (140.0 - Tv) * rA);
Qc := LREAL_TO_REAL(JCool * 2.0 * (Tv - 12.0) * rA);
Tv := Tv + (Qh - Qc - 0.02 * (Tv - 20.0) - Disturb) * TS / (Mass * 3.9 + 150.0);
TSens := TSens + (Tv - TSens) * TS / 15.0;
F.StZso := VSt.Zso;
F.StZsc := VSt.Zsc;
F.HeatPos := HeatV * 100.0;
F.CoolPos := CoolV * 100.0;

// outlet, routes, transfer pump, CIP return
VOut(Q := Cmd.Outlet, TS := TS);
VP1(Q := Cmd.P1, TS := TS);
VP2(Q := Cmd.P2, TS := TS);
VSup(Q := Cmd.CSup, TS := TS);
VRet(Q := Cmd.CRet, TS := TS);
MPmp(Q := Cmd.Pump, TS := TS);
MSup(Q := Cmd.CPmp, TS := TS);
MRet(Q := Cmd.CRPmp, TS := TS);
QOut := 0.0;
IF MPmp.Run AND NOT PmpDry AND Mass > 2.0 THEN
    QOut := 3.0 * MIN(VOut.Pass, MIN(VP1.Pass + VP2.Pass, 1.0));
END_IF
IF VP1.Pass + VP2.Pass > 0.0 THEN
    Tank1 := Tank1 + QOut * TS * VP1.Pass / (VP1.Pass + VP2.Pass);
    Tank2 := Tank2 + QOut * TS * VP2.Pass / (VP1.Pass + VP2.Pass);
END_IF
QSup := SEL(MSup.Run, 0.0, 2.0) * VSup.Pass;
QRet := 0.0;
IF MRet.Run AND NOT RetBlock AND Mass > 0.5 THEN
    QRet := 2.2 * MIN(VOut.Pass, VRet.Pass);
END_IF
SupT := SupT + (SEL(Cmd.Medium > 0, 20.0, Cmd.MedT) - SupT) * TS / 120.0;
IF QSup > 0.0 THEN // the vessel takes the temperature of what is sprayed in
    Tv := Tv + (SupT - Tv) * QSup * TS * 3.9 / (Mass * 3.9 + 150.0);
END_IF
Mass := MAX(Mass - QOut * TS + (QSup - QRet) * TS, 0.0);
kMed := (LIMIT(0, kMed, 199) + 1) MOD 200;
IF QRet > 0.0 THEN
    Cond := Cond + (aMed[kMed] - Cond) * TS / 45.0;
    RetT := RetT + (aMedT[kMed] - RetT) * TS / 45.0;
END_IF
aMed[kMed] := SEL(QSup > 0.0, LREAL_TO_REAL(Cond), aCond[LIMIT(0, Cmd.Medium, 3)]);
aMedT[kMed] := SEL(QSup > 0.0, LREAL_TO_REAL(RetT), LREAL_TO_REAL(SupT) - 1.0);

// transmitters
rNoise := SEL(Quiet, (0.1 + 0.3 * AgV / 100.0) * Gauss(), 0.0);
F.WtMa := SEL(WtBreak, LREAL_TO_REAL(4.0 + 16.0 * (Mass + rNoise + WJump) / 1500.0), 0.0);
IF WtNaN THEN
    pNaN := ADR(nNaN);
    F.WtMa := pNaN^;
END_IF
F.TtMa := SEL(TtBreak, LREAL_TO_REAL(4.0 + 16.0 * (TSens + TtAdd) / 150.0), 0.0);
F.CtMa := LREAL_TO_REAL(4.0 + 16.0 * Cond / 100.0);
F.TrMa := LREAL_TO_REAL(4.0 + 16.0 * RetT / 100.0);
F.L1Ma := SEL(LpBreak, LREAL_TO_REAL(4.0 + 16.0 * Tank1 / 3300.0), REAL#0.0);
F.L2Ma := SEL(LpBreak, LREAL_TO_REAL(4.0 + 16.0 * Tank2 / 3300.0), REAL#0.0);
F.OutZso := VOut.Zso;
F.OutZsc := VOut.Zsc;
F.P1Zso := VP1.Zso;
F.P1Zsc := VP1.Zsc;
F.P2Zso := VP2.Zso;
F.P2Zsc := VP2.Zsc;
F.SupZso := VSup.Zso;
F.SupZsc := VSup.Zsc;
F.RetZso := VRet.Zso;
F.RetZsc := VRet.Zsc;
F.PmpRun := MPmp.Run;
F.SupRun := MSup.Run;
F.RetRun := MRet.Run;
IF Blip <> 0 THEN
    F.OutZso := F.OutZso XOR Blip.0;
    F.OutZsc := F.OutZsc XOR Blip.1;
    F.D[1].CZsc := F.D[1].CZsc XOR Blip.2;
    F.D[1].FZsc := F.D[1].FZsc XOR Blip.3;
    F.P1Zso := F.P1Zso XOR Blip.4;
    F.P1Zsc := F.P1Zsc XOR Blip.5;
    F.P2Zsc := F.P2Zsc XOR Blip.6;
    F.RetZso := F.RetZso XOR Blip.7;
    F.RetZsc := F.RetZsc XOR Blip.8;
    F.SupZso := F.SupZso XOR Blip.9;
    F.SupZsc := F.SupZsc XOR Blip.10;
    F.RetRun := F.RetRun XOR Blip.11;
    F.SupRun := F.SupRun XOR Blip.12;
    F.PmpRun := F.PmpRun XOR Blip.13;
    F.CoolPos := SEL(Blip.14, F.CoolPos, 50.0);
    F.StZsc := F.StZsc XOR Blip.15;
    F.HeatPos := SEL(Blip.16, F.HeatPos, 50.0);
    F.D[2].CZsc := F.D[2].CZsc XOR Blip.17;
END_IF
// a random number with mean 0 and standard deviation 1: twelve even ones
METHOD PRIVATE Gauss : REAL
VAR
    j : INT;
    rSum : REAL;
END_VAR
IF Quiet THEN
    Gauss := 0.0;
    RETURN;
END_IF
rSum := -6.0;
FOR j := 1 TO 12 DO
    Seed := Seed * 1664525 + 1013904223;
    rSum := rSum + UDINT_TO_REAL(SHR(Seed, 8)) / 16777216.0;
END_FOR
Gauss := rSum;
END_METHOD
END_FUNCTION_BLOCK
