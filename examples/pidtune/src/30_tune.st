// The tuner of one loop, in % of span and % of output. It knows no controller: a binding (LibTune, FB_TuneBand) fills X, carries Drv and Val to
// the output, and writes WKp, WTi, WTd into the controller when Wr is TRUE. It proposes, the operator applies.
// Live is TRUE from an accepted start to the end of the test. It ends in the call that finds the reason; the chart shows it one call later.
// Call it in every cycle: a tuner that is no longer called in a test leaves the output at the last level of the relay.
FUNCTION_BLOCK FB_Tune
VAR_INPUT
    TS : REAL; // s since the last call
END_VAR
VAR_IN_OUT
    X : ST_TuneIn; // both in VAR_TEMP of the binding: no client can change them within the call
    P : ST_TunePar; // from F_SanePar
    H : ST_TuneHmi;
    Keep : ST_TuneKeep;
    Grp : INT; // lock shared by the loops of one plant: Id of the tuner that runs, 0 = none
    Evt : ST_TuneEvt;
END_VAR
VAR_OUTPUT
    Drv : BOOL; // the tuner drives the output with Val
    Val : REAL; // %
    Wr : BOOL; // one call: write the tuning below
    WKp : REAL;
    WTi : REAL;
    WTd : REAL;
    Live : BOOL;
    Reason : INT; // why the last test ended without a result
    Refused : INT; // why the last start was refused
    RunT : LREAL; // s since the start
    Seq : SEQ_Tune;
    nChart : INT; // times that the chart was put back
    Settle : FB_Settle;
    Relay : FB_Relay;
END_VAR
VAR
    xGo : BOOL; // a start on its way into the chart
    xShut : BOOL; // a close on its way
    xInit : BOOL;
    nId : INT; // the lock is taken and given back with the Id of the start
    rCtr : REAL; // in the relay these four are second copies of what Settle found: when the two differ, a client wrote into one
    rDz0 : REAL;
    rHz0 : REAL;
    rSp0 : REAL;
    xStart : BOOL;
    xAbort : BOOL;
    xApply : BOOL;
    xUndo : BOOL;
    xDrive : BOOL;
    xDriveOld : BOOL;
    nStepOld : INT;
    nLone : INT;
    nSteps : INT := 1; // the active step of the chart after its last call, one bit a step
    nNo : INT; // why a start is not possible now
    nEnd : INT;
    rSpan0 : REAL; // of the start of the test
    xDir0 : BOOL;
    rCalm : REAL := 90000.0; // s since the last call with X.Upset, also outside a test
    xUpset : BOOL; // there was one in this relay test
END_VAR
VAR_TEMP
    tStep : INT;
    tLive : BOOL;
    tSettled : BOOL;
    tSwung : BOOL;
    tClamp : BOOL;
    tNoD : BOOL;
    tTs : REAL;
    tRun : LREAL;
    tOut0 : REAL;
    tDz : REAL;
    tHz : REAL;
    tSp0 : REAL;
    tCtr : REAL;
    tVal : REAL;
    tCalm : REAL;
    tKu : REAL;
    tTu : REAL;
    tA : REAL;
    tB : REAL;
    tC : REAL;
    nRule : INT;
    rPKp : REAL;
    rPTi : REAL;
    rPTd : REAL;
END_VAR
tTs := TS;
IF NOT F_In(tTs, 0.0, 1.0) THEN
    tTs := 0.0;
END_IF
tLive := Live; // these flags once a call: a client may write them between two looks
tSettled := Settle.Done;
tSwung := Relay.Done;
tOut0 := Settle.Out0;
tDz := Settle.Dz;
tHz := Settle.Hz;
tSp0 := Settle.Sp0;
tCtr := rCtr;
tVal := Val;
// ---- commands: a page writes at any time. Cleared only when it was seen: one that comes just after the look is still there in the next call. Of several in one call the strongest counts
xAbort := H.OpAbort;
IF xAbort THEN
    H.OpAbort := FALSE;
END_IF
xApply := H.OpApply;
IF xApply THEN
    H.OpApply := FALSE;
END_IF
xStart := H.OpStart;
IF xStart THEN
    H.OpStart := FALSE;
END_IF
xUndo := H.OpUndo;
IF xUndo THEN
    H.OpUndo := FALSE;
END_IF

