// Texts and helpers of the pages. The colours are in 05_data.st, from themes.json

FUNCTION F_PumpColor : INT
VAR_INPUT
    State : INT;
END_VAR
CASE State OF // numbers of themes.json: off, run, clean, wait, fault
    1: F_PumpColor := 9;
    2: F_PumpColor := 10;
    3: F_PumpColor := 11;
    4: F_PumpColor := 12;
ELSE
    F_PumpColor := 8;
END_CASE
END_FUNCTION

FUNCTION F_PumpText : STRING(40)
VAR_IN_OUT
    Pump : FB_Pump;
END_VAR
IF Pump.Blocked THEN
    F_PumpText := 'BLOCKED';
ELSIF Pump.ThermLock THEN
    F_PumpText := 'THERMAL LOCKOUT';
ELSIF Pump.DryLock THEN
    F_PumpText := 'DRY RUN, LOCKED';
ELSIF Pump.Fault THEN
    F_PumpText := SEL(Pump.FaultCode = 4, 'DRIVE FAULT', 'THERMAL TRIP');
ELSIF Pump.Busy THEN
    F_PumpText := SEL(Pump.Cmd.Rev, 'Cleaning', 'Cleaning, backwards');
ELSIF Pump.Run THEN
    F_PumpText := SEL(Pump.OpMode = 1, 'Running', 'Running, manual');
ELSIF Pump.OpMode = 0 THEN
    F_PumpText := 'Off';
ELSIF Pump.DryWait > 0.0 THEN
    F_PumpText := CONCAT(CONCAT('Dry run, waits ', DINT_TO_STRING(REAL_TO_DINT(Pump.Wait))), ' s');
ELSIF Pump.Wait > 0.0 THEN
    F_PumpText := CONCAT(CONCAT('Rests ', DINT_TO_STRING(REAL_TO_DINT(Pump.Wait))), ' s');
ELSIF Pump.OpMode = 1 THEN
    F_PumpText := 'Stopped, manual';
ELSE
    F_PumpText := 'Ready';
END_IF
END_FUNCTION

FUNCTION F_ModeText : STRING(8)
VAR_INPUT
    OpMode : INT;
END_VAR
CASE OpMode OF
    1: F_ModeText := 'Manual';
    2: F_ModeText := 'Auto';
ELSE
    F_ModeText := 'Off';
END_CASE
END_FUNCTION

// What the station does, the strongest first; Color: number of the colour behind the text
FUNCTION F_StationText : STRING(60)
VAR_IN_OUT
    Sta : FB_Station;
END_VAR
VAR_OUTPUT
    Color : INT;
END_VAR
Color := 13;
IF NOT Sta.SupplyOk THEN
    F_StationText := SEL(Sta.Io.Volt, 'NO SUPPLY: pumps stopped', 'Supply back: waits for 60 s without a break');
ELSIF Sta.OvfAct THEN
    F_StationText := 'OVERFLOW into the receiving water';
    Color := 12;
ELSIF Sta.Backup THEN
    F_StationText := 'FLOAT BACKUP: the floats run the pumps';
ELSIF Sta.Storm THEN
    F_StationText := 'STORM: all pumps at 100 %';
ELSIF Sta.Hold THEN
    F_StationText := 'HELD BACK: station downstream is full';
ELSE
    Color := 1;
    IF Sta.PumpDown THEN
        F_StationText := 'Daily pump-down to the snore level';
    ELSIF Sta.OnGen THEN
        F_StationText := 'On the generator';
        Color := 13;
    ELSIF Sta.Flushing THEN
        F_StationText := 'Flushing the rising main';
    ELSIF Sta.nRun > 0 THEN
        F_StationText := SEL(Sta.Full, 'Pumping, speed by level', 'Pumping at 100 %');
    ELSE
        F_StationText := 'Filling';
    END_IF
END_IF
END_FUNCTION

FUNCTION F_StationColor : INT
VAR_IN_OUT
    Sta : FB_Station;
END_VAR
VAR
    s1 : STRING(60);
