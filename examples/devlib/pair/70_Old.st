// One row: a block of version Old in calls that are made by hand. Task ms between two calls; Miss calls are left out behind call 0, the first one with the cause. THit: true seconds from call 0 to what is waited for, -1 none
FUNCTION_BLOCK FB_ROWS_Old
VAR_INPUT
    Go : BOOL;
    Kase : INT;
    Task : DINT := 1000;
    Miss : INT;
    Par : REAL;
    Par2 : INT;
END_VAR
VAR_OUTPUT
    THit : REAL;
    R1 : REAL;
    R2 : REAL;
    R3 : REAL;
END_VAR
VAR
    M : OldMotor;
    V : OldValve;
    A : OldAnalog;
    C : OldPid;
END_VAR
VAR_TEMP
    k : INT;
    n0 : INT;
    ms : DINT;
    since : DINT;
    tSum : DINT;
    x : BOOL;
    hit : BOOL;
    pF : POINTER TO BOOL;
    pMT : POINTER TO CycleFull;
    pVT : POINTER TO CycleFull;
    pAT : POINTER TO CycleFull;
    pCT : POINTER TO CycleFull;
    pNow : POINTER TO CycleFull;
    pT : POINTER TO TIME;
    pL : POINTER TO LREAL;
    pB : POINTER TO LWORD;
    r0 : REAL;
END_VAR
IF NOT Go THEN
    RETURN;