// ---- what was kept: a test that a restart cut off, numbers that are none, a result for another span
IF NOT xInit THEN
    xInit := TRUE;
    IF Keep.xRun THEN
        Reason := 23;
        F_Note(Evt := Evt, sTag := P.Tag, sWhat := 'aborted', sText := F_TuneText(23));
        tCtr := Keep.rOut0;
        IF Keep.xDrv AND X.Resume AND F_In(tCtr, 0.0, 100.0) THEN // cut off in the relay: the output of the last call was a level of the relay
            tOut0 := tCtr;
            xDriveOld := TRUE; // as at the end of a test: one call at the output from before it
        END_IF
    END_IF
END_IF
tKu := Keep.rKu;
tTu := Keep.rTu;
IF Keep.xValid AND_THEN (NOT F_IsTune(tKu, tTu, 0.0) OR_ELSE tTu <= 0.0) THEN
    Keep.xValid := FALSE;
END_IF
IF Keep.xFresh AND NOT Keep.xValid THEN
    Keep.xFresh := FALSE;
    IF NOT tLive THEN // during a test there is no result to close, and the close would hit the one that comes
        xShut := TRUE;
        Refused := 22;
        F_Note(Evt := Evt, sTag := P.Tag, sWhat := 'refused', sText := F_TuneText(22));
    END_IF
END_IF
IF NOT F_IsTune(1.0, ABS(Keep.rAmp), ABS(Keep.rHz)) OR_ELSE NOT F_IsNum(ADR(Keep.rDz)) THEN // shown only
    Keep.rAmp := 0.0;
    Keep.rHz := 0.0;
    Keep.rDz := 0.0;
END_IF
IF Keep.xFresh AND NOT tLive AND_THEN (NOT F_IsNum(ADR(Keep.rSpan)) OR_ELSE X.Span <> Keep.rSpan OR X.Dir <> Keep.xDir) THEN // Kp is per % of span: it would be another gain
    Keep.xFresh := FALSE;
    xShut := TRUE;
    Refused := 21;
    F_Note(Evt := Evt, sTag := P.Tag, sWhat := 'refused', sText := F_TuneText(21));
END_IF

// ---- the rule and its proposal
nRule := H.Rule;
IF nRule >= 1 AND nRule <= SEL(X.HasTd, 2, 3) THEN
    Keep.nRule := nRule;
END_IF
IF Keep.nRule < 1 OR Keep.nRule > SEL(X.HasTd, 2, 3) THEN
    Keep.nRule := LIMIT(1, P.Rule0, SEL(X.HasTd, 2, 3));
END_IF
H.Rule := Keep.nRule;
F_Propose(nRule := Keep.nRule, xValid := Keep.xValid, rKu := tKu, rTu := tTu, rLag := Keep.rLag, P := P, rKp => rPKp, rTi => rPTi, rTd => rPTd, xClamp => tClamp, xNoD => tNoD);

// ---- may a test start
nNo := 0;
IF X.PvBad THEN
    nNo := 12;
ELSIF NOT X.Auto THEN
    nNo := 11;
ELSIF X.Held THEN
    nNo := 15;
ELSIF Grp <> 0 THEN
    nNo := 16;
ELSIF MIN(X.U - X.OutLo, X.OutHi - X.U) < 2.0 THEN
    nNo := 14;
END_IF

Wr := FALSE;
nEnd := 0;
IF xAbort THEN
    IF tLive THEN
        nEnd := 1;
    ELSIF xGo THEN
        nNo := 1; // the chart checks in this call
    ELSE
        xShut := TRUE;
        Refused := 0;
        Reason := 0;
        Keep.xFresh := FALSE;
    END_IF
ELSIF xApply THEN
    IF Keep.xFresh AND NOT tLive AND NOT xGo THEN // only a result just measured, and once: a second one would overwrite the old values
        Keep.rOldKp := X.Kp;
        Keep.rOldTi := X.Ti;
        Keep.rOldTd := X.Td;
        Keep.rOldSpan := X.Span;
        Keep.xOldDir := X.Dir;
        Keep.xOld := TRUE;
        Keep.sApp := Evt.sNow;
        Keep.sBy := H.Who;
        H.Who := '';
        WKp := rPKp;
        WTi := rPTi;
        WTd := rPTd;
        Wr := TRUE;
        Keep.xFresh := FALSE;
        xShut := TRUE;
        Refused := 0;
        F_Note(Evt := Evt, sTag := P.Tag, sWhat := 'applied', sText := F_KpTi(rPKp, rPTi, rPTd));
    END_IF
