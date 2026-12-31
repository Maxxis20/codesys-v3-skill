// The tuner for one LibPid of the device library, the only contact with the controller. Call it in every cycle, after Pid.Pv and Pid.PvBad are written and
// before the controller itself:
//     Pid.Pv := ...;  Pid.PvBad := ...;
//     Tune(Held := Interlock, HeldVal := 0.0, TS := ..., Par := ..., Pid := Pid, H := ..., Keep := ..., Grp := ..., Evt := ...);
//     Pid(TS := ...);
// The tracking pins of the controller belong to the tuner: an interlock goes in here as Held and HeldVal, and is stronger than a test.
// No conversion: Kp of LibPid is % output per % of span already.
// A client may write Kp, Ti and Td of the controller itself: the tuner writes only what the operator changes, by typing, Apply or Undo. These are written whatever stands
// in the pin by then: a client's write to the same pin in the middle of this call loses, one that comes after it stays. A new Kp, whoever
// wrote it, does not step the output: the controller holds it for one call. Not more than five in a row: a program that changes Kp in every call does not stop its controller.
FUNCTION_BLOCK LibTune
VAR_INPUT
    Held : BOOL;
    HeldVal : REAL;
    TS : REAL := 0.1; // s since the last call, 0 to 1
END_VAR
VAR_IN_OUT
    Par : ST_TunePar;
    Pid : DevLib.LibPid;
    H : ST_TuneHmi;
    Keep : ST_TuneKeep;
    Grp : INT;
    Evt : ST_TuneEvt;
END_VAR
VAR_OUTPUT
    Core : FB_Tune;
END_VAR
VAR
    fbKp : FB_Typed;
    fbTi : FB_Typed;
    fbTd : FB_Typed;
    fbOut : FB_Typed;
    // the last good numbers of what is read here: LibPid puts its own pins right, but only in its call below
    gHeld : REAL;
    gTS : REAL := 0.1;
    gPv : REAL;
    gPvLo : REAL;
    gPvHi : REAL := 100.0;
    gOutLo : REAL;
    gOutHi : REAL := 100.0;
    gKp : REAL;
    gTi : REAL;
    gTd : REAL;
    gOpOut : REAL;
    gSp : REAL;
    gOut : REAL;
    xSeen : BOOL;
    rKpPid : REAL; // the Kp that the controller got in the last call
    nHeld : INT; // calls in a row with another Kp than in the call before
END_VAR
VAR_TEMP
    P : ST_TunePar;
    X : ST_TuneIn;
    tKp : REAL;
    xNew : BOOL; // the controller gets another Kp than in the last call
    xEdit : BOOL;
    xBad : BOOL;
    xDrv : BOOL;
    tMode : INT;
    tVal : REAL;
    tHeld : REAL;
    tSp : REAL;
    tOut : REAL;
    tOpOut : REAL;
    tTs : REAL;
    rPv : REAL;
    rLo : REAL;
    rHi : REAL;
    rOutLo : REAL;
    rOutHi : REAL;
END_VAR
tTs := LIMIT(0.0, F_Read(ADR(TS), ADR(gTS)), 1.0);
tHeld := LIMIT(0.0, F_Read(ADR(HeldVal), ADR(gHeld)), 100.0);
tSp := F_Read(ADR(Pid.Sp), ADR(gSp));
tOut := LIMIT(0.0, F_Read(ADR(Pid.Out), ADR(gOut)), 100.0);
P := F_SanePar(Par := Par, Good := Keep.Good);
X.Kp := F_Read(ADR(Pid.Kp), ADR(gKp)); // each pin once
X.Ti := F_Read(ADR(Pid.Ti), ADR(gTi));
X.Td := F_Read(ADR(Pid.Td), ADR(gTd));