END_IF
M := FreshP.MOld;
V := FreshP.VOld;
A := FreshP.AOld;
C := FreshP.COld;
THit := -1.0;
R1 := 0.0;
R2 := 0.0;
R3 := 0.0;
pMT := ADR(M.fbTs);
pVT := ADR(V.fbTs);
pAT := ADR(A.fbTs);
pCT := ADR(C.fbTs);
M.OpMode := 2;
M.MaxStarts := 0;
V.OpMode := 2;
A.FiltT := 0.0;
C.SpRate := 0.0;
C.SpLo := 0.0;
C.SpHi := 100.0;
C.OpMode := 1;
C.OpOut := 50.0;
C.OpSp := 50.0;
n0 := -40;
tSum := 0;
since := Task;
FOR k := n0 TO SEL(Task < 500, 200, 700) DO
    IF k > 0 AND k <= Miss THEN
        since := since + Task;
        tSum := tSum + Task;
        CONTINUE;
    END_IF
    ms := since;
    IF Kase = 25 THEN // jitter
        ms := Task + SEL(k MOD 2 = 0, DINT#5, DINT#-5);
        IF Par2 > 0 THEN // two calls late, one early
            ms := Task + SEL((k + 60) MOD 3 = 2, INT_TO_DINT(Par2), -2 * INT_TO_DINT(Par2));
        END_IF
    END_IF
    since := Task;
    IF k > 0 THEN
        tSum := tSum + Task;
    END_IF
    x := k >= 0;
    IF k > n0 THEN
        pT := ADR(pMT^.tOld);
        pT^ := TIME() - DINT_TO_TIME(ms);
        pT := ADR(pVT^.tOld);
        pT^ := TIME() - DINT_TO_TIME(ms);
        pT := ADR(pAT^.tOld);
        pT^ := TIME() - DINT_TO_TIME(ms);
        pT := ADR(pCT^.tOld);
        pT^ := TIME() - DINT_TO_TIME(ms);
    END_IF
    hit := FALSE;
    CASE Kase OF
        1: // no feedback behind a start
            M(AutoCmd := k >= -1, RunFb := FALSE, OvlOk := TRUE, TS := 0.0);
            hit := M.Fault;
            R1 := M.FaultCode;
        2: // feedback without a command
            M(AutoCmd := FALSE, RunFb := x, OvlOk := TRUE, TS := 0.0);
            hit := M.Fault;
            R1 := M.FaultCode;
        3: // feedback lost
            M(AutoCmd := TRUE, RunFb := M.Out AND NOT x, OvlOk := TRUE, TS := 0.0);
            hit := M.Fault;
            R1 := M.FaultCode;
        4: // the feedback of a start stands
            M(AutoCmd := k >= -3, RunFb := x, OvlOk := TRUE, TS := 0.0);
            pF := ADR(M.xSeen);
            hit := pF^;
        5: // valve, travel
            V(AutoCmd := k >= -1, ZSO := FALSE, ZSC := k < 0, TS := 0.0);
            hit := V.Fault;
            R1 := V.FaultCode;
        6: // end position left
            V(AutoCmd := TRUE, ZSO := k > -35 AND NOT x, ZSC := FALSE, TS := 0.0);
            hit := V.Fault;
            R1 := V.FaultCode;
        7: // both limits
            V(AutoCmd := TRUE, ZSO := k > -35, ZSC := x, TS := 0.0);
            hit := V.Fault;
            R1 := V.FaultCode;
        8: // the end position stands
            V(AutoCmd := k >= -3, ZSO := x, ZSC := k < -3, TS := 0.0);
            pF := ADR(V.xReached);
            hit := x AND pF^;
        9: // HH
            A(Raw := SEL(k >= -1, REAL#12.0, REAL#18.56), TS := 0.0);
            hit := A.HH;
        10: // H
            A(Raw := SEL(k >= -1, REAL#12.0, REAL#17.12), TS := 0.0);
            hit := A.H;
        11: // Bad comes
            A(Raw := SEL(x, REAL#12.0, REAL#0.0), TS := 0.0);
            hit := A.Bad;
        12: // and goes
            A(Raw := SEL(k >= -20 AND NOT x, REAL#12.0, REAL#0.0), TS := 0.0);
            hit := x AND NOT A.Bad;
        13: // deviation alarm
            C.OpMode := 2;
            C.Kp := 0.0;
            C(Pv := SEL(x, REAL#50.0, REAL#80.0), PvBad := FALSE, TrkOn := FALSE, Sim := FALSE, TS := 0.0);
            hit := C.AlmDev;
        14: // T1 end position left, away in the call behind the missing ones
            V(AutoCmd := TRUE, ZSO := k > -35 AND (NOT x OR k = Miss + 1), ZSC := FALSE, TS := 0.0);
            hit := V.Fault;
        15: // T1 the same with H, one value later than the signal
            A(Raw := SEL(k >= -1, REAL#12.0, REAL#17.12), TS := 0.0);
            hit := A.H;
        16: // T2 run time of 50 calls, s
            M(AutoCmd := TRUE, RunFb := M.Out, OvlOk := TRUE, TS := 0.0);
            IF k = 0 THEN
                r0 := M.RunHrs;
            END_IF
            hit := k = 50;
            R1 := (M.RunHrs - r0) * 3600.0;
        17: // T3 start limit: from the start on until the next one is allowed
            M.MaxStarts := 1;
            M.StartWin := 60.0;
            M(AutoCmd := k >= 0 AND k <= 3, RunFb := M.Out, OvlOk := TRUE, TS := 0.0);
            hit := k > 3 AND NOT M.StartInh;
        18: // T4 the feedback comes Par2 calls behind the stop: counted?
            M(AutoCmd := k = -1, RunFb := k >= Par2 - 1 AND k < Par2 + 1 AND k >= 0, OvlOk := TRUE, TS := 0.0);
            hit := k = 60;
            R1 := DINT_TO_REAL(M.Starts);
        19: // T5 motor in Sim
            M(AutoCmd := k >= -1, RunFb := FALSE, OvlOk := TRUE, Sim := TRUE, TS := 0.0);
            hit := x AND M.Running;
        20: // T5 valve in Sim
            V(AutoCmd := k >= -1, ZSO := FALSE, ZSC := FALSE, Sim := TRUE, TS := 0.0);
            hit := x AND V.Opened;
        21: // T6 filter: 63.2 % of a step of the middle value; R1 the calls with it
            A.FiltT := 10.0;
            A(Raw := SEL(k >= -1, REAL#4.0, REAL#20.0), TS := 0.0);
            hit := A.Pv >= 63.2;
            R1 := R1 + BOOL_TO_INT(x);
        22: // T7 StartT behind a fault
            A.StartT := Par;
            A(Raw := SEL(k >= -20 AND NOT x, REAL#12.0, REAL#0.0), TS := 0.0);
            hit := k > 1 AND NOT A.Starting AND NOT A.Bad;
        23: // T8 ramp: the way of the set value in the call behind the missing ones, and in five calls more
            C.OpMode := 2;
            C.SpRate := 60.0;
            IF k = 0 THEN
                C.OpSp := 90.0;
            END_IF
            IF k = Miss + 1 THEN
                r0 := C.Sp;
            END_IF
            C(Pv := 50.0, PvBad := FALSE, TrkOn := FALSE, Sim := FALSE, TS := 0.0);
            IF k = Miss + 1 THEN
                R1 := C.Sp - r0;
            END_IF
            hit := k = Miss + 6;
            R2 := C.Sp - r0;
        24: // T10 ParLim in the call behind the missing one, before it and after it
            M.FbLoss := Par;
            M(AutoCmd := TRUE, RunFb := M.Out, OvlOk := TRUE, TS := 0.0);
            IF k = 0 THEN
                R1 := BOOL_TO_INT(M.ParLim);
            ELSIF k = Miss + 1 THEN
                R2 := BOOL_TO_INT(M.ParLim);
            ELSIF k > Miss + 1 AND k < 40 THEN
                R3 := R3 + BOOL_TO_INT(M.ParLim);
            END_IF
        25: // T10 a steady task whose calls come 5 ms early and late: calls with ParLim of 100, motor, valve and measurement
            M.FbLoss := Par;
            A.BadDly := Par;
            M(AutoCmd := TRUE, RunFb := M.Out, OvlOk := TRUE, TS := 0.0);
            A(Raw := 12.0, TS := 0.0);
            V.TravTime := Par;
            V(AutoCmd := TRUE, ZSO := k > -39, ZSC := FALSE, TS := 0.0);
            IF k >= 0 AND k < 100 THEN
                R1 := R1 + BOOL_TO_INT(M.ParLim);
                R2 := R2 + BOOL_TO_INT(A.ParLim);
                R3 := R3 + BOOL_TO_INT(V.ParLim);
            END_IF
        26: // T9 Sim of the controller: how far the simulated value goes past the output
            C.OpOut := SEL(x, REAL#50.0, REAL#100.0);
            C.Dir := FALSE;
            C(Pv := 0.0, PvBad := FALSE, TrkOn := FALSE, Sim := TRUE, TS := 0.0);
            R1 := MAX(R1, C.PvUsed);
        27: // T11 one write into the memory of the step just before call 0: Par2 1..3 TS 1E9, -1, no number; 4..6 tStep 0, 1 ms, 1 h; 7..9 tStep2 the same. A healthy plant in all four
            IF k = 0 THEN
                r0 := M.RunHrs;
                FOR ms := 1 TO 4 DO
                    pNow := pMT;
                    IF ms = 2 THEN
                        pNow := pVT;
                    ELSIF ms = 3 THEN
                        pNow := pAT;
                    ELSIF ms = 4 THEN
                        pNow := pCT;
                    END_IF
                    IF Par2 <= 3 THEN
                        pL := ADR(pNow^.TS);
                        pL^ := SEL(Par2 = 1, LREAL#-1.0, LREAL#1.0E9);
                        IF Par2 = 3 THEN
                            pB := ADR(pNow^.TS);
                            pB^ := LWORD#16#7FF8000000000000;
                        END_IF
                    ELSE
                        pT := ADR(pNow^.tStep);
                        IF Par2 >= 7 THEN
                            pT := ADR(pNow^.tStep2);
                        END_IF
                        CASE (Par2 - 4) MOD 3 OF
                            0:
                                pT^ := T#0S;
                            1:
                                pT^ := T#1MS;
                            2:
                                pT^ := T#1H;
                        END_CASE
                    END_IF
                END_FOR
            END_IF
            M(AutoCmd := TRUE, RunFb := M.Out, OvlOk := TRUE, TS := 0.0);
            V(AutoCmd := TRUE, ZSO := k > -35, ZSC := FALSE, TS := 0.0);
            A(Raw := 12.0, TS := 0.0);
            C.OpMode := 2;
            C.Kp := 1.0;
            C.Ti := 100.0;
            C.DevLim := 90.0;
            C(Pv := 51.0, PvBad := FALSE, TrkOn := FALSE, Sim := FALSE, TS := 0.0);
            IF k = -1 THEN
                R2 := C.Out;
            ELSIF k = 0 THEN
                R1 := (M.RunHrs - r0) * 3600.0;
                R2 := C.Out - R2;
            END_IF
            IF x THEN
                R3 := R3 + BOOL_TO_INT(M.Fault OR V.Fault OR A.Bad OR A.HH OR A.LL OR A.H OR A.L OR C.AlmDev OR M.ParLim OR V.ParLim OR A.ParLim OR C.ParLim);
            END_IF
    END_CASE
    IF hit AND x THEN
        THit := DINT_TO_REAL(tSum) / 1000.0;
        EXIT;
    END_IF
END_FOR
Go := FALSE;
END_FUNCTION_BLOCK

// The calls of the port, one by one: LibAnalog and LibPid of version Old. A call whose measured step is not the wanted one (the clock moved on between two lines) is taken back and made again
FUNCTION_BLOCK FB_PLAY_Old
VAR_INPUT
    Go : BOOL;
    N : INT;
    Front : BOOL;
    FiltT : REAL;
    StartT : REAL;
    Kp : REAL;
    Ti : REAL;
    Td : REAL;
    Act : INT;
    Out0 : REAL;
    aX : ARRAY[1..1600] OF REAL;
    aMs : ARRAY[1..1600] OF DINT;
    aFl : ARRAY[1..1600] OF INT; // 1 bad, 2 Auto, 4 tracking
END_VAR
VAR_OUTPUT
    aOut : ARRAY[1..1600] OF REAL;
    nBack : DINT;
    nLost : INT; // calls that were not right after 50 tries
END_VAR
VAR
    A : OldAnalog;
    C : OldPid;
    A0 : OldAnalog;
    C0 : OldPid;
    i : INT;
END_VAR
VAR_TEMP
    k : INT;
    j : INT;
    pR : POINTER TO REAL;
    pA : POINTER TO CycleFull;
    pC : POINTER TO CycleFull;
    pT : POINTER TO TIME;
    xBad : BOOL;
    rPv : REAL;
END_VAR
IF NOT Go THEN
    i := 0;
    RETURN;
END_IF
pA := ADR(A.fbTs);
pC := ADR(C.fbTs);
IF i = 0 THEN
    A := FreshP.AOld;
    C := FreshP.COld;
    nBack := 0;
    nLost := 0;
    pR := ADR(C.rLast);
    pR^ := Out0;
    pR := ADR(C.rLast2);
    pR^ := Out0;
    pR := ADR(C.rLast3);
    pR^ := Out0;
END_IF
A.FiltT := FiltT;
A.StartT := StartT;
A.LimHH := 200.0;
A.LimH := 200.0;
A.LimL := -200.0;
A.LimLL := -200.0;
C.Kp := Kp;
C.Ti := Ti;
C.Td := Td;
C.Dir := FALSE;
C.SpLo := 0.0;
C.SpHi := 100.0;
C.SpRate := 0.0;
C.OpSp := 50.0;
C.BadAct := Act;
C.SafeOut := 30.0;
FOR k := 1 TO 150 DO
    i := i + 1;
    xBad := (aFl[i] AND 1) <> 0;
    rPv := aX[i];
    IF Front THEN
        A0 := A;
        FOR j := 1 TO 50 DO
            IF i > 1 THEN
                pT := ADR(pA^.tOld);
                pT^ := TIME() - DINT_TO_TIME(aMs[i]);
            END_IF
            A(Raw := SEL(xBad, 4.0 + rPv * 0.16, REAL#0.0), TS := 0.0);
            pT := ADR(pA^.tStep);
            IF i = 1 OR TIME_TO_DINT(pT^) = aMs[i] THEN
                EXIT;
            END_IF
            A := A0;
            nBack := nBack + 1;
        END_FOR
        nLost := nLost + BOOL_TO_INT(j > 50);
        rPv := A.Pv;
        xBad := A.Bad;
    END_IF
    C0 := C;
    FOR j := 1 TO 50 DO
        IF i > 1 THEN
            pT := ADR(pC^.tOld);
            pT^ := TIME() - DINT_TO_TIME(aMs[i]);
        END_IF
        C.OpMode := SEL((aFl[i] AND 2) <> 0, 1, 2);
        IF C.OpMode = 1 THEN
            C.OpOut := 50.0;
        END_IF
        C(Pv := rPv, PvBad := xBad, PvStart := Front AND A.Starting, TrkOn := (aFl[i] AND 4) <> 0, TrkVal := 50.0, Sim := FALSE, TS := 0.0);
        pT := ADR(pC^.tStep);
        IF i = 1 OR TIME_TO_DINT(pT^) = aMs[i] THEN
            EXIT;
        END_IF
        C := C0;
        nBack := nBack + 1;
    END_FOR
    nLost := nLost + BOOL_TO_INT(j > 50);
    aOut[i] := C.Out;
    IF i >= N THEN
        Go := FALSE;
        i := 0;
        RETURN;
    END_IF
END_FOR
END_FUNCTION_BLOCK
