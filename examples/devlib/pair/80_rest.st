// The same variables in the same order as LibCycle of 1.0.13 and 2.0.0. Never called, only laid over fbTs
FUNCTION_BLOCK CycleFull
VAR_INPUT
    OVR : REAL;
END_VAR
VAR_OUTPUT
    TS : LREAL;
    Slow : BOOL;
    Gap : BOOL;
END_VAR
VAR
    tNow : TIME;
    tOld : TIME;
    tStep : TIME;
    xInit : BOOL;
END_VAR
VAR
    tStep2 : TIME;
END_VAR
;
END_FUNCTION_BLOCK

// The plain law on the calls of the port
FUNCTION_BLOCK FB_PLAY_Plain
VAR_INPUT
    Go : BOOL;
    N : INT;
    Kp : REAL;
    Ti : REAL;
    Td : REAL;
    Act : INT;
    Out0 : REAL;
    aX : ARRAY[1..1600] OF REAL;
    aMs : ARRAY[1..1600] OF DINT;
    aFl : ARRAY[1..1600] OF INT;
END_VAR
VAR_OUTPUT
    aOut : ARRAY[1..1600] OF REAL;
END_VAR
VAR
    C : FB_PLAINPID;
    F : FB_PLAINPID;
END_VAR
VAR_TEMP
    i : INT;
END_VAR
IF NOT Go THEN
    RETURN;
END_IF
C := F;
C(Pv := aX[1], Sp := 50.0, Bad := FALSE, Auto := FALSE, OutMan := Out0, Hold := Act = 0, Safe := 30.0, Cool := FALSE, Kp := Kp, Ti := Ti, Td := Td, Ts_ := 1.0);
FOR i := 1 TO N DO
    C(Pv := aX[i], Sp := 50.0, Bad := (aFl[i] AND 1) <> 0, Auto := (aFl[i] AND 2) <> 0 AND (aFl[i] AND 4) = 0, OutMan := 50.0, Ts_ := DINT_TO_REAL(aMs[i]) / 1000.0);
    aOut[i] := C.Out;
END_FOR
Go := FALSE;
END_FUNCTION_BLOCK

// GVL FreshP
{attribute 'qualified_only'}
VAR_GLOBAL
    MOld : OldMotor;
    VOld : OldValve;
    AOld : OldAnalog;
    COld : OldPid;
    MNew : LibMotor;
    VNew : LibValve;
    ANew : LibAnalog;
    CNew : LibPid;
END_VAR

// GVL Rig
{attribute 'qualified_only'}
{attribute 'symbol' := 'readwrite'}
VAR_GLOBAL
    ROld : FB_ROWS_Old;
    RNew : FB_ROWS_New;
    POld : ARRAY[1..4] OF FB_PLAY_Old;
    PNew : ARRAY[1..4] OF FB_PLAY_New;
    PPl : ARRAY[1..4] OF FB_PLAY_Plain;
END_VAR

PROGRAM PLC_PRG
VAR
    i : INT;
END_VAR
Rig.ROld();
Rig.RNew();
FOR i := 1 TO 4 DO
    Rig.POld[i]();
    Rig.PNew[i]();
    Rig.PPl[i]();
END_FOR
END_PROGRAM