ELSIF xStart THEN
    IF tLive OR xGo THEN
        Refused := 17;
        F_Note(Evt := Evt, sTag := P.Tag, sWhat := 'refused', sText := F_TuneText(17));
    ELSE
        xGo := TRUE;
        xShut := FALSE;
    END_IF
ELSIF xUndo THEN
    IF Keep.xOld AND NOT tLive AND NOT xGo THEN
        tA := Keep.rOldKp;
        tB := Keep.rOldTi;
        tC := Keep.rOldTd;
        IF NOT F_IsTune(tA, tB, tC) OR_ELSE NOT F_IsNum(ADR(Keep.rOldSpan)) OR_ELSE tA < 0.001 OR_ELSE (X.NeedTi AND tB < 0.001) THEN
            Refused := 22;
            Keep.xOld := FALSE;
        ELSE
            Refused := SEL(X.Span <> Keep.rOldSpan OR X.Dir <> Keep.xOldDir, 0, 21);
        END_IF
        IF Refused = 0 THEN
            WKp := tA;
            WTi := tB;
            WTd := tC;
            Wr := TRUE;
            Keep.xOld := FALSE;
            Keep.sApp := Evt.sNow;
            Keep.sBy := H.Who;
            H.Who := '';
            F_Note(Evt := Evt, sTag := P.Tag, sWhat := 'undone', sText := F_KpTi(tA, tB, tC));
        ELSE
            F_Note(Evt := Evt, sTag := P.Tag, sWhat := 'refused', sText := F_TuneText(Refused));
        END_IF
    END_IF
END_IF

// ---- must the test end
tStep := Seq.nStep; // once: a client may write it between two looks
IF tLive AND nEnd = 0 THEN
    tRun := RunT + tTs;
    IF NOT F_InL(tRun, 0.0, 90000.0) THEN
        tRun := 0.0;
        nEnd := 24;
    END_IF
    RunT := tRun;
    // the memory first: what follows calculates with it
    IF nEnd <> 0 OR tStep < 1 OR tStep > 3 THEN
        nEnd := 24;
    ELSIF tSwung AND NOT (tStep = 3 AND Relay.Good = 3) OR tSettled AND NOT F_In(Settle.SetT, P.TSet - 0.01, 90000.0) AND tStep = 2 THEN
        nEnd := 24; // a result that nobody measured
    ELSIF tStep = 3 AND_THEN (NOT (F_In(tOut0, 0.0, 100.0) AND F_In(tDz, 2.0, 50.0) AND F_In(tHz, 0.05, 50.0) AND F_IsNum(ADR(tSp0)) AND F_In(tCtr, 0.0, 100.0) AND F_In(rDz0, 2.0, 50.0)
        AND F_In(rHz0, 0.05, 50.0) AND F_IsNum(ADR(rSp0)) AND F_In(tVal, 0.0, 100.0)) OR_ELSE (tOut0 <> tCtr OR tDz <> rDz0 OR tHz <> rHz0 OR tSp0 <> rSp0)) THEN
        nEnd := 24;
    ELSIF X.PvBad THEN
        nEnd := 2;
    ELSIF NOT X.Auto THEN
        nEnd := 5;
    ELSIF X.Held OR (xDriveOld AND ABS(X.U - tVal) > 0.01) THEN // the second: the output is not what the tuner gave
        nEnd := 6;
    ELSIF Grp <> nId THEN
        nEnd := 16;
    ELSIF X.Span <> rSpan0 OR X.Dir <> xDir0 THEN
        nEnd := 20;
    ELSIF tStep = 3 AND ABS(X.Sp - tSp0) > P.H0 THEN
        nEnd := 18;
    ELSIF tStep = 3 AND ABS(X.E) > P.Guard THEN
        nEnd := 3;
    ELSIF tStep = 3 AND (tOut0 - tDz < X.OutLo - 0.01 OR tOut0 + tDz > X.OutHi + 0.01) THEN
        nEnd := 9; // a relay that is cut by a limit gives a wrong Ku, too high
    ELSIF tRun >= P.TMax THEN
        nEnd := SEL(tStep = 3, 8, 4);
    END_IF
END_IF

// ---- a disturbance that the output does not show. Its dip comes after the dead time and would count as noise: the settling begins when TSet has passed since the last one, before the start or after it
tCalm := rCalm;
IF X.Upset OR_ELSE NOT F_In(tCalm, 0.0, 90000.0) THEN // spoiled: only a longer settling
    tCalm := 0.0;