// ---- typed values, each one alone, none while a test runs; the mode at any time
xEdit := FALSE;
fbKp(Field := H.Kp, Have := X.Kp, Lo := P.KpMin, Hi := P.KpMax, Allow := NOT Core.Live);
fbTi(Field := H.Ti, Have := X.Ti, Lo := P.TiMin, Hi := P.TiMax, Allow := NOT Core.Live);
fbTd(Field := H.Td, Have := X.Td, Lo := 0.0, Hi := P.TiMax, Allow := NOT Core.Live);
IF fbKp.Got OR fbTi.Got OR fbTd.Got THEN
    IF fbKp.Got THEN
        X.Kp := LIMIT(P.KpMin, F_Read(ADR(fbKp.V), ADR(X.Kp)), P.KpMax);
        Pid.Kp := X.Kp;
    END_IF
    IF fbTi.Got THEN
        X.Ti := LIMIT(P.TiMin, F_Read(ADR(fbTi.V), ADR(X.Ti)), P.TiMax);
        Pid.Ti := X.Ti;
    END_IF
    IF fbTd.Got THEN
        X.Td := LIMIT(0.0, F_Read(ADR(fbTd.V), ADR(X.Td)), P.TiMax);
        Pid.Td := X.Td;
    END_IF
    xEdit := TRUE;
END_IF
tMode := H.OpMode; // cleared only when it was seen
IF tMode <> 0 THEN
    H.OpMode := 0;
    IF tMode >= 1 AND tMode <= 3 THEN
        Pid.OpMode := tMode;
    END_IF
END_IF
tOpOut := F_Read(ADR(Pid.OpOut), ADR(gOpOut));
fbOut(Field := H.OpOut, Have := tOpOut, Lo := 0.0, Hi := 100.0, Allow := Pid.OpMode = 1);
IF fbOut.Got THEN
    tOpOut := LIMIT(0.0, F_Read(ADR(fbOut.V), ADR(gOpOut)), 100.0);
    Pid.OpOut := tOpOut;
    gOpOut := tOpOut;
END_IF
H.Refused := fbKp.Bad OR fbTi.Bad OR fbTd.Bad OR fbOut.Bad;

// ---- the loop in normalised units, from the inputs that the controller will use in this cycle
rLo := F_Read(ADR(Pid.PvLo), ADR(gPvLo));
rHi := F_Read(ADR(Pid.PvHi), ADR(gPvHi));
rOutLo := F_Read(ADR(Pid.OutLo), ADR(gOutLo));
rOutHi := F_Read(ADR(Pid.OutHi), ADR(gOutHi));
X.Span := SEL(rHi - rLo < 0.001, rHi - rLo, 100.0); // as LibPid does it
xBad := (Pid.PvBad OR NOT F_IsNum(ADR(Pid.Pv))) AND NOT Pid.Sim;
rPv := SEL(Pid.Sim, F_Read(ADR(Pid.Pv), ADR(gPv)), F_Read(ADR(Pid.PvUsed), ADR(gPv)));
X.PvSp := LIMIT(-1000.0, (rPv - tSp) / X.Span * 100.0, 1000.0);
X.E := SEL(Pid.Dir, -X.PvSp, X.PvSp);
X.Sp := (tSp - rLo) / X.Span * 100.0;
X.U := tOut;
X.OutLo := SEL(rOutLo > rOutHi, LIMIT(0.0, rOutLo, 100.0), 0.0);
X.OutHi := SEL(rOutLo > rOutHi, LIMIT(0.0, rOutHi, 100.0), 100.0);
X.Dir := Pid.Dir;
X.Auto := Pid.OpMode = 2;
X.PvBad := xBad;
X.Held := Held;
X.Upset := FALSE; // no such trip here: every interlock of these loops goes in as Held
X.ManSet := fbOut.Got OR F_IsNum(ADR(Pid.OpOut)) AND ABS(tOpOut - tOut) > 0.001; // a manual output equal to the relay's present level cannot be told from it
X.KeepOut := Pid.BadAct <> 1;
X.HasTd := TRUE;
X.Resume := TRUE;

Core(X := X, TS := tTs, P := P, H := H, Keep := Keep, Grp := Grp, Evt := Evt);

X.Kp := Core.WKp;
X.Ti := Core.WTi;
X.Td := Core.WTd;
IF Core.Wr AND_THEN F_IsTune(X.Kp, X.Ti, X.Td) THEN
    Pid.Kp := X.Kp; // all three: a tuning belongs together
    Pid.Ti := X.Ti;
    Pid.Td := X.Td;
    xEdit := TRUE;
END_IF
xDrv := Core.Drv;
tVal := Core.Val;
IF NOT F_In(tVal, 0.0, 100.0) THEN
    tVal := tOut;
