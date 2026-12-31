// Backup by the two floats alone. It never sees the level: in a real station this is a relay circuit outside the PLC.
FUNCTION_BLOCK FB_Floats
VAR_INPUT
    High : BOOL; // lifted
    LowOk : BOOL;
    Ignore : BOOL; // the high float was found to hang
    Rel : BOOL; // the station confirms the stop level with a healthy transmitter
    Dry : BOOL; // a pump has just stopped for dry run
    TS : LREAL;
END_VAR
VAR_OUTPUT
    N : INT; // pumps wanted, 0 to 2
    Fresh : BOOL; // the float was seen down before this run: rest and start limit do not count
END_VAR
VAR
    xRun : BOOL;
    xSeenDown : BOOL := TRUE;
    tLow : LREAL := 1.0E6; // since the low float was down
    fbSecond : FB_Dly;
    fbLow1 : FB_Dly;
    tHigh : BOOL;
    tLowOk : BOOL;
    tIgnore : BOOL;
    tDry : BOOL;
    tTS : LREAL;
    tN : INT;
END_VAR
// every number is read once per call; the block works on the copies and writes its outputs at the end
tHigh := High;
tLowOk := LowOk;
tIgnore := Ignore;
tDry := Dry;
tTS := MIN(F_Fix(TS, 0.0, 1.0E9, 0.0), 1.0); // a longer pass counts as 1 s
tN := N;
fbLow1(X := NOT tLowOk, DLY := 1.0, TS := tTS); // a bounce of the low float ends nothing; the pumps stand anyway while it is down
// from 1 s on it may be a wave at the real low level: the well gets its 180 s, else the next pump starts right there when the high float hangs
tLow := F_Fix(tLow, 0.0, 1.0E6, 0.0);
tLow := SEL(fbLow1.Q OR tDry AND NOT tHigh, MIN(tLow + tTS, 1.0E6), 0.0);
IF NOT xRun AND tHigh AND NOT tIgnore AND tLowOk AND (xSeenDown OR tLow >= 180.0) THEN
    xRun := TRUE;
    Fresh := xSeenDown;
    xSeenDown := FALSE;
END_IF
IF NOT tHigh THEN
    xSeenDown := TRUE;
END_IF
IF fbLow1.Q OR Rel OR tIgnore OR tDry AND NOT tHigh THEN // dry although the low float says no: that float hangs. The other pumps are kept for the next filling
    xRun := FALSE;
END_IF
fbSecond(X := xRun AND (tHigh OR tN = 2), DLY := C.float_backup_t2, TS := tTS);
tN := SEL(xRun, 0, SEL(fbSecond.Q, 1, 2));
IF NOT xRun THEN
    Fresh := FALSE;
END_IF
N := tN;
END_FUNCTION_BLOCK

// A pumping station with three pumps. Order of what decides: low float, supply, float backup, storm, hold, daily pump-down, level.
FUNCTION_BLOCK FB_Station
VAR_INPUT
    TS : LREAL; // plant seconds since the last call, at most 1
    T : LREAL; // plant time, s
    Io : ST_In;
    DsHigh : BOOL; // the station downstream reports high level
    DsAge : LREAL; // s, age of that report
    Price : REAL := 1.0; // of the median of the day
    OpReset : BOOL; // operator: faults of the station
    OpAck : BOOL; // operator: all alarms seen
END_VAR
VAR_IN_OUT
    Cfg : ST_Cfg;
END_VAR
VAR_INPUT RETAIN
    P_Set : ST_Set; // set values of the operator
    ByHours : BOOL; // duty by fewest run hours, else in turn
    TariffOn : BOOL;
END_VAR
VAR_OUTPUT
    Cmd : ST_Cmd;
    P : ARRAY[1..3] OF FB_Pump;
    L : REAL; // m
    LtOk : BOOL;
    Flow : REAL;
    FlowGood : BOOL;
    QPress : REAL; // l/s, from the pressure loss in the main
    Press : REAL;
    SigBad : BOOL;
    nWant : INT;
    nRun : INT; // pumps running, all modes
    Speed : REAL; // % common speed
    NMin : REAL; // %
    Full : BOOL; // 100 % at the moment
    Backup : BOOL; // the floats decide
    Storm : BOOL;
    Hold : BOOL;
    PumpDown : BOOL;
    Flushing : BOOL;
    SupplyOk : BOOL;
    OnGen : BOOL;
    Inflow : REAL;
    InOk : BOOL;
    HighLevel : BOOL;
    WellFull : BOOL; // for the station above: high level by the transmitter or by the float
    OvfAct : BOOL;
    PdLast : REAL; // m, level at the end of the last pump-down
    KwhM3 : REAL; // today
    ParRefused : DINT; // refused set values
    nAlm : INT;
    nPrio : INT; // the highest of them, 0 = none
    xUnack : BOOL;
END_VAR
VAR_OUTPUT RETAIN
    aAlm : ARRAY[1..46] OF BOOL; // alarms
    aUn : ARRAY[1..46] OF BOOL; // not acknowledged
    aT0 : ARRAY[1..46] OF LREAL; // came at, plant time
    LtCode : INT; // 1 signal, 2 frozen, 3 float lifted or overflow at a low reading, 4 low float down at a high reading
    MeterBad : BOOL; // reads little although the pumps deliver
    HfBad : BOOL; // high float hangs
    LfBad : BOOL; // low float down although the well is full
    nOut : INT; // the pump whose start pulls the voltage down, kept out until the operator resets; 0 = none
    DipCount : DINT; // losses of all feedbacks at a time
    Today : ST_Day;
    Yesterday : ST_Day;
    aOvf : ARRAY[1..10] OF ST_Ovf; // the newest first
    OvfCount : DINT;
    nLast : INT := 3; // the pump that started last
    FlushCount : DINT;
END_VAR
VAR RETAIN
    xSet : BOOL;
    nDay : DINT := -1;
    nPdDay : DINT := -1;
    rSlow : LREAL; // s of slow running since the last flush
    xOvfRun : BOOL;
    rGoodPrice : REAL := 1.0;
    rContra : REAL; // reading when the contradiction came
    rP0 : REAL := -1.0; // kPa, main at rest; below 0: not measured yet
    xLtStay : BOOL; // doubted until the operator resets
    tAgree : LREAL := -1.0E6; // plant time when the transmitter was believed again by itself
