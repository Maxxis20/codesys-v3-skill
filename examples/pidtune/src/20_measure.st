// Step Settle: the loop must be steady for TSet without a break. Nothing is moved. Measures the mean output and the noise, and from them the relay.
FUNCTION_BLOCK FB_Settle
VAR_INPUT
    RST : BOOL;
    TS : REAL;
END_VAR
VAR_IN_OUT
    X : ST_TuneIn;
    P : ST_TunePar;
END_VAR
VAR_OUTPUT
    Done : BOOL; // stays until RST
    Fail : INT; // 9 no room for the relay; 19 too noisy: a swing of twice the hysteresis would pass the guard
    SetT : REAL; // s steady so far
    Out0 : REAL; // mean output, %
    Noise : REAL; // half of peak to peak, % of span
    Hz : REAL; // hysteresis, % of span
    Dz : REAL; // relay step, %
    Sp0 : REAL; // the set value the loop was steady at, % of span
END_VAR
VAR
    rSum : LREAL;
    rT : LREAL;
    rSlow : LREAL; // the error behind a filter of 5 s: a slow drift is no noise
    rHi : LREAL;
    rLo : LREAL;
    rULo : REAL; // lowest and highest output so far: the mean lies between them
    rUHi : REAL;
END_VAR
VAR_TEMP
    tTs : REAL;
    tT : LREAL;
    tSum : LREAL;
    tSlow : LREAL;
    tHi : LREAL;
    tLo : LREAL;
    tSp0 : REAL;
    tNoise : REAL;
    tOut : REAL;
    tHz : REAL;
    tDz : REAL;
END_VAR
tTs := TS;
IF NOT F_In(tTs, 0.0, 1.0) THEN
    tTs := 0.0;
END_IF
tT := rT;
tSum := rSum;
tSlow := rSlow;
tHi := rHi;
tLo := rLo;
tSp0 := Sp0;
// the second line: memory that a client spoiled. The time starts again
IF RST OR ABS(X.E) >= P.Band
    OR_ELSE NOT (F_InL(tT, 0.0, P.TSet + 1.0) AND F_InL(tSum, 0.0, 1.0E6) AND F_InL(tSlow, -1000.0, 1000.0) AND F_InL(tHi, -1000.0, 1000.0) AND F_InL(tLo, -1000.0, 1000.0) AND F_IsNum(ADR(tSp0)))
    OR_ELSE ABS(X.Sp - tSp0) > 0.5 * P.H0 THEN
    Done := FALSE;
    Fail := 0;
    rSum := 0.0;
    rT := 0.0;
    rSlow := X.E;
    rHi := -1000.0;
    rLo := 1000.0;
    rULo := X.U;
    rUHi := X.U;
    Sp0 := X.Sp;
    SetT := 0.0;
    Noise := 0.0;
    Out0 := 0.0; // nothing of the test before: with these no relay starts
    Hz := 0.0;
    Dz := 0.0;
    RETURN;
END_IF
tT := tT + tTs;
tSum := tSum + REAL_TO_LREAL(X.U) * tTs;
tSlow := tSlow + (X.E - tSlow) * tTs / (5.0 + tTs);
tNoise := 0.0;
IF tT > 5.0 THEN
    tHi := MAX(tHi, X.E - tSlow);
    tLo := MIN(tLo, X.E - tSlow);
    tNoise := LREAL_TO_REAL((tHi - tLo) / 2.0);
END_IF
rULo := MIN(rULo, X.U);
rUHi := MAX(rUHi, X.U);
rT := tT;
rSum := tSum;
rSlow := tSlow;
rHi := tHi;
rLo := tLo;
Noise := tNoise;
SetT := LREAL_TO_REAL(tT);
IF tT >= P.TSet - 0.001 THEN
    tOut := LREAL_TO_REAL(tSum / tT);
    IF NOT F_In(tOut, rULo - 0.01, rUHi + 0.01) THEN
        rT := -1.0; // no mean of what was measured: again, from the next call on
        RETURN;
    END_IF
    tHz := MAX(P.H0, 3.0 * tNoise);
    tDz := MIN(P.D0, MIN(tOut - X.OutLo, X.OutHi - tOut));
    Out0 := tOut;
    Hz := tHz;
    Dz := tDz;
    IF tDz < 2.0 THEN
        Fail := 9;
    ELSIF 2.0 * tHz >= P.Guard THEN
        Fail := 19;
    ELSE
        Done := TRUE;
    END_IF