END_IF
IF X.Held THEN
    tVal := tHeld;
ELSIF NOT xDrv THEN
    tVal := tOut;
END_IF

H.HasMan := TRUE;
H.PBand := 0.0;
H.PPBand := 0.0;
H.Mode := Pid.OpMode;
H.Pv := rPv;
H.Sp := tSp;
H.Out := tVal;

// new values in a loop that controls: one cycle of tracking its own output, so the controller sets its I part anew and does not jump.
// The last look at Kp stands here, just before the controller: a client may have written it since the look at the top
Pid.TrkVal := tVal;
tKp := Pid.Kp;
xNew := F_IsNum(ADR(tKp)) AND_THEN (xSeen AND tKp <> rKpPid); // no number: the controller goes on with its last good one
IF F_IsNum(ADR(tKp)) THEN
    rKpPid := tKp;
    xSeen := TRUE;
END_IF
xEdit := (xEdit OR (xNew AND nHeld < 5)) AND Pid.OpMode >= 2 AND NOT xBad;
nHeld := SEL(xNew, 0, LIMIT(0, nHeld, 5) + 1);
Pid.TrkOn := X.Held OR xDrv OR xEdit;
END_FUNCTION_BLOCK

// The tuner for a PI controller with a proportional band and without a tracking input: FB_PI of the example dh-ex2. The tuner sits as a selector
// between controller and valve. While it drives, the controller gets its own set value as PV: no error, so its I part stands.
//     Tune(Pv := TE1, Bad := ..., Sp := SP1, En := ..., U := TV1, ..., PBand := P1, Ti := I1, ...);
//     IF Tune.Pre THEN PI.Preset(I := Tune.PreI); END_IF
//     PI(PV := Tune.PvPi, SP := Tune.SpPi, EN_CTRL := ... AND Tune.Ok, PBAND := P1, TI := I1, ..., Y => TV1);
//     IF Tune.Drv THEN TV1 := Tune.Val; END_IF
// A new band or Ti does not move the valve: in that cycle the controller gets the I part that keeps its output where it is (its method Preset).
// Up to five changes in a row do so: two values written one after the other do not jump, and a band that changes all the time does not hold the valve for good.
// Conversion: proportional band = span / Kp. Example: Kp 2.19 % per % and a span of 100 K give 45.7 K. Ti is in seconds on both sides.
FUNCTION_BLOCK FB_TuneBand
VAR_INPUT
    Pv : REAL;
    Bad : BOOL;
    Sp : REAL;
    En : BOOL; // the controller is on
    U : REAL; // output of the last cycle, %
    Held : BOOL; // an interlock closes the valve
    Upset : BOOL; // in this call something disturbs the plant that U does not show: a short trip of the pump
    Span : REAL := 100.0; // of the PV, in its unit
    Dz : REAL; // dead band of the controller, in the unit of the PV
    TS : REAL := 0.1; // s since the last call, 0 to 1
END_VAR
VAR_IN_OUT
    Par : ST_TunePar;
    PBand : REAL;
    Ti : REAL;
    H : ST_TuneHmi;
    Keep : ST_TuneKeep;
    Grp : INT;
    Evt : ST_TuneEvt;
END_VAR
VAR_OUTPUT
    PvPi : REAL; // what the controller gets: always numbers
    SpPi : REAL;
    Ok : BOOL; // PV and set value are numbers
    Drv : BOOL; // the valve gets Val, not the output of the controller
    Val : REAL;
    Pre : BOOL; // the controller gets PreI as its I part before it is called
    PreI : LREAL;
    Core : FB_Tune;
END_VAR
VAR
    fbKp : FB_Typed;
    fbTi : FB_Typed;
    rTdNone : REAL;
    fbTd : FB_Typed;
    xInit : BOOL;
    gTS : REAL := 0.1;
    gSpan : REAL := 100.0;
    gPv : REAL;
    gSp : REAL;
    gU : REAL;
    gDz : REAL;
    rBandNow : REAL; // of the last call
    rTiNow : REAL;
    nHeld : INT; // calls in a row that held the valve
    rPv1 : REAL; // the PV of the two calls before
    rPv2 : REAL;
    gPv1 : REAL;
    gPv2 : REAL;