END_VAR
s1 := F_StationText(Sta := Sta, Color => F_StationColor);
END_FUNCTION

// Pixels from the top of the well (3.0 m) down to a level; 180 pixels a metre
FUNCTION F_Down : INT
VAR_INPUT
    Lev : LREAL;
END_VAR
F_Down := LREAL_TO_INT((3.0 - LIMIT(0.0, Lev, 3.0)) * 180.0);
END_FUNCTION

// One line of an alarm list
TYPE ST_Line :
STRUCT
    Prio : INT; // 0 = empty
    Unack : BOOL;
    Act : BOOL;
    T : LREAL;
    Station : STRING(12);
    Text : STRING(48);
    Came : STRING(24);
END_STRUCT
END_TYPE

// The alarms of all stations: by priority, the newest first; one that went stays until it is acknowledged
FUNCTION_BLOCK FB_AlarmList
VAR_OUTPUT
    aLine : ARRAY[1..20] OF ST_Line;
    n : INT; // active
    nUnack : INT;
    Flash : BOOL; // 1 Hz
    Color : INT; // of the button: highest priority 1 red, 2 orange, 3 yellow; not acknowledged = flashes against the neutral colour
END_VAR
VAR
    aNew : ARRAY[1..21] OF ST_Line;
    rNew : ST_Line;
    tNow : TIME;
END_VAR
VAR_TEMP
    nSta : INT;
    i : INT;
    j : INT;
    nAct : INT;
    nUn : INT;
END_VAR
tNow := TIME();
Flash := (TIME_TO_DINT(tNow) / 500) MOD 2 = 0;
FOR j := 1 TO 21 DO
    aNew[j].Prio := 0;
END_FOR
nAct := 0;
nUn := 0;
FOR nSta := 1 TO Data.nStations DO
    FOR i := 1 TO 46 DO
        IF G.Sta[nSta].aAlm[i] OR G.Sta[nSta].aUn[i] THEN
            rNew.Prio := Data.AlmPrio[i];
            rNew.Act := G.Sta[nSta].aAlm[i];
            rNew.Unack := G.Sta[nSta].aUn[i];
            rNew.T := G.Sta[nSta].aT0[i];
            nAct := nAct + SEL(rNew.Act, 0, 1);
            nUn := nUn + SEL(rNew.Unack, 0, 1);
            Insert(nSta, Data.AlmText[i]);
        END_IF
    END_FOR
END_FOR
FOR nSta := 1 TO Data.nStations DO // stations that send nothing
    IF G.Link[nSta].Stale OR G.Link[nSta].Unack THEN
        rNew.Prio := 2;
        rNew.Act := G.Link[nSta].Stale;
        rNew.Unack := G.Link[nSta].Unack;
        rNew.T := G.Link[nSta].TStale;
        nAct := nAct + SEL(rNew.Act, 0, 1);
        nUn := nUn + SEL(rNew.Unack, 0, 1);
        Insert(nSta, 'No data from this station');
    END_IF
END_FOR
FOR j := 1 TO 20 DO
    aLine[j] := aNew[j];
END_FOR
n := nAct;
nUnack := nUn;
Color := SEL(aLine[1].Prio = 0 OR (nUn > 0 AND NOT Flash), 11 + aLine[1].Prio, 15);

METHOD PRIVATE Insert
VAR_INPUT
    nFrom : INT;
    sText : STRING(48);
END_VAR
VAR
    j : INT;
END_VAR
j := 20;
WHILE j >= 1 DO // from below
    IF aNew[j].Prio <> 0 AND (aNew[j].Prio < rNew.Prio OR aNew[j].Prio = rNew.Prio AND aNew[j].T >= rNew.T) THEN
        EXIT;
    END_IF
    aNew[j + 1] := aNew[j];
    j := j - 1;
END_WHILE
IF j < 20 THEN
    rNew.Station := Data.Cfg[nFrom].Name;
    rNew.Text := sText;
    rNew.Came := F_Clock(rNew.T);
    aNew[j + 1] := rNew;
END_IF
END_METHOD
END_FUNCTION_BLOCK
