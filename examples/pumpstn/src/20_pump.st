// One pump: LibMotor of the device library does mode, start, stop, feedback, start limit; this block adds what a sewage pump needs: thermal trips,
// dry run, cleaning of a blocked impeller, capacity, energy, hours. The station decides which pump runs and how fast.
FUNCTION_BLOCK FB_Pump
VAR_INPUT
    TS : LREAL;
    Io : ST_PumpIn;
    Vsd : BOOL;
    Req : BOOL; // the station wants it to run (mode Auto)
    Spd : REAL; // %, common speed of the station
    Supply : BOOL;
    LowOk : BOOL; // low float
    Shut : BOOL; // the pressure says that the main is shut: little current is no dry run then
    KeptOut : BOOL; // the station keeps it out of Auto: its start pulls the voltage down
    StartOk : BOOL; // the supply carries one more pump
    Over : BOOL; // high level or fresh high float: rest and start limit do not count
    Others : BOOL; // another pump runs too
    Lead : BOOL; // no running pump is faster: this one must deliver
    Flow : REAL; // l/s in the main
    FlowGood : BOOL; // the meter is believed
    RagOk : BOOL; // the pressure in the main does not contradict the meter
    Fall : REAL; // l/s that the well loses
    NMin : REAL; // %
    QNom : REAL;
    INom : REAL;
    MaxStarts : INT;
    MinRest : REAL;
    NewDay : BOOL;
    AddM3 : LREAL; // m3, its share of the volume since the last call
    OpStart : BOOL; // operator pulses; the block clears them
    OpStop : BOOL;
    OpReset : BOOL; // faults and lockouts
    OpBase : BOOL; // after a repair: learn the capacity again
END_VAR
VAR_INPUT RETAIN
    OpMode : INT := 2; // 0 off, 1 manual, 2 auto
    ManSpd : REAL := 100.0; // %, manual, converter pumps
END_VAR
VAR_OUTPUT
    Cmd : ST_PumpCmd;
    Run : BOOL; // run command
    Avail : BOOL; // auto, no fault, no lockout
    CanStart : BOOL; // and may start now
    Busy : BOOL; // cleaning
    Fault : BOOL; // of LibMotor: contactor or converter
    FaultCode : INT;
    StartInh : BOOL; // start limit
    Wait : REAL; // s until it may start
    SigBad : BOOL; // a signal is no number
    tRun : LREAL; // s
    Emptied : BOOL; // for one call: stopped for dry run after it had delivered, so it has emptied the well
    ShutStop : BOOL; // its last dry stop was against a shut main
    Cur : REAL;
    SpdNow : REAL;
    Kw : REAL;
    Hours : REAL;
    StartsH : INT;
    StartsDay : DINT;
    CapPct : REAL; // of the baseline
    CapWarn : BOOL;
    CapAlm : BOOL;
    Cleans : INT; // in the last 30 min
    State : INT; // 0 ready, 1 runs, 2 cleaning, 3 waits, 4 fault or lockout, 5 off
END_VAR
VAR_OUTPUT RETAIN
    ThermLock : BOOL;
    DryLock : BOOL;
    Blocked : BOOL;
    DryWait : LREAL; // s until the next try after a dry run
    Starts : DINT;
    CleanTot : DINT;
    M3 : LREAL;
    Kwh : LREAL;
    CapBase : REAL; // l/s, median of the first 10; 0 = still learning
    CapNow : REAL; // l/s, mean of the last measurements
END_VAR
VAR RETAIN
    aCap : ARRAY[1..10] OF REAL;
    aCur : ARRAY[1..10] OF REAL;
    nCap : INT;
    iCap : INT;
    rIBase : REAL;
    nDry : INT;
    rDryGood : LREAL;
    tOff : LREAL := 1.0E6;
    nStart0 : DINT; // counter at midnight
    rGoodSpd : REAL := 100.0;
    xThermOld : BOOL := TRUE; // kept: a restart with an open switch is no second trip