END_VAR
VAR_TEMP
    P : ST_TunePar;
    X : ST_TuneIn;
    tTs : REAL;
    tU : REAL;
    tDz : REAL;
    tSp : REAL;
    sBand : REAL; // the two pins as they were read
    sTi : REAL;
    tPin : REAL;
    tBand : REAL; // band and Ti of this call. What the operator typed, applied or undid is written in any case, all else only while the pin holds what was read
    tTi : REAL;
    xBandNew : BOOL; // the operator changes it in this call
    xTiNew : BOOL;
    tVal : REAL;
    tPvPi : REAL;
    xOk : BOOL;
    xDrv : BOOL;
    rPv : REAL;
    rBandOld : REAL; // of the last call
    rTiOld : REAL;
    xHeld : BOOL; // this call holds the valve
    rErr : REAL;
    tPv1 : REAL;
    tPv2 : REAL;
END_VAR
tTs := LIMIT(0.0, F_Read(ADR(TS), ADR(gTS)), 1.0);
tU := LIMIT(0.0, F_Read(ADR(U), ADR(gU)), 100.0);
tDz := F_Read(ADR(Dz), ADR(gDz));
P := F_SanePar(Par := Par, Good := Keep.Good);
X.Span := MAX(F_Read(ADR(Span), ADR(gSpan)), 0.001);
sBand := PBand;
sTi := Ti;
tBand := sBand;
tTi := sTi;
IF NOT Keep.xBand THEN // the first call after a full download: the controller's own values
    Keep.xBand := TRUE;
    Keep.rPBand := X.Span / P.KpMin;
    Keep.rTi := P.TiMax;
ELSIF NOT xInit AND_THEN (F_In(Keep.rPBand, 0.001, 1.0E9) AND_THEN F_In(Keep.rTi, 0.001, 1.0E9)) THEN // after a restart: its variables have their start values again, the last tuning is in Keep
    tBand := Keep.rPBand;
    tTi := Keep.rTi;
END_IF
// in every call: a value written past the pop-up comes back after a restart too; no number, 0 or less: the last good one
rBandOld := rBandNow;
rTiOld := rTiNow;
IF NOT F_In(rBandOld, 0.001, 1.0E9) THEN // the first call, or spoiled: what was kept
    rBandOld := Keep.rPBand;
    IF NOT F_In(rBandOld, 0.001, 1.0E9) THEN
        rBandOld := X.Span / P.KpMin;
    END_IF
END_IF
IF NOT F_In(rTiOld, 0.001, 1.0E9) THEN
    rTiOld := Keep.rTi;
    IF NOT F_In(rTiOld, 0.001, 1.0E9) THEN
        rTiOld := P.TiMax;
    END_IF
END_IF
IF NOT F_In(tBand, 0.001, 1.0E9) THEN
    tBand := rBandOld;
END_IF
IF NOT F_In(tTi, 0.001, 1.0E9) THEN
    tTi := rTiOld;
END_IF
IF NOT xInit THEN
    rBandOld := tBand;
    rTiOld := tTi;
    rPv1 := Pv;
    rPv2 := rPv1;
END_IF
xInit := TRUE;

fbKp(Field := H.Kp, Have := X.Span / tBand, Lo := P.KpMin, Hi := P.KpMax, Allow := NOT Core.Live);
fbTi(Field := H.Ti, Have := tTi, Lo := P.TiMin, Hi := P.TiMax, Allow := NOT Core.Live);
fbTd(Field := H.Td, Have := 0.0, Lo := 0.0, Hi := 0.0, Allow := FALSE);
xBandNew := FALSE;
xTiNew := FALSE;
X.Kp := X.Span / tBand;
X.Ti := tTi;
IF fbKp.Got THEN
    X.Kp := LIMIT(P.KpMin, F_Read(ADR(fbKp.V), ADR(X.Kp)), P.KpMax);
    tBand := MAX(X.Span / X.Kp, 0.001);
    xBandNew := TRUE;
END_IF
IF fbTi.Got THEN
    X.Ti := LIMIT(P.TiMin, F_Read(ADR(fbTi.V), ADR(X.Ti)), P.TiMax);
    tTi := X.Ti;
    xTiNew := TRUE;
