// What a call of a library block does not use is set here before every call. OPC UA serves every input: a client that writes LocRem or Sim once would else
// have a motor that ignores its interlocks, or a transmitter that shows a number of its own, for good. Left alone are only the operator's inputs (Op...)
// and the limits of the service counters.
FUNCTION F_MotPins : BOOL
VAR_IN_OUT
    M : LibMotor;
END_VAR
M.LocRem := TRUE;
M.LocStart := FALSE;
M.LocStop := TRUE;
M.ResetIn := FALSE;
M.SafIlk1 := TRUE;
M.SafIlk2 := TRUE;
M.SafIlk3 := TRUE;
M.SafIlk4 := TRUE;
M.PrcIlk1 := TRUE; // the interlocks and permissives in use come with the call
M.PrcIlk2 := TRUE;
M.PrcIlk3 := TRUE;
M.PrcIlk4 := TRUE;
M.Perm1 := TRUE;
M.Perm2 := TRUE;
M.Perm3 := TRUE;
M.Perm4 := TRUE;
M.Sim := FALSE;
M.FbTime := 3.0;
M.FbLoss := 1.0;
M.MaxStarts := 0;
M.StartWin := 3600.0;
F_MotPins := TRUE;
END_FUNCTION

FUNCTION F_VlvPins : BOOL
VAR_IN_OUT
    V : LibValve;
END_VAR
VAR_INPUT
    Trav : REAL; // s
END_VAR
V.Ilk1 := TRUE;
V.Ilk2 := TRUE;
V.Ilk3 := TRUE;
V.Ilk4 := TRUE;
V.ResetIn := FALSE;
V.Sim := FALSE;
V.FailPos := FALSE;
V.TravTime := Trav;
F_VlvPins := TRUE;
END_FUNCTION

FUNCTION F_AnaPins : BOOL
VAR_IN_OUT
    A : LibAnalog;
END_VAR
VAR_INPUT
    Hi_ : REAL; // value at 20 mA; at 4 mA it is 0
    Filt : REAL; // s
    HH : REAL;
    H : REAL;
    L : REAL;
    LL : REAL;
    Hy : REAL;
END_VAR
A.Sim := FALSE;
A.SimVal := 0.0;
A.Supp := FALSE;
A.RawLo := 4.0;
A.RawHi := 20.0;
A.EuLo := 0.0;
A.EuHi := Hi_;
A.BadLo := 3.6;
A.BadHi := 21.0;
A.BadDly := 0.5;
A.FiltT := Filt;
A.StartT := 0.0;
A.LimHH := HH;
A.LimH := H;
A.LimL := L;
A.LimLL := LL;
A.Hyst := Hy;
A.DlyHL := 5.0;
A.DlyHHLL := 2.0;
A.SubstMode := 0;
A.SubstVal := 0.0;
F_AnaPins := TRUE;
END_FUNCTION

// Motor with a frequency converter: LibMotor of the device library for modes, start, supervision, counters; this block adds the speed.
// NOT a safety function. RETAIN: the speed for operation by hand.
FUNCTION_BLOCK FB_VSD
VAR_INPUT
    AutoCmd : BOOL;
    AutoSpd : REAL; // %
    RunFb : BOOL;
    OvlOk : BOOL;
    SpdFb : REAL; // %
    Ilk1 : BOOL := TRUE; // process interlocks, TRUE = healthy
    Ilk2 : BOOL := TRUE;
    Ilk3 : BOOL := TRUE;
    Perm1 : BOOL := TRUE;
    SpdMin : REAL := 10.0; // fixed at the instance
    SetMode : INT; // the rule for owned devices writes the mode here; 0 = leave it
    Ramp : REAL := 20.0; // % per second; 0 = none
    TS : REAL;
END_VAR
VAR_INPUT RETAIN
    OpSpd : REAL := 50.0; // speed in Man
END_VAR
VAR_OUTPUT
    Out : BOOL;
    Spd : REAL; // speed set value to the converter, %
END_VAR
VAR_INPUT // blocks with operator pins: as inputs the pages can write them
    M : LibMotor := (MaxStarts := 0, FbTime := 3.0); // fixed: a start value in the declaration comes back at every restart
END_VAR
VAR
    rOk : REAL := 50.0;
    rTgt : REAL;
