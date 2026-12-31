// The mixing unit: scale, dosing lines, vessel devices, phases. It sees field signals and gives commands; the plant model or the I/O is outside.
// Order in a pass: measurements, interlocks, phases with their devices, the shared devices behind them.
FUNCTION_BLOCK FB_UNIT
VAR_INPUT
    F : ST_Field;
    Tm : ST_Time;
    Stamp : STRING(19); // wall clock for reports and batch numbers
    Wall : UDINT; // the same in s; 0 = not known yet
END_VAR
VAR_OUTPUT
    Cmd : ST_Cmd;
    DoseOn : BOOL; // a dose is running or one of its valves is not closed: the outlet stays shut
    OutClosed : BOOL;
    CipOn : BOOL;
    Route : INT; // owner of the outlet: 0 free, 1 TRANSFER, 2 CIP
    nCall : DINT;
END_VAR
VAR_INPUT
    OpTotRst : BOOL; // operator: the totals of all materials to 0
END_VAR
VAR_INPUT RETAIN
    CleanHrs : REAL := 24.0; // h that a cleaning is good for
END_VAR
VAR_OUTPUT RETAIN
    Clean : BOOL;
    CleanAt : LREAL; // model time of the last cleaning
    Soiled : BOOL; // cleaning liquid was let in and the CIP has not come to its end
END_VAR
VAR_OUTPUT RETAIN
    Reject : BOOL; // the vessel holds product of a batch that was aborted or stopped: until it is pumped out or cleaned
END_VAR
VAR RETAIN
    nWallOld : UDINT;
    xProd : BOOL; // product of this batch has come into the vessel, and no TRANSFER has emptied it since
END_VAR
VAR_INPUT // blocks with operator pins: as inputs the pages can write them
//@mat     Dose# : FB_DOSE; // %
    Agi : FB_AGITATE;
    Temp : FB_TEMP;
    Trf : FB_TRANSFER;
    Cip : FB_CIP;
    Rcp : FB_RECIPES;
    Proc : FB_PROC;
    XvOut : LibValve;
    Late : FB_LATE;
    Full : FB_FULL;
    OpAlmAck : BOOL; // operator: seen, a valve is not shut
END_VAR
VAR
    Evt : FB_EVTS;
    Sc : FB_SCALE;
    Chk : ST_Checks;
    apPh : ARRAY[1..CFG.phTransfer] OF POINTER TO FB_PHASE;
    apDose : ARRAY[1..CFG.nMat] OF POINTER TO FB_DOSE; // for the pages
    OwnOut : FB_OWN;
    fbOutO : FB_SURE; // limit switches of the outlet
    fbOutC : FB_SURE;
    fbSup : FB_DLY;
    xTotRst : BOOL;
    aBusy : ARRAY[1..CFG.nMat] OF BOOL;
    rHrsOk : REAL := 24.0;
    tHrs : REAL;
    xOutHeld : BOOL;
    xWall : BOOL;
    xCleaned : BOOL; // since the start of the controller
    xOwned : BOOL;
    rOff : LREAL; // s that the controller was off, for one pass
    i : INT;
END_VAR
nCall := nCall + 1;
Evt.Scrub();
Sc(Raw := F.WtMa, TS := Tm.TS);
// the model time stands still while the controller is off, a clean vessel and caustic on steel do not
rOff := 0.0;
IF Wall > 0 THEN
    IF NOT xWall THEN
        xWall := TRUE;
        IF nWallOld = 0 THEN
            rOff := 1.0E7; // there was never a clock: nobody knows either
        ELSIF Wall > nWallOld THEN
            rOff := UDINT_TO_LREAL(Wall - nWallOld);
        ELSIF Wall < nWallOld THEN
            rOff := 1.0E7; // the clock was set back meanwhile: nobody knows how long it was, so it was too long
        END_IF
        IF NOT xCleaned THEN // cleaned since the start: the time off was before that
            CleanAt := CleanAt - rOff;
        END_IF
    END_IF
    nWallOld := Wall;
