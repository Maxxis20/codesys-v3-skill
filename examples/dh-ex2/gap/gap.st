// Test bench: a client writes "no number" into the inputs while the controllers work. DH_ALL is the program of gen.py under another name (gap.sh); here it runs many
// times in each task cycle, so that most writes fall into a pass. Counted are the passes after which one of the three controllers was disturbed.
// GVL B
{attribute 'qualified_only'}
VAR_GLOBAL
    {attribute 'symbol' := 'readwrite'}
    xCount : BOOL;
    {attribute 'symbol' := 'readwrite'}
    N : DINT := 8000;
    {attribute 'symbol' := 'readwrite'}
    nNan : UDINT; // an output is no number
    {attribute 'symbol' := 'readwrite'}
    nJump : UDINT; // an output moved by more than 3 in one pass (a valve steps by up to 1.25 at the edge of the dead band)
    {attribute 'symbol' := 'readwrite'}
    nAlarm : UDINT; // a standing temperature alarm or the summer stop went away, or a sensor alarm came
    {attribute 'symbol' := 'readwrite'}
    tUsed : LREAL; // ms, time of the passes in one cycle
END_VAR

FUNCTION F_IsNum : BOOL
VAR_INPUT
    pVal : POINTER TO DWORD;
END_VAR
F_IsNum := (pVal^ AND DWORD#16#7F800000) <> DWORD#16#7F800000;
END_FUNCTION

PROGRAM PLC_PRG
VAR
    i : DINT;
    j : INT;
    k : INT;
    a : ARRAY[1..3, 1..4] OF REAL;
    aOld : ARRAY[1..3, 1..4] OF REAL;
    t0 : LTIME;
END_VAR
t0 := LTIME();
FOR i := 1 TO B.N DO
    DH_ALL();
    a[1, 1] := G.DhSt.TE2B_F;
    a[1, 2] := G.DhSt.HEAT_SP;
    a[1, 3] := G.DhSt.TV1;
    a[1, 4] := G.DhSt.TV2;
    a[2, 1] := G.DhFbd.TE2B_F;
    a[2, 2] := G.DhFbd.HEAT_SP;
    a[2, 3] := G.DhFbd.TV1;
    a[2, 4] := G.DhFbd.TV2;
    a[3, 1] := G.DhLd.TE2B_F;
    a[3, 2] := G.DhLd.HEAT_SP;
    a[3, 3] := G.DhLd.TV1;
    a[3, 4] := G.DhLd.TV2;
    FOR j := 1 TO 3 DO
        FOR k := 1 TO 4 DO
            IF NOT F_IsNum(ADR(a[j, k])) THEN
                B.nNan := B.nNan + 1;
            ELSE
                IF B.xCount AND ABS(a[j, k] - aOld[j, k]) > 3.0 THEN
                    B.nJump := B.nJump + 1;
                END_IF
                aOld[j, k] := a[j, k];
            END_IF
        END_FOR
    END_FOR
    IF B.xCount THEN
        IF NOT (G.DhSt.DHW_TEMP_ALM AND G.DhFbd.DHW_TEMP_ALM AND G.DhLd.DHW_TEMP_ALM AND G.DhSt.HEAT_TEMP_ALM AND G.DhFbd.HEAT_TEMP_ALM AND G.DhLd.HEAT_TEMP_ALM)
            OR G.DhSt.TE2B_FAULT OR G.DhFbd.TE2B_FAULT OR G.DhLd.TE2B_FAULT THEN
            B.nAlarm := B.nAlarm + 1;
        END_IF
    END_IF
END_FOR
B.tUsed := LTIME_TO_LREAL(LTIME() - t0) / 1.0E6;
END_PROGRAM
