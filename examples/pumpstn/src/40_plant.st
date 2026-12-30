// Faults and disturbances of the model, for tests
TYPE ST_Hk :
STRUCT
    QIn : REAL := -1.0; // l/s; below 0: the daily curve
    SetL : REAL := -1.0; // m; from 0 on: puts the level there, once
    Storm : BOOL; // a pulse starts one storm
    Rag : ARRAY[1..3] OF REAL; // 0 free, 1 blocked
    RagStick : ARRAY[1..3] OF BOOL; // turning backwards does not free it
    Therm : ARRAY[1..3] OF BOOL; // thermal switch open
    NoFb : ARRAY[1..3] OF BOOL; // converter or contactor does not follow
    FbHang : ARRAY[1..3] OF BOOL; // the run feedback hangs, the pump itself does as it is told
    FbLost : ARRAY[1..3] OF BOOL; // the run feedback is gone, the pump turns on
    Weld : ARRAY[1..3] OF BOOL; // the contactor is welded: the pump turns without a command
    Seal : ARRAY[1..3] OF BOOL;
    LtMode : INT; // 0 good, 1 frozen, 2 3.0 mA, 3 the value of Odd
    CurOdd : BOOL; // current of Pump01 = Odd
    FlowOdd : BOOL; // flow = Odd
    Odd : REAL; // a test writes a NaN here
    HighFloat : INT; // 0 good, 1 hangs lifted
    LowWire : BOOL; // wire of the low float broken
    LowHang : BOOL; // the low float never goes down
    Meter0 : BOOL; // flow meter reads 0, status good
    MeterErr : BOOL; // flow meter reports its own fault
    Mains : BOOL; // mains failure
    NoGen : BOOL; // the generator does not start
    Volt : BOOL; // no voltage at the pumps, the mains signal stays
    DipPump : INT; // the start of this pump pulls the voltage down for 2 s; 0 = none
    DipAfter : LREAL := 1.0; // s after its start
    DipSeen : BOOL; // the voltage relay shows it
    KF : REAL := 1.0; // loss of the main, times what the station believes
    LtOff : REAL; // m, error of the transmitter
END_STRUCT
END_TYPE

// Wet well, three pumps on their curves, rising main, weir, floats, supply. One block for all stations, not calibrated.
FUNCTION_BLOCK FB_Plant
VAR_INPUT
    TS : LREAL;
    T : LREAL;
    QUp : LREAL; // l/s from the station above
    ClrOvf : BOOL; // forget the times of the last overflow
    Cmd : ST_Cmd;
END_VAR
VAR_IN_OUT
    Cfg : ST_Cfg;
    Hk : ST_Hk;
END_VAR
VAR_OUTPUT
    Io : ST_In;
    QOut : LREAL; // l/s
END_VAR
VAR_OUTPUT RETAIN
    L : LREAL := 0.9; // m, the truth
    QIn : LREAL; // all that flows in
    QOvf : LREAL;
    VolIn : LREAL; // m3, for the balance
    VolOut : LREAL;
    VolOvf : LREAL;
    OvfT0 : LREAL := -1.0; // plant time of the first water over the weir since the last reset
    OvfT1 : LREAL := -1.0;
    tStorm : LREAL := 1.0E6;
END_VAR
VAR
    aN : ARRAY[1..3] OF LREAL; // speed 0..1
    aH : ARRAY[1..3] OF LREAL; // shut-off head
    aQ : ARRAY[1..3] OF LREAL;
    aBack : ARRAY[1..3] OF BOOL;
    xGen : BOOL;
    tGen : LREAL;
    rGap : LREAL; // dead time of the transfer switch
    xSrc : INT;
    xSrcOld : INT;
    xVolt : BOOL;
    rStorm : LREAL;
    rLo : LREAL;
    rHi : LREAL;
    rH : LREAL;
    rQ : LREAL;
    rP : LREAL;
    rScale : LREAL;
    rHead : LREAL;
    rFroz : REAL;
    tCul : LREAL; // s since the start of the pump of DipPump
    xDip : BOOL;
    nMod : INT;
    dwRnd : DWORD := 12345;