END_IF
H.OpMode := 0;
H.Refused := fbKp.Bad OR fbTi.Bad OR fbTd.Bad;

rPv := Pv;
tSp := Sp;
xOk := F_IsNum(ADR(rPv)) AND F_IsNum(ADR(tSp));
rPv := F_Read(ADR(rPv), ADR(gPv));
tSp := F_Read(ADR(tSp), ADR(gSp));
X.PvSp := LIMIT(-1000.0, (rPv - tSp) / X.Span * 100.0, 1000.0);
X.E := -X.PvSp; // heating
X.Sp := tSp / X.Span * 100.0;
X.U := tU;
X.Dir := FALSE;
X.Auto := En;
X.PvBad := Bad OR NOT xOk;
X.Held := Held;
X.Upset := Upset;
X.ManSet := TRUE; // off means closed here
X.KeepOut := FALSE;
X.HasTd := FALSE;
X.Resume := FALSE; // FB_PI does not keep its I part over a restart: it starts from its P part, with a test or without
X.NeedTi := TRUE;

Core(X := X, TS := tTs, P := P, H := H, Keep := Keep, Grp := Grp, Evt := Evt);

X.Kp := Core.WKp;
X.Ti := Core.WTi;
IF Core.Wr AND_THEN (F_IsTune(X.Kp, X.Ti, 0.0) AND_THEN X.Ti >= 0.001) THEN
    tBand := MAX(X.Span / MAX(X.Kp, 0.001), 0.001);
    tTi := X.Ti;
    xBandNew := TRUE; // both: a tuning belongs together
    xTiNew := TRUE;
END_IF
IF xBandNew THEN
    PBand := tBand;
ELSE
    F_Put(ADR(PBand), sBand, tBand);
END_IF
IF xTiNew THEN
    Ti := tTi;
ELSE
    F_Put(ADR(Ti), sTi, tTi);
END_IF
xDrv := Core.Drv;
tVal := Core.Val;
IF NOT F_In(tVal, 0.0, 100.0) THEN
    tVal := tU;
END_IF
tPvPi := SEL(xDrv, rPv, tSp);
tPv1 := F_Read(ADR(rPv1), ADR(gPv1));
tPv2 := F_Read(ADR(rPv2), ADR(gPv2));
rPv2 := tPv1;
rPv1 := rPv;
rErr := tSp - MAX(MIN(rPv, tPv1), MIN(MAX(rPv, tPv1), tPv2)); // the middle one of three: a single wrong value would stay in the I part for the time of Ti
IF ABS(rErr) < tDz THEN
    rErr := 0.0;
END_IF
Ok := xOk;
SpPi := tSp;
PvPi := tPvPi;
Val := tVal;
Drv := xDrv;

H.HasMan := FALSE;
H.Mode := SEL(X.Auto, 0, 2);
H.OpOut := tU;
H.PPBand := X.Span / MAX(H.PKp, 0.001);
H.Pv := rPv;
H.Sp := tSp;

// The last look, just before the controller: it works with what stands in the pins now. A client may have written them since the look at the top; one that cannot be goes back
tPin := PBand;
IF F_In(tPin, 0.001, 1.0E9) THEN
    tBand := tPin;
ELSE
    F_Put(ADR(PBand), tPin, tBand);
END_IF
tPin := Ti;
IF F_In(tPin, 0.001, 1.0E9) THEN
    tTi := tPin;
ELSE
    F_Put(ADR(Ti), tPin, tTi);
END_IF
xHeld := (tBand <> rBandOld OR tTi <> rTiOld) AND nHeld < 5 AND NOT xDrv AND X.Auto AND NOT X.Held AND xOk; // also with the alarm of the sensor: the controller may go on then
nHeld := SEL(xHeld, 0, LIMIT(0, nHeld, 5) + 1);
IF xHeld THEN
    PreI := tU - REAL_TO_LREAL(100.0 / tBand * rErr);
END_IF
Pre := xHeld;
Keep.rPBand := tBand;
Keep.rTi := tTi;
rBandNow := tBand;
rTiNow := tTi;
H.PBand := tBand;
END_FUNCTION_BLOCK
