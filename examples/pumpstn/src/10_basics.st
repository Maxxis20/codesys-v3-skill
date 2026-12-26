// Signals of one pump, from the field
TYPE ST_PumpIn :
STRUCT
    Fb : BOOL; // running feedback
    ThermOk : BOOL; // thermal switch, FALSE = tripped
    Seal : BOOL; // seal leak
    Cur : REAL; // motor current, A
    SpdFb : REAL; // speed, % (converter pumps)
    Kw : REAL; // power from the converter
END_STRUCT
END_TYPE

TYPE ST_PumpCmd :
STRUCT
    Run : BOOL;
    Rev : BOOL; // turn backwards (converter pumps)
    Spd : REAL; // %
END_STRUCT
END_TYPE

// Signals of a station, from the field
TYPE ST_In :
STRUCT
    LtMa : REAL; // level transmitter, mA
    HighFloat : BOOL; // TRUE = lifted
    LowOk : BOOL; // low float, normally closed: FALSE = down, or its wire is broken
    Ovf : BOOL; // water at the weir
    Flow : REAL; // l/s
    FlowOk : BOOL; // status of the flow meter
    Press : REAL; // kPa
    Mains : BOOL;
    Gen : BOOL; // generator ready
    Volt : BOOL; // voltage relay at the pumps
    P : ARRAY[1..3] OF ST_PumpIn;
END_STRUCT
END_TYPE

TYPE ST_Cmd : ARRAY[1..3] OF ST_PumpCmd;
END_TYPE

// What is fixed when a station is built
TYPE ST_Cfg :
STRUCT
    Name : STRING(12);
    Area : LREAL; // m2
    BaseQ : LREAL; // l/s, dry weather (plant model)
    ZOut : LREAL; // m, outlet above the well floor
    MainD : LREAL; // m, inner diameter of the rising main
    K : LREAL; // m per (l/s)2
    H0 : LREAL; // pump curve H = H0 - A Q2
    A : LREAL;
    GenMax : INT; // pumps allowed on the generator
    HasUp : BOOL; // another station pumps into this well
    HasDown : BOOL; // this one pumps into another station
    QNom : REAL; // one pump alone, l/s
    INom : REAL; // A
    Vsd : ARRAY[1..3] OF BOOL;
END_STRUCT
END_TYPE

// Set values of the operator. REAL only: FB_SETGUARD walks through them
TYPE ST_Set :
STRUCT
    Stop : REAL; // m
    SetL : REAL; // m, level controller
    StartD : REAL; // m, duty
    StartA : REAL; // m, assist
    StartA2 : REAL; // m, second assist
    HighL : REAL; // m, alarm
    Kp : REAL; // % per m
    Ti : REAL; // s
    MaxStarts : REAL; // per pump and hour
    MinRun : REAL; // s
    MinRest : REAL; // s
    PdHour : REAL; // h, daily pump-down
    FlushH : REAL; // h of slow running before a flush of the main
END_STRUCT
END_TYPE

// Totals of one day
TYPE ST_Day :
STRUCT
    M3 : LREAL;
    Kwh : LREAL;
    InM3 : LREAL;
    OvfM3 : LREAL;
    OvfMin : LREAL;
    RunH : LREAL;
    Starts : DINT;
END_STRUCT
END_TYPE

TYPE ST_Ovf :
STRUCT
    T0 : LREAL; // s, plant time
    Dur : LREAL; // s
    M3 : LREAL;
    NoVol : BOOL; // no level for a part of it: the volume is not complete
END_STRUCT
END_TYPE

// The bits of a REAL are a number below 2^40. Tested without comparing the value: a NaN can stop a controller
FUNCTION F_Num : BOOL
VAR_INPUT
    pVal : POINTER TO DWORD;