END_VAR
VAR
    M : LibMotor;
    fbClean : SEQ_Clean;
    fbLong : FB_Dly; // the whole cleaning takes too long
    nChart : INT; // times that the chart was put back: not exactly one step active
    fbTherm : FB_Dly;
    fbThermOff : FB_Dly;
    fbThermOn : FB_Dly;
    xTherm : BOOL; // the thermal switch, without drop-outs
    fbDry : FB_Dly;
    fbRag : FB_Dly;
    winTherm : FB_Window;
    winRag : FB_Window;
    winStart : FB_Window;
    xRunOld : BOOL;
    xDryQ : BOOL;
    tGood : LREAL; // s with a right current in this run
    fbDead : FB_Dly;
    xRagGo : BOOL;
    xRagOld : BOOL;
    xRagQ : BOOL;
    xRst : BOOL;
    xCap : BOOL; // this start is a clean measurement
    rCapQ : LREAL;
    rCapI : LREAL;
    rCapT : LREAL;
    tRev : LREAL := 100.0; // since it last turned backwards
    rRaw : REAL;
    rGoodQ : REAL;
    rGoodI : REAL;
    rNewQ : REAL; // of the last call
    rNewI : REAL;
    xBusy1 : BOOL;
    xBusy2 : BOOL;
    xChart1 : BOOL; // the chart says that it cleans, whether the pump follows it or not: two copies, for the time limit
    xChart2 : BOOL;
    aSort : ARRAY[1..10] OF REAL;
END_VAR
VAR_TEMP
    tStart : BOOL;
    tStop : BOOL;
    tWas : BOOL;
    i : INT;
    k : INT;
    rQB : REAL; // baseline in force
    rIB : REAL;
    rN : REAL;
    rTmp : REAL;
    tTS : LREAL;
    tIo : ST_PumpIn;
    tVsd : BOOL;
    tReq : BOOL;
    tSupply : BOOL;
    tLowOk : BOOL;
    tShut : BOOL;
    tOver : BOOL;
    tOthers : BOOL;
    tFlow : REAL;
    tFlowGood : BOOL;
    tNMin : REAL;
    tQNom : REAL;
    tINom : REAL;
    tMinRest : REAL;
    tAddM3 : LREAL;
    tOpMode : INT;
    tManSpd : REAL;
    cRun : BOOL;
    tAvail : BOOL;
    tBusy : BOOL;
    tFlip : BOOL;
    tFault : BOOL;
    tStartInh : BOOL;
    tWait : REAL;
    tSigBad : BOOL;
    ttRun : LREAL;
    tEmptied : BOOL;
    tCur : REAL;
    tSpdNow : REAL;
    tKw : REAL;
    tCapPct : REAL;
    tCapWarn : BOOL;
    tCapAlm : BOOL;
    tThermLock : BOOL;
    tDryLock : BOOL;
    tBlocked : BOOL;
    tDryWait : LREAL;
    tStarts : DINT;
    tCleanTot : DINT;
    tM3 : LREAL;
    tKwh : LREAL;
    tCapBase : REAL;
    tCapNow : REAL;
    tnCap : INT;
END_VAR
// every number is read once per call; the block works on the copies and writes its outputs at the end
tTS := MIN(F_Fix(TS, 0.0, 1.0E9, 0.0), 1.0); // a longer pass counts as 1 s
tIo := Io;
tVsd := Vsd;
tReq := Req;
tSupply := Supply;
tLowOk := LowOk;
tShut := Shut;
tOver := Over;
tOthers := Others;
tFlow := LREAL_TO_REAL(F_Fix(Flow, -1.0E9, 1.0E9, 0.0));
tFlowGood := FlowGood;
tNMin := LREAL_TO_REAL(F_Fix(NMin, 0.0, 100.0, 100.0));
// nominal flow and current: a new value counts when it is there in two calls one after the other. One wrong call would make the learnt capacity look impossible
tQNom := F_Nom(QNom, rGoodQ, rNewQ);
tINom := F_Nom(INom, rGoodI, rNewI);
tMinRest := LREAL_TO_REAL(F_Fix(MinRest, 0.0, 1.0E6, 1.0E6)); // no number: no start in this call
tAddM3 := F_Fix(AddM3, -1.0E9, 1.0E9, 0.0);
tOpMode := OpMode;
rGoodSpd := LREAL_TO_REAL(F_Fix(rGoodSpd, 0.0, 100.0, 100.0));
IF F_Take(ADR(ManSpd), ADR(rGoodSpd), 0.0, 100.0) THEN // refused: the last good one goes back to the operator
    ManSpd := rGoodSpd;
