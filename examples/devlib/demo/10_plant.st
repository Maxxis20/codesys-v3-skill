// A REAL that is no number, for the test devices
FUNCTION F_NAN : REAL
VAR
    n : DWORD := DWORD#16#7FC00000;
    p : POINTER TO REAL;
END_VAR
p := ADR(n);
F_NAN := p^;
END_FUNCTION

// Seconds since the last call, at most 0.5 (the largest step of the plant model)
FUNCTION_BLOCK FB_CLOCK
VAR_OUTPUT
    TS : REAL;
END_VAR
VAR
    tNow : TIME;
    tOld : TIME;
    xInit : BOOL;
END_VAR
tNow := TIME();
TS := SEL(xInit, 0.0, MIN(TIME_TO_REAL(tNow - tOld) / 1000.0, 0.5));
tOld := tNow;
xInit := TRUE;
END_FUNCTION_BLOCK

// Plant model: tank T01 (0.5 m2, 2.0 m), feed pump P01 (4.0 l/s), outlet valve XV01 (stem 8 s) and control valve FCV01 (10 %/s)
// in series. dh/dt = (Qin - Qout) / 1000 / 0.5;  Qout = 8.0 x FCV x XV x sqrt(h / 2.0).
FUNCTION_BLOCK FB_TANK
VAR_INPUT
    PumpQ : BOOL; // contactor of P01
    XvQ : BOOL; // solenoid of XV01, energised = open
    FcvCmd : REAL; // %
    Supply : BOOL := TRUE;
    HkFbBlk : BOOL; // hooks: running feedback blocked
    HkFbStk : BOOL; // running feedback stuck at 1
    HkOvl : BOOL; // overload relay tripped
    HkXvStk : BOOL; // XV01 stuck
    HkLshh : BOOL; // LSHH01 trips
    HkWire : BOOL; // LT01 wire break
    TS : REAL;
END_VAR
VAR_OUTPUT
    RunFb : BOOL;
    OvlOk : BOOL := TRUE;
    Zso : BOOL;
    Zsc : BOOL := TRUE;
    LtMa : REAL := 4.0;
    LshhOk : BOOL := TRUE; // level below 95 %
    LvlPct : REAL;
    Qin : REAL; // l/s
    Qout : REAL;
    XvPos : REAL; // %
    FcvPos : REAL;
    PumpOn : BOOL;
END_VAR
VAR
    Lvl : LREAL; // m
    rT : REAL;
    xQ : BOOL;
    xRun : BOOL;
END_VAR
// the pump turns 1.0 s after its contactor, both ways
IF PumpQ <> xQ THEN
    xQ := PumpQ;
    rT := 0.0;
END_IF
rT := MIN(rT + TS, 10.0);
IF rT >= 0.999 THEN
    xRun := xQ;
END_IF
PumpOn := xRun AND NOT HkOvl;
RunFb := (PumpOn AND NOT HkFbBlk) OR HkFbStk;
OvlOk := NOT HkOvl;
IF NOT HkXvStk THEN
    XvPos := LIMIT(0.0, XvPos + SEL(XvQ, -12.5, 12.5) * TS, 100.0);
END_IF
Zso := XvPos > 95.0;
Zsc := XvPos < 5.0;
FcvPos := LIMIT(FcvPos - 10.0 * TS, LIMIT(0.0, FcvCmd, 100.0), FcvPos + 10.0 * TS);
Qin := SEL(PumpOn AND Supply, 0.0, 4.0);
Qout := 8.0 * FcvPos / 100.0 * XvPos / 100.0 * LREAL_TO_REAL(SQRT(MAX(Lvl, 0.0) / 2.0));
Lvl := LIMIT(0.0, Lvl + (Qin - Qout) / 500.0 * TS, 2.0);
LvlPct := LREAL_TO_REAL(Lvl * 50.0);
LtMa := SEL(HkWire, 4.0 + 8.0 * LREAL_TO_REAL(Lvl), 0.0);
LshhOk := Lvl < 1.9 AND NOT HkLshh;
END_FUNCTION_BLOCK

// One line of the alarm list
TYPE ST_Alarm :
STRUCT
    Tag : STRING(12);
    Text : STRING(60);
    Prio : INT; // 1 high, 2 medium, 3 low; 0 = empty line
    Unack : BOOL;
    Act : BOOL; // FALSE: gone, but nobody has acknowledged it
END_STRUCT
END_TYPE

// The alarm list of the page: Clear(), Report() for every alarm in every cycle, then the call sorts. In the list is what is active or not acknowledged: not acknowledged first, then priority.
FUNCTION_BLOCK FB_ALARMS
VAR_OUTPUT
    nCount : INT; // active alarms
    nUnack : INT;
    Flash : BOOL; // 1 Hz, for what is not acknowledged
    nPrio : INT; // the highest priority that is active, 0 = none
    aLine : ARRAY[1..6] OF ST_Alarm;
END_VAR
VAR
    aAll : ARRAY[1..64] OF ST_Alarm;
    stNone : ST_Alarm;
    n : INT;
    nCall : INT; // the reports of this cycle; each alarm has its own place, for the calls always come in the same order
    aKeep : ARRAY[1..64] OF BOOL; // came, and not acknowledged since
END_VAR
VAR_TEMP // what counts through a list is no variable that a client can write
    nNow : INT;
    i : INT;
    k : INT;
    nKey : INT;
END_VAR
nNow := LIMIT(0, n, 64);
Flash := TIME_TO_UDINT(TIME()) MOD 1000 < 500;
nCount := 0;
nUnack := 0;
nPrio := 0;
k := 0;
FOR nKey := 1 TO 6 DO // 1..3 not acknowledged by priority, 4..6 acknowledged
    FOR i := 1 TO nNow DO
        IF aAll[i].Prio + SEL(aAll[i].Unack, 3, 0) = nKey THEN
            IF aAll[i].Act THEN
                nCount := nCount + 1;
            END_IF
            IF nKey <= 3 THEN
                nUnack := nUnack + 1;
            END_IF
            IF aAll[i].Act AND (nPrio = 0 OR aAll[i].Prio < nPrio) THEN
                nPrio := aAll[i].Prio;
            END_IF
            IF k < 6 THEN
                k := k + 1;
                aLine[k] := aAll[i];
            END_IF
        END_IF
    END_FOR
END_FOR
FOR i := k + 1 TO 6 DO
    aLine[i] := stNone;
END_FOR
METHOD Clear
n := 0;
nCall := 0;
END_METHOD
METHOD Report
VAR_INPUT
    Act : BOOL;
    Unack : BOOL;
    Prio : INT;
    Tag : STRING(12);
    Text : STRING(60);
END_VAR
VAR
    k : INT; // the place in the list, read once: n can be written by a client
    m : INT;
    xShow : BOOL;
END_VAR
m := LIMIT(0, nCall, 63) + 1;
nCall := m;
aKeep[m] := Unack AND (Act OR aKeep[m]);
xShow := Act OR aKeep[m];
k := LIMIT(0, n, 64) + 1;
IF xShow AND k <= 64 THEN
    n := k;
    aAll[k].Tag := Tag;
    aAll[k].Text := Text;
    aAll[k].Prio := Prio;
    aAll[k].Unack := Unack;
    aAll[k].Act := Act;
END_IF
END_METHOD
END_FUNCTION_BLOCK
