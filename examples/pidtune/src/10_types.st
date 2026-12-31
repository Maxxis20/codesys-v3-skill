// The data of one tuner, from loops.json. The numbers may be changed while it runs: a value that is no number goes back to the last good one.
TYPE ST_TunePar :
STRUCT
    Id : INT; // unique, 1 or more: the group lock holds it
    Tag : STRING(15);
    Text : STRING(60);
    Rule0 : INT := 1; // rule after a full download
    D0 : REAL := 10.0; // relay step, % of output
    H0 : REAL := 0.5; // least hysteresis, % of span; three times the measured noise if that is more
    TSet : REAL := 30.0; // s without a break inside Band before the first step
    Band : REAL := 2.0; // steady: error below this, % of span
    TMax : REAL := 1800.0; // s from the start to a result
    Guard : REAL := 10.0; // largest error in the relay test, % of span
    KpMin : REAL := 0.1; // limits of a proposal and of a typed value
    KpMax : REAL := 20.0;
    TiMin : REAL := 5.0;
    TiMax : REAL := 3600.0;
END_STRUCT
END_TYPE

// What a tuner sees of its loop, in % of span and % of output. The binding fills it in every call, only with good numbers.
TYPE ST_TuneIn :
STRUCT
    E : REAL; // error, % of span; positive = the output must rise, whatever the direction of the controller
    PvSp : REAL; // PV minus set value, % of span, for the trend
    Sp : REAL; // set value, % of span
    U : REAL; // output of the last call, %
    OutLo : REAL;
    OutHi : REAL := 100.0;
    Span : REAL := 100.0; // of the PV, in its unit
    Dir : BOOL; // TRUE direct (cooling)
    Auto : BOOL; // the controller controls, with its own set value
    PvBad : BOOL;
    Held : BOOL; // an interlock owns the output
    Upset : BOOL; // in this call something disturbs the plant that U does not show: a short trip of the pump
    ManSet : BOOL; // not in Auto: the output has an owner already, a manual output of the operator or the controller's own rule for off
    KeepOut : BOOL; // with a bad PV the controller holds its last output
    HasTd : BOOL; // the controller has a D part
    NeedTi : BOOL; // Ti 0 is no tuning for it
    Resume : BOOL; // the controller goes on from an output that it is given: after a restart in a relay test it gets the one from before the test
    Kp : REAL; // tuning in force: % output per % of span, s, s
    Ti : REAL;
    Td : REAL;
END_STRUCT
END_TYPE

// What a tuner must still know after a restart. In a VAR_GLOBAL RETAIN list, one a loop.
TYPE ST_TuneKeep :
STRUCT
    xSet : BOOL; // the controller has its first tuning from loops.json
    Good : ST_TunePar; // the last good number of each parameter
    nRule : INT; // 1 calm PI, 2 fast PI, 3 PID
    xValid : BOOL; // there is a result
    rKu : REAL;
    rTu : REAL;
    rAmp : REAL;
    rHz : REAL;
    rDz : REAL;
    xFresh : BOOL; // it waits for Apply
    xRun : BOOL; // a test runs: still TRUE at a start of the controller = it was cut off
    rSpan : REAL; // span and direction that the result belongs to
    xDir : BOOL;
    xOld : BOOL; // there are values to go back to
    rOldSpan : REAL;
    xOldDir : BOOL;
    rOldKp : REAL;
    rOldTi : REAL;
    rOldTd : REAL;
    sRes : STRING(20); // time of the result, of the last apply, and who applied
    sApp : STRING(20);
    sBy : STRING(20);
    xBand : BOOL; // FB_TuneBand only: the two below hold the tuning of its controller
    rPBand : REAL;
    rTi : REAL;
    rLag : REAL; // apparent dead time of the result, s: for the D part of the PID rule
    xDrv : BOOL; // the relay has the output, and the output from before the test: for a start after a restart in the test
    rOut0 : REAL;
    xUpset : BOOL; // the result was measured with such a trip in the relay test