END_IF
tManSpd := rGoodSpd;
cRun := Run;
tAvail := Avail;
tBusy := Busy;
tFault := Fault;
tStartInh := StartInh;
tWait := LREAL_TO_REAL(F_Fix(Wait, -1.0E9, 1.0E9, 0.0));
tSigBad := SigBad;
ttRun := F_Fix(tRun, -1.0E9, 1.0E9, 0.0);
tEmptied := Emptied;
tCur := LREAL_TO_REAL(F_Fix(Cur, -1.0, 1.0E4, 0.0));
tSpdNow := LREAL_TO_REAL(F_Fix(SpdNow, -10.0, 200.0, 0.0));
tKw := LREAL_TO_REAL(F_Fix(Kw, -10.0, 1.0E5, 0.0));
tCapPct := LREAL_TO_REAL(F_Fix(CapPct, -1.0E9, 1.0E9, 0.0));
tCapWarn := CapWarn;
tCapAlm := CapAlm;
tThermLock := ThermLock;
tDryLock := DryLock;
tBlocked := Blocked;
tDryWait := F_Fix(DryWait, -1.0E9, 1.0E9, 0.0);
tStarts := Starts;
tCleanTot := CleanTot;
tM3 := F_Fix(M3, -1.0E9, 1.0E9, 0.0);
tKwh := F_Fix(Kwh, -1.0E9, 1.0E9, 0.0);
tCapBase := LREAL_TO_REAL(F_Fix(CapBase, 0.0, 1.0E9, -1.0));
tCapNow := LREAL_TO_REAL(F_Fix(CapNow, -1.0E9, 1.0E9, 0.0));
// what the block remembers, written from outside: back into what it can be
tOff := F_Fix(tOff, 0.0, 1.0E6, 1.0E6);
ttRun := F_Fix(ttRun, 0.0, 1.0E9, 0.0);
tGood := F_Fix(tGood, 0.0, 1.0E9, 0.0);
tRev := F_Fix(tRev, 0.0, 100.0, 0.0);
tDryWait := F_Fix(tDryWait, 0.0, C.dry_retry, 0.0);
rDryGood := F_Fix(rDryGood, 0.0, 1.0E9, 0.0);
nDry := LIMIT(0, nDry, C.dry_faults);
rCapQ := F_Fix(rCapQ, -1.0E6, 1.0E6, 0.0);
rCapI := F_Fix(rCapI, -1.0E6, 1.0E6, 0.0);
rCapT := F_Fix(rCapT, 0.0, 1.0E3, 0.0);
tCapNow := LREAL_TO_REAL(F_Fix(tCapNow, 0.0, 3.0 * tQNom, 0.0));
tnCap := 0;
FOR i := 1 TO 10 DO
    aCap[i] := LREAL_TO_REAL(F_Fix(aCap[i], 0.0, 3.0 * tQNom, tQNom));
    aCur[i] := LREAL_TO_REAL(F_Fix(aCur[i], 0.0, 3.0 * tINom, tINom));
    tnCap := tnCap + SEL(aCap[i] > 0.0, INT#0, INT#1);
END_FOR
nCap := tnCap; // only shown: the measurements that are there are counted in each call. A number that a client writes makes no baseline
IF F_Fix(tCapBase, 0.0, 2.0 * tQNom, -1.0) < 0.0 OR tCapBase > 0.0 AND F_Fix(rIBase, 0.2 * tINom, 2.0 * tINom, -1.0) < 0.0 THEN // impossible: learnt again
    OpBase := TRUE;
    tCapBase := 0.0;
    rIBase := tINom;
END_IF
tKwh := F_Fix(tKwh, -1.0E9, 1.0E9, 0.0);
tM3 := F_Fix(tM3, -1.0E9, 1.0E9, 0.0);
tAddM3 := F_Fix(tAddM3, -1.0E3, 1.0E3, 0.0); AddM3 := tAddM3;
// signals that are no number are refused, the last good value stays
tSigBad := F_Take(ADR(tIo.Cur), ADR(tCur), -1.0, 12.0 * tINom);
rRaw := LREAL_TO_REAL(F_Fix(rRaw, -10.0, 200.0, 0.0));
tSigBad := F_Take(ADR(tIo.SpdFb), ADR(rRaw), -10.0, 200.0) OR tSigBad;
tSpdNow := SEL(tVsd, SEL(tIo.Fb, 0.0, 100.0), rRaw);
IF tVsd THEN
    tSigBad := F_Take(ADR(tIo.Kw), ADR(tKw), -10.0, 12.0 * tINom) OR tSigBad;
ELSE
    tKw := tCur * 0.58890; // sqrt(3) x 400 V x 0.85 / 1000
END_IF
IF NOT tIo.Fb AND NOT M.RunCmd THEN // a lost signal must not go on counting energy
    tKw := 0.0;
END_IF
IF tManSpd < tNMin THEN
    tManSpd := tNMin;
    ManSpd := tManSpd;
END_IF
rQB := SEL(tCapBase > 0.0, tQNom, tCapBase);
rIB := SEL(tCapBase > 0.0, tINom, rIBase);

xRst := OpReset; // buttons are cleared only when they were seen: a press that comes just after the look is still there in the next call
IF xRst THEN
    OpReset := FALSE;
END_IF
tStart := OpStart;
IF tStart THEN
    OpStart := FALSE;
END_IF
tStop := OpStop;
IF tStop THEN
    OpStop := FALSE;
END_IF
tWas := xBusy1 AND xBusy2; // the chart was cleaning at the end of the last call. Two copies: one written from outside does nothing
IF xRst THEN
    tBlocked := FALSE;
    tDryLock := FALSE;
    tDryWait := 0.0;
    nDry := 0;
    IF tIo.ThermOk THEN
        tThermLock := FALSE;
    END_IF
END_IF

// thermal trip: back by itself 15 min after the switch closed, locked at the third in 24 h
// A drop-out of a signal, or a switch that is fed by the lost supply, is no trip
fbThermOff(X := NOT tIo.ThermOk AND tSupply, DLY := 0.5, TS := tTS);
fbThermOn(X := tIo.ThermOk, DLY := 0.5, TS := tTS);
xTherm := SEL(xThermOld, fbThermOn.Q, NOT fbThermOff.Q); // one trip until the switch has closed, whatever the supply does
winTherm(Push := xThermOld AND NOT xTherm, Clear := xRst AND tIo.ThermOk, Win := C.thermal_window, TS := tTS);
xThermOld := xTherm;
IF winTherm.N >= C.thermal_trips THEN
    tThermLock := TRUE;
END_IF
fbTherm(X := tIo.ThermOk AND M.Fault AND M.FaultCode = 4 AND NOT tThermLock, DLY := C.thermal_auto_reset, TS := tTS);

// blocked impeller: little flow, much current, alone at full speed, and the well does not fall faster than the meter says.
fbRag(X := M.RunCmd AND tOpMode = 2 AND NOT tOthers AND NOT tWas AND NOT tSigBad AND tFlowGood AND ttRun >= C.rag_time
    AND tSpdNow >= C.rag_speed AND tCur >= C.rag_cur_rel / 100.0 * rIB AND tFlow < C.rag_flow_rel / 100.0 * rQB AND Fall < tFlow + 0.15 * rQB,
    DLY := C.rag_time, TS := tTS);
xRagGo := FALSE;
xRagQ := fbRag.Q AND RagOk;
IF xRagQ AND NOT xRagOld THEN // once: the chart shows Busy one call later
    IF winRag.N >= C.rag_max_cycles THEN
        tBlocked := TRUE;
    ELSE
        xRagGo := TRUE;
        tCleanTot := tCleanTot + 1;
    END_IF
END_IF
xRagOld := xRagQ;
winRag(Push := xRagGo, Clear := xRst, Win := C.rag_window, TS := tTS);
Cleans := winRag.N;
IF BOOL_TO_INT(fbClean.Idle._x) + BOOL_TO_INT(fbClean.StopIt._x) + BOOL_TO_INT(fbClean.Rest._x) + BOOL_TO_INT(fbClean.Backwards._x) + BOOL_TO_INT(fbClean.Stand._x) + BOOL_TO_INT(fbClean.FlushIt._x) <> 1 THEN
    fbClean := ChartStart.Clean; // a client has written its step flags
    nChart := MIN(nChart + 1, 30000);
END_IF
// the time of the whole cleaning, outside of the chart: a step that is held (a client writes its timer again and again) would keep dry run and dead drive unwatched
fbLong(X := xChart1 OR xChart2, DLY := INT_TO_LREAL(C.rag_stop_max + C.rag_rest + C.rag_rev_time + C.rag_flush_time) + 15.0, TS := tTS); // 5 s for the stand and 10 s in reserve
fbClean(Go := xRagGo, Abort := fbLong.Q OR tOpMode <> 2 OR NOT tReq OR NOT tSupply OR NOT tLowOk OR M.Fault OR tThermLock OR tDryLock OR tBlocked, Vsd := tVsd, Still := NOT tIo.Fb, TS := tTS);
xChart1 := fbClean.Busy;
xChart2 := fbClean.Busy;
tBusy := fbClean.Busy AND NOT fbLong.Q; // the limit acts here, beside the chart: a client that writes the step flags before every call holds the chart, not the pump
tFlip := (xBusy1 OR xBusy2) AND NOT tBusy AND Cmd.Rev AND Cmd.Run; // it turned backwards until now: a stop first, and Perm2 keeps it standing for 5 s. Either copy is enough: one written from outside must not skip the stop
xBusy1 := tBusy;
xBusy2 := tBusy;
tStop := tStop OR tOpMode <> 2 AND tWas; // LibMotor would keep it running into Manual, perhaps backwards
tRev := SEL(Cmd.Rev AND Cmd.Run, MIN(tRev + tTS, 100.0), 0.0);

// dry run: hardly any current. A slow pump needs less (n^3), several in one main deliver less each
rN := tSpdNow / 100.0;
fbDry(X := M.RunCmd AND Lead AND NOT tBusy AND NOT tSigBad AND tSpdNow >= tNMin - 1.0
    AND tCur < C.dry_cur_rel / 100.0 * rIB * rN * rN * rN * SEL(tOthers, 1.0, 0.6), DLY := C.dry_time, TS := tTS);
xDryQ := fbDry.Q AND tDryWait <= 0.0;
tGood := SEL(cRun, 0.0, tGood + SEL(fbDry.X OR ttRun < 5.0, tTS, 0.0));
tEmptied := xDryQ AND NOT tShut AND tGood >= 30.0;
IF xDryQ THEN
    ShutStop := tShut;
    IF NOT tShut AND NOT tEmptied THEN // only a pump that is dry from its start on has a fault of its own; the end of an emptying and a shut main are none
        nDry := nDry + 1;
        rDryGood := 0.0;
    END_IF
    tDryWait := C.dry_retry;
    IF nDry >= C.dry_faults THEN
        tDryLock := TRUE;
    END_IF
ELSE
    tDryWait := MAX(tDryWait - tTS, 0.0);
END_IF
IF M.RunCmd AND NOT fbDry.X AND nDry > 0 AND NOT tDryLock THEN
    rDryGood := rDryGood + tTS;
    IF rDryGood > 1800.0 THEN // half an hour of good running: forgotten
        nDry := 0;
    END_IF
END_IF

// a converter that shows its feedback and does not turn: the feedback hangs, or the drive does not follow
fbDead(X := tVsd AND M.RunCmd AND tIo.Fb AND NOT tBusy AND ttRun >= 15.0 AND tSpdNow < 5.0 AND (tCur < 0.05 * tINom OR tSigBad), DLY := 5.0, TS := tTS);

// the drive
M.OpMode := tOpMode;
M.OpStart := tStart;
M.OpStop := tStop;
M.OpReset := xRst;
M.FbTime := 5.0; // fixed here: a client could write them
M.FbLoss := 4.0; // later than the station: with three feedbacks a second apart it sees the loss of the supply 2.5 s after the first, 3 s when it is called once a second
M.StartWin := 3600.0;
M.Sim := FALSE; // what is not used here: set in every call as well
M.LocRem := TRUE;
M.SafIlk1 := TRUE;
M.SafIlk2 := TRUE;
M.SafIlk3 := TRUE;
M.SafIlk4 := TRUE;
M.Perm4 := TRUE;
M.MaxStarts := SEL(tOver OR tBusy, MaxStarts, 0);
M(AutoCmd := SEL(tBusy, tReq AND NOT tFlip, fbClean.Run) AND NOT tThermLock, RunFb := tIo.Fb AND NOT fbDead.Q, OvlOk := xTherm, ResetIn := fbTherm.Q,
    PrcIlk1 := tSupply, PrcIlk2 := tLowOk, PrcIlk3 := tDryWait <= 0.0, PrcIlk4 := NOT (tBlocked OR tDryLock OR tThermLock),
    Perm1 := StartOk, Perm2 := tRev > 5.0 OR (tBusy AND fbClean.Run), Perm3 := tOff >= tMinRest OR tOver OR tBusy, TS := LREAL_TO_REAL(tTS));
IF M.OpMode <> tOpMode THEN // written back only when it was out of range: an operator's choice during this call is not lost
    tOpMode := M.OpMode;
    OpMode := tOpMode;
END_IF
cRun := M.RunCmd;
tFault := M.Fault;
FaultCode := M.FaultCode;
tStartInh := M.StartInh;
Hours := M.RunHrs;
tStarts := M.Starts;
Cmd.Run := cRun;
Cmd.Rev := fbClean.Rev AND tBusy;
IF NOT tVsd THEN
    Cmd.Spd := 100.0;
ELSIF Cmd.Rev THEN
    Cmd.Spd := C.rag_rev_speed;
ELSIF tBusy THEN
    Cmd.Spd := 100.0;
ELSIF tOpMode = 1 THEN
    Cmd.Spd := SEL(tOthers, tManSpd, 100.0); // beside another pump a slow one would turn without any flow
ELSE
    Cmd.Spd := LIMIT(tNMin, Spd, 100.0);
END_IF

// times and counters
winStart(Push := cRun AND NOT xRunOld, Clear := FALSE, Win := 3600.0, TS := tTS);
StartsH := winStart.N;
IF NewDay THEN
    nStart0 := tStarts;
END_IF
StartsDay := tStarts - nStart0;
IF cRun AND NOT xRunOld THEN
    ttRun := 0.0;
    xCap := NOT tBusy;
    rCapQ := 0.0;
    rCapI := 0.0;
    rCapT := 0.0;
ELSIF cRun THEN
    ttRun := ttRun + tTS;
END_IF
tOff := SEL(cRun, MIN(tOff + tTS, 1.0E6), 0.0);
xRunOld := cRun;
tKwh := tKwh + tKw * tTS / 3600.0;
tM3 := tM3 + tAddM3;
tAddM3 := 0.0; AddM3 := tAddM3;

// capacity: the meter from 15 to 60 s after a start, alone, at full speed. Not from the level: the inflow may change meanwhile
IF cRun AND xCap AND ttRun >= C.cap_win_start THEN
    IF tOthers OR tBusy OR NOT tFlowGood OR tSigBad OR tSpdNow < 95.0 THEN
        xCap := FALSE;
    ELSE
        rCapQ := rCapQ + tFlow * tTS;
        rCapI := rCapI + tCur * tTS;
        rCapT := rCapT + tTS;
        IF ttRun >= C.cap_win_end THEN
            xCap := FALSE;
            k := LIMIT(0, iCap, 10) MOD 10 + 1;
            iCap := k;
            tnCap := tnCap + SEL(aCap[k] > 0.0, INT#1, INT#0);
            aCap[k] := MAX(LREAL_TO_REAL(rCapQ / rCapT), REAL#0.001); // 0 = no measurement in this place
            aCur[k] := LREAL_TO_REAL(rCapI / rCapT);
            nCap := tnCap;
            IF tnCap = 10 AND tCapBase <= 0.0 THEN
                tCapBase := Median(aCap);
                rIBase := Median(aCur);
            END_IF
            rTmp := 0.0;
            FOR i := 1 TO 10 DO // places without a measurement hold 0
                rTmp := rTmp + aCap[i];
            END_FOR
            tCapNow := rTmp / tnCap;
        END_IF
    END_IF
END_IF
IF OpBase THEN
    OpBase := FALSE;
    nCap := 0;
    iCap := 0;
    FOR i := 1 TO 10 DO
        aCap[i] := 0.0;
        aCur[i] := 0.0;
    END_FOR
    tCapBase := 0.0;
    tCapNow := 0.0;
END_IF
IF tCapBase > 0.0 AND tCapNow > 0.0 THEN
    tCapPct := 100.0 * tCapNow / tCapBase;
    tCapWarn := tCapPct < 100.0 - C.cap_warn_pct + SEL(tCapWarn, 0.0, 2.0);
    tCapAlm := tCapPct < 100.0 - C.cap_alm_pct + SEL(tCapAlm, 0.0, 2.0);
ELSE
    tCapPct := 0.0;
    tCapWarn := FALSE;
    tCapAlm := FALSE;
END_IF

tAvail := tOpMode = 2 AND NOT tFault AND NOT tThermLock AND NOT tDryLock AND NOT tBlocked AND tDryWait <= 0.0 AND xTherm AND NOT KeptOut;
CanStart := tAvail AND NOT cRun AND NOT tBusy AND NOT tIo.Fb AND (tOver OR (NOT tStartInh AND tOff >= tMinRest));
tWait := LREAL_TO_REAL(MAX(tDryWait, SEL(cRun OR tOver, MAX(tMinRest - tOff, M.StartWait), 0.0)));
IF tFault OR tThermLock OR tDryLock OR tBlocked THEN
    State := 4;
ELSIF tBusy THEN
    State := 2;
ELSIF cRun THEN
    State := 1;
ELSIF tOpMode = 0 THEN
    State := 5;
ELSIF tWait > 0.0 THEN
    State := 3;
ELSE
    State := 0;
END_IF
Run := cRun;
Avail := tAvail;
Busy := tBusy;
Fault := tFault;
StartInh := tStartInh;
Wait := tWait;
SigBad := tSigBad;
tRun := ttRun;
Emptied := tEmptied;
Cur := tCur;
SpdNow := tSpdNow;
Kw := tKw;
CapPct := tCapPct;
CapWarn := tCapWarn;
CapAlm := tCapAlm;
ThermLock := tThermLock;
DryLock := tDryLock;
Blocked := tBlocked;
DryWait := tDryWait;
Starts := tStarts;
CleanTot := tCleanTot;
M3 := tM3;
Kwh := tKwh;
CapBase := tCapBase;
CapNow := tCapNow;

METHOD PRIVATE Median : REAL
VAR_IN_OUT
    aVal : ARRAY[1..10] OF REAL;
END_VAR
VAR
    j : INT;
    k : INT;
    rTmp : REAL;
END_VAR
aSort := aVal;
FOR j := 1 TO 9 DO
    FOR k := 1 TO 10 - j DO
        IF aSort[k] > aSort[k + 1] THEN
            rTmp := aSort[k];
            aSort[k] := aSort[k + 1];
            aSort[k + 1] := rTmp;
        END_IF
    END_FOR
END_FOR
Median := (aSort[5] + aSort[6]) / 2.0;
END_METHOD
END_FUNCTION_BLOCK

// A value of the plant that hardly ever changes: Good until New has been there twice
FUNCTION F_Nom : REAL
VAR_INPUT
    New : REAL;
END_VAR
VAR_IN_OUT
    Good : REAL;
    Last : REAL;
END_VAR
VAR
    tNew : REAL;
    tGood : REAL;
END_VAR
tNew := LREAL_TO_REAL(F_Fix(New, 0.1, 1.0E4, 0.0));
tGood := LREAL_TO_REAL(F_Fix(Good, 0.1, 1.0E4, 0.0));
IF tNew > 0.0 AND (tNew = Last OR tGood <= 0.0) THEN
    tGood := tNew;
END_IF
IF tGood <= 0.0 THEN
    tGood := 1.0;
END_IF
Last := tNew;
Good := tGood;
F_Nom := tGood;
END_FUNCTION