ELSE
    tCalm := MIN(tCalm + tTs, 90000.0);
END_IF
rCalm := tCalm;
IF tLive AND tStep = 3 AND X.Upset THEN // the relay has begun: the result gets a mark
    xUpset := TRUE;
END_IF

// ---- the measurement of the step
IF tLive AND nEnd = 0 THEN
    IF tStep = 2 AND NOT tSettled THEN
        Settle(RST := tCalm < P.TSet, X := X, P := P, TS := tTs);
        nEnd := Settle.Fail;
        tSettled := Settle.Done;
    ELSIF tStep = 3 THEN
        Relay(RST := FALSE, E := X.E, Hz := tHz, Dz := tDz, TS := tTs);
        nEnd := Relay.Fail;
        tSwung := Relay.Done;
        tA := Relay.Ku;
        tB := Relay.Tu;
        IF nEnd = 0 AND tSwung AND_THEN (NOT F_IsTune(tA, tB, 0.0) OR_ELSE tB <= 0.0) THEN
            nEnd := 24;
        END_IF
    END_IF
END_IF

// ---- the end of the test
IF tLive AND (nEnd <> 0 OR tSwung) THEN
    tLive := FALSE;
    Refused := 0; // 'a test is running' is no longer true
    IF Grp = nId THEN
        Grp := 0;
    END_IF
    IF nEnd <> 0 THEN
        Reason := nEnd;
        F_Note(Evt := Evt, sTag := P.Tag, sWhat := 'aborted', sText := F_TuneText(nEnd));
    ELSE
        Keep.xFresh := TRUE;
        Keep.xValid := TRUE;
        Keep.rSpan := X.Span;
        Keep.xDir := X.Dir;
        tKu := tA;
        tTu := tB;
        Keep.rKu := tKu;
        Keep.rTu := tTu;
        Keep.rAmp := Relay.Amp;
        Keep.rLag := Relay.Lag;
        Keep.rHz := tHz;
        Keep.rDz := tDz;
        Keep.xUpset := xUpset;
        Keep.sRes := Evt.sNow;
        F_Propose(nRule := Keep.nRule, xValid := Keep.xValid, rKu := tKu, rTu := tTu, rLag := Keep.rLag, P := P, rKp => rPKp, rTi => rPTi, rTd => rPTd, xClamp => tClamp, xNoD => tNoD);
        F_Note(Evt := Evt, sTag := P.Tag, sWhat := 'result', sText := CONCAT(CONCAT('Ku ', F_Dec(tKu, 2)), CONCAT(CONCAT(', Tu ', F_Dec(tTu, 1)), SEL(Keep.xUpset, ' s', ' s, disturbed by a trip'))));
    END_IF
END_IF

// OPC UA serves the step flags of a chart too. The active step is not the one that the last call left: a client wrote the flags. Without this the chart could stand still
// for ever, or begin a new test around a level of the relay. It starts again from its first step
IF F_Steps(Seq.Idle._x, Seq.CheckIt._x, Seq.Settling._x, Seq.Swinging._x, Seq.HasResult._x, Seq.Aborted._x) <> nSteps THEN
    Seq := ChartStart.Tune;
    nChart := MIN(nChart + 1, 30000);
    IF tLive THEN
        tLive := FALSE;
        Reason := 24;
        IF Grp = nId THEN
            Grp := 0;
        END_IF
        F_Note(Evt := Evt, sTag := P.Tag, sWhat := 'aborted', sText := F_TuneText(24));
    END_IF
END_IF
Seq(Go := xGo, Refuse := nNo, Waiting := Keep.xFresh, Settled := tSettled, Swung := tSwung, Stop := Reason <> 0, Shut := xShut, TS := tTs);
nSteps := F_Steps(Seq.Idle._x, Seq.CheckIt._x, Seq.Settling._x, Seq.Swinging._x, Seq.HasResult._x, Seq.Aborted._x);
tStep := Seq.nStep;
// the chart is in a test that the block does not know, for more than the one call at the end of a test: one of the two was written from outside. Without this the chart would wait for ever
nLone := SEL(NOT tLive AND (tStep = 2 OR tStep = 3) AND Reason = 0, 0, LIMIT(0, nLone, 2) + 1);
IF nLone > 2 THEN
    nLone := 0;
    Reason := 24;
    IF Grp = nId THEN
        Grp := 0;
    END_IF
    F_Note(Evt := Evt, sTag := P.Tag, sWhat := 'aborted', sText := F_TuneText(24));