END_IF
fbOutO(X := F.OutZso, Stay := XvOut.OpenCmd, TS := Tm.TS);
fbOutC(X := F.OutZsc, Stay := NOT XvOut.OpenCmd, TS := Tm.TS);
OutClosed := fbOutC.Q AND NOT XvOut.OpenCmd;
CipOn := Cip.CipOn;
F_Fix(ADR(rHrsOk), 0.0, 1000.0, 24.0);
tHrs := CleanHrs;
rHrsOk := LIMIT(0.0, F_Num(tHrs, rHrsOk), 1000.0);
F_Back(ADR(CleanHrs), tHrs, rHrsOk);
F_FixL(ADR(CleanAt), -1.0E10, 1.0E10, -1.0E10); // spoiled: too long ago

// the batch: what START needs, then the procedure, which gives its commands before the phases are called
//@mat apPh[$] := ADR(Dose#.Ph);
//@mat apDose[$] := ADR(Dose#);
apPh[CFG.phAgitate] := ADR(Agi.Ph);
apPh[CFG.phTemp] := ADR(Temp.Ph);
apPh[CFG.phTransfer] := ADR(Trf.Ph);
Rcp(Frozen := Proc.InBatch, MT := Tm.MT, Evt := Evt);
Chk.Rcp := Rcp.Ok;
Chk.Stock := TRUE;
//@mat Chk.Stock := Chk.Stock AND (Rcp.aNeed[$] = 0.0 OR Dose#.Stock - CFG.aMat[$].Heel >= Rcp.aNeed[$] * 1.05);
Chk.Empty := Sc.Kg < 5.0 AND NOT Sc.Wt.Bad;
Chk.Clean := Clean AND (xWall OR xCleaned); // without a clock nobody knows how long the controller was off
Chk.Outlet := OutClosed;
Chk.Dest := Route = 0 AND ((Rcp.Dest = 1 AND Trf.Room1 >= Rcp.Mass * 1.05) OR (Rcp.Dest = 2 AND Trf.Room2 >= Rcp.Mass * 1.05));
Chk.NoCip := NOT CipOn AND (Cip.Ph.State = 0 OR Cip.Ph.State = 5);
Chk.Dev := NOT Agi.Ag.M.Fault AND NOT Agi.Ag.M.Tripped AND NOT Temp.xDev AND NOT Temp.Trip AND NOT Trf.xDev AND NOT Cip.xDev AND NOT XvOut.Fault AND NOT Sc.Wt.Bad;
//@mat Chk.Dev := Chk.Dev AND NOT Dose#.xDev AND NOT Dose#.Tk.Bad;
Chk.Auto := Agi.Ag.M.OpMode = 2 AND Temp.TcvC.OpMode = 2 AND Temp.TcvH.OpMode = 2 AND Temp.XvSt.OpMode = 2 AND Temp.Tic.OpMode = 3 AND Trf.XvP1.OpMode = 2 AND Trf.XvP2.OpMode = 2
    AND Trf.Pmp.OpMode = 2 AND XvOut.OpMode = 2 AND Cip.XvS.OpMode = 2 AND Cip.XvR.OpMode = 2 AND Cip.PmpS.OpMode = 2 AND Cip.PmpR.OpMode = 2;
//@mat Chk.Auto := Chk.Auto AND Dose#.InAuto;
Chk.Free := NOT DoseOn;
FOR i := 1 TO CFG.phTransfer DO
    Chk.Free := Chk.Free AND apPh[i]^.State = 0;
END_FOR
Proc(pPh := apPh, Chk := Chk, Kg := Sc.Kg, LateKg := Late.Sum, Stamp := Stamp, Tm := Tm, Rc := Rcp, Evt := Evt);
IF Proc.Ph.Started THEN // the start checks have seen an empty vessel
    Reject := FALSE;
ELSIF Proc.Ph.Entered AND (Proc.Ph.State = 7 OR Proc.Ph.State = 9) THEN
    Reject := Sc.Wt.Bad OR Sc.Kg >= 5.0;
    FOR i := 1 TO CFG.nMat DO // whatever the scale says now
        Reject := Reject OR (xProd AND Proc.Rep.aCons[i] > 0.5);
    END_FOR
