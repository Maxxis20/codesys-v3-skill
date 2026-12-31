// Test bench: a controller that is not called for a while, although the plant moves, and then takes over. In real time, one pass in each cycle of the PLC (100 ms), for the pause is found with the clock.
// Beside a twin that is called in every cycle, and beside the textbook law that begins from the last value and is called like the block under test. Each has its own process: 1 % for each %, 60 s
FUNCTION_BLOCK FB_PAUSE
VAR_INPUT
    Go : BOOL;
    Pause : INT; // cycles without a call; the release is the first call behind them
    Kase : INT; // 1 Man to Auto, 2 end of tracking, 3 in Auto before and after, 4 no controller: LibAnalog, two good calls behind the pause, then the signal breaks. No call is left out: 5 Sim is switched off, 6 it is switched on, both before Man goes to Auto. 7 in Auto before and after, and instead of the pause a fault of the measurement, output held; the twin has none
    Late : INT; // kase 5 and 6: calls between that switch and the release
    Dist : REAL; // %, a disturbance of the process that comes with the pause
    Cool : BOOL;
    Td : REAL;
    TsPin : REAL; // the pin TS
    Every : INT := 1; // called in each n-th cycle, the twin too
    Tail : INT := 300; // cycles behind the release
    Spoil : INT; // one write into the memory of the pause just before the release: 1 Gap TRUE, 2 Gap FALSE, 3 and 4 one copy of 'it waited' TRUE, 5 both, 6 the step before 1 ms, 7 the step before 1 h, 8 the time of the last call = now, 9 and 10 one copy of 'Sim in the last call' = the new state, 11 and 12 one copy of 'calls were missing before' TRUE; 13 and 14 the same of the LibAnalog (kase 4). Before the second call behind the pause: 15 and 16 one copy of 'begin at once' TRUE, 17 and 18 0 and 30000 into the number of values still to come, 19 and 20 90 into the two values kept for the D part, 21 no number into the first. Before the third call: 22 and 23 1E11 and -1E11 into both of these two; 24 and 25 the same with rNew1 alone, written before the second and before the third call; 26 and 27 200 and -200 into both, inside of 100 spans; 28 200 into both copies of both; 29 and 30 200 and -200 into both copies of rNew1
END_VAR
VAR_OUTPUT
    Busy : BOOL;
    Up : REAL; // most that the output stood above the twin's, %, from the release on
    Dn : REAL;
    Secs : REAL; // s with more than 1 % between them
    PlUp : REAL; // the plain law beside the twin
    PlDn : REAL;
    PlSecs : REAL;
    PvUp : REAL; // the process beside that of the twin, from the release on
    PvDn : REAL;
    Moved : REAL; // of the measured value while the block was not called
    nHeld : INT; // calls from the release on in which the output stood still
    nSkip : INT; // calls left out
    nHit : INT; // values written
    StepOut : REAL; // the output at the first call behind the pause, less the one before it
    HeldErr : REAL; // kase 4: the value that LibAnalog holds, less the last good one
END_VAR
VAR
    Lib : LibPid;
    Twin : LibPid;
    ALib : LibAnalog;
    Plain : FB_PLAINPID;
    rL : LREAL;
    rT : LREAL;
    rP : LREAL;
    n : INT;
    nCall : INT;
    r0 : REAL;
    rPv0 : REAL;
    xMoved : BOOL;
    rGood : REAL;
END_VAR
VAR_TEMP
    xPause : BOOL;
    xSw : BOOL; // Sim is switched
    xAway : BOOL;
    xRel : BOOL;
    rD : REAL;
    d : REAL;
    pFlag : POINTER TO BOOL;
    pTime : POINTER TO TIME;
    pCyc : POINTER TO CycleImage;
    pInt : POINTER TO INT;
    pBits : POINTER TO DWORD;
    pReal : POINTER TO REAL;
    pTwo : POINTER TO REAL;
END_VAR
VAR CONSTANT
    START : INT := 40;
END_VAR
IF Go THEN
    Go := FALSE;
    Busy := TRUE;
    n := 0;
    nCall := 0;
    rL := 50.0;
    rT := 50.0;
    rP := 50.0;
    Up := 0.0;
    Dn := 0.0;
    Secs := 0.0;
    PlUp := 0.0;
    PlDn := 0.0;
    PlSecs := 0.0;
    PvUp := 0.0;
    PvDn := 0.0;
    Moved := 0.0;
    nHeld := 0;
    nSkip := 0;
    nHit := 0;
    StepOut := 0.0;
    HeldErr := 0.0;
    xMoved := FALSE;
END_IF
IF NOT Busy THEN
    RETURN;