END_VAR
VAR_TEMP
    tSeen : REAL;
END_VAR
VAR RETAIN
    xSet : BOOL; // the first values of retained pins are set
END_VAR
IF NOT xSet THEN
    xSet := TRUE;
    M.OpMode := 2;
END_IF
F_Fix(ADR(Spd), 0.0, 100.0, 0.0);
F_Fix(ADR(SpdMin), 0.0, 100.0, 10.0);
F_Fix(ADR(Ramp), 0.0, 1000.0, 0.0);
IF SetMode > 0 THEN
    M.OpMode := SetMode;
END_IF
F_MotPins(M := M);
M(AutoCmd := AutoCmd, RunFb := RunFb, OvlOk := OvlOk, PrcIlk1 := Ilk1, PrcIlk2 := Ilk2, PrcIlk3 := Ilk3, Perm1 := Perm1, TS := TS);
F_Fix(ADR(rOk), 0.0, 100.0, 50.0);
tSeen := OpSpd;
rOk := LIMIT(SpdMin, F_Num(tSeen, rOk), 100.0);
F_Back(ADR(OpSpd), tSeen, rOk);
rTgt := LIMIT(SpdMin, SEL(M.Mode = 1, F_Num(AutoSpd, SpdMin), rOk), 100.0);
IF NOT M.RunCmd THEN
    Spd := 0.0;
ELSIF Ramp > 0.0 THEN
    Spd := LIMIT(Spd - Ramp * TS, rTgt, Spd + Ramp * TS);
ELSE
    Spd := rTgt;
END_IF
Out := M.Out;
END_FUNCTION_BLOCK

// Control valve: position in Man and Auto, interlocks to the closed position, fault when the feedback stays away from the set position.
// NOT a safety function. RETAIN: mode, position by hand, fault, parameters.
FUNCTION_BLOCK FB_CTLVALVE
VAR_INPUT
    AutoPos : REAL; // %
    PosFb : REAL; // %
    Ilk1 : BOOL := TRUE; // TRUE = healthy
    Ilk2 : BOOL := TRUE;
    Ilk3 : BOOL := TRUE;
    OpReset : BOOL; // operator pulses, cleared by the block
    OpAck : BOOL;
    TS : REAL;
END_VAR
VAR_INPUT RETAIN
    OpMode : INT := 2; // 1 Man, 2 Auto
    OpPos : REAL; // position in Man, %
    DevLim : REAL := 10.0; // %
    DevTime : REAL := 15.0; // s
END_VAR
VAR_OUTPUT
    Pos : REAL; // set position, %
    PosAct : REAL; // feedback, always a number
    ManOpen : BOOL; // by hand it is told to open; for FB_OWN, which must not compare the unguarded OpPos itself
    IlkAct : BOOL;
    Unack : BOOL;
    Status : WORD; // 0 open, 1 fault, 2 interlocked, 3 Man, 6 unacknowledged
END_VAR
VAR_OUTPUT RETAIN
    Fault : BOOL; // latched; the valve goes closed
    FirstOut : INT;
END_VAR
VAR
    aOk : ARRAY[1..3] OF REAL := [0.0, 10.0, 15.0];
    fbDev : FB_DLY;
    xRst : BOOL;
    xAck : BOOL;
END_VAR
VAR_TEMP
    tPos : REAL; // the three pins and the mode as they were read, once in a call
    tLim : REAL;
    tTime : REAL;
    tMode : INT;
END_VAR
F_Fix(ADR(aOk[1]), 0.0, 100.0, 0.0);
F_Fix(ADR(aOk[2]), 1.0, 1.0E9, 10.0);
F_Fix(ADR(aOk[3]), 1.0, 1.0E9, 15.0);
tPos := OpPos;
tLim := DevLim;
tTime := DevTime;
aOk[1] := LIMIT(0.0, F_Num(tPos, aOk[1]), 100.0);
aOk[2] := MAX(F_Num(tLim, aOk[2]), 1.0);
aOk[3] := MAX(F_Num(tTime, aOk[3]), 1.0);
F_Back(ADR(DevLim), tLim, aOk[2]);
F_Back(ADR(DevTime), tTime, aOk[3]);
F_Fix(ADR(Pos), 0.0, 100.0, 0.0);
F_Fix(ADR(PosAct), -1000.0, 1000.0, 0.0);
PosAct := F_Num(PosFb, PosAct);
tMode := OpMode;
IF tMode < 1 OR tMode > 2 THEN
    IF OpMode = tMode THEN
        OpMode := 2;
    END_IF
    tMode := 2;
