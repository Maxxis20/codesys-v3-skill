// Test bench: the loops of the examples behind a LibAnalog, each three times with a process of its own. 1: LibAnalog, and the reading may be wrong for some calls. 2: the same without the wrong
// reading, the twin. 3: the wrong reading again, but the plain first-order filter in front, as LibAnalog had it up to 1.0.11. All three have a LibPid behind. Calls of 0.1 s, 300 in each cycle of the PLC.
// The event is in call 3000. Plants: 1 tank and LIC01 of this demo, 2 a well of the example pumpstn, 3 the vessel of batchmixer (FiltT 0)
FUNCTION_BLOCK FB_LOOP
VAR_INPUT
    Go : BOOL;
    Plant : INT := 1;
    Event : INT := 1; // 1 a real change: set value (1, 3) or inflow (2); 2 a restart: all blocks fresh, in Auto; 3 Man to Auto after 30 s in Man; 4 the end of a fault of 60 s (0 mA),
    // in Auto; 5 the first call after a pause of 5 s in the calls, in Auto before and after; 6 the same, in Man before and in Auto from that call on
    From_ : INT; // first call with the wrong reading, counted from the event
    Len : INT; // calls with it
    Size : REAL; // % of the transmitter's span
    Noise : REAL; // the same, up and down, in all three
    Filt : REAL := -1.0; // s; below 0: that of the example
    Spoil : INT; // one write into a memory of the first LibAnalog just before the event: 1 rR1, 2 rR2 20 mA, 3 rRun 0, 4 rRun no number, 5 rRun2 0, 6 rSet 1.0E5, 7 nSet 1000, 8 xGoodOld TRUE, 9 no number into rSet and rSet2, 10 rRun -1.0E9, 11 no number into rSet2 alone, 12 into rSet alone
    Act : INT := 1; // event 4: BadAct of the controllers, 0 output held, 1 SafeOut 0
    Moved : REAL; // event 4: so much moves the level of plant 1 in the middle of the fault, %; 5 and 6: in the pause
    Ideal : BOOL; // the third loop is another one: no filter, no noise, never a wrong reading, the same Bad; what the best controller could do
    Early : BOOL; // the loop without a filter gets Bad FALSE one call earlier, as LibAnalog had it up to 1.0.11: with FiltT 0 it is that version
    StartT : REAL; // of both LibAnalogs
    Wire : BOOL := TRUE; // their Starting goes to PvStart of the controllers
    Cyc : REAL := 0.1; // s, plant 1 only
    SpoilAt : INT; // calls from the event to the write
    Raise : INT; // below 0: StartT is 0 until so many calls before the event, then it is set; 0 = there from the start
    nEnd : DINT := 23000;
END_VAR
VAR_OUTPUT
    Busy : BOOL;
    Up : REAL; // the first beside the twin, output, %, from the event on
    Dn : REAL;
    Secs : REAL; // s with more than 1 % between them
    PlUp : REAL; // the one with the plain filter beside the twin
    PlDn : REAL;
    PlSecs : REAL;
    SdUp : REAL; // the first beside the one with the plain filter
    SdDn : REAL;
    SdSecs : REAL;
    PvUp : REAL; // the process, the first beside the one with the plain filter, % of the controller's span
    PvDn : REAL;
    OutOld : REAL; // output of the twin in the call before the event
    nWrong : INT;
    nHit : INT;
    nSlow : INT; // calls in which the cycle of the PLC was too long for this bench
    nNoNum : INT; // calls in which Pv or PvMeas of the first LibAnalog, or the output of its controller, was no number (its bits)
    nDiff : INT; // calls in which Bad or Starting of the first LibAnalog was not that of the twin
    nLimD : INT; // calls in which HH, H, L or LL was not that of the twin
    PvTwin : REAL; // the largest distance between the two Pv, EU, from the event on
    nStart : INT; // calls with Starting, and with HH, of the first, from the event on
    nHH : INT;
    PvOff : REAL; // the largest distance of its Pv from the true level after StartT, %, from 6 s after the event on, plant 1
    nBad : INT; // event 4: calls from the first good reading on in which the first LibAnalog still said Bad
END_VAR
VAR
    ALib : LibAnalog;
    ATwin : LibAnalog;
    C : ARRAY[1..3] OF LibPid;
    F : REAL; // the plain filter
    xF : BOOL;
    h : ARRAY[1..3] OF LREAL; // m, m, degC
    v : ARRAY[1..3] OF LREAL; // position or speed, %
    w : ARRAY[1..3] OF LREAL; // cooling valve
    jh : ARRAY[1..3] OF LREAL;
    jc : ARRAY[1..3] OF LREAL;
    sn : ARRAY[1..3] OF LREAL; // sensor
    n : DINT;
    dwRnd : DWORD;