END_IF
END_FUNCTION_BLOCK

// Step Relay (Astrom and Hagglund): High until the error falls to -Hz, Low until it rises to +Hz. A cycle runs from one switch to High to the
// next. The first cycle is dropped. Good counts how many of the last cycles agree within 10 % in period and in amplitude; three make a result:
// Ku = 4 Dz / (pi sqrt(a2 - Hz2)), Tu = the period. A swing below 2 Hz is no result: the root is noise and there is no dead time to find.
// Lag, the apparent dead time: s from a switch until the PV has turned, that is, has left its extreme by more than 0.7 Hz (the noise is at most 0.67 Hz
// from peak to peak); the longest of the three cycles.
FUNCTION_BLOCK FB_Relay
VAR_INPUT
    RST : BOOL;
    E : REAL; // the three in every call
    Hz : REAL;
    Dz : REAL;
    TS : REAL;
END_VAR
VAR_OUTPUT
    High : BOOL;
    Done : BOOL;
    Fail : INT; // 7 not repeatable, 10 swing too small, 24 the memory was spoiled
    Cycle : INT; // full cycles so far
    Good : INT; // 0 to 3
    HalfMin : REAL; // shortest half cycle, s
    Ku : REAL;
    Tu : REAL;
    Amp : REAL; // half of peak to peak, mean of the cycles that agree, also of a swing that was refused
    Lag : REAL; // s
END_VAR
VAR
    rT : LREAL;
    rTSw : LREAL; // last switch
    rTUp : LREAL; // last switch to High
    xSw : BOOL; // there was one
    xUp : BOOL;
    rHi : REAL;
    rLo : REAL;
    aP : ARRAY[1..3] OF REAL; // period and amplitude of the last cycles, the newest first
    aA : ARRAY[1..3] OF REAL;
    aL : ARRAY[1..3] OF REAL; // Lag of the last cycles
    rExt : REAL; // extreme since the last switch, in the direction in which the error still runs
    rLagH : REAL; // Lag of this half cycle so far, of this cycle so far
    rLagC : REAL;
END_VAR
VAR_TEMP
    tE : REAL;
    tHz : REAL;
    tDz : REAL;
    tTs : REAL;
    tT : LREAL;
    tTSw : LREAL;
    tTUp : LREAL;
    tHi : REAL;
    tLo : REAL;
    tHalf : REAL;
    tAmp : REAL;
    tP : ARRAY[1..3] OF REAL;
    tA : ARRAY[1..3] OF REAL;
    tL : ARRAY[1..3] OF REAL;
    tExt : REAL;
    tLagH : REAL;
    tLagC : REAL;
    tDirE : REAL;
    xOk : BOOL;
    xUpNow : BOOL;
    nCyc : INT;
    nGood : INT;
    rPHi : REAL;
    rPLo : REAL;
    rAHi : REAL;
    rALo : REAL;
    rPSum : REAL;
    rASum : REAL;
    k : INT;
END_VAR
tE := E;
tHz := Hz;
tDz := Dz;
tTs := TS;
IF RST THEN
    High := tE >= 0.0;
    Done := FALSE;
    Fail := 0;
    Cycle := 0;
    Good := 0;
    HalfMin := 0.0;
    Amp := 0.0;
    Ku := 0.0; // nothing of the test before
    Tu := 0.0;
    Lag := 0.0;
    rExt := -1000.0;
    rLagH := 0.0;
    rLagC := 0.0;
    rT := 0.0;
    rTSw := 0.0;
    rTUp := 0.0;
    FOR k := 1 TO 3 DO
        aP[k] := 0.0;
        aA[k] := 0.0;
        aL[k] := 0.0;
    END_FOR
    xSw := FALSE;
    xUp := FALSE;
    rHi := tE;
    rLo := tE;
    RETURN;
END_IF
IF Done OR Fail <> 0 THEN
    RETURN;