END_IF
xRst := OpReset; // taken once: a press that comes later in this pass counts in the next one
IF xRst THEN
    OpReset := FALSE;
END_IF
xAck := OpAck;
IF xAck THEN
    OpAck := FALSE;
END_IF
IF xRst OR xAck THEN
    Unack := FALSE;
END_IF
IF xRst THEN
    Fault := FALSE;
    FirstOut := 0;
    fbDev(X := FALSE, DLY := aOk[3], TS := TS);
END_IF
fbDev(X := ABS(Pos - PosAct) > aOk[2], DLY := aOk[3], TS := TS);
IF fbDev.Q AND NOT Fault THEN
    Fault := TRUE;
    Unack := TRUE;
END_IF
IlkAct := NOT (Ilk1 AND Ilk2 AND Ilk3);
ManOpen := tMode = 1 AND aOk[1] > 0.0;
IF IlkAct AND FirstOut = 0 AND Pos > 0.0 THEN
    FirstOut := SEL(Ilk1, 1, SEL(Ilk2, 2, 3));
END_IF
IF IlkAct OR Fault THEN
    Pos := 0.0;
    aOk[1] := 0.0; // by hand it waits for the operator
ELSIF tMode = 1 THEN
    Pos := aOk[1];
ELSE
    Pos := LIMIT(0.0, F_Num(AutoPos, 0.0), 100.0);
    aOk[1] := Pos; // to Man without a jump
    IF Pos > 0.0 THEN
        FirstOut := 0;
    END_IF
END_IF
F_Back(ADR(OpPos), tPos, aOk[1]);
Status := 0;
Status.0 := PosAct > 1.0;
Status.1 := Fault;
Status.2 := IlkAct;
Status.3 := tMode = 1;
Status.6 := Unack;
END_FUNCTION_BLOCK

// The rule for a device of a phase: it stays in Auto while its phase is active; by hand only in HELD, and that is logged. Without an
// active phase the operator is free. Logs a command that meets an interlock too. Called before the device; Q goes into its OpMode when Lock is TRUE. Without Lock Q is what the pin holds: nothing is
// written then, so that a mode pressed just now is not lost.
FUNCTION_BLOCK FB_OWN
VAR_INPUT
    Active : BOOL; // an owner is not IDLE
    Held : BOOL; // and it is HELD
    Mode : INT; // OpMode of the device
    Want : BOOL; // a command to open or start, by hand or by program
    Healthy : BOOL := TRUE; // its interlocks
    Dev : INT; // number of the device
    MT : LREAL;
END_VAR
VAR_IN_OUT
    Evt : FB_EVTS;
END_VAR
VAR_OUTPUT
    Q : INT;
    Lock : BOOL; // the phase has the device: Auto, whatever is pressed
    Acts : INT; // operations by hand in HELD since the phase started
END_VAR
VAR
    xManOld : BOOL;
    xMetOld : BOOL;
END_VAR
Q := Mode;
Lock := Active AND NOT Held;
IF NOT Active THEN
    Acts := 0;
ELSIF Mode <> 2 THEN
    IF NOT Held THEN
        Q := 2;
        Evt.Put(MT, 100 + Dev, 6, 0.0);
    ELSIF NOT xManOld THEN
        Acts := Acts + 1;
        Evt.Put(MT, 100 + Dev, 5, 0.0);
    END_IF
END_IF
xManOld := Q <> 2;
IF Want AND NOT Healthy AND NOT xMetOld THEN
    Evt.Put(MT, 100 + Dev, 7, 0.0);
END_IF
xMetOld := Want AND NOT Healthy;
END_FUNCTION_BLOCK

// The vessel's weight: LibAnalog plus what dosing needs: mean and spread over the last seconds, weight some seconds ago, a step that no flow explains.
FUNCTION_BLOCK FB_SCALE
VAR_INPUT
    Raw : REAL; // mA of the load cells
    TS : REAL;