END_VAR
VAR
    tOld : LREAL; // the clock of the last pass
    xJump : BOOL := TRUE;
    Ltx : LibAnalog;
    Pid : LibPid;
    fbSupply : SEQ_Supply;
    nChart : INT; // times that the chart was put back: not exactly one step active
    fbDip : FB_Dly;
    aDry : ARRAY[1..3] OF LREAL;
    xDry : BOOL;
    xEmptied : BOOL;
    tStill : LREAL; // s since the reading moved
    rStill : REAL;
    aSeen : ARRAY[1..3] OF BOOL; // its feedback has come in this run
    aHang : ARRAY[1..3] OF LREAL; // s with a feedback and no command
    nLost : INT;
    nLive : INT;
    xDipOld : BOOL;
    tDip : LREAL := 1.0E6; // s since the last loss of all feedbacks
    nSusp : INT; // the pump that had started last before the last dip
    nStarted : INT; // the pump that started last, also by hand
    tLowOk : LREAL := 1.0E6; // s since the low float was down, however short
    fbFloats : FB_Floats;
    fbGuard : FB_SetGuard;
    fbBal : FB_Balance;
    fbHiContra : FB_Dly;
    fbLoContra : FB_Dly;
    fbLfWire : FB_Dly;
    fbHfOk : FB_Dly;
    fbLfOk : FB_Dly;
    fbOvfOn : FB_Dly;
    fbOvfOff : FB_Dly;
    fbMeterA : FB_Dly;
    fbMeterB : FB_Dly;
    fbMeterOk : FB_Dly;
    fbPdCur : FB_Dly;
    aRefused : ARRAY[1..3] OF FB_Dly;
    aReq : ARRAY[1..3] OF BOOL;
    xInit : BOOL;
    xRst : BOOL;
    xNewDay : BOOL;
    rPress : REAL;
    lvlL0 : LREAL; // frozen check: level, flow and time of the reference
    lvlQ0 : LREAL;
    lvlV : LREAL;
    lvlT : LREAL;
    tDear : LREAL;
    t100 : LREAL; // s that the duty pump has run at full speed
    tOn : LREAL := 1000.0; // since the last start, stop, supply event
    tOffs : LREAL := 1000.0;
    tSup : LREAL := 1000.0;
    nLevel : INT;
    nReq : INT;
    nAllow : INT;
    nCap : INT; // available pumps
    nCapRun : INT; // of them running
    xOver : BOOL;
    xHoldOff : BOOL;
    xFull : BOOL;
    tFull : LREAL;
    tStorm : LREAL;
    lvlStorm : REAL;
    xStormOld : BOOL;
    xPdWait : BOOL;
    tPdWait : LREAL;
    tPd : LREAL;
    nPd : INT;
    xPressOk : BOOL;
    tRest : LREAL;
    fbAgree : FB_Dly;
    fbLowLong : FB_Dly;
    aRunOld : ARRAY[1..3] OF BOOL;
    aRunMan : ARRAY[1..3] OF BOOL;
    xTake : BOOL; // its Avail is still that of the last call, in Manual
    t0Ovf : LREAL;
    rOvfPre : LREAL; // m3 before the delay of the alarm has passed
    tHigh : LREAL := 1.0E6; // s since the high float was lifted
    tUp : LREAL; // s since the start of the controller
    aX : ARRAY[1..46] OF BOOL; // alarm conditions, order as in Data.AlmPrio
    aEt : ARRAY[1..46] OF LREAL;
    xSupOld : BOOL;
    xRunOld : BOOL;
END_VAR
VAR_TEMP
    tSet : ST_Set; // the set values of this call: a client may write the pin at any moment
    i : INT;
    j : INT;
    nBest : INT;
    rStart : REAL;
    rSetL : REAL;
    rPrice : REAL;
    rSum : REAL;
    rQ : LREAL;
    rKw : LREAL;
    rWeir : LREAL; // m3/s over the weir
    rVol : LREAL;
    rBest : REAL;
    rHour : LREAL;
    rShut : REAL;
    rMa : REAL;
    xRise : BOOL;
    rStag : LREAL; // s between two starts
    rMaxSpd : REAL;
    xShut : BOOL;
    xFixed : BOOL;
    xMan : BOOL;
    tTS : LREAL;
    tT : LREAL;
    tEt : LREAL;
    xAck : BOOL;
    tIo : ST_In;
    tDsHigh : BOOL;
    tDsAge : LREAL;
    tPrice : REAL;
    tTariffOn : BOOL;
    tL : REAL;
    tLtOk : BOOL;
    tFlow : REAL;
    tFlowGood : BOOL;
    tQPress : REAL;
    tPress : REAL;
    tSigBad : BOOL;
    tnWant : INT;
    tnRun : INT;
    tSpeed : REAL;
    tNMin : REAL;
    cFull : BOOL;
    tBackup : BOOL;
    cStorm : BOOL;
    tHold : BOOL;
    tPumpDown : BOOL;
    tSupplyOk : BOOL;
    tOnGen : BOOL;
    tInflow : REAL;
    tHighLevel : BOOL;
    tParRefused : DINT;
    tnAlm : INT;
    tnPrio : INT;
    txUnack : BOOL;
    tLtCode : INT;
    tMeterBad : BOOL;
    tHfBad : BOOL;
    tLfBad : BOOL;
    tnOut : INT;
    tDipCount : DINT;
    tOvfCount : DINT;
    tnLast : INT;
    tFlushCount : DINT;
END_VAR
// every number is read once per call; the block works on the copies and writes its outputs at the end
tTS := MIN(F_Fix(TS, 0.0, 1.0E9, 0.0), 1.0); // a longer pass counts as 1 s
tOld := F_Fix(tOld, 0.0, 1.0E9, 0.0) + tTS;
tT := F_Fix(T, 0.0, 1.0E9, tOld);
IF ABS(tT - tOld) > 3600.0 AND NOT xJump THEN // one wrong value would be a midnight: a jump counts when it is still there in the next pass
    xJump := TRUE;
    tT := tOld;
ELSE
    xJump := FALSE;
END_IF
tOld := tT;
tIo := Io;
tDsHigh := DsHigh;
tDsAge := F_Fix(DsAge, 0.0, 1.0E8, 0.0);
rGoodPrice := LREAL_TO_REAL(F_Fix(rGoodPrice, -100.0, 100.0, 1.0));
IF F_Take(ADR(Price), ADR(rGoodPrice), -100.0, 100.0) THEN
    Price := rGoodPrice;
END_IF
tPrice := rGoodPrice;
tTariffOn := TariffOn;
tL := LREAL_TO_REAL(F_Fix(L, -10.0, 10.0, 0.0));
tLtOk := LtOk;
tFlow := LREAL_TO_REAL(F_Fix(Flow, -1.0E4, 1.0E4, 0.0));
tFlowGood := FlowGood;
tQPress := LREAL_TO_REAL(F_Fix(QPress, -1.0E9, 1.0E9, 0.0));
tPress := LREAL_TO_REAL(F_Fix(Press, -100.0, 2000.0, 0.0));
tSigBad := SigBad;
tnWant := nWant;
tnRun := nRun;
tSpeed := LREAL_TO_REAL(F_Fix(Speed, -1.0E9, 1.0E9, 0.0));
tNMin := LREAL_TO_REAL(F_Fix(NMin, -1.0E9, 1.0E9, 0.0));
cFull := Full;
tBackup := Backup;
cStorm := Storm;
tHold := Hold;
tPumpDown := PumpDown;
tSupplyOk := SupplyOk;
tOnGen := OnGen;
tInflow := LREAL_TO_REAL(F_Fix(Inflow, -1.0E9, 1.0E9, 0.0));
tHighLevel := HighLevel;
tParRefused := ParRefused;
tnAlm := nAlm;
tnPrio := nPrio;
txUnack := xUnack;
tLtCode := LtCode;
tMeterBad := MeterBad;
tHfBad := HfBad;
tLfBad := LfBad;
tnOut := nOut;
tDipCount := DipCount;
tOvfCount := OvfCount;
tnLast := nLast;
tFlushCount := FlushCount;
IF NOT xSet THEN // first start after a download
    P_Set := Data.SetDef;
