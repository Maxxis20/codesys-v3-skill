// Test bench: the level loop of the demo twice, tank, outlet valve and controller. In the first one the open limit switch of XV01 is wrong for nWrong
// calls after 2400 s, in the second never. 1200 s after it, in calls of 0.1 s, as fast as the PLC can. What tracks LIC01 comes from devices.json, over LicTrk
FUNCTION_BLOCK FB_TRKLOOP
VAR_INPUT
    Wrong : BOOL;
    Open : BOOL := TRUE; // XV01 commanded open
END_VAR
VAR_OUTPUT
    Out : REAL; // of the controller, %
    Lvl : REAL; // %
    Fault : BOOL; // of the valve
END_VAR
VAR
    Tank : FB_TANK;
    XV01 : LibValve;
    Pid : LibPid := (Dir := TRUE, OpSp := 50.0, Kp := 2.0, Ti := 120.0, OpMode := 2);
END_VAR
Tank(PumpQ := Open, XvQ := XV01.Out, FcvCmd := Pid.Out, TS := 0.1);
XV01(AutoCmd := Open, ZSO := Tank.Zso AND NOT Wrong, ZSC := Tank.Zsc, TS := 0.1);
Pid(Pv := Tank.LvlPct, TrkOn := LicTrk(XV01 := XV01), TrkVal := 0.0, TS := 0.1);
Out := Pid.Out;
Lvl := Tank.LvlPct;
Fault := XV01.Fault;
END_FUNCTION_BLOCK

FUNCTION_BLOCK FB_TRK
VAR_INPUT
    Go : BOOL; // starts; the block clears it
    nWrong : INT; // calls
    Shut : BOOL; // instead: both valves commanded shut for 600 s, then open
END_VAR
VAR_OUTPUT
    Busy : BOOL;
    OutBefore : REAL;
    LvlBefore : REAL;
    Diff : REAL; // largest difference of the two outputs, %
    DiffUp : REAL; // most that the output of the block stood above the other one, %
    DiffDn : REAL; // most below it, a negative number
    LvlDiff : REAL; // of the two levels, %
    LvlUp : REAL; // most that the level of the block stood above the other one, %
    LvlDn : REAL; // most below it, a negative number
    OffTime : REAL; // seconds with more than 1 % between the outputs
    OutShut : REAL; // largest output from 1 s after the command to shut until the command to open
    LvlMax : REAL; // after the command to open
    Fault : BOOL; // of the valve with the wrong switch
END_VAR
VAR
    A : FB_TRKLOOP;
    B : FB_TRKLOOP;
    n : DINT;
END_VAR
VAR_TEMP
    k : INT;
    xEvt : BOOL;
    rAbs : REAL;
END_VAR
IF Go THEN
    Go := FALSE;
    Busy := TRUE;
    n := 0;
    Diff := 0.0;
    DiffUp := 0.0;
    DiffDn := 0.0;
    LvlDiff := 0.0;
    LvlUp := 0.0;
    LvlDn := 0.0;
    OffTime := 0.0;
    OutShut := 0.0;
    LvlMax := 0.0;
    Fault := FALSE;
END_IF
IF NOT Busy THEN
    RETURN;
END_IF
FOR k := 1 TO 150 DO
    n := n + 1;
    xEvt := n > 24000 AND n <= 24000 + SEL(Shut, INT_TO_DINT(nWrong), 6000);
    A(Wrong := xEvt AND NOT Shut, Open := NOT (xEvt AND Shut));
    B(Wrong := FALSE, Open := NOT (xEvt AND Shut));
    IF n = 24000 THEN
        OutBefore := B.Out;
        LvlBefore := B.Lvl;
    ELSIF n > 24000 THEN
        rAbs := ABS(A.Out - B.Out);
        Diff := MAX(Diff, rAbs);
        DiffUp := MAX(DiffUp, A.Out - B.Out);
        DiffDn := MIN(DiffDn, A.Out - B.Out);
        LvlDiff := MAX(LvlDiff, ABS(A.Lvl - B.Lvl));
        LvlUp := MAX(LvlUp, A.Lvl - B.Lvl);
        LvlDn := MIN(LvlDn, A.Lvl - B.Lvl);
        IF rAbs > 1.0 THEN
            OffTime := OffTime + 0.1;
        END_IF
        Fault := Fault OR A.Fault;
        IF Shut AND xEvt AND n > 24010 THEN
            OutShut := MAX(OutShut, A.Out);
        ELSIF Shut AND NOT xEvt THEN
            LvlMax := MAX(LvlMax, A.Lvl);
        END_IF
    END_IF
    IF n >= 42000 THEN
        Busy := FALSE;
        RETURN;
    END_IF
END_FOR
END_FUNCTION_BLOCK

// GVL Trk
{attribute 'qualified_only'}
{attribute 'symbol' := 'readwrite'}
VAR_GLOBAL
    T : ARRAY[1..4] OF FB_TRK; // they run at the same time
END_VAR
