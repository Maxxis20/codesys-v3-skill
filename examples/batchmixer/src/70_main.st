// GVL G
{attribute 'qualified_only'}
{attribute 'symbol' := 'readwrite'}
VAR_GLOBAL
    Clock : FB_TIME;
    Pl : FB_PLANT;
    U : FB_UNIT;
    Wall : FB_WALL;
    nCycle : DINT;
    msCycle : DINT; // time that the last cycle took
    V : FB_VIEW;
    Trd : FB_BTREND;
    File : FB_REPFILE;
    Cold : BOOL; // everything as after the first download; the program clears it
END_VAR

// Wall clock: local time as text for reports, seconds for "how long was the controller off"
FUNCTION_BLOCK FB_WALL
VAR_OUTPUT
    Stamp : STRING(19); // 2026-12-25-23:10:11
    Secs : UDINT; // 0 = not known
END_VAR
VAR
    nUtc : DWORD;
    nLoc : DWORD;
    nRes : SysTimeRtc.RTS_IEC_RESULT;
    sDt : STRING(31);
END_VAR
nUtc := SysTimeRtc.SysTimeRtcGet(pResult := nRes);
IF nRes = 0 AND nUtc > 1700000000 THEN
    Secs := DWORD_TO_UDINT(nUtc);
    IF SysTimeRtc.SysTimeRtcConvertUtcToLocal(nUtc, nLoc) <> 0 THEN
        nLoc := nUtc;
    END_IF
    sDt := DT_TO_STRING(DWORD_TO_DT(nLoc)); // DT#2026-12-25-23:10:11
    Stamp := MID(sDt, 19, 4);
ELSE
    Secs := 0;
END_IF
END_FUNCTION_BLOCK

// GVL ChartStart
// never called and not served to clients: the charts as they are before their first call
{attribute 'qualified_only'}
VAR_GLOBAL
    Dose : SEQ_Dose;
    Temp : SEQ_Temp;
    Transfer : SEQ_Transfer;
    Cip : SEQ_Cip;
    Proc : SEQ_Proc;
END_VAR

// The unit with its plant model, for the pages; the test copies behind it
PROGRAM PLC_PRG
VAR
    tNow : TIME;
END_VAR
tNow := TIME();
G.nCycle := G.nCycle + 1;
IF G.Cold THEN
    G.Clock := VIRGIN.Clock;
    G.Pl := VIRGIN.Pl;
    G.U := VIRGIN.U;
    G.Cold := FALSE;
END_IF
G.Wall();
G.Clock();
WHILE G.Clock.Tick() DO
    G.Pl(Cmd := G.U.Cmd, TS := G.Clock.Tm.TS);
    G.U(F := G.Pl.F, Tm := G.Clock.Tm, Stamp := G.Wall.Stamp, Wall := G.Wall.Secs);
END_WHILE
G.V(U := G.U);
G.Trd(On := G.U.Proc.InBatch, tStart := G.U.Proc.Rep.tStart, MT := G.Clock.Tm.MT, Kg := G.U.Sc.Kg, T := G.U.Temp.T0, SpT := G.U.Temp.SpU);
G.File(Proc := G.U.Proc);
RIGCALL();
G.msCycle := TIME_TO_DINT(TIME() - tNow);
END_PROGRAM