END_IF
n := n + 1;
xPause := n > START AND n <= START + Pause AND Kase < 5;
xSw := n > START + Pause - Late;
xAway := n <= START + Pause AND Kase <> 3 AND Kase <> 7 OR n <= 20;
xRel := n > START + Pause;
rD := SEL(n > START, REAL#0.0, Dist);
rL := rL + (50.0 + SEL(Cool, REAL#1.0, REAL#-1.0) * (Lib.Out - 50.0) + rD - rL) * 0.1 / 60.0;
rT := rT + (50.0 + SEL(Cool, REAL#1.0, REAL#-1.0) * (Twin.Out - 50.0) + rD - rT) * 0.1 / 60.0;
rP := rP + (50.0 + SEL(Cool, REAL#1.0, REAL#-1.0) * (Plain.Out - 50.0) + rD - rP) * 0.1 / 60.0;
IF n = 1 THEN
    rL := 50.0;
    rT := 50.0;
    rP := 50.0;
END_IF
IF n = START THEN
    rPv0 := LREAL_TO_REAL(rL);
END_IF
IF xPause THEN
    nSkip := nSkip + 1;
END_IF
IF Kase = 4 THEN
    ALib.FiltT := 0.0;
    ALib.SubstMode := 0;
    IF NOT xPause THEN
        IF n <= START + Pause + 2 THEN
            rGood := LREAL_TO_REAL(rL);
        END_IF
        // NEW-1.0.12 begin: the second copy is not in an older library
        IF n = START + Pause + 1 AND Spoil = 14 THEN
            pFlag := ADR(ALib.xGapOl2);
            pFlag^ := TRUE;
            nHit := nHit + 1;
        END_IF
        // NEW-1.0.12 end
        IF n = START + Pause + 1 AND Spoil = 13 THEN
            pFlag := ADR(ALib.xGapOld);
            pFlag^ := TRUE;
            nHit := nHit + 1;
        END_IF
        ALib(Raw := SEL(n > START + Pause + 2, 4.0 + LREAL_TO_REAL(rL) * 0.16, REAL#0.0), Sim := FALSE, TS := TsPin);
    END_IF
END_IF
IF n MOD MAX(Every, 1) = 0 THEN
    PauseCall(C := Twin, rPv := LREAL_TO_REAL(rT), xAway := xAway, xTrk := Kase = 2 AND n > 20, xCool := Cool, rTd := Td, rTs := TsPin, xSim := Kase = 6 AND n > START, xBad := FALSE); // from there on its simulated value is the 50 % that it has as output
    IF NOT xPause THEN
        r0 := Lib.Out;
        // NEW-1.0.11 begin: these memories are not in an older library (a script of the lab leaves the lines out)
        IF n = START + Pause + 1 AND Spoil > 0 AND Spoil <= 12 THEN
            nHit := nHit + 1;
            pCyc := ADR(Lib.fbTs);
            IF Spoil >= 9 THEN
                CASE Spoil OF
                    9:
                        pFlag := ADR(Lib.xSimOld);
                    10:
                        pFlag := ADR(Lib.xSimOl2);
                    11:
                        pFlag := ADR(Lib.xGapOld);
                ELSE
                    pFlag := ADR(Lib.xGapOl2);
                END_CASE
                pFlag^ := Spoil >= 11 OR Kase = 6;
            ELSIF Spoil <= 5 THEN
                pFlag := ADR(pCyc^.Gap);
                IF Spoil = 3 OR Spoil = 5 THEN
                    pFlag := ADR(Lib.xWaitOld);
                ELSIF Spoil = 4 THEN
                    pFlag := ADR(Lib.xWaitOl2);
                END_IF
                pFlag^ := Spoil <> 2;
                IF Spoil = 5 THEN
                    pFlag := ADR(Lib.xWaitOl2);
                    pFlag^ := TRUE;
                END_IF
            ELSE
                pTime := ADR(pCyc^.tStep);
                IF Spoil = 8 THEN
                    pTime := ADR(pCyc^.tOld);
                END_IF
                pTime^ := SEL(Spoil = 6, SEL(Spoil = 7, TIME(), T#1H), T#1MS);
            END_IF
        END_IF
        // NEW-1.0.11 end
        // NEW-2.0.0 begin: these memories are not in an older library
        IF n = START + Pause + 2 AND Spoil >= 15 AND Spoil <= 21 THEN
            nHit := nHit + 1;
            IF Spoil <= 16 THEN
                pFlag := SEL(Spoil = 15, ADR(Lib.xSoon2), ADR(Lib.xSoon));
                pFlag^ := TRUE;
            ELSIF Spoil <= 18 THEN
                pInt := ADR(Lib.nNew);
                pInt^ := SEL(Spoil = 17, 30000, 0);
            ELSE
                pBits := SEL(Spoil = 20, ADR(Lib.rNew1), ADR(Lib.rNew2));
                pBits^ := SEL(Spoil = 21, DWORD#16#42B40000, DWORD#16#7FC00000); // 90, or no number
            END_IF
        END_IF
        IF Spoil >= 22 AND (n = START + Pause + 3 OR (n = START + Pause + 2 AND (Spoil = 24 OR Spoil = 25))) THEN
            nHit := nHit + 1;
            pReal := ADR(Lib.rNew1);
            pReal^ := SEL(Spoil >= 26, REAL#1.0E11, REAL#200.0) * SEL(Spoil = 29 OR (Spoil MOD 2 = 0 AND Spoil <> 30), REAL#-1.0, REAL#1.0);
            IF Spoil <> 24 AND Spoil <> 25 AND Spoil < 29 THEN
                nHit := nHit + 1;
                pTwo := ADR(Lib.rNew2);
                pTwo^ := pReal^;
            END_IF
            // NEW-2.0.1 begin: the second copies are not in an older library
            IF Spoil >= 28 THEN
                nHit := nHit + 1;
                pTwo := ADR(Lib.rNew1b);
                pTwo^ := pReal^;
            END_IF
            IF Spoil = 28 THEN
                nHit := nHit + 1;
                pTwo := ADR(Lib.rNew2b);
                pTwo^ := pReal^;
            END_IF
            // NEW-2.0.1 end
        END_IF
        // NEW-2.0.0 end
        PauseCall(C := Lib, rPv := LREAL_TO_REAL(rL), xAway := xAway, xTrk := Kase = 2 AND n > 20, xCool := Cool, rTd := Td, rTs := TsPin, xSim := (Kase = 5 AND n > START AND NOT xSw) OR (Kase = 6 AND xSw), xBad := Kase = 7 AND n > START AND n <= START + Pause);
        Plain(Pv := LREAL_TO_REAL(rP), Sp := 50.0, Bad := Kase = 7 AND n > START AND n <= START + Pause, Auto := NOT xAway, OutMan := 50.0, Hold := TRUE, Safe := 0.0, Cool := Cool, Kp := 4.0, Ti := 120.0, Td := Td, Ts_ := 0.1 * INT_TO_REAL(MAX(Every, 1)));
        IF xRel THEN
            nCall := nCall + 1;
            IF nCall = 1 THEN
                StepOut := Lib.Out - r0;
                Moved := LREAL_TO_REAL(rL) - rPv0;
            END_IF
            xMoved := xMoved OR ABS(Lib.Out - r0) > 0.0001;
            IF NOT xMoved THEN
                nHeld := nHeld + 1;
            END_IF
        END_IF
    END_IF
END_IF
IF xRel THEN
    d := Lib.Out - Twin.Out;
    Up := MAX(Up, d);
    Dn := MIN(Dn, d);
    Secs := Secs + SEL(ABS(d) > 1.0, REAL#0.0, REAL#0.1);
    d := Plain.Out - Twin.Out;
    PlUp := MAX(PlUp, d);
    PlDn := MIN(PlDn, d);
    PlSecs := PlSecs + SEL(ABS(d) > 1.0, REAL#0.0, REAL#0.1);
    d := LREAL_TO_REAL(rL - rT);
    PvUp := MAX(PvUp, d);
    PvDn := MIN(PvDn, d);
END_IF
IF n >= START + Pause + Tail THEN
    HeldErr := SEL(Kase = 4, REAL#0.0, ALib.Pv - rGood);
    Busy := FALSE;
END_IF
END_FUNCTION_BLOCK

// The same variables in the same order as LibCycle of the library, which is INTERNAL there: OPC UA serves them, the compiler does not. Never called, only laid over fbTs
FUNCTION_BLOCK CycleImage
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
;
END_FUNCTION_BLOCK

FUNCTION PauseCall : BOOL
VAR_IN_OUT
    C : LibPid;
END_VAR
VAR_INPUT
    rPv : REAL;
    xAway : BOOL;
    xTrk : BOOL;
    xCool : BOOL;
    rTd : REAL;
    rTs : REAL;
    xSim : BOOL;
    xBad : BOOL;
END_VAR
C.PvLo := 0.0;
C.PvHi := 100.0;
C.SpLo := 0.0;
C.SpHi := 100.0;
C.OutLo := 0.0;
C.OutHi := 100.0;
C.SpRate := 0.0;
C.Dir := xCool;
C.Kp := 4.0;
C.Ti := 120.0;
C.Td := rTd;
C.OpSp := 50.0;
C.BadAct := SEL(xBad, 1, 0);
C.OpMode := SEL(xAway AND NOT xTrk, 2, 1);
IF xAway AND NOT xTrk THEN
    C.OpOut := 50.0;
END_IF
C(Pv := rPv, PvBad := xBad, TrkOn := xAway AND xTrk, TrkVal := 50.0, Sim := xSim, TS := rTs);
PauseCall := TRUE;
END_FUNCTION

// GVL Pauses
{attribute 'qualified_only'}
{attribute 'symbol' := 'readwrite'}
VAR_GLOBAL
    T : ARRAY[1..32] OF FB_PAUSE; // 1 to 16 test A4w, 17 to 32 test A4x, at the same time
END_VAR