END_IF
tSet := P_Set;
fbGuard(xFirst := NOT xSet, Val := tSet);
IF fbGuard.Refused THEN
    P_Set := tSet;
END_IF
// what the station remembers, written from outside: back into what it can be
tOn := F_Fix(tOn, 0.0, 1000.0, 1000.0);
tOffs := F_Fix(tOffs, 0.0, 1000.0, 1000.0);
tSup := F_Fix(tSup, 0.0, 1.0E6, 0.0);
tDear := F_Fix(tDear, 0.0, 1.0E9, 0.0);
t100 := F_Fix(t100, 0.0, 1.0E9, 0.0);
tFull := F_Fix(tFull, 0.0, 1.0E4, 0.0);
tStorm := F_Fix(tStorm, 0.0, 1.0E4, 0.0);
tPdWait := F_Fix(tPdWait, 0.0, 1.0E6, 1.0E6);
tPd := F_Fix(tPd, 0.0, 1.0E6, 1.0E6);
tRest := F_Fix(tRest, 0.0, 1.0E9, 0.0);
tHigh := F_Fix(tHigh, 0.0, 1.0E6, 1.0E6);
tUp := F_Fix(tUp, 0.0, 1.0E6, 1.0E6);
tStill := F_Fix(tStill, 0.0, 1.0E6, 0.0);
tDip := F_Fix(tDip, 0.0, 1.0E6, 1.0E6);
tLowOk := F_Fix(tLowOk, 0.0, 1.0E6, 0.0);
tAgree := F_Fix(tAgree, -1.0E6, 1.0E9, -1.0E6);
lvlL0 := F_Fix(lvlL0, -10.0, 10.0, tL);
lvlQ0 := F_Fix(lvlQ0, -1.0E3, 1.0E3, tFlow);
lvlV := F_Fix(lvlV, -1.0E6, 1.0E6, 0.0);
lvlT := F_Fix(lvlT, 0.0, 1.0E6, 0.0);
rStill := LREAL_TO_REAL(F_Fix(rStill, -10.0, 10.0, 0.0));
rContra := LREAL_TO_REAL(F_Fix(rContra, -10.0, 10.0, 0.0));
lvlStorm := LREAL_TO_REAL(F_Fix(lvlStorm, -10.0, 10.0, 10.0));
rP0 := LREAL_TO_REAL(F_Fix(rP0, -1.0, 1.0E3, -1.0));
rSlow := F_Fix(rSlow, 0.0, 1.0E9, 0.0);
rOvfPre := F_Fix(rOvfPre, 0.0, 1.0E6, 0.0);
IF tLtCode < 0 OR tLtCode > 4 THEN
    tLtCode := 0;
END_IF
tnLast := LIMIT(1, tnLast, 3);
nStarted := LIMIT(0, nStarted, 3);
FOR i := 1 TO 3 DO
    aDry[i] := F_Fix(aDry[i], 0.0, C.dry_retry, 0.0);
    aHang[i] := F_Fix(aHang[i], 0.0, 1.0E9, 0.0);
END_FOR
FOR i := 1 TO 10 DO
    aOvf[i].M3 := F_Fix(aOvf[i].M3, 0.0, 1.0E9, 0.0);
    aOvf[i].Dur := F_Fix(aOvf[i].Dur, 0.0, 1.0E9, 0.0);
    aOvf[i].T0 := F_Fix(aOvf[i].T0, 0.0, 1.0E9, 0.0);
END_FOR
Today.M3 := F_Fix(Today.M3, -1.0E9, 1.0E9, 0.0);
Today.Kwh := F_Fix(Today.Kwh, -1.0E9, 1.0E9, 0.0);
Today.InM3 := F_Fix(Today.InM3, -1.0E9, 1.0E9, 0.0);
Today.OvfM3 := F_Fix(Today.OvfM3, 0.0, 1.0E9, 0.0);
Today.OvfMin := F_Fix(Today.OvfMin, 0.0, 1.0E9, 0.0);
Today.RunH := F_Fix(Today.RunH, 0.0, 1.0E9, 0.0);
xSet := TRUE;
IF fbGuard.Refused THEN
    tParRefused := tParRefused + 1;
END_IF
xRst := OpReset; // buttons are cleared only when they were seen
IF xRst THEN
    OpReset := FALSE;
END_IF

// lowest speed: what keeps the rising main clean (0.7 m/s), at the highest static head
rQ := C.vel_min * 3.14159265 * Cfg.MainD * Cfg.MainD / 4.0 * 1000.0;
tNMin := LREAL_TO_REAL(MIN(100.0, 100.0 * SQRT((Cfg.ZOut - tSet.Stop + (Cfg.K + Cfg.A) * rQ * rQ) / Cfg.H0) + C.n_min_margin));

// ---- signals
xPressOk := NOT F_Take(ADR(tIo.Press), ADR(tPress), -100.0, 2000.0);
tFlowGood := NOT F_Take(ADR(tIo.Flow), ADR(tFlow), -0.2 * Cfg.QNom, 5.0 * Cfg.QNom);
tSigBad := NOT xPressOk OR NOT tFlowGood;
tFlowGood := tFlowGood AND tIo.FlowOk AND NOT tMeterBad;
Ltx.Sim := FALSE; // what is not used here: set in every call as well
Ltx.Supp := FALSE;
Ltx.SubstMode := 0;
Ltx.DlyHHLL := 2.0;
rMa := tIo.LtMa; // LibAnalog refuses a NaN by itself: bad signal
Ltx(Raw := rMa, RawLo := 4.0, RawHi := 20.0, EuLo := C.lt_lo, EuHi := C.lt_hi, Unit := 'm', BadLo := C.lt_bad_lo_ma, BadHi := C.lt_bad_hi_ma, BadDly := C.alm_lt_delay, FiltT := 1.0, StartT := 0.0,
    LimHH := 3.9, LimH := tSet.HighL, LimL := 0.02, LimLL := 0.01, Hyst := 0.05, DlyHL := C.alm_high_delay, TS := LREAL_TO_REAL(tTS));
tL := Ltx.Pv;