END_VAR
VAR_OUTPUT
    Kg : REAL; // filtered, 1 s
    Jump : BOOL; // more than 10 kg within 0.5 s, by more than one reading: no flow of this plant can do that
    tGood : REAL; // s since the last signal that was no weight (broken wire, no number, out of range); up to 100
END_VAR
VAR
    // fixed values: a start value in the declaration comes back at every restart
    Wt : LibAnalog := (EuHi := 1500.0, Unit := 'kg', FiltT := 1.0, LimHH := 1000.0, LimH := 950.0, LimL := -20.0, LimLL := -30.0, Hyst := 5.0);
    aF : ARRAY[0..127] OF REAL; // rings of 12.8 s: filtered and measured
    aM : ARRAY[0..127] OF REAL;
    k : INT;
    i : INT;
    xFull : BOOL;
    xRaw : BOOL;
    aR : ARRAY[0..2] OF REAL := [4.0, 4.0, 4.0]; // the last three good signals, mA
    rIn : REAL;
END_VAR
// One reading that stands alone is no weight: of the last three the middle one counts, 0.1 s late; FB_FEED reckons with that. From DevLib 1.0.13 on LibAnalog does it for Kg. Here it is for Jump, which looks at the weight before the filter
xRaw := F_InLim(Raw, 3.6, 21.0);
rIn := Raw;
IF xRaw THEN
    FOR i := 0 TO 2 DO
        F_Fix(ADR(aR[i]), 3.6, 21.0, Raw);
        IF NOT xFull THEN
            aR[i] := Raw;
        END_IF
    END_FOR
    aR[2] := aR[1];
    aR[1] := aR[0];
    aR[0] := Raw;
    rIn := MAX(MIN(aR[0], aR[1]), MIN(MAX(aR[0], aR[1]), aR[2]));
END_IF
F_AnaPins(A := Wt, Hi_ := 1500.0, Filt := 1.0, HH := 1000.0, H := 950.0, L := -20.0, LL := -30.0, Hy := 5.0);
Wt(Raw := Raw, TS := TS);
Kg := Wt.Pv;
F_Fix(ADR(tGood), 0.0, 100.0, 0.0);
tGood := SEL(xRaw, 0.0, MIN(tGood + TS, 100.0));
k := (LIMIT(0, k, 127) + 1) MOD 128;
IF NOT xFull THEN // after a start the rings hold the first value
    xFull := TRUE;
    FOR i := 0 TO 127 DO
        aF[i] := Kg;
        aM[i] := Kg;
    END_FOR
END_IF
FOR i := 0 TO 127 DO
    F_Fix(ADR(aF[i]), -1.0E5, 1.0E5, Kg);
    F_Fix(ADR(aM[i]), -1.0E5, 1.0E5, Kg);
END_FOR
aF[k] := Kg;
aM[k] := SEL(xRaw, Kg, (rIn - 4.0) * 1500.0 / 16.0);
Jump := xRaw AND ABS(aM[k] - aM[(k + 123) MOD 128]) > 10.0;
METHOD Mean : REAL // of the measured weight over the last Secs, 0.1 to 12 s
VAR_INPUT
    Secs : REAL;
END_VAR
VAR
    j : INT;
    n : INT;
    rSum : REAL;
END_VAR
n := LIMIT(1, REAL_TO_INT(Secs * 10.0), 120);
rSum := 0.0;
FOR j := 0 TO n - 1 DO
    rSum := rSum + aM[(k + 128 - j) MOD 128];
END_FOR
Mean := rSum / INT_TO_REAL(n);
END_METHOD
METHOD Spread : REAL // largest minus smallest filtered weight of the last Secs
VAR_INPUT
    Secs : REAL;
END_VAR
VAR
    j : INT;
    rLo : REAL;
    rHi : REAL;
END_VAR
rLo := Kg;
rHi := Kg;
FOR j := 1 TO LIMIT(1, REAL_TO_INT(Secs * 10.0), 120) - 1 DO
    rLo := MIN(rLo, aF[(k + 128 - j) MOD 128]);
    rHi := MAX(rHi, aF[(k + 128 - j) MOD 128]);
END_FOR
Spread := rHi - rLo;
END_METHOD
METHOD Ago : REAL // filtered weight Secs ago, up to 12 s
VAR_INPUT
    Secs : REAL;
END_VAR
Ago := aF[(k + 128 - LIMIT(0, REAL_TO_INT(Secs * 10.0), 120)) MOD 128];
END_METHOD
END_FUNCTION_BLOCK