END_VAR
VAR_TEMP
    nHour : INT;
    k : INT;
    i : INT;
END_VAR
// supply: the generator is ready 60 s after the loss; the switch needs 2 s
tGen := SEL(Hk.Mains AND NOT Hk.NoGen, 0.0, MIN(tGen + TS, 1000.0));
xGen := tGen >= 60.0;
xSrc := SEL(Hk.Mains, 1, SEL(xGen, 0, 2));
IF xSrc <> xSrcOld THEN
    rGap := C.transfer_gap;
    xSrcOld := xSrc;
END_IF
rGap := MAX(rGap - TS, LREAL#0.0);
k := Hk.DipPump; // an index that a client writes: one copy, checked and used
tCul := SEL(k >= 1 AND k <= 3, LREAL#0.0, tCul + TS);
IF k >= 1 AND k <= 3 THEN
    IF NOT Cmd[k].Run THEN
        tCul := 0.0;
    END_IF
END_IF
xDip := tCul >= Hk.DipAfter AND tCul < Hk.DipAfter + 2.0;
xVolt := xSrc > 0 AND rGap <= 0.0 AND NOT Hk.Volt AND NOT xDip;

// inflow
nHour := LIMIT(0, DINT_TO_INT(TRUNC(T / 3600.0) MOD 24), 23);
IF Hk.Storm THEN
    Hk.Storm := FALSE;
    tStorm := 0.0;
END_IF
tStorm := MIN(tStorm + TS, 1.0E6);
IF tStorm < C.storm_up THEN
    rStorm := tStorm / C.storm_up;
ELSIF tStorm < C.storm_up + C.storm_hold THEN
    rStorm := 1.0;
ELSE
    rStorm := MAX(0.0, 1.0 - (tStorm - C.storm_up - C.storm_hold) / C.storm_down);
END_IF
IF Hk.QIn >= 0.0 THEN
    QIn := Hk.QIn;
ELSE
    QIn := Cfg.BaseQ * Data.HourF[nHour];
END_IF
QIn := QIn + C.storm_q * rStorm + QUp;

// pumps: speed follows at 10 % a second
FOR i := 1 TO 3 DO
    Io.P[i].ThermOk := NOT Hk.Therm[i];
    Io.P[i].Seal := Hk.Seal[i];
    Io.P[i].Fb := (Cmd[i].Run OR Hk.Weld[i]) AND xVolt AND NOT Hk.Therm[i] AND NOT Hk.NoFb[i];
    IF NOT Io.P[i].Fb THEN
        aN[i] := 0.0;
    ELSE
        aN[i] := LIMIT(aN[i] - 0.1 * TS, SEL(Hk.Weld[i], REAL_TO_LREAL(Cmd[i].Spd) / 100.0, LREAL#1.0), aN[i] + 0.1 * TS);
    END_IF
    IF aBack[i] AND NOT (Io.P[i].Fb AND Cmd[i].Rev) THEN // the end of a reverse run frees a part
        IF NOT Hk.RagStick[i] THEN
            Hk.Rag[i] := MAX(REAL#0.0, Hk.Rag[i] - C.rag_clear);
        END_IF
    END_IF
    aBack[i] := Io.P[i].Fb AND Cmd[i].Rev;
    aH[i] := SEL(aBack[i], Cfg.H0 * aN[i] * aN[i] * (1.0 - 0.5 * Hk.Rag[i]), 0.0);
    aQ[i] := 0.0;
END_FOR
// common head by bisection; a pump below it gives nothing, its check valve is shut
rHead := Cfg.ZOut - L;
QOut := 0.0;
rScale := LIMIT(0.0, (L - C.pump_intake) / (C.snore - C.pump_intake), 1.0);
rLo := rHead;
rHi := MAX(aH[1], aH[2], aH[3]);
IF rHi > rLo THEN
    FOR k := 1 TO 22 DO
        rH := (rLo + rHi) / 2.0;
        rQ := 0.0;
        FOR i := 1 TO 3 DO
            IF aH[i] > rH THEN
                rQ := rQ + SQRT((aH[i] - rH) / Cfg.A);
            END_IF
        END_FOR
        IF rHead + Cfg.K * Hk.KF * rQ * rQ > rH THEN
            rLo := rH;
        ELSE
            rHi := rH;
        END_IF
    END_FOR
    FOR i := 1 TO 3 DO
        IF aH[i] > rH THEN
            aQ[i] := SQRT((aH[i] - rH) / Cfg.A) * rScale;
            QOut := QOut + aQ[i];
        END_IF
    END_FOR
END_IF
FOR i := 1 TO 3 DO
    rP := 9.81 * aQ[i] * rH / 1000.0 / 0.62 + aN[i] * aN[i] * aN[i] + 10.0 * Hk.Rag[i] * aN[i] * aN[i];
    Io.P[i].Kw := LREAL_TO_REAL(rP);
    Io.P[i].Cur := LREAL_TO_REAL(rP / 0.58890);
    Io.P[i].SpdFb := LREAL_TO_REAL(100.0 * aN[i]);
    Io.P[i].Fb := (Io.P[i].Fb OR Hk.FbHang[i]) AND NOT Hk.FbLost[i];
END_FOR

// well
IF ClrOvf THEN
    ClrOvf := FALSE;
    OvfT0 := -1.0;
    OvfT1 := -1.0;
END_IF
QOvf := 0.0;
IF L > C.weir_crest THEN
    QOvf := 1840.0 * C.weir_width * EXPT(L - C.weir_crest, 1.5);
    IF OvfT0 < 0.0 THEN
        OvfT0 := T;
    END_IF
    OvfT1 := T;
END_IF
L := MAX(0.0, L + (QIn - QOut - QOvf) * TS / 1000.0 / Cfg.Area);
VolIn := VolIn + QIn * TS / 1000.0;
VolOut := VolOut + QOut * TS / 1000.0;
VolOvf := VolOvf + QOvf * TS / 1000.0;
IF Hk.SetL >= 0.0 THEN
    L := Hk.SetL;
    Hk.SetL := -1.0;
END_IF

// signals
dwRnd := dwRnd * 1103515245 + 12345;
rQ := (DWORD_TO_LREAL(SHR(dwRnd, 16) AND 16#7FFF) / 16384.0) - 1.0; // -1..1
Io.Mains := NOT Hk.Mains;
Io.Gen := xGen;
Io.Volt := xVolt OR xDip AND NOT Hk.DipSeen;
Io.HighFloat := L >= C.high_float OR (Io.HighFloat AND L >= C.high_float - 0.05) OR Hk.HighFloat = 1;
Io.LowOk := (L >= C.low_float + 0.04 OR (Io.LowOk AND L >= C.low_float) OR Hk.LowHang) AND NOT Hk.LowWire;
Io.Ovf := L > C.weir_crest;
Io.Flow := LREAL_TO_REAL(QOut * (1.0 + 0.01 * rQ));
Io.FlowOk := NOT Hk.MeterErr;
Io.Press := LREAL_TO_REAL(9.81 * (Cfg.ZOut - C.gauge_height + Cfg.K * Hk.KF * QOut * QOut));
IF Hk.Meter0 OR Hk.MeterErr THEN
    Io.Flow := 0.0;
END_IF
IF Hk.LtMode <> 1 THEN
    rFroz := LREAL_TO_REAL(4.0 + 16.0 * LIMIT(0.0, L + Hk.LtOff + 0.001 * rQ, 4.1) / 4.0);
END_IF
CASE Hk.LtMode OF
    2: Io.LtMa := 3.0;
    3: Io.LtMa := Hk.Odd;
ELSE
    Io.LtMa := rFroz;
END_CASE
IF Hk.CurOdd THEN
    Io.P[1].Cur := Hk.Odd;
END_IF
IF Hk.FlowOdd THEN
    Io.Flow := Hk.Odd;
END_IF
END_FUNCTION_BLOCK

// The record of a test. Outside FB_Rig: a block with one RETAIN variable lies in the retain memory as a whole, and that is small.
// Kinds: 1 start, 2 stop, 3 cleaning, 4 fault or lockout of a pump; 1xx alarm xx came, 2xx went
TYPE ST_Rec :
STRUCT
    nLog : INT;
    aTime : ARRAY[1..400] OF REAL; // s since ClearLog
    aKind : ARRAY[1..400] OF INT;
    aPump : ARRAY[1..400] OF INT;
    aLev : ARRAY[1..400] OF REAL; // true level
    aQ : ARRAY[0..119] OF REAL; // true inflow of the last 120 s, one a second
END_STRUCT
END_TYPE

// Writes the events of one station into a record. aPump = 10 x number of the station + pump
FUNCTION_BLOCK FB_Watch
VAR_INPUT
    nSta : INT;
    T : LREAL; // s since the start of the record
    Lev : LREAL; // true level
    OnlyAlarms : BOOL;
    Clear : BOOL;
    StopKind : INT; // Hit is TRUE when an event of this kind comes
END_VAR
VAR_IN_OUT
    Sta : FB_Station;
    Rec : ST_Rec;
END_VAR
VAR_OUTPUT
    LMin : REAL;
    LMax : REAL;
    nMax : INT; // most pumps running at a time
    SpdMin : REAL; // lowest speed command of a running converter pump, not backwards
    Hit : BOOL;
END_VAR
VAR
    aRun : ARRAY[1..3] OF BOOL;
    aBusy : ARRAY[1..3] OF BOOL;
    aLock : ARRAY[1..3] OF BOOL;
    aA : ARRAY[1..46] OF BOOL;
END_VAR
VAR_TEMP
    i : INT;
END_VAR
Hit := FALSE;
IF Clear THEN
    Clear := FALSE;
    LMin := 9.0;
    LMax := 0.0;
    nMax := 0;
    SpdMin := 999.0;
END_IF
LMin := MIN(LMin, LREAL_TO_REAL(Lev));
LMax := MAX(LMax, LREAL_TO_REAL(Lev));
nMax := MAX(nMax, Sta.nRun);
FOR i := 1 TO 3 DO
    IF Sta.P[i].Run <> aRun[i] THEN
        aRun[i] := Sta.P[i].Run;
        Note(SEL(aRun[i], 2, 1), i, Rec);
    END_IF
    IF Sta.P[i].Busy AND NOT aBusy[i] THEN
        Note(3, i, Rec);
    END_IF
    aBusy[i] := Sta.P[i].Busy;
    IF Sta.P[i].State = 4 AND NOT aLock[i] THEN
        Note(4, i, Rec);
    END_IF
    aLock[i] := Sta.P[i].State = 4;
    IF Sta.P[i].Run AND NOT Sta.P[i].Cmd.Rev AND Sta.P[i].Vsd THEN
        SpdMin := MIN(SpdMin, Sta.P[i].Cmd.Spd);
    END_IF
END_FOR
FOR i := 1 TO 46 DO
    IF Sta.aAlm[i] <> aA[i] THEN
        aA[i] := Sta.aAlm[i];
        Note(SEL(aA[i], 200, 100) + i, 0, Rec);
    END_IF
END_FOR

METHOD PRIVATE Note
VAR_INPUT
    k : INT;
    nPump : INT;
END_VAR
VAR_IN_OUT
    Rc : ST_Rec;
END_VAR
VAR
    n : INT;
END_VAR
n := LIMIT(0, Rc.nLog, 400);
IF n < 400 AND (k > 100 OR NOT OnlyAlarms) THEN
    n := n + 1;
    Rc.aTime[n] := LREAL_TO_REAL(T);
    Rc.aKind[n] := k;
    Rc.aPump[n] := 10 * nSta + nPump;
    Rc.aLev[n] := LREAL_TO_REAL(Lev);
END_IF
Rc.nLog := n;
IF k = StopKind THEN
    Hit := TRUE;
END_IF
END_METHOD
END_FUNCTION_BLOCK

// Station and plant model of the tests, with their own time: a test says until when it runs, and the pair runs as fast as it can.
FUNCTION_BLOCK FB_Rig
VAR_INPUT
    nCfg : INT := 1; // a copy of this station
    RunTo : LREAL; // s, plant time; below T: stands still
    StopHi : REAL := 9.0; // m; stop when the true level comes from below to it; 9 = off
    StopLo : REAL := -1.0; // m; the same from above; -1 = off
    StopKind : INT; // stop at the next event of this kind; 0 = off
    ClearLog : BOOL;
    SetT : LREAL := -1.0; // sets the clock
    DsHigh : BOOL;
    DsAge : LREAL;
    Hk : ST_Hk;
    HoldStep : INT; // what a client can do: the flags of the steps of Pump01's cleaning written before EVERY call. 1 Backwards, 2 FlushIt; 3 and 4 Backwards, and FALSE into xBusy1 or xBusy2 (the pump cleaned in the last call); 0 = no write
END_VAR
VAR_OUTPUT RETAIN
    T : LREAL; // kept like the clock of the plant: the station remembers days
END_VAR
VAR_IN_OUT
    Rec : ST_Rec;
END_VAR
VAR_OUTPUT
    Sta : FB_Station;
    G : FB_Plant;
    W : FB_Watch;
    T0 : LREAL;
    InErr : REAL; // largest error of the inflow estimate, l/s, beyond 10 %
    tBack : LREAL; // s, Pump01 driven backwards since ClearLog
    tFlush : LREAL; // s, Pump01 cleaning and driven forwards
    nHold : INT; // calls with the flags of HoldStep written before them
    nFlip : INT; // from backwards to forwards without a stop between them
END_VAR
VAR
    tQ : LREAL;
    rQSum : LREAL;
    iQ : INT;
    tBeg : TIME;
    xBack : BOOL;
END_VAR
VAR_TEMP
    n : INT;
    iCfg : INT; // indexes: copies, checked and used
    k : INT; // of the action alone: an ACTION has its own VAR_TEMP
END_VAR
VAR CONSTANT
    STEP : LREAL := 0.5;
END_VAR
IF SetT >= 0.0 THEN
    T := SetT;
    RunTo := SetT;
    SetT := -1.0;
END_IF
IF ClearLog THEN
    ClearLog := FALSE;
    Rec.nLog := 0;
    T0 := T;
    W.Clear := TRUE;
    InErr := 0.0;
    tBack := 0.0;
    tFlush := 0.0;
    nFlip := 0;
    nHold := 0;
    G.ClrOvf := TRUE;
END_IF
iCfg := LIMIT(1, nCfg, 3);
nCfg := iCfg;
T := F_Fix(T, 0.0, 1.0E9, 0.0);
RunTo := F_Fix(RunTo, 0.0, 1.0E9, T);
tBeg := TIME();
WHILE T < RunTo - 0.001 AND TIME() - tBeg < T#9MS DO
    n := 0;
    REPEAT // the clock is asked every 20 passes only
        T := T + STEP;
        G(TS := STEP, T := T, QUp := 0.0, Cmd := Sta.Cmd, Cfg := Data.Cfg[iCfg], Hk := Hk);
        IF HoldStep > 0 THEN
            Hold();
        END_IF
        Sta(TS := STEP, Price := Data.PriceF[LIMIT(0, DINT_TO_INT(TRUNC(T / 3600.0) MOD 24), 23)], T := T, Io := G.Io, DsHigh := DsHigh, DsAge := DsAge, Cfg := Data.Cfg[iCfg]);
        Look();
        n := n + 1;
    UNTIL n >= 20 OR T >= RunTo - 0.001
    END_REPEAT
END_WHILE

ACTION Hold:
nHold := MIN(nHold + 1, 30000);
PutFlag(ADR(Sta.P[1].fbClean.Idle._x), FALSE);
PutFlag(ADR(Sta.P[1].fbClean.Idle.x), FALSE);
PutFlag(ADR(Sta.P[1].fbClean.StopIt._x), FALSE);
PutFlag(ADR(Sta.P[1].fbClean.StopIt.x), FALSE);
PutFlag(ADR(Sta.P[1].fbClean.Rest._x), FALSE);
PutFlag(ADR(Sta.P[1].fbClean.Rest.x), FALSE);
PutFlag(ADR(Sta.P[1].fbClean.Stand._x), FALSE);
PutFlag(ADR(Sta.P[1].fbClean.Stand.x), FALSE);
PutFlag(ADR(Sta.P[1].fbClean.Backwards._x), HoldStep <> 2);
PutFlag(ADR(Sta.P[1].fbClean.Backwards.x), HoldStep <> 2);
PutFlag(ADR(Sta.P[1].fbClean.FlushIt._x), HoldStep = 2);
PutFlag(ADR(Sta.P[1].fbClean.FlushIt.x), HoldStep = 2);
IF HoldStep = 3 THEN
    PutFlag(ADR(Sta.P[1].xBusy1), FALSE);
ELSIF HoldStep = 4 THEN
    PutFlag(ADR(Sta.P[1].xBusy2), FALSE);
END_IF
END_ACTION

ACTION Look:
IF Sta.P[1].Cmd.Run AND Sta.P[1].Cmd.Rev THEN
    tBack := tBack + STEP;
ELSIF Sta.P[1].Cmd.Run THEN
    tFlush := tFlush + SEL(Sta.P[1].Busy, LREAL#0.0, STEP);
    nFlip := nFlip + SEL(xBack, INT#0, INT#1);
END_IF
xBack := Sta.P[1].Cmd.Run AND Sta.P[1].Cmd.Rev;
W(nSta := 0, T := T - T0, Lev := G.L, StopKind := StopKind, Sta := Sta, Rec := Rec);
IF W.Hit THEN
    StopKind := 0;
    RunTo := T;
END_IF
tQ := tQ + STEP;
IF tQ >= 1.0 THEN
    tQ := 0.0;
    k := (LIMIT(0, iQ, 119) + 1) MOD 120;
    iQ := k;
    rQSum := rQSum - Rec.aQ[k] + LREAL_TO_REAL(G.QIn);
    Rec.aQ[k] := LREAL_TO_REAL(G.QIn);
    IF Sta.InOk AND T - T0 > 130.0 THEN
        InErr := MAX(InErr, LREAL_TO_REAL(ABS(Sta.Inflow - rQSum / 120.0) - 0.1 * rQSum / 120.0));
    END_IF
END_IF
IF G.L >= StopHi THEN
    StopHi := 9.0;
    RunTo := T;
END_IF
IF G.L <= StopLo THEN
    StopLo := -1.0;
    RunTo := T;
END_IF
END_ACTION
END_FUNCTION_BLOCK

// Writes a flag as a client does, past the compiler
FUNCTION PutFlag : BOOL
VAR_INPUT
    pFlag : POINTER TO BOOL;
    xVal : BOOL;
END_VAR
pFlag^ := xVal;
PutFlag := xVal;
END_FUNCTION