// ---- is the transmitter right? the floats and the pumped volume tell
IF ABS(tL - lvlL0) >= C.lt_frozen_m OR tnRun > 0 AND NOT cFull OR NOT tFlowGood OR tIo.Ovf OR Ltx.Bad THEN // a dead signal shows nothing, and it may come back at the same reading; the weir or the controller holds the level still: that proves nothing
    lvlL0 := tL;
    lvlQ0 := tFlow;
    lvlV := 0.0;
    lvlT := 0.0;
ELSE // still for a while. Only a change of the pumped volume that the level does not show proves a fault, inflow = outflow does not
    lvlT := lvlT + tTS;
    IF lvlT <= 30.0 THEN // the reference is a flow at which the reading stood still, not the last one before a stop
        lvlQ0 := tFlow;
    END_IF
    lvlV := lvlV + (tFlow - lvlQ0) * tTS / 1000.0;
    IF lvlT >= C.lt_frozen_time THEN
        IF ABS(lvlV) > 0.1 * Cfg.Area AND tLtCode = 0 THEN
            tLtCode := 2;
        END_IF
        lvlQ0 := tFlow; // a new window, or the noise of the meter adds up over hours
        lvlV := 0.0;
        lvlT := 0.0;
    END_IF
END_IF
fbHiContra(X := (tIo.HighFloat AND NOT tHfBad AND tL < C.lt_contra_level OR tIo.Ovf AND tL < C.weir_crest - 0.2) AND NOT Ltx.Bad, DLY := 2.0, TS := tTS);
fbLoContra(X := NOT tIo.LowOk AND NOT Ltx.Bad AND tL > tSet.Stop, DLY := 3.0, TS := tTS);
IF tLtCode = 0 AND fbHiContra.Q THEN
    tLtCode := 3;
    rContra := tL;
    xLtStay := ABS(tT - tAgree) < 86400.0;
ELSIF tLtCode = 0 AND fbLoContra.Q AND NOT tLfBad THEN
    tLtCode := 4;
    rContra := tL;
    xLtStay := ABS(tT - tAgree) < 86400.0;
END_IF
IF tLtCode = 3 AND NOT Ltx.Bad AND NOT tIo.LowOk AND tIo.HighFloat AND tL < tSet.Stop THEN // the well is empty, the transmitter says so too: the high float hangs
    tHfBad := TRUE;
    tLtCode := 0;
END_IF
// The reading lives and is above the float: the low float or its wire is the fault. Only a rise tells it: with the float down no pump runs, so the level can only rise.
// A fall is a wrong transmitter that comes right, sliding through the band above the float. A jump up is no proof before it has stood for 5 s: in the signal itself too, the filter
// makes a jump of 3 s longer than that
xRise := F_Num(ADR(rMa)) AND_THEN C.lt_lo + (rMa - 4.0) / 16.0 * (C.lt_hi - C.lt_lo) > rContra + 0.1;
fbLfWire(X := tLtCode = 4 AND NOT tIo.LowOk AND NOT Ltx.Bad AND xRise AND tL > rContra + 0.1 AND tL > C.low_float + 0.1, DLY := 5.0, TS := tTS);
IF fbLfWire.Q THEN
    tLfBad := TRUE;
    tLtCode := 0;
END_IF
// a float that hung or bounced for a while: it agrees again and the reading has moved, so the transmitter lives
fbAgree(X := (tLtCode = 3 OR tLtCode = 4) AND NOT fbHiContra.X AND NOT fbLoContra.X AND NOT Ltx.Bad AND ABS(tL - rContra) > 0.1, DLY := 60.0, TS := tTS);
// A living transmitter may still be wrong: a second contradiction within a day stays until the operator resets
IF fbAgree.Q AND NOT xLtStay THEN
    tLtCode := 0;
    tAgree := tT;
END_IF
fbHfOk(X := NOT tIo.HighFloat, DLY := 10.0, TS := tTS);
fbLfOk(X := tIo.LowOk, DLY := 10.0, TS := tTS);
tHfBad := tHfBad AND NOT fbHfOk.Q;
tLfBad := tLfBad AND NOT fbLfOk.Q;
IF xRst THEN
    tLtCode := 0;
    tAgree := -1.0E6;
    xLtStay := FALSE;
    tMeterBad := FALSE;
END_IF
IF Ltx.Bad AND tLtCode = 0 THEN
    tLtCode := 1;
ELSIF tLtCode = 1 AND NOT Ltx.Bad THEN
    tLtCode := 0;
END_IF
tLtOk := tLtCode = 0;

// ---- supply
// Two or more pumps that lose their feedback together have lost the voltage, also when the voltage signal is too slow to show it. Without this every
// drive would be in fault afterwards. The supply sequence then waits as after any loss
// A pump with an open thermal switch does not count: that is a trip of its own, and three of them together are three trips
nLost := 0;
nLive := 0;
xDry := FALSE;
xEmptied := FALSE;
FOR i := 1 TO 3 DO
    aSeen[i] := P[i].Run AND (aSeen[i] OR tIo.P[i].Fb);
    IF P[i].Run AND tIo.P[i].ThermOk AND (P[i].tRun > 6.0 OR aSeen[i]) THEN // past the 5 s a drive has to answer a start, or it has answered
        IF NOT tIo.P[i].Fb THEN
            nLost := nLost + 1;
        ELSIF P[i].Cur >= 0.05 * Cfg.INom OR P[i].SigBad THEN // a feedback without any current may hang: it does not prove that there is voltage
            nLive := nLive + 1;
        END_IF
    END_IF
    xDry := xDry OR P[i].DryWait > aDry[i];
    aDry[i] := P[i].DryWait;
    xEmptied := xEmptied OR P[i].Emptied AND P[i].DryWait > C.dry_retry - 2.0; // the two come together; one alone was written from outside
END_FOR
fbDip(X := nLost >= 2 AND nLive = 0, DLY := 0.5, TS := tTS);
// The pump whose start does it, twice in a row, is kept out, so that the others can go on. Never more than one, and not when no other is left
tDip := MIN(tDip + tTS, 1.0E6);
IF (fbDip.Q OR NOT tIo.Volt AND (tIo.Mains OR tIo.Gen)) AND NOT xDipOld THEN
    IF fbDip.Q THEN
        tDip := 0.0;
        tDipCount := tDipCount + 1;
    END_IF
    IF tOn < 15.0 AND nStarted > 0 AND fbSupply.Ok AND xSupOld THEN // both of the last call: one alone was written from outside
        IF nSusp = nStarted AND tnOut = 0 THEN
            tnOut := nStarted;
        END_IF
        nSusp := nStarted;
    ELSE
        nSusp := 0;
    END_IF
END_IF
xDipOld := fbDip.Q OR NOT tIo.Volt;
IF xRst OR tnOut < 0 OR tnOut > 3 THEN
    tnOut := 0;
    nSusp := 0;
END_IF
// A pump has emptied the well and the reading has stood still above the stop level: the transmitter is frozen
IF ABS(tL - rStill) > 0.02 THEN
    rStill := tL;
    tStill := 0.0;