// Material that comes into the vessel although no dose is at work and no valve is told to open. A dose ends when its weight stands or, behind a slow leak, after 10 s;
// what comes later belongs to no dose, and nobody looked. The scale tells 3 kg while no line is at work. The level of a raw tank tells 0.4 % of the tank whenever its own line is
// not at work, whatever the others do: what leaks while another line doses is weighed as the material of that line, and no weight can tell. The alarm closes nothing: the
// valve is told to be shut already. It stays until it is acknowledged, then the count starts again.
FUNCTION_BLOCK FB_LATE
VAR_INPUT
    Free : BOOL; // the outlet is shut and nothing of a TRANSFER or a cleaning is at work
    TS : REAL;
    MT : LREAL;
    aAt : ARRAY[1..CFG.nMat] OF BOOL; // the dose is at work, or held: there the weight question looks
    aCmd : ARRAY[1..CFG.nMat] OF BOOL; // a valve or the pump is told to give
    aKg : ARRAY[1..CFG.nMat] OF REAL; // stock of the raw tanks
    aBad : ARRAY[1..CFG.nMat] OF BOOL;
    OpAck : BOOL;
    New : BOOL; // a batch starts: what came before is not its own
END_VAR
VAR_IN_OUT
    Sc : FB_SCALE;
    Evt : FB_EVTS;
END_VAR
VAR_OUTPUT RETAIN
    Alarm : BOOL;
    Kg : REAL; // that have come
    Line : INT; // whose tank says so; 0 = the scale
    Sum : REAL; // the most since the last batch has started, for its report
    rRef : REAL; // weight when it began to look
    xRef : BOOL;
    aRef : ARRAY[1..CFG.nMat] OF REAL; // the highest stock since the line came to rest
    aRefOk : ARRAY[1..CFG.nMat] OF BOOL;
END_VAR
VAR
    aQuiet : ARRAY[1..CFG.nMat] OF REAL; // s since the last command to a valve of the line
    tBlk : REAL; // s of the present second; below 0: it waits for a calm scale to begin with, or for a signal
    aLo : ARRAY[0..9] OF REAL; // smallest and largest weight of each of the last ten seconds
    aHi : ARRAY[0..9] OF REAL;
    kSec : INT;
    nSec : INT; // how many are filled
    rLo : REAL; // of all ten
    rHi : REAL;
    i : INT;
    xLook : BOOL;
    rNow : REAL;
END_VAR
F_Fix(ADR(tBlk), -10.0, 11.0, 0.0);
kSec := LIMIT(0, kSec, 9);
nSec := LIMIT(0, nSec, 10);
F_Fix(ADR(rLo), -1.0E5, 1.0E5, 1.0E5);
F_Fix(ADR(rHi), -1.0E5, 1.0E5, -1.0E5);
FOR i := 0 TO 9 DO // spoiled from outside: such a second counts for nothing
    F_Fix(ADR(aLo[i]), -1.0E5, 1.0E5, 1.0E5);
    F_Fix(ADR(aHi[i]), -1.0E5, 1.0E5, -1.0E5);
END_FOR
F_Fix(ADR(rRef), -1.0E5, 1.0E5, 0.0);
F_Fix(ADR(Kg), 0.0, 1.0E5, 0.0);
F_Fix(ADR(Sum), 0.0, 1.0E5, 0.0);
IF New THEN
    Sum := 0.0;
    xRef := FALSE;
END_IF
xLook := Free;
FOR i := 1 TO CFG.nMat DO
    F_Fix(ADR(aRef[i]), -1.0E5, 1.0E5, 0.0);
    F_Fix(ADR(aQuiet[i]), 0.0, 1000.0, 0.0);
    aQuiet[i] := SEL(aAt[i] OR aCmd[i], MIN(aQuiet[i] + TS, 1000.0), 0.0);
    aRefOk[i] := aRefOk[i] AND aQuiet[i] >= 9.95 AND NOT OpAck AND NOT New; // the valve shuts and the pipe runs empty
    xLook := xLook AND NOT aAt[i] AND aQuiet[i] >= 9.95;
END_FOR
rNow := Sc.Mean(3.0);
IF OpAck THEN
    OpAck := FALSE;
    Alarm := FALSE;
    Kg := 0.0;
    Line := 0;
    xRef := FALSE;