END_STRUCT
END_TYPE

// Everything the pop-up shows and writes, one a loop. The commands are pulses: the tuner clears them.
TYPE ST_TuneHmi :
STRUCT
    OpStart : BOOL;
    OpAbort : BOOL; // running: abort. Result or aborted: close
    OpApply : BOOL;
    OpUndo : BOOL;
    OpMode : INT; // 1 Man, 2 Auto, 3 Cas; the binding clears it
    Ask : BOOL; // the page asks before it starts
    Who : STRING(20); // the user of the page, written with OpApply
    Rule : INT;
    Kp : REAL; // the tuning in force; may be written while no test runs
    Ti : REAL;
    Td : REAL;
    OpOut : REAL; // manual output; may be written in Man
    Refused : BOOL; // the last typed value was not taken
    HasMan : BOOL; // the pop-up may switch the mode and set the output
    HasTd : BOOL;
    Unit : STRING(7);
    Mode : INT;
    Pv : REAL; // in its unit
    Sp : REAL;
    Out : REAL;
    Dir : BOOL;
    OutLo : REAL;
    OutHi : REAL;
    PBand : REAL; // proportional band in the unit of the PV, 0 = the controller has none
    PPBand : REAL;
    nStep : INT; // 0 idle, 1 check, 2 settle, 3 relay, 4 result, 9 aborted
    StepT : REAL; // s
    Live : BOOL; // a test runs
    nTest : DINT; // counts the tests: a new number starts a new trend
    Good : INT; // the last cycles that agree, 0 to 3
    Cycle : INT;
    Progress : REAL; // %
    Info : STRING(79); // reason of an abort or a refusal, in words
    Fault : BOOL; // Info is such a reason
    Fresh : BOOL; // the result is new and waits for Apply
    Valid : BOOL;
    Upset : BOOL; // a trip in the relay test disturbed this result
    Ku : REAL;
    Tu : REAL;
    Amp : REAL;
    Dz : REAL;
    Hz : REAL;
    PKp : REAL; // proposal
    PTi : REAL;
    PTd : REAL;
    DKp : REAL; // change against the tuning in force, %
    DTi : REAL;
    Clamp : BOOL; // the proposal was cut to its limits
    NoD : BOOL; // the PID rule proposes Td 0: the dead time is too long for a D part
    CanUndo : BOOL;
    OldKp : REAL;
    OldTi : REAL;
    OldTd : REAL;
    sRes : STRING(20);
    sApp : STRING(20);
    sBy : STRING(20);
    PvSp : REAL; // for the trend
    Ctr : REAL; // output in the middle of its trend
    D0 : REAL;
    Guard : REAL;
END_STRUCT
END_TYPE

TYPE ST_TuneLine :
STRUCT
    sTime : STRING(20);
    sTag : STRING(15);
    sWhat : STRING(15);
    sText : STRING(79);
END_STRUCT
END_TYPE

// The events of all tuners, the newest first. RETAIN
TYPE ST_TuneEvt :
STRUCT
    sNow : STRING(20); // local time of the controller, written by the program
    nCount : DINT;
    aLine : ARRAY[1..10] OF ST_TuneLine;
END_STRUCT
END_TYPE

// One model loop of loops.json
TYPE ST_LoopPar :
STRUCT
    Tune : ST_TunePar;
    K : REAL := 1.0; // plant: % of span per % of output
    Tau : REAL := 60.0; // s
    Dead : REAL := 10.0; // s
    Bias : REAL; // PV at output 0
    Dir : BOOL; // TRUE direct
    Kp : REAL := 2.0; // tuning after a full download
    Ti : REAL := 120.0;
    Td : REAL;
    Sp : REAL := 50.0;
END_STRUCT
END_TYPE

// Is this REAL a number to calculate with: not NaN, not infinite, below 2^40? The bits are tested: comparing a NaN can stop a controller.
FUNCTION F_IsNum : BOOL
VAR_INPUT
    pVal : POINTER TO DWORD; // ADR of the REAL
