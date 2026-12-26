// What a station sends to the overview and to the station above it
TYPE ST_Tlm :
STRUCT
    T : LREAL := -1.0; // sent at, plant time; below 0: never
    L : REAL;
    Flow : REAL;
    Press : REAL;
    Inflow : REAL;
    nRun : INT;
    aState : ARRAY[1..3] OF INT; // FB_Pump.State
    Text : STRING(60);
    Color : INT;
    nAlm : INT;
    nPrio : INT;
    WellFull : BOOL;
    Hold : BOOL;
    Today : ST_Day;
    Yesterday : ST_Day;
END_STRUCT
END_TYPE

// The telemetry of one station: sends on change and at least every 60 s; the receiver sees the age of what it has.
// Here a block inside one controller with a switch for the link. In a plant this is the place of MQTT or the controller's own network.
FUNCTION_BLOCK FB_Link
VAR_INPUT
    T : LREAL;
    OpAck : BOOL;
END_VAR
VAR_INPUT RETAIN
    Cut : BOOL; // the link is broken; a restart does not mend it
END_VAR
VAR_IN_OUT
    Sta : FB_Station;
END_VAR
VAR_OUTPUT
    Age : LREAL; // s
    nSent : DINT;
END_VAR
VAR_OUTPUT RETAIN
    Rx : ST_Tlm; // what the receiver has
    Stale : BOOL;
    Unack : BOOL;
    TStale : LREAL; // since
END_VAR
VAR
    x : ST_Tlm;
END_VAR
VAR_TEMP
    xNew : BOOL;
    i : INT;
    tT : LREAL; // the clock of this call, read once
    tAge : LREAL;
END_VAR
Rx.T := F_Fix(Rx.T, -1.0, 1.0E9, -1.0);
tT := F_Fix(T, 0.0, 1.0E9, MAX(Rx.T, 0.0));
x.L := Sta.L;
x.Flow := Sta.Flow;
x.nRun := Sta.nRun;
x.nAlm := Sta.nAlm;
x.nPrio := Sta.nPrio;
x.WellFull := Sta.WellFull;
x.Hold := Sta.Hold;
x.Color := F_StationColor(Sta);
xNew := tT - Rx.T >= C.tlm_heartbeat OR tT < Rx.T OR ABS(x.L - Rx.L) >= 0.02 OR ABS(x.Flow - Rx.Flow) >= 2.0 OR x.nRun <> Rx.nRun OR x.nAlm <> Rx.nAlm
    OR x.nPrio <> Rx.nPrio OR x.WellFull <> Rx.WellFull OR x.Hold <> Rx.Hold OR x.Color <> Rx.Color;
FOR i := 1 TO 3 DO
    x.aState[i] := Sta.P[i].State;
    xNew := xNew OR x.aState[i] <> Rx.aState[i];
END_FOR
IF xNew AND NOT Cut THEN
    x.T := tT;
    x.Press := Sta.Press;
    x.Inflow := Sta.Inflow;
    x.Text := F_StationText(Sta);
    x.Today := Sta.Today;
    x.Yesterday := Sta.Yesterday;
    Rx := x;
    nSent := nSent + 1;
END_IF
tAge := tT - F_Fix(Rx.T, -1.0, 1.0E9, -1.0);
Age := tAge;
IF tAge >= C.tlm_stale AND NOT Stale THEN
    Unack := TRUE;
    TStale := tT;
END_IF
Stale := tAge >= C.tlm_stale;
IF OpAck THEN
    OpAck := FALSE;
    Unack := FALSE;
END_IF
END_FUNCTION_BLOCK

// Curves of the last 24 h (a sample every 2 min) and of the last 30 days (capacity, at midnight). Take is called in every pass, the body once a cycle
FUNCTION_BLOCK FB_History
VAR_INPUT
    X0 : INT; // the drawing areas on the page: left edge, width, lower edge and height of the level, the flow and the capacity
    W : INT;
    YL : INT;
    HL : INT;
    YQ : INT;
    HQ : INT;
    YC : INT;
    HC : INT;
END_VAR
VAR_OUTPUT
    n : INT;
    nDays : INT;
    pLev : POINTER TO ARRAY[0..719] OF VisuElems.VisuElemBase.VisuStructPoint; // what the page draws
    pFlow : POINTER TO ARRAY[0..719] OF VisuElems.VisuElemBase.VisuStructPoint;
    pCap : ARRAY[1..3] OF POINTER TO ARRAY[0..29] OF VisuElems.VisuElemBase.VisuStructPoint;
    aCap : ARRAY[1..3, 0..29] OF REAL; // %, the oldest first
END_VAR
VAR
    aLev : ARRAY[0..719] OF REAL;
    aFlow : ARRAY[0..719] OF REAL;
    ptLev : ARRAY[0..719] OF VisuElems.VisuElemBase.VisuStructPoint;
    ptFlow : ARRAY[0..719] OF VisuElems.VisuElemBase.VisuStructPoint;
    ptCap : ARRAY[1..3] OF ARRAY[0..29] OF VisuElems.VisuElemBase.VisuStructPoint;
    i0 : INT; // the next to write
    tSum : LREAL;
    rSumQ : LREAL;
    xDraw : BOOL := TRUE;