END_VAR
VAR_TEMP
    k : INT;
    i : INT;
    xWrong : BOOL;
    xAuto : BOOL;
    xGone : BOOL; // the wire is broken
    rU0 : REAL;
    rSp : REAL;
    rFilt : REAL;
    rHi : REAL; // of the transmitter
    rN : REAL;
    a : ARRAY[1..3] OF REAL; // measured, EU
    u : LREAL;
    q : LREAL;
    d : REAL;
    pReal : POINTER TO REAL;
    pLong : POINTER TO LWORD;
    pTime : POINTER TO TIME;
    pCyc : POINTER TO CycleImage;
    pInt : POINTER TO INT;
    pFlag : POINTER TO BOOL;
    pBits : POINTER TO DWORD;
    xNoNum : BOOL;
    nMin : DINT; // calls in 60 s
    xSkip : BOOL;
END_VAR
VAR CONSTANT
    EV : DINT := 3000;
END_VAR
IF Go THEN
    Go := FALSE;
    Busy := TRUE;
    n := 0;
    dwRnd := 4711;
    Up := 0.0;
    Dn := 0.0;
    Secs := 0.0;
    PlUp := 0.0;
    PlDn := 0.0;
    PlSecs := 0.0;
    SdUp := 0.0;
    SdDn := 0.0;
    SdSecs := 0.0;
    PvUp := 0.0;
    PvDn := 0.0;
    nWrong := 0;
    nHit := 0;
    nSlow := 0;
    nBad := 0;
    nNoNum := 0;
    nDiff := 0;
    nLimD := 0;
    PvTwin := 0.0;
    nStart := 0;
    nHH := 0;
    PvOff := 0.0;
END_IF
IF NOT Busy THEN
    RETURN;
END_IF
CASE Plant OF
    1:
        rU0 := 70.7107;
        rFilt := 2.0;
        rHi := 100.0;
    2:
        rU0 := 89.588;
        rFilt := 1.0;
        rHi := 4.0;
ELSE
    rU0 := 52.8958;
    rFilt := 0.0;
    rHi := 150.0;
END_CASE
IF Filt >= 0.0 THEN
    rFilt := Filt;