END_VAR
F_Num := (pVal^ AND DWORD#16#7F800000) < DWORD#16#53800000;
END_FUNCTION

// The same for an LREAL, below 2^33 (as seconds: 272 years)
FUNCTION F_NumL : BOOL
VAR_INPUT
    pVal : POINTER TO LREAL;
END_VAR
VAR
    pBits : POINTER TO ARRAY[0..1] OF DWORD;
END_VAR
pBits := pVal;
F_NumL := (pBits^[1] AND DWORD#16#7FF00000) < DWORD#16#42000000;
END_FUNCTION

// What a block remembers can be written by a client as well: a value outside of what it can ever be becomes Dflt. X is a copy, so what is checked is what comes back
FUNCTION F_Fix : LREAL
VAR_INPUT
    X : LREAL;
    Lo : LREAL;
    Hi : LREAL;
    Dflt : LREAL;
END_VAR
F_Fix := Dflt;
IF F_NumL(ADR(X)) THEN
    IF X >= Lo AND X <= Hi THEN
        F_Fix := X;
    END_IF
END_IF
END_FUNCTION

// Takes a signal over when it is a number inside what its sensor can show; otherwise the old value stays and the result is TRUE
FUNCTION F_Take : BOOL
VAR_INPUT
    pNew : POINTER TO REAL;
    pOld : POINTER TO REAL;
    Lo : REAL;
    Hi : REAL;
END_VAR
VAR
    rNow : REAL; // read once: it may be written meanwhile
END_VAR
rNow := pNew^;
F_Take := NOT F_Num(ADR(rNow));
IF NOT F_Take THEN
    IF rNow < Lo OR rNow > Hi THEN
        F_Take := TRUE;
    ELSE
        pOld^ := rNow;
    END_IF
END_IF
END_FUNCTION

// On-delay in plant seconds; the call in which X comes counts as 0 s
FUNCTION_BLOCK FB_Dly
VAR_INPUT
    X : BOOL;
    DLY : LREAL;
    TS : LREAL;
END_VAR
VAR_OUTPUT
    Q : BOOL;
    ET : LREAL;
END_VAR
VAR
    xOld : BOOL;
END_VAR
VAR_TEMP
    xNow : BOOL;
    tDly : LREAL;
    tEt : LREAL;
END_VAR
// each pin is read once; the output is written at the end
xNow := X;
tDly := F_Fix(DLY, 0.0, 1.0E9, 1.0E9);
tEt := F_Fix(ET, 0.0, 1.0E9, 0.0); // spoiled from outside: the delay starts again
IF NOT xNow OR NOT xOld THEN
    tEt := 0.0;
ELSIF tEt < tDly THEN
    tEt := tEt + F_Fix(TS, 0.0, 1.0E6, 0.0);
END_IF
xOld := xNow;
ET := tEt;
Q := xNow AND tEt >= tDly - 0.0005;
END_FUNCTION_BLOCK

// Counts events inside a moving window. Kept over a restart; time while the controller stands does not count
FUNCTION_BLOCK FB_Window
VAR_INPUT
    Push : BOOL; // TRUE for one call = one event
    Clear : BOOL;
    Win : LREAL; // s
    TS : LREAL;
END_VAR
VAR_OUTPUT
    N : INT;
END_VAR
VAR RETAIN
    aAge : ARRAY[1..24] OF LREAL := [24(1.0E9)];
END_VAR
VAR_TEMP
    i : INT;
    k : INT;
    tAge : LREAL;
    tWin : LREAL;
    tStep : LREAL;
END_VAR
tWin := F_Fix(Win, 0.0, 1.0E8, 86400.0);
tStep := F_Fix(TS, 0.0, 1.0E6, 0.0);
IF Push THEN
    FOR i := 24 TO 2 BY -1 DO
        aAge[i] := aAge[i - 1];
    END_FOR
    aAge[1] := 0.0;
END_IF
k := 0;
FOR i := 1 TO 24 DO
    IF Clear THEN
        aAge[i] := 1.0E9;
    END_IF
    tAge := F_Fix(aAge[i], 0.0, 1.0E9, 0.0); // spoiled from outside: rather an event too many than one too few
    IF tAge >= tWin THEN
        aAge[i] := 1.0E9; // sorted: all behind it are older
        EXIT;
    END_IF
    aAge[i] := tAge + tStep;
    k := k + 1;
END_FOR
N := k;
END_FUNCTION_BLOCK

// Set values: no number, outside the limits or in a wrong order = refused, the last good set comes back
FUNCTION_BLOCK FB_SetGuard
VAR_INPUT
    xFirst : BOOL; // first start after a download: take the values as they are
END_VAR
VAR_IN_OUT
    Val : ST_Set;
END_VAR
VAR_OUTPUT
    Refused : BOOL; // one call
END_VAR
VAR RETAIN
    Good : ST_Set;
END_VAR
VAR_TEMP
    rOld : ST_Set;
    xBad : BOOL;
END_VAR
rOld := Good;
xBad := Wrong(Val);
IF NOT xBad OR xFirst THEN
    Good := Val;
ELSIF Wrong(rOld) THEN // the kept set was spoiled as well
    Val := Data.SetDef;
    Good := Val;
ELSE
    Val := rOld;
END_IF
Refused := xBad;

METHOD PRIVATE Wrong : BOOL
VAR_IN_OUT
    Val : ST_Set;
END_VAR
VAR
    pV : POINTER TO ARRAY[1..13] OF REAL;
    pL : POINTER TO ARRAY[1..13] OF REAL;
    pH : POINTER TO ARRAY[1..13] OF REAL;
    pBits : POINTER TO DWORD;
    i : INT;
    n : INT;
END_VAR
pV := ADR(Val);
pL := ADR(Data.SetLo);
pH := ADR(Data.SetHi);
n := DINT_TO_INT(SIZEOF(ST_Set) / 4);
Wrong := FALSE;
FOR i := 1 TO n DO
    pBits := ADR(pV^[i]);
    IF NOT F_Num(pBits) THEN
        Wrong := TRUE;
    ELSIF pV^[i] < pL^[i] OR pV^[i] > pH^[i] THEN
        Wrong := TRUE;
    END_IF
END_FOR
IF NOT Wrong THEN
    Wrong := NOT (Val.Stop + 0.1 <= Val.SetL AND Val.SetL + 0.1 <= Val.StartD AND Val.StartD + 0.1 <= Val.StartA
        AND Val.StartA + 0.1 <= Val.StartA2 AND Val.StartA2 + 0.1 <= Val.HighL);
END_IF
END_METHOD
END_FUNCTION_BLOCK

// Level and pumped volume of the last two minutes, one sample every 5 s
FUNCTION_BLOCK FB_Balance
VAR_INPUT
    L : LREAL; // m
    Qp : LREAL; // l/s out of the well, from the meter
    Area : LREAL;
    Ok : BOOL; // level and meter believed; a break empties the record
    TS : LREAL;
END_VAR
VAR_OUTPUT
    Inflow : LREAL; // l/s, mean of 120 s
    InOk : BOOL;
    Fall : LREAL; // l/s that the well loses, mean of 30 s; negative while it fills
    Q30 : LREAL; // l/s pumped, mean of the same 30 s
    FallOk : BOOL;
END_VAR
VAR
    aL : ARRAY[0..24] OF LREAL;
    aV : ARRAY[0..24] OF LREAL;
    v : LREAL; // l since the oldest sample of the record: since its start this would lose its last digits and one day its range
    t : LREAL;
    n : INT; // samples there
    i0 : INT := -1; // the newest
END_VAR
VAR_TEMP
    j : INT;
    k : INT;
    tL : LREAL;
    tArea : LREAL;
    tTS : LREAL;
    tV : LREAL;
    tBase : LREAL;
    xNew : BOOL;
    nn : INT;
END_VAR
// every number is read once per call; the block works on the copies and writes its outputs at the end
tL := F_Fix(L, -10.0, 10.0, 0.0);
tArea := F_Fix(Area, 0.1, 1.0E4, 1.0);
tTS := MIN(F_Fix(TS, 0.0, 1.0E9, 0.0), 1.0); // a longer pass counts as 1 s
k := i0; // the place in the record, read once
nn := n;
IF k < -1 OR k > 24 OR nn < 0 OR nn > 25 THEN
    k := -1;
    nn := 0;
END_IF
tV := F_Fix(v, -1.5E6, 1.5E6, 1.0E9); // 125 s of the largest Qp that is taken below, 1E4 l/s
t := F_Fix(t, 0.0, 100.0, 0.0);
xNew := tV > 1.5E6;
IF t + tTS >= 4.999 THEN // a sample comes: the record is used
    FOR j := 0 TO 24 DO
        xNew := xNew OR F_Fix(aV[j], -1.5E6, 1.5E6, 1.0E9) > 1.5E6;
    END_FOR
END_IF
IF xNew THEN // spoiled from outside: the record starts again, and the station keeps its last inflow for these two minutes
    tV := 0.0;
    k := -1;
    nn := 0;
    FOR j := 0 TO 24 DO
        aV[j] := 0.0;
    END_FOR
END_IF
IF NOT Ok THEN
    n := 0;
    t := 0.0;
    v := 0.0;
    InOk := FALSE;
    FallOk := FALSE;
    Fall := 0.0;
    RETURN;
END_IF
tV := tV + F_Fix(Qp, -1.0E4, 1.0E4, 0.0) * tTS;
t := t + tTS;
IF nn = 0 OR t >= 4.999 THEN
    t := 0.0;
    k := (k + 1) MOD 25;
    i0 := k;
    aL[k] := tL;
    aV[k] := tV;
    nn := MIN(nn + 1, 25);
    FallOk := nn >= 7;
    IF FallOk THEN
        Fall := (aL[(k + 19) MOD 25] - tL) * tArea * 1000.0 / 30.0;
        Q30 := (tV - aV[(k + 19) MOD 25]) / 30.0;
    END_IF
    InOk := nn >= 25;
    IF InOk THEN
        j := (k + 1) MOD 25; // the oldest
        Inflow := MAX(0.0, ((tL - aL[j]) * tArea * 1000.0 + tV - aV[j]) / 120.0);
        tBase := F_Fix(aV[j], -1.5E6, 1.5E6, 0.0);
        FOR j := 0 TO 24 DO
            aV[j] := F_Fix(aV[j], -1.5E6, 1.5E6, tV) - tBase;
        END_FOR
        tV := tV - tBase;
    END_IF
END_IF
n := nn;
v := tV;
END_FUNCTION_BLOCK

// The charts as they are before their first call. Without the attribute symbol: a client does not see this list. OPC UA serves the step flags of a chart that runs, and
// one write could leave it without an active step, for good: its block then puts it back to its start from here
// GVL ChartStart
{attribute 'qualified_only'}
VAR_GLOBAL
    Supply : SEQ_Supply;
    Clean : SEQ_Clean;
END_VAR