END_IF

// ---- a new step
IF tStep <> nStepOld THEN
    CASE tStep OF
        0:
            xShut := FALSE;
        1:
            xGo := FALSE;
            xShut := FALSE;
            Reason := 0;
            Refused := Seq.nNo;
            IF Refused = 0 THEN
                tLive := TRUE;
                nId := P.Id;
                Grp := nId;
                RunT := 0.0;
                xUpset := FALSE;
                Keep.xFresh := FALSE;
                rSpan0 := X.Span;
                xDir0 := X.Dir;
                Settle(RST := TRUE, X := X, P := P, TS := tTs);
                Relay(RST := TRUE, E := X.E, Hz := 1.0, Dz := 1.0, TS := tTs);
                H.nTest := H.nTest + 1;
                tCtr := X.U;
                rCtr := tCtr;
                F_Note(Evt := Evt, sTag := P.Tag, sWhat := 'started', sText := '');
            ELSE
                F_Note(Evt := Evt, sTag := P.Tag, sWhat := 'refused', sText := F_TuneText(Refused));
            END_IF
        3:
            tOut0 := Settle.Out0;
            tDz := Settle.Dz;
            tHz := Settle.Hz;
            tSp0 := Settle.Sp0;
            IF NOT (F_In(tOut0, X.OutLo, X.OutHi) AND F_In(tDz, 2.0, 50.0) AND F_In(tHz, 0.05, 50.0) AND F_IsNum(ADR(tSp0))) THEN
                tOut0 := X.U; // spoiled between the two steps: nothing moves, and the next call ends the test
                tDz := 0.0;
                tHz := 0.0;
                tSp0 := 0.0;
            END_IF
            tCtr := tOut0;
            rCtr := tOut0;
            rDz0 := tDz;
            rHz0 := tHz;
            rSp0 := tSp0;
            Relay(RST := TRUE, E := X.E, Hz := tHz, Dz := tDz, TS := tTs);
    END_CASE
    nStepOld := tStep;
END_IF

// ---- the output: the relay, and after it one call at the output from before the test, where the tuner is still entitled to it
xDrive := tLive AND tStep = 3;
Drv := FALSE;
IF xDrive THEN
    Drv := TRUE;
    Val := LIMIT(X.OutLo, tOut0 + SEL(Relay.High, -tDz, tDz), X.OutHi);
ELSIF xDriveOld THEN
    // by the state of the loop, not by the reason: two things can happen in one call
    IF X.Held THEN
        Drv := FALSE; // the interlock has it
    ELSIF NOT X.Auto THEN
        Drv := NOT X.ManSet; // a manual output stands; without one the relay's last level would
    ELSIF X.PvBad THEN
        Drv := X.KeepOut; // the controller's own action for a bad value; if that is to hold, then not the relay's last level
    ELSE
        Drv := TRUE;
    END_IF
    // the output from before the test. Its two copies are the same; if one was spoiled, the one nearer to the present output, which is one relay step away
    tA := X.U;
    IF F_In(tOut0, 0.0, 100.0) AND_THEN (NOT F_In(tCtr, 0.0, 100.0) OR_ELSE ABS(tOut0 - X.U) <= ABS(tCtr - X.U)) THEN
        tA := tOut0;
    ELSIF F_In(tCtr, 0.0, 100.0) THEN
        tA := tCtr;
    END_IF
    Val := LIMIT(X.OutLo, tA, X.OutHi);
END_IF
xDriveOld := xDrive;

// ---- the page
H.nStep := tStep;
IF tLive OR xGo OR tStep <> 0 THEN
    H.Ask := FALSE; // the question before a start, asked again by a late click
END_IF
H.StepT := Seq.rTime;
H.Live := tLive;
H.Cycle := Relay.Cycle;
H.Good := Relay.Good;
CASE tStep OF
    2: H.Progress := 20.0 * MIN(Settle.SetT / P.TSet, 1.0);
    3: H.Progress := SEL(Relay.Cycle > 0, 20.0, 40.0 + 20.0 * INT_TO_REAL(Relay.Good));
    4: H.Progress := 100.0;
ELSE
    H.Progress := 0.0;