ELSE
    tStill := MIN(tStill + tTS, 1.0E6);
END_IF
IF xEmptied AND tLtOk AND tStill > 30.0 AND tL > tSet.Stop + 0.1 THEN
    tLtCode := 2;
    tLtOk := FALSE;
END_IF
tLowOk := SEL(tIo.LowOk, 0.0, MIN(tLowOk + tTS, 1.0E6));
IF BOOL_TO_INT(fbSupply.Lost._x) + BOOL_TO_INT(fbSupply.WaitMains._x) + BOOL_TO_INT(fbSupply.WaitGen._x) + BOOL_TO_INT(fbSupply.MainsRun._x) + BOOL_TO_INT(fbSupply.GenRun._x) <> 1 THEN
    fbSupply := ChartStart.Supply; // a client has written its step flags
    nChart := MIN(nChart + 1, 30000);
END_IF
fbSupply(Mains := tIo.Mains, Gen := tIo.Gen, Volt := tIo.Volt AND NOT fbDip.Q, TS := tTS);
tSupplyOk := fbSupply.Ok AND NOT fbDip.Q AND tIo.Volt AND (tIo.Mains OR tIo.Gen);
tOnGen := fbSupply.OnGen;
nAllow := SEL(tOnGen, 3, Cfg.GenMax);
tSup := SEL(tSupplyOk AND NOT xSupOld, MIN(tSup + tTS, 1.0E6), 0.0);
xSupOld := tSupplyOk;

// ---- what runs
tnRun := 0;
nCap := 0;
nCapRun := 0;
xFixed := FALSE;
xMan := FALSE;
rMaxSpd := 0.0;
FOR i := 1 TO 3 DO
    IF P[i].Run THEN
        tnRun := tnRun + 1;
        xFixed := xFixed OR NOT Cfg.Vsd[i];
        xMan := xMan OR P[i].OpMode = 1;
        rMaxSpd := MAX(rMaxSpd, P[i].SpdNow);
    END_IF
    IF P[i].Avail THEN
        nCap := nCap + 1;
        IF P[i].Run THEN
            nCapRun := nCapRun + 1;
        END_IF
    END_IF
END_FOR

// ---- flow meter: against the well. The well cannot fall faster than the pumps deliver
rWeir := 0.0;
IF tIo.Ovf AND tLtOk AND tL > C.weir_crest THEN
    rWeir := 1.84 * C.weir_width * EXPT(tL - C.weir_crest, 1.5);
END_IF
fbBal(L := tL, Qp := SEL(tFlowGood, 0.0, tFlow) + 1000.0 * rWeir, Area := Cfg.Area, Ok := tLtOk AND (tFlowGood OR tnRun = 0), TS := tTS);
IF fbBal.InOk THEN
    tInflow := LREAL_TO_REAL(fbBal.Inflow);
END_IF
InOk := fbBal.InOk;
// and against the pressure: the loss in the main grows with the square of the true flow
tRest := SEL(tnRun = 0, 0.0, tRest + tTS);
IF tRest >= 60.0 AND xPressOk THEN
    rP0 := tPress;