END_IF
xOwned := Proc.InBatch; // the batch owns every device; by hand only those of a phase that is HELD, or something would come into the vessel or leave it unseen
xTotRst := OpTotRst;
IF xTotRst THEN
    OpTotRst := FALSE;
//@mat     Dose#.OpTotRst := TRUE;
END_IF

IF OpAlmAck THEN
    OpAlmAck := FALSE;
//@mat     Dose#.OpOpenAck := TRUE;
END_IF

// one scale, one dose: a line is busy from START until nothing can flow any more
//@mat aBusy[$] := F_Busy(Dose#.Ph.State, Dose#.Shut);
//@mat Dose#(Mat := CFG.aMat[$], F := F.D[$], No := $, Other := OtherBusy($), OutClosed := OutClosed, Cip := CipOn, Soiled := Soiled, InBatch := Proc.InBatch, Owned := xOwned, Tm := Tm, Sc := Sc, Evt := Evt);
//@mat aBusy[$] := F_Busy(Dose#.Ph.State, Dose#.Shut);
//@mat Cmd.C[$] := Dose#.OutC;
//@mat Cmd.F[$] := Dose#.OutF;
//@mat Cmd.Spd[$] := Dose#.OutSpd;
DoseOn := OtherBusy(0);
xProd := xProd OR DoseOn;

// the vessel's outlet and what lies behind it has one owner; who comes second waits
IF (Route = 1 AND NOT Trf.RouteReq) OR (Route = 2 AND NOT Cip.RouteReq) THEN
    Route := 0;
END_IF
IF Route = 0 THEN
    IF Trf.RouteReq AND NOT Soiled THEN // a TRANSFER behind a broken off CIP goes on waiting
        Route := 1;
    ELSIF Cip.RouteReq THEN
        Route := 2;
    END_IF
END_IF

Agi(RunFb := F.AgRun, Ovl := F.AgOvl, SpdFb := F.AgSpd, Kg := Sc.Kg, KgBad := Sc.Wt.Bad, InBatch := Proc.InBatch, Owned := xOwned, Tm := Tm, Evt := Evt);
Cmd.Ag := Agi.Ag.Out;
Cmd.AgSpd := Agi.Ag.Spd;
Temp(TtMa := F.TtMa, StZso := F.StZso, StZsc := F.StZsc, HeatFb := F.HeatPos, CoolFb := F.CoolPos, AgOk := Agi.Ok20, InBatch := Proc.InBatch, Owned := xOwned, Tm := Tm, Evt := Evt);
Cmd.Steam := Temp.XvSt.Out;
Cmd.Heat := Temp.TcvH.Pos;
Cmd.Cool := Temp.TcvC.Pos;
Trf(F1o := F.P1Zso, F1c := F.P1Zsc, F2o := F.P2Zso, F2c := F.P2Zsc, PmpRun := F.PmpRun, L1Ma := F.L1Ma, L2Ma := F.L2Ma, Kg := Sc.Kg, KgBad := Sc.Wt.Bad, OutOpen := fbOutO.Q,
    OutShut := OutClosed, OutFault := XvOut.Fault, RouteMine := Route = 1, RetShut := Cip.RetShut, Soiled := Soiled, CipOn := CipOn, CipBusy := Cip.RouteReq, DoseOn := DoseOn, Reject := Reject, InBatch := Proc.InBatch, Owned := xOwned, Tm := Tm, Evt := Evt);
IF Trf.Ph.Entered AND Trf.Ph.State = 5 AND Sc.Kg < 5.0 AND NOT Sc.Wt.Bad THEN
    Reject := FALSE;
    xProd := FALSE;
END_IF
Cmd.P1 := Trf.XvP1.Out;
Cmd.P2 := Trf.XvP2.Out;
Cmd.Pump := Trf.Pmp.Out;
Cip(SupO := F.SupZso, SupC := F.SupZsc, SupRun := F.SupRun, RetOp := F.RetZso, RetCl := F.RetZsc, RetRun := F.RetRun, CtMa := F.CtMa, TrMa := F.TrMa, Kg := Sc.Kg, KgBad := Sc.Wt.Bad,
    OutOpen := fbOutO.Q, OutShut := OutClosed, OutFault := XvOut.Fault, RouteMine := Route = 2, RouteTrf := Route = 1, Soiled := Soiled, OffSecs := rOff, ClockOk := xWall, ProdShut := Trf.Shut, DoseOn := DoseOn, Batch := Proc.InBatch, Owned := xOwned, Tm := Tm, Evt := Evt);