END_CASE
H.Fault := Reason <> 0 OR Refused <> 0;
H.Info := F_TuneText(SEL(Refused <> 0, Reason, Refused));
H.Fresh := Keep.xFresh;
H.Valid := Keep.xValid;
H.Upset := Keep.xUpset AND Keep.xValid;
H.Ku := tKu;
H.Tu := tTu;
H.Amp := Keep.rAmp;
H.Hz := Keep.rHz;
H.Dz := Keep.rDz;
H.PKp := rPKp;
H.PTi := rPTi;
H.PTd := rPTd;
H.DKp := (rPKp - X.Kp) / MAX(ABS(X.Kp), 0.001) * 100.0;
H.DTi := (rPTi - X.Ti) / MAX(ABS(X.Ti), 0.1) * 100.0;
H.Clamp := tClamp;
H.NoD := tNoD;
H.CanUndo := Keep.xOld AND NOT tLive;
H.OldKp := Keep.rOldKp;
H.OldTi := Keep.rOldTi;
H.OldTd := Keep.rOldTd;
H.sRes := Keep.sRes;
H.sApp := Keep.sApp;
H.sBy := Keep.sBy;
H.HasTd := X.HasTd;
H.Dir := X.Dir;
H.OutLo := X.OutLo;
H.OutHi := X.OutHi;
H.PvSp := X.PvSp;
H.Out := SEL(Drv, X.U, Val);
H.Ctr := tCtr;
H.D0 := P.D0;
Keep.xRun := tLive;
Keep.xDrv := xDrive;
IF xDrive THEN
    Keep.rOut0 := tOut0;
END_IF
Live := tLive;
H.Guard := P.Guard;
END_FUNCTION_BLOCK

// The tuning that a rule gives for Ku and Tu, inside the limits; zeros without a result. A function: an ACTION of the block has its own copy of
// the block's VAR_TEMP, so results written there do not come back
FUNCTION F_Propose : BOOL
VAR_INPUT
    nRule : INT;
    xValid : BOOL;
    rKu : REAL;
    rTu : REAL;
    rLag : REAL; // apparent dead time, s
END_VAR
VAR_IN_OUT
    P : ST_TunePar;
END_VAR
VAR_OUTPUT
    rKp : REAL;
    rTi : REAL;
    rTd : REAL;
    xClamp : BOOL;
    xNoD : BOOL; // PID rule without its D part
END_VAR
rKp := 0.0;
rTi := 0.0;
rTd := 0.0;
xClamp := FALSE;
xNoD := FALSE;
F_Propose := xValid;
IF NOT xValid THEN
    RETURN;
END_IF
CASE nRule OF
    2: // fast PI, Ziegler and Nichols
        rKp := 0.45 * rKu;
        rTi := rTu / 1.2;
    3: // PID, Tyreus and Luyben
        rKp := rKu / 2.2;
        rTi := 2.2 * rTu;
        // With a dead time much longer than the lag this Td makes the loop unstable: the D part of the controller (its filter is Td / 10) has 11 times Kp at the
        // frequency of the second and third turn. In 572 calculated tests (one and two lags, gain 0.5 to 2, noise) the loop gain there stayed below 0.65
        // up to 0.34 Tu and passed 1 above 0.42 Tu. Without a measured dead time: no D part
        xNoD := NOT F_In(rLag, 0.001, 0.34 * rTu);
        rTd := SEL(xNoD, rTu / 6.3, 0.0);
ELSE // calm PI, Tyreus and Luyben
    rKp := rKu / 3.2;
    rTi := 2.2 * rTu;
END_CASE
xClamp := rKp < P.KpMin OR rKp > P.KpMax OR rTi < P.TiMin OR rTi > P.TiMax;
rKp := LIMIT(P.KpMin, rKp, P.KpMax);
rTi := LIMIT(P.TiMin, rTi, P.TiMax);
END_FUNCTION

// The steps of the chart that are active, one bit each
FUNCTION F_Steps : INT
VAR_INPUT
    x1 : BOOL;
    x2 : BOOL;
    x3 : BOOL;
    x4 : BOOL;
    x5 : BOOL;
    x6 : BOOL;
END_VAR
F_Steps := BOOL_TO_INT(x1) + 2 * BOOL_TO_INT(x2) + 4 * BOOL_TO_INT(x3) + 8 * BOOL_TO_INT(x4) + 16 * BOOL_TO_INT(x5) + 32 * BOOL_TO_INT(x6);
END_FUNCTION

// The chart as it is before its first call. Without the attribute symbol: a client does not see this list
// GVL ChartStart
{attribute 'qualified_only'}
VAR_GLOBAL
    Tune : SEQ_Tune;
END_VAR