END_IF
IF NOT xLook THEN
    xRef := FALSE;
    tBlk := 0.0;
ELSIF NOT xRef THEN
    IF tBlk >= 0.0 THEN
        tBlk := -10.0;
    END_IF
    tBlk := MIN(tBlk + TS, -TS);
    IF Sc.Wt.Bad OR (Sc.tGood > 3.0 AND (Sc.Spread(3.0) < 0.5 OR tBlk >= -1.5 * TS)) THEN // calm, or not calm for 10 s: much comes
        xRef := TRUE;
        rRef := SEL(Sc.Wt.Bad, rNow, 1.0E5); // no weight yet: the first good one
        tBlk := 0.0;
        nSec := 0;
    END_IF
ELSIF Sc.Wt.Bad OR Sc.tGood <= 3.0 THEN
    tBlk := 0.0;
    nSec := 0;
ELSE
    // wrong readings and pushes are no material: what has come is the smallest weight of the last 10 s, and the reference falls only to the largest one of them
    IF tBlk <= 0.0 THEN
        aLo[kSec] := rNow;
        aHi[kSec] := rNow;
    END_IF
    aLo[kSec] := MIN(aLo[kSec], rNow);
    aHi[kSec] := MAX(aHi[kSec], rNow);
    tBlk := tBlk + TS;
    IF tBlk >= 0.95 THEN
        tBlk := 0.0;
        kSec := (kSec + 1) MOD 10;
        nSec := MIN(nSec + 1, 10);
        IF nSec = 10 THEN
            rLo := 1.0E5;
            rHi := -1.0E5;
            FOR i := 0 TO 9 DO
                rLo := MIN(rLo, aLo[i]);
                rHi := MAX(rHi, aHi[i]);
            END_FOR
            rRef := MIN(rRef, rHi);
            Come(rLo - rRef, 3.0, 0);
        END_IF
    END_IF
END_IF
FOR i := 1 TO CFG.nMat DO
    IF aQuiet[i] >= 9.95 AND NOT aBad[i] THEN
        aRef[i] := SEL(aRefOk[i], aKg[i], MAX(aRef[i], aKg[i])); // filled meanwhile
        aRefOk[i] := TRUE;
        Come(aRef[i] - aKg[i], CFG.aMat[i].Tank * 0.004, i);
    END_IF
END_FOR
METHOD PRIVATE Come
VAR_INPUT
    Got : REAL;
    Lim : REAL;
    From_ : INT;
END_VAR
IF Got > Lim THEN
    Sum := MAX(Sum, Got);
END_IF
IF Got > Lim AND NOT Alarm THEN
    Alarm := TRUE;
    Line := From_;
    Kg := Got;
    Evt.Put2(MT, CFG.phProcedure, 26, Got, INT_TO_REAL(From_));
ELSIF Alarm AND Line = From_ THEN
    Kg := MAX(Kg, Got);
END_IF
END_METHOD
END_FUNCTION_BLOCK

// The vessel is too full: 950 and 1000 kg, the limits of LibAnalog. From 1000 kg on the dosing valves are locked, but a valve that is stuck open does not care. The alarm stays
// until it is acknowledged and the weight is below the limit again.
FUNCTION_BLOCK FB_FULL
VAR_INPUT
    MT : LREAL;
    OpAck : BOOL;
END_VAR
VAR_IN_OUT
    Sc : FB_SCALE;
    Evt : FB_EVTS;
END_VAR
VAR_OUTPUT
    Alarm : BOOL;
    Unack : BOOL;
    Lvl : INT; // 0, 1 above 950 kg, 2 above 1000 kg
END_VAR
VAR
    nNow : INT;
END_VAR
nNow := SEL(Sc.Wt.AlmHH, SEL(Sc.Wt.AlmH, 0, 1), 2);
IF OpAck THEN
    OpAck := FALSE;
    Unack := FALSE;
END_IF
IF nNow > Lvl THEN
    Unack := TRUE;
    Evt.Put2(MT, CFG.phProcedure, 28, Sc.Kg, INT_TO_REAL(nNow));
END_IF
Lvl := nNow;
Alarm := Unack OR nNow > 0;
END_FUNCTION_BLOCK