END_VAR
F_IsNum := (pVal^ AND DWORD#16#7F800000) < DWORD#16#53800000;
END_FUNCTION

// A number inside lo..hi? The value comes as a copy: what is tested is what is used
FUNCTION F_In : BOOL
VAR_INPUT
    rX : REAL;
    lo : REAL;
    hi : REAL;
END_VAR
F_In := F_IsNum(ADR(rX)) AND_THEN (rX >= lo AND rX <= hi);
END_FUNCTION

FUNCTION F_InL : BOOL
VAR_INPUT
    rX : LREAL;
    lo : LREAL;
    hi : LREAL;
END_VAR
VAR
    p : POINTER TO ARRAY[0..1] OF DWORD;
END_VAR
p := ADR(rX);
F_InL := (p^[1] AND DWORD#16#7FF00000) < DWORD#16#42700000 AND_THEN (rX >= lo AND rX <= hi); // below 2^40
END_FUNCTION

// Three numbers that a loop can have as its tuning; Ku and Tu too
FUNCTION F_IsTune : BOOL
VAR_INPUT
    rKp : REAL;
    rTi : REAL;
    rTd : REAL;
END_VAR
F_IsTune := F_In(rKp, 0.0, 1000.0) AND_THEN rKp > 0.0 AND_THEN F_In(rTi, 0.0, 100000.0) AND_THEN F_In(rTd, 0.0, 100000.0);
END_FUNCTION

// Remembers the last good number of a value and puts it back when the value is none. Each of the two is read once
FUNCTION F_Guard : BOOL
VAR_INPUT
    pVal : POINTER TO DWORD;
    pGood : POINTER TO DWORD;
END_VAR
VAR
    d : DWORD;
END_VAR
d := pVal^;
F_Guard := F_IsNum(ADR(d));
IF F_Guard THEN
    pGood^ := d;
ELSE
    d := pGood^;
    IF NOT F_IsNum(ADR(d)) THEN // both spoiled
        d := 0;
        pGood^ := d;
    END_IF
    pVal^ := d;
END_IF
END_FUNCTION

// Reads a value once and without touching it: the last good number while it is none, 0 when that is none either
FUNCTION F_Read : REAL
VAR_INPUT
    pVal : POINTER TO DWORD;
    pGood : POINTER TO DWORD;
END_VAR
VAR
    d : DWORD;
    pRes : POINTER TO DWORD;
END_VAR
d := pVal^;
IF F_IsNum(ADR(d)) THEN
    pGood^ := d;
ELSE
    d := pGood^;
    IF NOT F_IsNum(ADR(d)) THEN
        d := 0;
    END_IF
END_IF
pRes := ADR(F_Read);
pRes^ := d;
END_FUNCTION

// Writes a new value into a pin that clients write too: only when it differs from what was read there, and only while the pin still holds that. A write
// of a client that came meanwhile stays. TRUE = written. The bits are compared: what was read may be no number
FUNCTION F_Put : BOOL
VAR_INPUT
    pPin : POINTER TO DWORD;
    Seen : REAL; // read from the pin before Now was worked out
    Now : REAL;
END_VAR
VAR
    pSeen : POINTER TO DWORD;
    pNow : POINTER TO DWORD;
END_VAR
pSeen := ADR(Seen);
pNow := ADR(Now);
F_Put := pNow^ <> pSeen^ AND_THEN pPin^ = pSeen^;
IF F_Put THEN
    pPin^ := pNow^;
END_IF
END_FUNCTION

// One parameter: itself, else its last good number, else its default
FUNCTION F_ParNum : REAL
VAR_INPUT
    pVal : POINTER TO DWORD;
    pGood : POINTER TO DWORD;
    rDef : REAL;
END_VAR
VAR
    d : DWORD;
    p : POINTER TO DWORD;
END_VAR
d := pVal^;
IF F_IsNum(ADR(d)) THEN
    pGood^ := d;
ELSE
    d := pGood^;
    IF NOT F_IsNum(ADR(d)) THEN
        p := ADR(rDef);
        d := p^;
        pGood^ := d;
    END_IF
    pVal^ := d;
END_IF
p := ADR(F_ParNum);
p^ := d;
END_FUNCTION

// The parameters as the tuner uses them: good numbers inside sane limits. Par itself keeps what was written, if it is a number.
FUNCTION F_SanePar : ST_TunePar
VAR_IN_OUT
    Par : ST_TunePar;
    Good : ST_TunePar;
END_VAR
VAR
    Def : ST_TunePar; // the defaults of the type
END_VAR
F_SanePar := Par;
F_SanePar.Id := MAX(F_SanePar.Id, 1); // 0 is the free lock
F_SanePar.D0 := LIMIT(2.0, F_ParNum(ADR(Par.D0), ADR(Good.D0), Def.D0), 50.0);
F_SanePar.H0 := LIMIT(0.05, F_ParNum(ADR(Par.H0), ADR(Good.H0), Def.H0), 5.0);
F_SanePar.TSet := LIMIT(10.0, F_ParNum(ADR(Par.TSet), ADR(Good.TSet), Def.TSet), 3600.0);
F_SanePar.Guard := LIMIT(1.0, F_ParNum(ADR(Par.Guard), ADR(Good.Guard), Def.Guard), 50.0);
F_SanePar.Band := LIMIT(0.1, F_ParNum(ADR(Par.Band), ADR(Good.Band), Def.Band), F_SanePar.Guard);
F_SanePar.TMax := LIMIT(F_SanePar.TSet + 10.0, F_ParNum(ADR(Par.TMax), ADR(Good.TMax), Def.TMax), 86400.0);
F_SanePar.KpMin := LIMIT(0.001, F_ParNum(ADR(Par.KpMin), ADR(Good.KpMin), Def.KpMin), 1000.0);
F_SanePar.KpMax := LIMIT(F_SanePar.KpMin, F_ParNum(ADR(Par.KpMax), ADR(Good.KpMax), Def.KpMax), 1000.0);
F_SanePar.TiMin := LIMIT(0.1, F_ParNum(ADR(Par.TiMin), ADR(Good.TiMin), Def.TiMin), 100000.0);
F_SanePar.TiMax := LIMIT(F_SanePar.TiMin, F_ParNum(ADR(Par.TiMax), ADR(Good.TiMax), Def.TiMax), 100000.0);
END_FUNCTION

// A value on a page that shows what is in force and may be typed over. Anything that differs from what was shown has been typed.
// A value outside the limits, no number, or typed while it is not allowed is refused: the field goes back.
FUNCTION_BLOCK FB_Typed
VAR_IN_OUT
    Field : REAL;
END_VAR
VAR_INPUT
    Have : REAL; // in force, a good number
    Lo : REAL;
    Hi : REAL;
    Allow : BOOL;
END_VAR
VAR_OUTPUT
    Got : BOOL; // one call: V is new
    V : REAL;
    Bad : BOOL; // the last typed value was refused
END_VAR
VAR
    rShown : REAL;
    xInit : BOOL;
END_VAR
VAR_TEMP
    d : DWORD; // the field, read once
    pF : POINTER TO DWORD;
    pS : POINTER TO DWORD;
    pV : POINTER TO DWORD;
    tV : REAL;
    xGot : BOOL;
END_VAR
pF := ADR(Field);
pS := ADR(rShown);
pV := ADR(tV);
d := pF^;
tV := Have;
xGot := FALSE;
IF xInit AND d <> pS^ THEN
    pV^ := d;
    xGot := Allow AND_THEN F_In(tV, Lo, Hi);
    IF NOT xGot THEN
        tV := Have;
    END_IF
    Bad := NOT xGot;
END_IF
Got := xGot;
V := tV;
IF pF^ = d THEN // typed since the look above: it stays and counts in the next call
    Field := tV;
END_IF
rShown := tV;
xInit := TRUE;
END_FUNCTION_BLOCK

// Why a test ended (1 to 10, 16, 18 to 20, 23, 24), did not start (1, 11 to 17), or why Apply or Undo was refused (21, 22)
FUNCTION F_TuneText : STRING(79)
VAR_INPUT
    n : INT;
END_VAR
CASE n OF
    0: F_TuneText := '';
    1: F_TuneText := 'aborted by the operator';
    2: F_TuneText := 'PV bad';
    3: F_TuneText := 'PV guard: the PV went too far from the set value';
    4: F_TuneText := 'time-out: no oscillation';
    5: F_TuneText := 'the loop left Auto';
    6: F_TuneText := 'interlocked, or tracked by something else';
    7: F_TuneText := 'the cycles are not repeatable';
    8: F_TuneText := 'the loop did not become steady';
    9: F_TuneText := 'output too near its limit';
    10: F_TuneText := 'swing no wider than the hysteresis: nothing to measure';
    11: F_TuneText := 'not started: the loop is not in Auto';
    12: F_TuneText := 'not started: PV bad';
    14: F_TuneText := 'not started: output too near its limit';
    15: F_TuneText := 'not started: interlocked, or tracked by something else';
    16: F_TuneText := 'another loop of this plant is being tuned';
    17: F_TuneText := 'not started: a test is running';
    18: F_TuneText := 'the set value was changed in the test';
    19: F_TuneText := 'the PV is too noisy for this guard: nothing was moved';
    20: F_TuneText := 'span or direction was changed in the test';
    21: F_TuneText := 'not taken: span or direction is no longer that of the test';
    22: F_TuneText := 'not taken: the stored values are no tuning';
    23: F_TuneText := 'the controller was restarted in the test';
    24: F_TuneText := 'the memory of the tuner was changed from outside';
ELSE
    F_TuneText := 'unknown reason';
END_CASE
END_FUNCTION

// 12.345 with 2 decimals: 12.35
FUNCTION F_Dec : STRING(15)
VAR_INPUT
    rX : REAL;
    n : INT; // decimals, 0 to 3
END_VAR
VAR
    d : DINT;
    k : DINT := 1;
    i : INT;
END_VAR
FOR i := 1 TO n DO
    k := k * 10;
END_FOR
d := REAL_TO_DINT(LIMIT(0.0, ABS(rX), 99999.0) * DINT_TO_REAL(k));
F_Dec := DINT_TO_STRING(d / k);
IF n > 0 THEN
    F_Dec := CONCAT(CONCAT(F_Dec, '.'), RIGHT(CONCAT('000', DINT_TO_STRING(d MOD k)), n));
END_IF
IF rX < 0.0 AND d > 0 THEN
    F_Dec := CONCAT('-', F_Dec);
END_IF
END_FUNCTION

FUNCTION F_KpTi : STRING(79)
VAR_INPUT
    rKp : REAL;
    rTi : REAL;
    rTd : REAL;
END_VAR
F_KpTi := CONCAT(CONCAT('Kp ', F_Dec(rKp, 2)), CONCAT(CONCAT(', Ti ', F_Dec(rTi, 1)), ' s'));
IF rTd > 0.0 THEN
    F_KpTi := CONCAT(F_KpTi, CONCAT(CONCAT(', Td ', F_Dec(rTd, 1)), ' s'));
END_IF
END_FUNCTION

FUNCTION F_Note : BOOL
VAR_IN_OUT
    Evt : ST_TuneEvt;
END_VAR
VAR_INPUT
    sTag : STRING(15);
    sWhat : STRING(15);
    sText : STRING(79);
END_VAR
VAR
    i : INT;
END_VAR
FOR i := 10 TO 2 BY -1 DO
    Evt.aLine[i] := Evt.aLine[i - 1];
END_FOR
Evt.aLine[1].sTime := Evt.sNow;
Evt.aLine[1].sTag := sTag;
Evt.aLine[1].sWhat := sWhat;
Evt.aLine[1].sText := sText;
Evt.nCount := Evt.nCount + 1;
F_Note := TRUE;
END_FUNCTION