END_VAR
VAR_TEMP
    i : INT;
    j : INT;
    k : INT;
    nPts : INT; // places in the lists: copies, checked once
    nD : INT;
    nTop : INT;
END_VAR
pLev := ADR(ptLev);
pFlow := ADR(ptFlow);
FOR i := 1 TO 3 DO
    pCap[i] := ADR(ptCap[i]);
END_FOR
nPts := LIMIT(0, n, 720);
nD := LIMIT(0, nDays, 30);
nTop := LIMIT(0, i0, 719);
IF xDraw THEN
    xDraw := FALSE;
    FOR i := 0 TO 719 DO // points that are not there yet lie on the newest one
        j := MIN(i, MAX(nPts - 1, 0));
        k := (nTop - nPts + j + 1440) MOD 720;
        ptLev[i].iX := X0 + DINT_TO_INT(INT_TO_DINT(720 - nPts + j) * W / 719);
        ptFlow[i].iX := ptLev[i].iX;
        ptLev[i].iY := YL - REAL_TO_INT(LIMIT(0.0, aLev[k], 3.0) / 3.0 * HL);
        ptFlow[i].iY := YQ - REAL_TO_INT(LIMIT(0.0, aFlow[k], 120.0) / 120.0 * HQ);
    END_FOR
    FOR j := 1 TO 3 DO
        FOR i := 0 TO 29 DO
            k := MIN(i, MAX(nD - 1, 0));
            WHILE k < nD - 1 AND aCap[j, k] <= 0.0 DO // no baseline yet on that day: the line starts later
                k := k + 1;
            END_WHILE
            ptCap[j][i].iX := X0 + (30 - nD + k) * W / 30;
            ptCap[j][i].iY := YC - REAL_TO_INT((LIMIT(60.0, aCap[j, k], 110.0) - 60.0) / 50.0 * HC);
            IF aCap[j, k] <= 0.0 THEN // never measured: only a dot in the corner
                ptCap[j][i].iX := X0 + W;
                ptCap[j][i].iY := YC;
            END_IF
        END_FOR
    END_FOR
END_IF

METHOD Take
VAR_INPUT
    TS : LREAL;
    L : REAL;
    Flow : REAL;
END_VAR
VAR
    k : INT;
END_VAR
tSum := F_Fix(tSum, 0.0, 1.0E3, 0.0) + TS;
rSumQ := F_Fix(rSumQ, -1.0E6, 1.0E6, 0.0) + Flow * TS;
k := LIMIT(0, i0, 719);
IF tSum >= 119.99 THEN
    aLev[k] := L;
    aFlow[k] := LREAL_TO_REAL(rSumQ / tSum);
    i0 := (k + 1) MOD 720;
    n := MIN(LIMIT(0, n, 720) + 1, 720);
    tSum := 0.0;
    rSumQ := 0.0;
    xDraw := TRUE;
END_IF
END_METHOD

METHOD TakeDay
VAR_INPUT
    c1 : REAL;
    c2 : REAL;
    c3 : REAL;
END_VAR
VAR
    i : INT;
    j : INT;
    nD : INT;
END_VAR
nD := LIMIT(0, nDays, 30);
IF nD = 30 THEN
    FOR j := 1 TO 3 DO
        FOR i := 0 TO 28 DO
            aCap[j, i] := aCap[j, i + 1];
        END_FOR
    END_FOR
ELSE
    nD := nD + 1;
END_IF
aCap[1, nD - 1] := c1;
aCap[2, nD - 1] := c2;
aCap[3, nD - 1] := c3;
FOR j := 1 TO 3 DO // while a new baseline is learnt the last value stays
    IF nD > 1 AND aCap[j, nD - 1] <= 0.0 THEN
        aCap[j, nD - 1] := aCap[j, nD - 2];
    END_IF
END_FOR
nDays := nD;
xDraw := TRUE;
END_METHOD
END_FUNCTION_BLOCK

// 'Day 1  09:14 to 10:17     63 min     40.9 m3'
FUNCTION F_OvfText : STRING(80)
VAR_INPUT
    Ovf : ST_Ovf;
END_VAR
VAR
    n : DINT;
END_VAR
IF Ovf.Dur <= 0.0 THEN
    F_OvfText := '';
    RETURN;
END_IF
F_OvfText := CONCAT(CONCAT(F_Clock(Ovf.T0), ' to '), CONCAT(RIGHT(F_Clock(Ovf.T0 + Ovf.Dur), 5), '     '));
IF Ovf.Dur < 120.0 THEN
    F_OvfText := CONCAT(F_OvfText, CONCAT(DINT_TO_STRING(LREAL_TO_DINT(Ovf.Dur)), ' s     '));
ELSE
    F_OvfText := CONCAT(F_OvfText, CONCAT(DINT_TO_STRING(LREAL_TO_DINT(Ovf.Dur / 60.0)), ' min     '));
END_IF
n := LREAL_TO_DINT(Ovf.M3 * 10.0);
F_OvfText := CONCAT(F_OvfText, CONCAT(CONCAT(DINT_TO_STRING(n / 10), '.'), CONCAT(DINT_TO_STRING(n MOD 10), SEL(Ovf.NoVol, ' m3', ' m3, not complete'))));
END_FUNCTION