END_IF
nMin := REAL_TO_DINT(60.0 / Cyc);
FOR k := 1 TO 300 DO
    n := n + 1;
    IF n = EV THEN
        OutOld := C[2].Out;
    END_IF
    IF n = 1 OR (n = EV AND Event = 2) THEN
        ALib := Filters.FreshA;
        ATwin := Filters.FreshA;
        FOR i := 1 TO 3 DO
            C[i] := Starts.Fresh;
        END_FOR
        xF := FALSE;
    END_IF
    IF n = 1 THEN
        FOR i := 1 TO 3 DO
            h[i] := SEL(Plant = 1, SEL(Plant = 2, LREAL#60.0, LREAL#0.9), LREAL#1.0);
            v[i] := SEL(Plant = 3, REAL_TO_LREAL(rU0), ((rU0 - 50.0) * 2.0 - 5.0) / 0.95);
            w[i] := 0.0;
            jh[i] := v[i] / 100.0;
            jc[i] := 0.0;
            sn[i] := h[i];
        END_FOR
    END_IF
    dwRnd := dwRnd * 1103515245 + 12345;
    rN := Noise * (DWORD_TO_REAL(SHR(dwRnd, 16) AND 16#7FFF) / 16384.0 - 1.0) * rHi / 100.0;
    xWrong := n >= EV + From_ AND n < EV + From_ + Len;
    nWrong := nWrong + BOOL_TO_INT(xWrong);
    xGone := Event = 4 AND n >= EV - nMin AND n < EV;
    xSkip := Event >= 5 AND n >= EV - nMin / 12 AND n < EV;
    IF Event = 4 AND n = EV - nMin / 2 OR Event >= 5 AND n = EV THEN
        FOR i := 1 TO 3 DO
            h[i] := h[i] + Moved / 50.0;
        END_FOR
    END_IF
    FOR i := 1 TO 3 DO
        a[i] := LREAL_TO_REAL(SEL(Plant = 1, SEL(Plant = 2, sn[i], h[i]), h[i] * 50.0)) + SEL(Ideal AND i = 3, rN, REAL#0.0) + SEL(xWrong AND i <> 2 AND (i = 1 OR NOT Ideal), REAL#0.0, Size * rHi / 100.0);
    END_FOR
    // NEW-1.0.13 begin: these memories are not in an older library (a script of the lab leaves the lines out)
    ALib.StartT := SEL(Raise < 0 AND n < EV + Raise, StartT, REAL#0.0);
    ATwin.StartT := ALib.StartT;
    IF n = EV + SpoilAt AND Spoil > 0 THEN
        nHit := nHit + 1;
        IF Spoil <= 2 THEN
            pReal := SEL(Spoil = 1, ADR(ALib.rR2), ADR(ALib.rR1));
            pReal^ := 20.0;
        ELSIF Spoil <= 5 THEN
            pLong := SEL(Spoil = 5, ADR(ALib.rRun), ADR(ALib.rRun2));
            pLong^ := SEL(Spoil = 4, LWORD#0, LWORD#16#7FF8000000000000);
        ELSIF Spoil = 6 THEN
            pLong := ADR(ALib.rSet);
            pLong^ := LWORD#16#40F86A0000000000; // 1.0E5
        ELSIF Spoil = 7 THEN
            pInt := ADR(ALib.nSet);
            pInt^ := 1000;
        ELSIF Spoil = 9 THEN
            pLong := ADR(ALib.rSet);
            pLong^ := LWORD#16#7FF8000000000000;
            pLong := ADR(ALib.rSet2);
            pLong^ := LWORD#16#7FF8000000000000;
        ELSIF Spoil = 10 THEN
            pLong := ADR(ALib.rRun);
            pLong^ := LWORD#16#C1CDCD6500000000; // -1.0E9
        ELSIF Spoil <= 12 AND Spoil > 10 THEN
            pLong := SEL(Spoil = 11, ADR(ALib.rSet), ADR(ALib.rSet2));
            pLong^ := LWORD#16#7FF8000000000000;
        ELSE
            pFlag := ADR(ALib.xGoodOld);
            pFlag^ := TRUE;
        END_IF
    END_IF
    // NEW-1.0.13 end
    ALib.EuHi := rHi;
    ALib.FiltT := rFilt;
    ALib.BadLo := SEL(Event = 4, REAL#-1.0E6, REAL#3.6); // the wrong reading is a number that the transmitter can show, or not: here only the filter is looked at
    ALib.BadHi := SEL(Event = 4, REAL#1.0E6, REAL#21.0);
    ATwin.EuHi := rHi;
    ATwin.FiltT := rFilt;
    ATwin.BadLo := SEL(Event = 4, REAL#-1.0E6, REAL#3.6);
    ATwin.BadHi := SEL(Event = 4, REAL#1.0E6, REAL#21.0);
    IF Event >= 5 AND n = EV THEN // the clock of the blocks: 5 s ago
        FOR i := 1 TO 5 DO
            CASE i OF
                1:
                    pCyc := ADR(ALib.fbTs);
                2:
                    pCyc := ADR(ATwin.fbTs);
            ELSE
                pCyc := ADR(C[i - 2].fbTs);
            END_CASE
            pTime := ADR(pCyc^.tOld);
            pTime^ := pTime^ - T#5S;
        END_FOR
    END_IF
    IF NOT xSkip THEN
    ALib(Raw := SEL(xGone, 4.0 + 16.0 * a[1] / rHi, 0.0), Sim := FALSE, TS := Cyc);
    ATwin(Raw := SEL(xGone, 4.0 + 16.0 * a[2] / rHi, 0.0), Sim := FALSE, TS := Cyc);
    END_IF
    nSlow := nSlow + BOOL_TO_INT(ALib.ParLim AND NOT (Event >= 5 AND n = EV));
    nBad := nBad + SEL(n >= EV AND ALib.Bad, INT#0, INT#1);
    IF NOT xF OR rFilt <= 0.001 OR Ideal THEN
        F := a[3];
        xF := TRUE;
    ELSE
        F := F + (a[3] - F) * (1.0 - EXP(-0.1 / rFilt));
    END_IF
    a[1] := ALib.Pv;
    a[2] := ATwin.Pv;
    a[3] := F;
    xAuto := n > 100 AND NOT ((Event = 3 OR Event = 6) AND n >= EV - 300 AND n < EV);
    rSp := SEL(Plant = 1, SEL(Plant = 2, REAL#60.0, REAL#0.9), REAL#50.0);
    IF Event = 1 AND n > EV THEN
        IF Plant = 1 THEN
            rSp := MIN(50.0 + DINT_TO_REAL(n - EV) / 60.0, 55.0); // 10 per minute
        ELSIF Plant = 3 THEN
            rSp := 62.0;
        END_IF
    END_IF
    FOR i := 1 TO 3 DO
        C[i].BadAct := Act;
        // NEW-1.0.13 begin
        C[i].PvStart := Wire AND (i = 1 AND ALib.Starting OR i = 2 AND ATwin.Starting);
        // NEW-1.0.13 end
        IF NOT xSkip THEN
            CallL(C := C[i], xBad := SEL(i = 1, ATwin.Bad AND NOT (Early AND i = 3 AND n >= EV + REAL_TO_DINT(0.5 / Cyc + 0.49)), ALib.Bad), rPv := a[i], rSp := rSp, xAuto := xAuto, rMan := rU0, nPlant := Plant, rCyc := Cyc);
        END_IF
        u := C[i].Out;
        CASE Plant OF
            1: // FCV01 10 %/s, the outlet of the tank; the pump runs
                v[i] := v[i] + LIMIT(-10.0 * Cyc, u - v[i], 10.0 * Cyc);
                h[i] := LIMIT(0.0, h[i] + (4.0 - 8.0 * v[i] / 100.0 * SQRT(MAX(h[i], 0.0) / 2.0)) / 500.0 * Cyc, 2.0);
            2: // station 1, one pump behind its converter, 14 m up; 28 l/s come, from the event on 30
                v[i] := v[i] + (u - v[i]) * 0.1 / 2.0;
                q := SQRT(MAX(0.0, (30.0 * v[i] * v[i] / 10000.0 - 14.0 + h[i]) / 0.014));
                h[i] := LIMIT(0.0, h[i] + (SEL(Event = 1 AND n >= EV, 28.0, 30.0) - q) / 7500.0 * 0.1, 4.0);
        ELSE // 800 kg, jacket 60 s, sensor 15 s; above 50 % heating, below cooling
            u := (u - 50.0) * 2.0;
            v[i] := v[i] + (LIMIT(0.0, (u - 5.0) / 0.95, 100.0) - v[i]) * 0.1 / 2.0;
            w[i] := w[i] + (LIMIT(0.0, (-u - 5.0) / 0.95, 100.0) - w[i]) * 0.1 / 2.0;
            jh[i] := jh[i] + (v[i] / 100.0 - jh[i]) * 0.1 / 60.0;
            jc[i] := jc[i] + (w[i] / 100.0 - jc[i]) * 0.1 / 60.0;
            h[i] := h[i] + (jh[i] * 1.2 * (140.0 - h[i]) - jc[i] * 2.0 * (h[i] - 12.0) - 0.02 * (h[i] - 20.0)) * 0.1 / 3270.0;
            sn[i] := sn[i] + (h[i] - sn[i]) * 0.1 / 15.0;
        END_CASE
    END_FOR
    // NEW-1.0.13 begin
    nDiff := nDiff + BOOL_TO_INT(ALib.Starting <> ATwin.Starting OR ALib.Bad <> ATwin.Bad);
    nLimD := nLimD + BOOL_TO_INT(ALib.HH <> ATwin.HH OR ALib.H <> ATwin.H OR ALib.L <> ATwin.L OR ALib.LL <> ATwin.LL);
    xNoNum := FALSE;
    FOR i := 1 TO 3 DO
        CASE i OF
            1:
                pBits := ADR(ALib.Pv);
            2:
                pBits := ADR(ALib.PvMeas);
        ELSE
            pBits := ADR(C[1].Out);
        END_CASE
        xNoNum := xNoNum OR (pBits^ AND DWORD#16#7F800000) = DWORD#16#7F800000;
    END_FOR
    nNoNum := nNoNum + BOOL_TO_INT(xNoNum);
    IF n >= EV THEN
        nStart := nStart + BOOL_TO_INT(ALib.Starting);
        nHH := nHH + BOOL_TO_INT(ALib.HH);
        IF NOT xNoNum THEN
            PvTwin := MAX(PvTwin, ABS(ALib.Pv - ATwin.Pv));
        END_IF
        IF n >= EV + 60 AND Plant = 1 AND NOT xNoNum THEN
            PvOff := MAX(PvOff, ABS(ALib.Pv - LREAL_TO_REAL(h[1] * 50.0)));
        END_IF
    END_IF
    // NEW-1.0.13 end
    IF n >= EV THEN
        d := C[1].Out - C[2].Out;
        Up := MAX(Up, d);
        Dn := MIN(Dn, d);
        Secs := Secs + SEL(ABS(d) > 1.0, REAL#0.0, Cyc);
        d := C[3].Out - C[2].Out;
        PlUp := MAX(PlUp, d);
        PlDn := MIN(PlDn, d);
        PlSecs := PlSecs + SEL(ABS(d) > 1.0, REAL#0.0, Cyc);
        d := C[1].Out - C[3].Out;
        SdUp := MAX(SdUp, d);
        SdDn := MIN(SdDn, d);
        SdSecs := SdSecs + SEL(ABS(d) > 1.0, REAL#0.0, Cyc);
        d := LREAL_TO_REAL(h[1] - h[3]) * SEL(Plant = 1, SEL(Plant = 2, REAL#1.0, REAL#25.0), REAL#50.0);
        PvUp := MAX(PvUp, d);
        PvDn := MIN(PvDn, d);
    END_IF
    IF n >= nEnd THEN
        Busy := FALSE;
        RETURN;
    END_IF
END_FOR
END_FUNCTION_BLOCK

FUNCTION CallL : BOOL // the controller with the settings of its example
VAR_IN_OUT
    C : LibPid;
END_VAR
VAR_INPUT
    xBad : BOOL;
    rPv : REAL;
    rSp : REAL;
    xAuto : BOOL;
    rMan : REAL;
    nPlant : INT;
    rCyc : REAL;
END_VAR
C.PvLo := 0.0;
C.PvHi := SEL(nPlant = 2, REAL#100.0, REAL#4.0);
C.SpLo := 0.0;
C.SpHi := C.PvHi;
C.SpRate := 0.0;
C.Dir := nPlant <> 3;
C.OutLo := SEL(nPlant = 2, REAL#0.0, REAL#84.0);
C.OutHi := 100.0;
C.Kp := SEL(nPlant = 1, SEL(nPlant = 2, REAL#10.0, REAL#8.0), REAL#2.0);
C.Ti := SEL(nPlant = 1, SEL(nPlant = 2, REAL#400.0, REAL#600.0), REAL#120.0);
C.Td := 0.0;
C.OpSp := rSp;
C.OpMode := SEL(xAuto, 1, 2);
IF NOT xAuto THEN
    C.OpOut := rMan;
END_IF
C(Pv := rPv, PvBad := xBad, TrkOn := FALSE, Sim := FALSE, TS := rCyc);
CallL := TRUE;
END_FUNCTION

// Test bench: a cause that chatters, in calls of 0.1 s: nOn calls with it, nOff without, again and again, 2000 calls in each cycle of the PLC. When does the fault or the alarm come?
FUNCTION_BLOCK FB_CHATTER
VAR_INPUT
    Go : BOOL;
    Kase : INT; // 1 signal out of range (BadDly 0.5 s), 2 HH (2 s), 3 H (5 s), 4 LL, 5 L; motor: 6 running feedback lost (FbLoss 1 s), 7 feedback without a command (FbTime 5 s); valve: 8 end position lost (2 s), 9 both (1 s);
    // 10 feedback of a motor behind the start command, 11 the end position of a valve behind the command: there nOn calls from call First on, then again from call Late on for good;
    // 12 a motor is started for 2 s and stopped for 2 s again and again, its feedback falls 1.8 s late; 13 HH is on, then nOff calls below its hysteresis, then above the limit again
    nOn : INT := 1;
    nOff : INT;
    First : INT;
    Late : INT := 30000;
    nCalls : DINT := 6000;
END_VAR
VAR_OUTPUT
    Busy : BOOL;
    THit : REAL; // s from the first call with the cause (10, 11: from the first call behind the command) to the fault or alarm; -1 none
    Code : INT;
    nSlow : INT;
END_VAR
VAR
    A : LibAnalog;
    M : LibMotor;
    V : LibValve;
    n : DINT;
END_VAR
VAR_TEMP
    k : INT;
    m0 : DINT; // calls since the cause began
    xCause : BOOL;
    xHit : BOOL;
    nCode : INT;
END_VAR
IF Go THEN
    Go := FALSE;
    Busy := TRUE;
    n := -100; // ten seconds of healthy work before
    THit := -1.0;
    Code := 0;
    nSlow := 0;
    A := Filters.FreshA;
    M := Filters.FreshM;
    V := Filters.FreshV;
END_IF
IF NOT Busy THEN
    RETURN;
END_IF
FOR k := 1 TO 2000 DO
    m0 := n;
    n := n + 1;
    xCause := m0 >= 0 AND m0 MOD (nOn + nOff) < nOn;
    xHit := FALSE;
    nCode := 0;
    CASE Kase OF
        1 .. 5, 13:
            A.FiltT := 0.0;
            IF Kase = 13 THEN
                xCause := m0 >= 0 AND NOT (m0 >= 100 AND m0 < 100 + nOff);
            END_IF
            CASE Kase OF
                1:
                    A(Raw := SEL(xCause, 12.0, 0.0), TS := 0.1);
                2, 13:
                    A(Raw := SEL(xCause, 12.0, 18.56), TS := 0.1);
                3:
                    A(Raw := SEL(xCause, 12.0, 17.12), TS := 0.1);
                4:
                    A(Raw := SEL(xCause, 12.0, 5.44), TS := 0.1);
                5:
                    A(Raw := SEL(xCause, 12.0, 6.88), TS := 0.1);
            END_CASE
            nSlow := nSlow + BOOL_TO_INT(A.ParLim);
            CASE Kase OF
                1:
                    xHit := A.Bad;
                2:
                    xHit := A.HH;
                3:
                    xHit := A.H;
                4:
                    xHit := A.LL;
                5:
                    xHit := A.L;
                13:
                    xHit := m0 >= 100 + nOff AND A.HH;
                    m0 := m0 - 100 - nOff;
            END_CASE
        6, 7, 10, 12:
            M.OpMode := 2;
            M.MaxStarts := 0;
            CASE Kase OF
                6:
                    M(AutoCmd := TRUE, RunFb := M.Out AND NOT xCause, OvlOk := TRUE, TS := 0.1);
                7:
                    M(AutoCmd := FALSE, RunFb := xCause, OvlOk := TRUE, TS := 0.1);
                10: // the command is seen in call -1, so call 0 is the first one that can be late
                    M(AutoCmd := m0 >= -1, RunFb := (m0 >= First AND m0 < First + nOn) OR m0 >= Late, OvlOk := TRUE, TS := 0.1);
                12:
                    M(AutoCmd := m0 >= 0 AND m0 MOD 40 < 20, RunFb := m0 >= 5 AND m0 MOD 40 < 38, OvlOk := TRUE, TS := 0.1);
            END_CASE
            nSlow := nSlow + BOOL_TO_INT(M.ParLim);
            xHit := M.Fault;
            nCode := M.FaultCode;
        8, 9, 11:
            V.OpMode := 2;
            CASE Kase OF
                8:
                    V(AutoCmd := FALSE, ZSO := FALSE, ZSC := NOT xCause, TS := 0.1);
                9:
                    V(AutoCmd := FALSE, ZSO := xCause, ZSC := TRUE, TS := 0.1);
                11:
                    V(AutoCmd := m0 >= -1, ZSO := (m0 >= First AND m0 < First + nOn) OR m0 >= Late, ZSC := m0 < 0, TS := 0.1);
            END_CASE
            nSlow := nSlow + BOOL_TO_INT(V.ParLim);
            xHit := V.Fault;
            nCode := V.FaultCode;
    END_CASE
    IF xHit THEN
        THit := DINT_TO_REAL(m0) / 10.0;
        Code := nCode;
        Busy := FALSE;
        RETURN;
    END_IF
    IF n >= nCalls THEN
        Busy := FALSE;
        RETURN;
    END_IF
END_FOR
END_FUNCTION_BLOCK

// Test bench: one LibAnalog, a signal of 50 with a peak of Len calls up to 100, DlyHHLL 0: what comes out?
FUNCTION_BLOCK FB_PEAK
VAR_INPUT
    Go : BOOL;
    Len : INT;
    Filt : REAL;
    Mode : INT; // 0 the peak; 1 a step to 100 that stays; 2 a broken wire of 20 calls, then Len calls 100, then broken again, over and over: a wire that chatters while Bad stands;
    // 3 a broken wire of 30 calls, then 100 for good; 4 the same, 100 for Len calls, then 50
    StartT : REAL;
END_VAR
VAR_OUTPUT
    Busy : BOOL;
    PvMax : REAL;
    xHH : BOOL;
    nLate : INT; // calls from the step until Pv has moved
    PvEnd : REAL;
    nHH : INT; // calls from the first good one behind the fault to HH, 0 = in it; -1 none
    nPv : INT; // to the first Pv above 50.01
    nStart : INT; // calls with Starting TRUE
    nBad : INT; // calls with Bad TRUE from the first good one on
    xPar : BOOL; // ParLim at the end
END_VAR
VAR
    A : LibAnalog;
    n : INT;
END_VAR
VAR_TEMP
    m : INT;
    rRaw : REAL;
END_VAR
IF Go THEN
    Go := FALSE;
    Busy := TRUE;
    A := Filters.FreshA;
    n := 0;
    PvMax := 0.0;
    xHH := FALSE;
    nLate := -1;
    nHH := -1;
    nPv := -1;
    nStart := 0;
    nBad := 0;
END_IF
WHILE Busy DO
    n := n + 1;
    m := n - 201;
    rRaw := 12.0;
    IF Mode = 1 AND m >= 0 OR Mode = 0 AND m >= 0 AND m < Len THEN
        rRaw := 20.0;
    ELSIF Mode = 2 AND m >= 0 THEN
        rRaw := SEL(m MOD (20 + Len) < 20, 20.0, 0.0);
    ELSIF Mode >= 3 AND m >= 0 THEN
        rRaw := SEL(m < 30, SEL(Mode = 3 OR m < 30 + Len, 12.0, 20.0), 0.0);
    END_IF
    // NEW-1.0.13 begin
    A.StartT := StartT;
    // NEW-1.0.13 end
    A.FiltT := Filt;
    A.DlyHHLL := 0.0;
    A(Raw := rRaw, TS := 0.1);
    PvMax := MAX(PvMax, A.Pv);
    xHH := xHH OR A.HH;
    IF m >= 0 AND nLate < 0 AND A.Pv > 50.01 THEN
        nLate := m;
    END_IF
    IF Mode >= 3 AND m >= 30 THEN
        nHH := SEL(nHH < 0 AND A.HH, nHH, m - 30);
        nPv := SEL(nPv < 0 AND A.Pv > 50.01, nPv, m - 30);
        nBad := nBad + BOOL_TO_INT(A.Bad);
        // NEW-1.0.13 begin
        nStart := nStart + BOOL_TO_INT(A.Starting);
        // NEW-1.0.13 end
    END_IF
    IF n >= 1000 THEN
        PvEnd := A.Pv;
        xPar := A.ParLim;
        Busy := FALSE;
    END_IF
END_WHILE
END_FUNCTION_BLOCK

// Test bench: a LibPid (Kp 1, Td 60 s, no I) in a task of any time, on a ramp of its measured value of -0.05 % a second: its D part is then -3 %. The time between two calls is made by
// writing the time of the last call into the block, so a slow task takes no longer than a fast one
FUNCTION_BLOCK FB_SLOW
VAR_INPUT
    Go : BOOL;
    Step : INT := 1000; // ms between two calls
    Jit : INT := 5; // ms, up and down
    TsPin : REAL;
    Dly : REAL; // s, DevDly of the controller; 0 = one step
    Gap80 : UDINT; // ms between call 79 and call 80, 0 = Step
    Twice : BOOL; // the same gap before call 81
END_VAR
VAR_OUTPUT
    Busy : BOOL;
    nMs : UDINT; // ms that the block itself measured before call 80
    DMean : REAL; // the D part, the last 30 of 100 calls
    DMin : REAL;
    DMax : REAL;
    nGap : INT; // calls that the block took for the first one behind a pause
    nPar : INT; // calls with ParLim; the time that it is about, DevDly, is as long as Dly says
END_VAR
VAR
    C : LibPid;
    C0 : LibPid;
END_VAR
VAR_TEMP
    n : INT;
    k : INT;
    tms : DINT;
    tGap : TIME;
    dwRnd : DWORD;
    rPv : REAL;
    rBase : REAL;
    d : REAL;
    pCyc : POINTER TO CycleImage;
    pTime : POINTER TO TIME;
    pGap : POINTER TO BOOL;
END_VAR
IF NOT Go THEN
    RETURN;
END_IF
C := Starts.Fresh;
C.Kp := 1.0;
C.Ti := 0.0;
C.Td := 60.0;
C.PvLo := 0.0;
C.PvHi := 100.0;
C.SpLo := 0.0;
C.SpHi := 100.0;
C.SpRate := 0.0;
C.OpSp := 50.0;
C.OutLo := 0.0;
C.OutHi := 100.0;
C.Dir := TRUE;
C.DevDly := SEL(Dly > 0.0, INT_TO_REAL(Step) / 1000.0, Dly);
nPar := 0;
DMean := 0.0;
DMin := 1.0E6;
DMax := -1.0E6;
nGap := 0;
dwRnd := 4711;
rPv := 75.0;
pCyc := ADR(C.fbTs);
pTime := ADR(pCyc^.tOld);
pGap := ADR(pCyc^.Gap);
FOR n := 1 TO 100 DO
    dwRnd := dwRnd * 1103515245 + 12345;
    tms := Step + DWORD_TO_DINT(SHR(dwRnd, 16) AND 16#7FFF) MOD (2 * Jit + 1) - Jit;
    tGap := DINT_TO_TIME(tms);
    IF Gap80 > 0 AND (n = 80 OR n = 81 AND Twice) THEN
        tGap := UDINT_TO_TIME(Gap80); // the measured value goes on by one step only
    END_IF
    IF n > 1 THEN
        rPv := rPv - 0.05 * DINT_TO_REAL(tms) / 1000.0;
    END_IF
    C.OpMode := SEL(n > 5, 1, 2);
    IF n <= 5 THEN
        C.OpOut := 70.0;
    END_IF
    C0 := C;
    FOR k := 1 TO 50 DO // again when the clock went on between the two lines
        IF n > 1 THEN
            pTime^ := TIME() - tGap;
        END_IF
        C(Pv := rPv, PvBad := FALSE, TrkOn := FALSE, Sim := FALSE, TS := TsPin);
        IF n = 1 OR pCyc^.tStep = tGap THEN
            EXIT;
        END_IF
        C := C0;
    END_FOR
    IF n = 80 THEN
        nMs := TIME_TO_UDINT(pCyc^.tStep);
    END_IF
    nGap := nGap + BOOL_TO_INT(pGap^);
    nPar := nPar + BOOL_TO_INT(C.ParLim);
    IF n = 6 THEN
        rBase := C.Out - C.Err;
    END_IF
    d := C.Out - C.Err - rBase;
    IF n > 70 THEN
        DMean := DMean + d / 30.0;
        DMin := MIN(DMin, d);
        DMax := MAX(DMax, d);
    END_IF
END_FOR
Go := FALSE;
Busy := FALSE;
END_FUNCTION_BLOCK

// Test bench: a LibPid in Auto (Kp 4, Ti 120 s) in a slow task that misses calls, beside the same block called every time, and beside the plain law with the true time, called like the block.
// Each has its own process: 1 % for each %, 60 s, and a disturbance that comes with the first missing call. Or a ramp of the measured value, the same for all three. The time between two calls is made as in FB_SLOW
FUNCTION_BLOCK FB_MISS
VAR_INPUT
    Go : BOOL;
    Step : INT := 995; // ms between two calls
    Miss : INT; // calls left out
    Off : INT; // ms, the call behind them comes later by this
    Td : REAL;
    Ramp : BOOL; // the measured value goes 0.5 % a second, from 8 s before the gap on; else the loop is closed, disturbance 42 % (0.7 % a second at the beginning)
    Down : BOOL;
END_VAR
VAR_OUTPUT
    Step1 : REAL; // the block less its twin in the first call behind the gap, % of output
    Up : REAL; // most above and below the twin from that call on, for 60 s (ramp: 4 calls)
    Dn : REAL;
    Secs : REAL; // s with more than 1 % between them
    PlStep1 : REAL; // the plain law less the twin
    PlUp : REAL;
    PlDn : REAL;
    PlSecs : REAL;
    nGap : INT; // calls that the block took for the first one behind a pause
    nTwin : INT; // the same of the twin
END_VAR
VAR
    C : ARRAY[1..2] OF LibPid; // the block, the twin
    Plain : FB_PLAINPID;
END_VAR
VAR_TEMP
    n : INT;
    k : INT;
    i : INT;
    n0 : INT; // the last call before the gap
    nEnd : INT;
    tms : DINT;
    tWait : DINT;
    tCall : DINT;
    rBase : REAL;
    rS : REAL;
    rOut : REAL;
    x : ARRAY[1..3] OF LREAL; // the process of the block, of the twin, of the plain law
    xSkip : BOOL;
    d : REAL;
    dP : REAL;
    pCyc : POINTER TO CycleImage;
    pTime : POINTER TO TIME;
    pGap : POINTER TO BOOL;
END_VAR
IF NOT Go THEN
    RETURN;
END_IF
rS := SEL(Down, REAL#1.0, REAL#-1.0);
rBase := 50.0 - rS * SEL(Ramp, REAL#20.0, REAL#40.0);
n0 := 10;
nEnd := 4;
IF Ramp THEN
    n0 := 10 + REAL_TO_INT(8000.0 / INT_TO_REAL(Step));
ELSE
    nEnd := REAL_TO_INT(60000.0 / INT_TO_REAL(Step));
END_IF
nEnd := nEnd + n0 + Miss;
FOR k := 1 TO 2 DO
    C[k] := Starts.Fresh;
    C[k].Kp := 4.0;
    C[k].Ti := 120.0;
    C[k].Td := Td;
    C[k].PvLo := 0.0;
    C[k].PvHi := 100.0;
    C[k].SpLo := 0.0;
    C[k].SpHi := 100.0;
    C[k].SpRate := 0.0;
    C[k].OpSp := 50.0;
    C[k].OutLo := 0.0;
    C[k].OutHi := 100.0;
    C[k].Dir := TRUE;
END_FOR
FOR k := 1 TO 3 DO
    x[k] := 50.0;
END_FOR
Step1 := 0.0;
Up := 0.0;
Dn := 0.0;
Secs := 0.0;
PlStep1 := 0.0;
PlUp := 0.0;
PlDn := 0.0;
PlSecs := 0.0;
nGap := 0;
nTwin := 0;
tWait := 0;
FOR n := 1 TO nEnd DO
    tms := Step;
    IF n = n0 + Miss + 1 THEN
        tms := tms + Off;
    END_IF
    tWait := tWait + tms;
    xSkip := n > n0 AND n <= n0 + Miss;
    FOR k := 1 TO 3 DO
        IF Ramp THEN
            IF n > 10 THEN
                x[k] := x[k] + rS * 0.5 * DINT_TO_REAL(tms) / 1000.0;
            END_IF
        ELSIF n > 1 THEN
            rOut := Plain.Out;
            IF k < 3 THEN
                rOut := C[k].Out;
            END_IF
            FOR i := 1 TO DINT_TO_INT(tms / 10) DO
                x[k] := x[k] + (50.0 - (rOut - rBase) + rS * SEL(n > n0, REAL#0.0, REAL#42.0) - x[k]) * 0.01 / 60.0;
            END_FOR
        END_IF
    END_FOR
    FOR k := 1 TO 2 DO
        IF k = 2 OR NOT xSkip THEN
            tCall := SEL(k = 2, tWait, tms);
            pCyc := ADR(C[k].fbTs);
            pTime := ADR(pCyc^.tOld);
            pGap := ADR(pCyc^.Gap);
            IF n > 1 THEN
                pTime^ := TIME() - DINT_TO_TIME(tCall);
            END_IF
            C[k].OpMode := SEL(n > 5, 1, 2);
            IF n <= 5 THEN
                C[k].OpOut := rBase;
            END_IF
            C[k](Pv := LREAL_TO_REAL(x[k]), PvBad := FALSE, TrkOn := FALSE, Sim := FALSE, TS := 0.0);
            IF pGap^ THEN
                nGap := nGap + SEL(k = 2, 1, 0);
                nTwin := nTwin + SEL(k = 2, 0, 1);
            END_IF
        END_IF
    END_FOR
    IF NOT xSkip THEN
        Plain(Pv := LREAL_TO_REAL(x[3]), Sp := 50.0, Bad := FALSE, Auto := n > 5, OutMan := rBase, Hold := TRUE, Safe := 0.0, Cool := TRUE, Kp := 4.0, Ti := 120.0, Td := Td, Ts_ := DINT_TO_REAL(tWait) / 1000.0);
        tWait := 0;
    END_IF
    IF n > n0 + Miss THEN
        d := C[1].Out - C[2].Out;
        dP := Plain.Out - C[2].Out;
        IF n = n0 + Miss + 1 THEN
            Step1 := d;
            PlStep1 := dP;
        END_IF
        Up := MAX(Up, d);
        Dn := MIN(Dn, d);
        Secs := Secs + SEL(ABS(d) > 1.0, REAL#0.0, INT_TO_REAL(Step) / 1000.0);
        PlUp := MAX(PlUp, dP);
        PlDn := MIN(PlDn, dP);
        PlSecs := PlSecs + SEL(ABS(dP) > 1.0, REAL#0.0, INT_TO_REAL(Step) / 1000.0);
    END_IF
END_FOR
Go := FALSE;
END_FUNCTION_BLOCK

// GVL Filters
{attribute 'qualified_only'}
{attribute 'symbol' := 'readwrite'}
VAR_GLOBAL
    T : ARRAY[1..2] OF FB_LOOP;
    Ch : ARRAY[1..4] OF FB_CHATTER;
    Pk : FB_PEAK;
    Sl : FB_SLOW;
    Ms : FB_MISS;
    FreshA : LibAnalog; // never called: the memory of a block as after a start of the PLC
    FreshM : LibMotor;
    FreshV : LibValve;
END_VAR