Cmd.CSup := Cip.XvS.Out;
Cmd.CPmp := Cip.PmpS.Out;
Cmd.CRet := Cip.XvR.Out;
Cmd.CRPmp := Cip.PmpR.Out;
Cmd.Medium := Cip.Medium;
Cmd.MedT := Cip.MedT;

// clean: from the end of a cleaning until its time is over; the first product in the vessel takes it away
fbSup(X := F.SupRun AND NOT Cip.PmpS.RunCmd, DLY := 1.0, TS := Tm.TS); // a feedback for less than 1 s without a command is no liquid
IF (F.SupRun AND Cip.PmpS.RunCmd) OR fbSup.Q THEN
    Soiled := TRUE;
END_IF
IF Cip.Finished THEN
    Soiled := FALSE;
    Reject := FALSE;
    Clean := TRUE;
    xCleaned := TRUE;
    CleanAt := Tm.MT;
    Evt.Put(Tm.MT, CFG.phCip, 14, 0.0);
ELSIF Clean AND (Soiled OR Tm.MT - CleanAt > CleanHrs * 3600.0 OR DoseOn OR (Cip.Ph.Active AND Cip.Ph.State <> 5)) THEN
    Clean := FALSE;
    Evt.Put(Tm.MT, CFG.phCip, 15, 0.0);
END_IF

// one of them is held, and the other one is not at work: COMPLETE and not yet reset does not count
xOutHeld := (Trf.Ph.Held OR Cip.Ph.Held) AND (NOT Trf.Ph.Active OR Trf.Ph.Held OR Trf.Ph.State = 5) AND (NOT Cip.Ph.Active OR Cip.Ph.Held OR Cip.Ph.State = 5);
OwnOut(Active := Trf.Ph.Active OR Cip.Ph.Active OR xOwned, Held := xOutHeld, Mode := XvOut.OpMode, Want := XvOut.OpOpen, Healthy := NOT DoseOn, Dev := CFG.dvOut, MT := Tm.MT, Evt := Evt);
IF OwnOut.Lock THEN
    XvOut.OpMode := OwnOut.Q;
END_IF
F_VlvPins(V := XvOut, Trav := 15.0);
XvOut(AutoCmd := Trf.OutWant OR Cip.OutWant, ZSO := F.OutZso, ZSC := F.OutZsc, Ilk1 := NOT DoseOn, TS := Tm.TS);
Cmd.Outlet := XvOut.Out;

// what comes although nobody has ordered it: a dosing valve that leaks when its dose has long ended
//@mat Late.aAt[$] := (Dose#.Ph.State >= 1 AND Dose#.Ph.State <= 4) OR Dose#.Ph.State = 6 OR Dose#.Ph.State = 8;
//@mat Late.aCmd[$] := Dose#.OutC OR Dose#.OutF;
//@mat Late.aKg[$] := Dose#.Stock;
//@mat Late.aBad[$] := Dose#.Tk.Bad;
Late(New := Proc.Ph.Started, Free := Route = 0 AND OutClosed AND NOT CipOn, TS := Tm.TS, MT := Tm.MT, Sc := Sc, Evt := Evt);
Full(MT := Tm.MT, Sc := Sc, Evt := Evt);

METHOD PRIVATE OtherBusy : BOOL // a line other than Me is busy
VAR_INPUT
    Me : INT;
END_VAR
OtherBusy := FALSE;
FOR i := 1 TO CFG.nMat DO
    IF i <> Me AND aBusy[i] THEN
        OtherBusy := TRUE;
    END_IF
END_FOR
END_METHOD
END_FUNCTION_BLOCK

FUNCTION F_Busy : BOOL
VAR_INPUT
    State : INT;
    Shut : BOOL;
END_VAR
F_Busy := (State >= 1 AND State <= 4) OR State = 6 OR State = 8 OR NOT Shut;
END_FUNCTION