END_IF
tT := rT;
tTSw := rTSw;
tTUp := rTUp;
tHi := rHi;
tLo := rLo;
tHalf := HalfMin;
tExt := rExt;
tLagH := rLagH;
tLagC := rLagC;
xOk := F_In(tE, -1000.0, 1000.0) AND F_In(tHz, 0.05, 50.0) AND F_In(tDz, 2.0, 50.0) AND F_In(tTs, 0.0, 1.0);
xOk := xOk AND_THEN (F_InL(tT, 0.0, 90000.0) AND_THEN (F_InL(tTSw, 0.0, tT) AND F_InL(tTUp, 0.0, tT)));
xOk := xOk AND F_In(tHi, -1000.0, 1000.0) AND F_In(tLo, -1000.0, 1000.0) AND F_In(tHalf, 0.0, 90000.0) AND F_In(Amp, 0.0, 1000.0);
xOk := xOk AND F_In(tExt, -1000.0, 1000.0) AND F_In(tLagH, 0.0, 90000.0) AND F_In(tLagC, 0.0, 90000.0);
FOR k := 1 TO 3 DO
    tP[k] := aP[k];
    tA[k] := aA[k];
    tL[k] := aL[k];
    xOk := xOk AND F_In(tP[k], 0.0, 90000.0) AND F_In(tA[k], 0.0, 1000.0) AND F_In(tL[k], 0.0, 90000.0);
END_FOR
IF NOT xOk THEN
    Fail := 24;
    RETURN;
END_IF
tT := tT + tTs;
tHi := MAX(tHi, tE);
tLo := MIN(tLo, tE);
tDirE := SEL(High, -tE, tE); // after a switch the error runs on for the dead time
tExt := MAX(tExt, tDirE);
IF tDirE >= tExt - 0.7 * tHz THEN
    tLagH := LREAL_TO_REAL(tT - tTSw);
END_IF
IF SEL(High, tE > tHz, tE < -tHz) THEN
    xUpNow := NOT High;
    High := xUpNow;
    IF xSw AND (tHalf <= 0.0 OR tT - tTSw < tHalf) THEN
        tHalf := LREAL_TO_REAL(tT - tTSw);
        HalfMin := tHalf;
    END_IF
    xSw := TRUE;
    rTSw := tT;
    tLagC := MAX(tLagC, tLagH);
    tLagH := 0.0;
    tExt := -1000.0;
    IF xUpNow THEN
        IF xUp THEN // a full cycle
            nCyc := LIMIT(0, Cycle, 99) + 1;
            Cycle := nCyc;
            FOR k := 3 TO 2 BY -1 DO
                tP[k] := tP[k - 1];
                tA[k] := tA[k - 1];
                tL[k] := tL[k - 1];
            END_FOR
            tP[1] := LREAL_TO_REAL(tT - tTUp);
            tA[1] := (tHi - tLo) / 2.0;
            tL[1] := tLagC;
            nGood := 0;
            rPHi := tP[1];
            rPLo := tP[1];
            rAHi := tA[1];
            rALo := tA[1];
            rPSum := 0.0;
            rASum := 0.0;
            FOR k := 1 TO MIN(nCyc - 1, 3) DO
                rPHi := MAX(rPHi, tP[k]);
                rPLo := MIN(rPLo, tP[k]);
                rAHi := MAX(rAHi, tA[k]);
                rALo := MIN(rALo, tA[k]);
                IF rPHi - rPLo > 0.1 * rPLo OR rAHi - rALo > 0.1 * rALo THEN
                    EXIT;
                END_IF
                nGood := k;
                rPSum := rPSum + tP[k];
                rASum := rASum + tA[k];
            END_FOR
            tAmp := tA[1];
            IF nGood > 0 THEN
                tAmp := rASum / INT_TO_REAL(nGood);
            END_IF
            Good := nGood;
            Amp := tAmp;
            IF nGood = 3 THEN
                IF tAmp >= 2.0 * tHz THEN
                    Tu := rPSum / 3.0;
                    Lag := MAX(tL[1], tL[2], tL[3]);
                    Ku := 4.0 * tDz / (3.14159265 * SQRT(tAmp * tAmp - tHz * tHz));
                    Done := TRUE;
                ELSE
                    Fail := 10;
                END_IF
            ELSIF nCyc >= 10 THEN
                Fail := 7;
            END_IF
            FOR k := 1 TO 3 DO
                aP[k] := tP[k];
                aA[k] := tA[k];
                aL[k] := tL[k];
            END_FOR
        END_IF
        xUp := TRUE;
        rTUp := tT;
        tLagC := 0.0;
        tHi := tE;
        tLo := tE;
    END_IF
END_IF
rT := tT;
rHi := tHi;
rLo := tLo;
rExt := tExt;
rLagH := tLagH;
rLagC := tLagC;
END_FUNCTION_BLOCK