END_IF
tQPress := 0.0;
IF rP0 >= 0.0 AND tPress > rP0 THEN
    tQPress := LREAL_TO_REAL(SQRT((tPress - rP0) / (9.81 * Cfg.K)));
    // not more than the pumps can give against this pressure: a main that is partly shut has much loss and little flow. Level not known: the highest
    rSum := 0.0;
    FOR i := 1 TO 3 DO
        IF P[i].Run THEN
            rSum := rSum + LREAL_TO_REAL(SQRT(MAX(REAL#0.0, Cfg.H0 * P[i].SpdNow * P[i].SpdNow / 10000.0 - (tPress / 9.81 + C.gauge_height - SEL(tLtOk, C.weir_crest, LREAL_TO_REAL(tL)))) / Cfg.A));
        END_IF
    END_FOR
    tQPress := MIN(tQPress, rSum);
END_IF
fbMeterA(X := tnRun > 0 AND tFlowGood AND fbBal.FallOk AND fbBal.Fall > fbBal.Q30 + 0.2 * Cfg.QNom, DLY := 15.0, TS := tTS);
// Not while a pump may draw air. Level not known: only while the high float was lifted a short time ago, with one pump
tHigh := SEL(tIo.HighFloat AND NOT tHfBad, MIN(tHigh + tTS, 1.0E6), 0.0);
fbMeterB(X := tFlowGood AND xPressOk AND (tnRun > 0 AND tLtOk AND tL > C.snore + 0.05 OR tnRun = 1 AND NOT tLtOk AND tHigh < 60.0) AND tFlow < 0.5 * Cfg.QNom AND tQPress > tFlow + 0.4 * Cfg.QNom, DLY := 8.0, TS := tTS);
fbMeterOk(X := tMeterBad AND tnRun = 1 AND tFlow > 0.6 * Cfg.QNom, DLY := 30.0, TS := tTS);
tMeterBad := (tMeterBad OR fbMeterA.Q OR fbMeterB.Q) AND NOT fbMeterOk.Q;

// ---- how many pumps by the level
rPrice := SEL(tTariffOn, 1.0, tPrice);
tDear := SEL(rPrice >= C.tariff_dear, 0.0, tDear + tTS);
tHighLevel := tLtOk AND Ltx.H;
IF NOT tDsHigh OR tDsAge >= C.hold_stale OR tnWant = 0 AND tL < tSet.StartD THEN
    xHoldOff := FALSE;
END_IF
WellFull := tHighLevel OR tIo.HighFloat AND NOT tHfBad;
IF tLtOk AND tL >= tSet.HighL OR tIo.HighFloat AND NOT tHfBad THEN
    xHoldOff := TRUE; // its own limit wins, for this run
END_IF
tHold := Cfg.HasDown AND tDsHigh AND tDsAge < C.hold_stale AND NOT xHoldOff;
rStart := tSet.StartD;
rSetL := tSet.SetL;
IF tHold THEN
    rStart := C.hold_start;
ELSIF rPrice >= C.tariff_dear AND tDear < C.tariff_max AND NOT cStorm THEN
    rStart := MAX(rStart, MIN(C.tariff_start, tSet.StartA - 0.05));
    rSetL := MIN(C.tariff_set, rStart - 0.1);
ELSIF rPrice <= C.tariff_cheap AND tTariffOn THEN
    rSetL := tSet.Stop + 0.05;
END_IF
IF tLtOk THEN
    IF tL >= rStart THEN
        nLevel := MAX(nLevel, 1);
    END_IF
    IF nLevel >= 1 AND (tL >= tSet.StartA AND t100 >= C.assist_delay OR tL >= tSet.StartA2) THEN
        nLevel := MAX(nLevel, 2);
    END_IF
    IF nLevel >= 2 AND tL >= tSet.StartA2 AND tnRun >= 2 THEN
        nLevel := 3;
    END_IF
    IF tHold THEN
        nLevel := MIN(nLevel, 1);
    END_IF
    IF tL <= tSet.Stop THEN
        nLevel := 0;
    END_IF
ELSE
    nLevel := 0;
END_IF

// ---- floats, whatever the level logic believes
fbFloats(High := tIo.HighFloat, LowOk := tIo.LowOk, Ignore := tHfBad AND tLtOk, Rel := tLtOk AND tL <= tSet.Stop, Dry := xDry, TS := tTS);
tBackup := fbFloats.N > 0 OR NOT tLtOk;

// ---- storm: everything runs and the well still rises
IF tLtOk AND tL > tSet.StartA2 AND nCap > 0 AND nCapRun = nCap THEN
    IF NOT xStormOld THEN
        lvlStorm := tL;
        tStorm := 0.0;
    END_IF
    tStorm := tStorm + tTS;
    IF tStorm >= C.storm_time THEN
        IF tL > lvlStorm + 0.01 THEN
            cStorm := TRUE;
        END_IF
        lvlStorm := tL;
        tStorm := 0.0;
    END_IF
    xStormOld := TRUE;
ELSE
    xStormOld := FALSE;
END_IF
IF NOT tLtOk OR tL < tSet.StartA THEN
    cStorm := FALSE;
END_IF

// ---- daily pump-down: from the end of a run, or by itself at a low level
rHour := (tT - TRUNC(tT / 86400.0) * 86400.0) / 3600.0;
IF rHour >= tSet.PdHour AND rHour < tSet.PdHour + 1.0 AND nPdDay <> TRUNC(tT / 86400.0) THEN
    nPdDay := TRUNC(tT / 86400.0);
    xPdWait := TRUE;
    tPdWait := 0.0;
END_IF
tPdWait := tPdWait + tTS;
IF tPdWait > 3600.0 THEN // no chance within an hour: dropped
    xPdWait := FALSE;
END_IF
IF xPdWait AND NOT tPumpDown AND tLtOk AND tSupplyOk AND NOT tHold AND NOT cStorm AND tIo.LowOk AND fbFloats.N = 0 AND NOT xMan THEN
    IF tnRun = 1 AND tL <= tSet.Stop + 0.01 OR tnRun = 0 AND tnWant = 0 AND tL > C.snore + 0.05 AND tL <= tSet.Stop + 0.4 THEN
        tPumpDown := TRUE;
        xPdWait := FALSE;
        tPd := 0.0;
        nPd := 0;
    END_IF
END_IF
IF tPumpDown THEN
    j := 0;
    FOR i := 1 TO 3 DO
        IF P[i].Run THEN
            j := i;
        END_IF
    END_FOR
    IF j > 0 THEN // the time counts from the first turn of the pump
        nPd := j;
        tPd := tPd + tTS;
        fbPdCur(X := P[j].tRun > 15.0 AND P[j].SpdNow > 95.0 AND P[j].Cur < C.pumpdown_cur_rel / 100.0 * Cfg.INom, DLY := C.pumpdown_cur_time, TS := tTS);
    ELSE
        fbPdCur(X := FALSE);
        tPdWait := tPdWait + tTS;
    END_IF
    IF tL <= C.snore + 0.005 OR fbPdCur.Q OR tPd >= C.pumpdown_max OR nPd > 0 AND tnRun <> 1 OR NOT tLtOk OR NOT tSupplyOk OR NOT tIo.LowOk OR tHold OR nLevel > 1 OR tPdWait > 3600.0 THEN
        tPumpDown := FALSE;
        PdLast := tL;
        nLevel := SEL(tL <= tSet.Stop, nLevel, 0);
        fbPdCur(X := FALSE);
    END_IF
END_IF

tnWant := MAX(nLevel, fbFloats.N);
IF tPumpDown THEN
    tnWant := 1;
END_IF

// ---- which pump. A pump that cannot run gives its place away; one that runs already, switched from Manual to Auto, is taken over
rStag := SEL(tOnGen OR tSup < 600.0, C.stagger_on, C.power_stagger);
nReq := 0;
FOR i := 1 TO 3 DO
    IF P[i].Run AND P[i].OpMode = 2 AND NOT aReq[i] AND nReq < tnWant AND aRunMan[i] THEN
        aReq[i] := TRUE;
        tnLast := i;
        xTake := TRUE;
    ELSE
        xTake := FALSE;
    END_IF
    aRunMan[i] := P[i].Run AND P[i].OpMode = 1;
    aRefused[i](X := aReq[i] AND NOT P[i].Run AND NOT P[i].Busy, DLY := 5.0, TS := tTS);
    aReq[i] := aReq[i] AND (P[i].Avail OR xTake) AND tSupplyOk AND NOT aRefused[i].Q AND tIo.LowOk; // the low float drops every request, also of a pump that has not started yet
    IF aReq[i] THEN
        nReq := nReq + 1;
    END_IF
END_FOR
xOver := tLtOk AND tL >= tSet.HighL OR fbFloats.Fresh;
tOn := MIN(tOn + tTS, 1000.0);
tOffs := MIN(tOffs + tTS, 1000.0);
IF nReq < tnWant AND tSupplyOk AND tIo.LowOk AND tnRun < nAllow AND nReq < nAllow AND tOn >= rStag
    AND (tLtOk OR tLowOk >= 180.0) THEN // level not known: a wave at the low float, however short, means the bottom. The well gets time to fill
    nBest := 0;
    rBest := 1.0E30;
    FOR j := 1 TO 3 DO
        i := (tnLast + j - 1) MOD 3 + 1;
        IF P[i].CanStart AND NOT aReq[i] THEN
            rSum := SEL(ByHours, INT_TO_REAL(j), P[i].Hours);
            IF tHold AND NOT Cfg.Vsd[i] THEN // a slow pump holds back better
                rSum := rSum + 1.0E9;
            END_IF
            IF rSum < rBest THEN
                rBest := rSum;
                nBest := i;
            END_IF
        END_IF
    END_FOR
    IF nBest > 0 THEN
        aReq[nBest] := TRUE;
        tnLast := nBest;
    END_IF
ELSIF nReq > tnWant AND tOffs >= C.stagger_off THEN // the one that runs longest goes first
    nBest := 0;
    rBest := -1.0;
    FOR i := 1 TO 3 DO
        IF aReq[i] AND LREAL_TO_REAL(P[i].tRun) > rBest AND (P[i].tRun >= tSet.MinRun OR tL <= tSet.Stop - 0.1 OR tPumpDown) THEN
            rBest := LREAL_TO_REAL(P[i].tRun);
            nBest := i;
        END_IF
    END_FOR
    IF tHold AND tnWant > 0 THEN // the converter pump stays; a fixed one that is too young to stop is waited for
        FOR i := 1 TO 3 DO
            IF aReq[i] AND NOT Cfg.Vsd[i] THEN
                nBest := SEL(P[i].tRun >= tSet.MinRun, 0, i);
            END_IF
        END_FOR
    END_IF
    IF nBest > 0 THEN
        aReq[nBest] := FALSE;
        tOffs := 0.0;
    END_IF
END_IF

// ---- speed, one for all converter pumps
IF tnRun = 0 THEN
    tFull := SEL(rSlow >= tSet.FlushH * 3600.0, C.full_speed_time, C.flush_time);
END_IF
xFull := tBackup OR cStorm OR tPumpDown OR xFixed OR xMan;
FOR i := 1 TO 3 DO
    xFull := xFull OR (aReq[i] AND P[i].tRun < tFull);
END_FOR
IF tHold AND NOT tBackup AND NOT xFixed AND NOT xMan THEN
    xFull := FALSE;
END_IF
Flushing := tnRun > 0 AND tFull > C.full_speed_time AND xFull;
Pid.OpMode := 2;
Pid.Sim := FALSE;
Pid.BadAct := 1;
Pid.SafeOut := 0.0;
Pid.DevDly := 60.0;
Pid(Pv := tL, PvBad := NOT tLtOk, PvStart := FALSE, TrkOn := tnRun = 0 OR xFull OR tHold, TrkVal := SEL(tHold AND NOT xFull, 100.0, tNMin), OpSp := rSetL, Kp := tSet.Kp * (C.lt_hi - C.lt_lo) / 100.0,
    Ti := tSet.Ti, Td := 0.0, Dir := TRUE, PvLo := C.lt_lo, PvHi := C.lt_hi, SpLo := 0.3, SpHi := 3.0, SpRate := 0.0, OutLo := tNMin, OutHi := 100.0, DevLim := 100.0, TS := LREAL_TO_REAL(tTS));
tSpeed := Pid.Out;
cFull := tSpeed >= 99.5;
t100 := SEL(tnRun > 0 AND rMaxSpd >= C.rag_speed, 0.0, t100 + tTS);
// slow running lets solids settle in the main: after some hours the next run flushes it
IF tnRun > 0 AND rMaxSpd < C.flush_speed_below THEN
    rSlow := rSlow + tTS;
END_IF
IF tnRun > 0 AND rMaxSpd >= C.rag_speed THEN
    IF t100 >= C.flush_time - 15.0 AND rSlow >= tSet.FlushH * 3600.0 THEN
        rSlow := 0.0;
        tFlushCount := tFlushCount + 1;
    END_IF
END_IF

// ---- the pumps, one after the other: each sees what the one before it did in this call
xNewDay := FALSE;
IF nDay <> TRUNC(tT / 86400.0) THEN
    xNewDay := nDay >= 0;
    nDay := TRUNC(tT / 86400.0);
END_IF
IF xNewDay THEN
    Yesterday := Today;
    Today := Data.NoDay;
END_IF
rKw := 0.0;
rSum := 0.0;
FOR i := 1 TO 3 DO
    nReq := 0; // others that run
    rMaxSpd := 0.0;
    FOR j := 1 TO 3 DO
        // a feedback alone may hang: only with current does it hold a place on the generator (a welded contactor)
        // a current that is no number: a converter shows by its speed whether it turns, a contactor gets five minutes
        IF j <> i AND (P[j].Run OR tIo.P[j].Fb AND (P[j].Cur > 0.05 * Cfg.INom AND NOT P[j].SigBad OR P[j].SigBad AND P[j].SpdNow > 5.0 AND (Cfg.Vsd[j] OR aHang[j] < 300.0))) THEN
            nReq := nReq + 1;
            rMaxSpd := MAX(rMaxSpd, P[j].SpdNow);
        END_IF
    END_FOR
    IF xRst THEN
        P[i].OpReset := TRUE; // not written back otherwise: a press that comes in between would be lost
    END_IF
    aHang[i] := SEL(tIo.P[i].Fb AND NOT P[i].Run, 0.0, aHang[i] + tTS);
    // the main is shut: the pumps press almost their whole head and move nothing
    rShut := MAX(rMaxSpd, P[i].SpdNow) / 100.0;
    xShut := xPressOk AND P[i].Run AND tPress / 9.81 + C.gauge_height - SEL(tLtOk, 1.0, LREAL_TO_REAL(tL)) > 0.9 * Cfg.H0 * rShut * rShut;
    P[i](TS := tTS, Io := tIo.P[i], Vsd := Cfg.Vsd[i], Req := aReq[i], Spd := tSpeed, Supply := tSupplyOk, LowOk := tIo.LowOk, Shut := xShut, KeptOut := tnOut = i AND (P[i MOD 3 + 1].Avail OR P[(i + 1) MOD 3 + 1].Avail), StartOk := nReq < nAllow AND (tOn >= rStag OR P[i].Busy OR P[i].OpMode = 1 AND NOT tOnGen),
        Over := xOver, Others := nReq > 0, Lead := P[i].SpdNow >= rMaxSpd - 1.0, Flow := tFlow, FlowGood := tFlowGood, RagOk := NOT xPressOk OR tQPress < tFlow + 0.25 * Cfg.QNom, Fall := LREAL_TO_REAL(fbBal.Fall), NMin := tNMin,
        QNom := Cfg.QNom, INom := Cfg.INom, MaxStarts := REAL_TO_INT(tSet.MaxStarts), MinRest := tSet.MinRest, NewDay := xNewDay);
    Cmd[i] := P[i].Cmd;
    IF P[i].Run AND NOT aRunOld[i] THEN // every start counts, also by hand or after a cleaning
        tOn := 0.0;
        nStarted := i;
    END_IF
    aRunOld[i] := P[i].Run;
    IF P[i].Run THEN
        rSum := rSum + SEL(P[i].CapBase > 0.0, Cfg.QNom, P[i].CapBase);
        Today.RunH := Today.RunH + tTS / 3600.0;
    END_IF
    rKw := rKw + P[i].Kw;
END_FOR

// ---- volumes: the meter, or without it the pressure; shared by capacity when several run
rQ := SEL(tFlowGood, SEL(tnRun > 0, REAL#0.0, SEL(xPressOk AND rP0 >= 0.0, Cfg.QNom, tQPress)), tFlow) * tTS / 1000.0;
IF rSum > 0.0 THEN
    FOR i := 1 TO 3 DO
        IF P[i].Run THEN
            P[i].AddM3 := rQ * SEL(P[i].CapBase > 0.0, Cfg.QNom, P[i].CapBase) / rSum;
        END_IF
    END_FOR
    Today.M3 := Today.M3 + rQ;
END_IF
Today.Kwh := Today.Kwh + rKw * tTS / 3600.0;
Today.InM3 := Today.InM3 + tInflow * tTS / 1000.0;
Today.Starts := P[1].StartsDay + P[2].StartsDay + P[3].StartsDay;
KwhM3 := LREAL_TO_REAL(SEL(Today.M3 > 1.0, 0.0, Today.Kwh / MAX(Today.M3, 1.0)));

// ---- overflow: from the first water at the sensor; the record is kept over a restart
fbOvfOn(X := tIo.Ovf, DLY := C.ovf_on_delay, TS := tTS);
fbOvfOff(X := NOT tIo.Ovf AND xOvfRun, DLY := C.ovf_off_delay, TS := tTS);
IF tIo.Ovf THEN
    IF fbOvfOn.ET = 0.0 AND NOT xOvfRun THEN
        t0Ovf := tT;
        rVol := 0.0;
    END_IF
    rVol := rWeir * tTS;
    IF NOT xOvfRun AND fbOvfOn.Q THEN
        xOvfRun := TRUE;
        tOvfCount := tOvfCount + 1;
        FOR i := 10 TO 2 BY -1 DO
            aOvf[i] := aOvf[i - 1];
        END_FOR
        aOvf[1].T0 := t0Ovf;
        aOvf[1].M3 := rOvfPre;
        aOvf[1].NoVol := FALSE;
        Today.OvfM3 := Today.OvfM3 + rOvfPre;
    END_IF
    IF xOvfRun THEN
        aOvf[1].M3 := aOvf[1].M3 + rVol;
        aOvf[1].Dur := tT - aOvf[1].T0;
        aOvf[1].NoVol := aOvf[1].NoVol OR NOT tLtOk OR tL < C.weir_crest - 0.05;
        Today.OvfM3 := Today.OvfM3 + rVol;
        Today.OvfMin := Today.OvfMin + tTS / 60.0;
    ELSE
        rOvfPre := SEL(fbOvfOn.ET = 0.0, rOvfPre, 0.0) + rVol;
    END_IF
END_IF
IF fbOvfOff.Q THEN
    xOvfRun := FALSE;
END_IF
OvfAct := xOvfRun;

// ---- alarms
aX[1] := xOvfRun;
aX[2] := tHighLevel;
aX[3] := tIo.HighFloat AND NOT tHfBad;
aX[4] := nCap = 0 AND tnRun = 0;
fbLowLong(X := NOT tIo.LowOk AND NOT tLtOk, DLY := 600.0, TS := tTS); // no level to compare with: longer than a normal refill
aX[5] := NOT tIo.LowOk AND (tLfBad OR tLtOk AND tL > tSet.Stop OR fbLowLong.Q OR aAlm[5] OR tIo.HighFloat AND NOT tHfBad); // once there it stays while the float is down, also over a restart
aX[6] := NOT tLtOk;
aX[7] := NOT tIo.Mains;
aX[8] := NOT tIo.Volt OR NOT tIo.Mains AND NOT tIo.Gen;
aX[9] := NOT tIo.Volt AND (tIo.Mains OR tIo.Gen);
aX[10] := tDsAge >= C.tlm_stale AND Cfg.HasDown;
aX[11] := cStorm;
aX[12] := tHfBad;
aX[13] := NOT tIo.FlowOk OR tMeterBad;
aX[14] := tSigBad OR P[1].SigBad OR P[2].SigBad OR P[3].SigBad;
aX[15] := tHold;
aX[16] := tnWant > tnRun AND tSupplyOk AND tnRun < nAllow AND (P[1].StartInh OR P[2].StartInh OR P[3].StartInh);
aX[17] := fbGuard.Refused OR (aX[17] OR aAlm[17]) AND NOT xRst; // stays until the operator resets
FOR i := 1 TO 3 DO
    j := 17 + (i - 1) * 8;
    aX[j + 1] := P[i].Fault AND P[i].FaultCode <> 4;
    aX[j + 2] := P[i].Blocked;
    aX[j + 3] := P[i].ThermLock;
    aX[j + 4] := P[i].Fault AND P[i].FaultCode = 4 AND NOT P[i].ThermLock;
    aX[j + 5] := P[i].DryWait > 0.0 AND NOT P[i].ShutStop OR P[i].DryLock;
    aX[j + 6] := P[i].CapAlm;
    aX[j + 7] := P[i].CapWarn AND NOT P[i].CapAlm;
    aX[j + 8] := tIo.P[i].Seal;
END_FOR
aX[42] := tDip < 3600.0;
FOR i := 1 TO 3 DO
    aX[42 + i] := tnOut = i;
END_FOR
aX[46] := P[1].ShutStop AND P[1].DryWait > 0.0 OR P[2].ShutStop AND P[2].DryWait > 0.0 OR P[3].ShutStop AND P[3].DryWait > 0.0;
tUp := MIN(tUp + tTS, 1.0E6);
xAck := OpAck; // once for the whole list
IF xAck THEN
    OpAck := FALSE;
END_IF
txUnack := FALSE;
tnPrio := 0;
tnAlm := 0;
FOR i := 1 TO 46 DO
    tEt := F_Fix(aEt[i], 0.0, Data.AlmDly[i] + 1.0, 0.0); // spoiled from outside: the delay starts again
    IF NOT aX[i] THEN
        tEt := 0.0;
        IF tUp > SEL(i = 11 OR i = 16, LREAL#60.0, LREAL#400.0) OR xRst THEN // after a restart a condition needs its time: storm and start limit the longest
            aAlm[i] := FALSE;
        END_IF
    ELSIF tEt >= Data.AlmDly[i] THEN
        IF NOT aAlm[i] THEN
            aAlm[i] := TRUE;
            aUn[i] := TRUE;
            aT0[i] := tT;
        END_IF
    ELSE
        tEt := tEt + tTS;
    END_IF
    aEt[i] := tEt;
    IF xAck THEN
        aUn[i] := FALSE;
    END_IF
    IF aAlm[i] THEN
        tnAlm := tnAlm + 1;
        tnPrio := SEL(tnPrio = 0, MIN(tnPrio, Data.AlmPrio[i]), Data.AlmPrio[i]);
    END_IF
    txUnack := txUnack OR aUn[i];
END_FOR
L := tL;
LtOk := tLtOk;
Flow := tFlow;
FlowGood := tFlowGood;
QPress := tQPress;
Press := tPress;
SigBad := tSigBad;
nWant := tnWant;
nRun := tnRun;
Speed := tSpeed;
NMin := tNMin;
Full := cFull;
Backup := tBackup;
Storm := cStorm;
Hold := tHold;
PumpDown := tPumpDown;
SupplyOk := tSupplyOk;
OnGen := tOnGen;
Inflow := tInflow;
HighLevel := tHighLevel;
ParRefused := tParRefused;
nAlm := tnAlm;
nPrio := tnPrio;
xUnack := txUnack;
LtCode := tLtCode;
MeterBad := tMeterBad;
HfBad := tHfBad;
LfBad := tLfBad;
nOut := tnOut;
DipCount := tDipCount;
OvfCount := tOvfCount;
nLast := tnLast;
FlushCount := tFlushCount;
END_FUNCTION_BLOCK
