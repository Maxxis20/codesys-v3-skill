// One step of a recipe, as delivered (recipes.json): value, lowest and highest of each parameter
TYPE ST_RStep :
STRUCT
    Phase : INT; // CFG.ph...
    Wait : BOOL; // FALSE: the procedure goes on as soon as the phase runs
    nP : INT; // parameters in use
    P : ARRAY[1..3] OF REAL;
    Lo : ARRAY[1..3] OF REAL;
    Hi : ARRAY[1..3] OF REAL;
END_STRUCT
END_TYPE

TYPE ST_Recipe :
STRUCT
    Name : STRING(20);
    Ver : INT;
    Size : REAL; // kg, nominal
    SizeMin : REAL;
    SizeMax : REAL;
    nStep : INT;
    aS : ARRAY[1..12] OF ST_RStep;
END_STRUCT
END_TYPE

// The recipes. Master = the values that every batch starts from; control recipe = the copy of one batch, scaled to its size and free to edit within
// the limits until START. Steps, order and limits come from recipes.json and are constants; only values and versions are kept here, RETAIN.
// Every edit is checked here, whatever the page let through. UserLevel is a placeholder: a real plant takes it from the user management.
FUNCTION_BLOCK FB_RECIPES
VAR_INPUT
    OpSel : INT := 1; // recipe to load
    OpLoad : BOOL; // operator pulses, cleared by the block
    EdStep : INT; // step in the editor; a new number fetches its values
    EdP1 : REAL;
    EdP2 : REAL;
    EdP3 : REAL;
    EdSave : BOOL; // into the control recipe
    OpToMst : BOOL; // the control recipe becomes the master, version + 1; level 2
    OpDeliv : BOOL; // the masters as delivered; level 2
    UserLevel : INT := 1; // 1 operator, 2 recipe manager
    Frozen : BOOL; // a batch is active
    MT : LREAL;
END_VAR
VAR_INPUT RETAIN
    OpSize : REAL := 800.0; // kg, size of the next batch
END_VAR
VAR_IN_OUT
    Evt : FB_EVTS;
END_VAR
VAR_OUTPUT
    Ok : BOOL; // a control recipe is loaded and everything in it is within its limits
    Msg : INT; // answer to the last action: 0 none, 1 done, 2 value out of range, 3 size out of range, 4 a batch is active, 5 level too low, 6 no such recipe or step
    Mass : REAL; // kg, sum of the doses
    aNeed : ARRAY[1..CFG.nMat] OF REAL; // kg of each material
    Dest : INT; // product tank of the TRANSFER
    EdLo1 : REAL; // limits of the step in the editor
    EdHi1 : REAL;
    EdLo2 : REAL;
    EdHi2 : REAL;
    EdLo3 : REAL;
    EdHi3 : REAL;
END_VAR
VAR_OUTPUT RETAIN
    nCtl : INT; // recipe of the control recipe, 0 = none
    CtlVer : INT;
    CtlSize : REAL;
    Edited : BOOL;
    aC : ARRAY[1..12, 1..3] OF REAL;
    aM : ARRAY[1..CFG.nRcp, 1..12, 1..3] OF REAL;
    aVer : ARRAY[1..CFG.nRcp] OF INT;
    nSum : UDINT; // checksum of the recipes.json that the masters came from
END_VAR
VAR
    iR : INT;
    iT : INT;
    j : INT;
    k : INT;
    nEdOld : INT;
    rSizeOk : REAL := 800.0;
    xEdBad : BOOL; // a value in the editor was no number
    xOk : BOOL;
    aE : ARRAY[1..3] OF REAL;
    xSecond : BOOL;
END_VAR
VAR_OUTPUT
    Stale : BOOL; // the active batch belongs to recipes that are not in the program any more: it can only be ended
END_VAR
VAR_TEMP
    rF : REAL;
    tSize : REAL;
    xOpDeliv : BOOL;
    xOpLoad : BOOL;
    xOpToMst : BOOL;
    xEdSave : BOOL;
END_VAR
// other recipes were downloaded: the kept values belong to other steps. Not in the first pass, which does not know yet whether a batch is active
IF nSum <> CFG.nRcpSum AND xSecond AND NOT Frozen THEN
    nSum := CFG.nRcpSum;
    nCtl := 0;
    FOR iR := 1 TO CFG.nRcp DO
        aVer[iR] := 0;
    END_FOR
    Evt.Put(MT, CFG.phProcedure, 10, 0.0);
END_IF
Stale := nSum <> CFG.nRcpSum AND Frozen;
xSecond := TRUE;
// the operator's pulses are taken once: a press that comes later in this pass counts in the next one
xOpDeliv := OpDeliv;
IF xOpDeliv THEN
    OpDeliv := FALSE;
END_IF
xOpLoad := OpLoad;
IF xOpLoad THEN
    OpLoad := FALSE;
END_IF
xOpToMst := OpToMst;
IF xOpToMst THEN
    OpToMst := FALSE;
END_IF
xEdSave := EdSave;
IF xEdSave THEN
    EdSave := FALSE;
END_IF
// what is kept must make sense: a master value outside its limits, or no number, goes back to the delivered one
FOR iR := 1 TO CFG.nRcp DO
    IF aVer[iR] < 1 THEN
        aVer[iR] := CFG.aRcp[iR].Ver;
        FOR iT := 1 TO 12 DO
            FOR j := 1 TO 3 DO
                aM[iR, iT, j] := CFG.aRcp[iR].aS[iT].P[j];
            END_FOR
        END_FOR
    END_IF
    FOR iT := 1 TO CFG.aRcp[iR].nStep DO
        FOR j := 1 TO CFG.aRcp[iR].aS[iT].nP DO
            IF NOT F_InLim(aM[iR, iT, j], CFG.aRcp[iR].aS[iT].Lo[j], CFG.aRcp[iR].aS[iT].Hi[j]) THEN
                aM[iR, iT, j] := CFG.aRcp[iR].aS[iT].P[j];
                Evt.Put(MT, CFG.phProcedure, 10, INT_TO_REAL(iR * 100 + iT));
            END_IF
        END_FOR
    END_FOR
END_FOR
FOR iT := 1 TO 12 DO // spoiled from outside: 0 is outside the limits of what is in use, so START refuses it and says so
    FOR j := 1 TO 3 DO
        F_Fix(ADR(aC[iT, j]), -1.0E9, 1.0E9, 0.0);
        FOR iR := 1 TO CFG.nRcp DO
            F_Fix(ADR(aM[iR, iT, j]), -1.0E9, 1.0E9, 0.0);
        END_FOR
    END_FOR
END_FOR
FOR j := 1 TO 3 DO
    F_Fix(ADR(aE[j]), -1.0E9, 1.0E9, 0.0);
END_FOR
xEdBad := F_Fix(ADR(EdP1), -1.0E9, 1.0E9, 0.0) OR xEdBad; // 0 may be a good value: what was no number must not be saved as 0
xEdBad := F_Fix(ADR(EdP2), -1.0E9, 1.0E9, 0.0) OR xEdBad;
xEdBad := F_Fix(ADR(EdP3), -1.0E9, 1.0E9, 0.0) OR xEdBad;
F_Fix(ADR(EdLo1), -1.0E9, 1.0E9, 0.0);
F_Fix(ADR(EdLo2), -1.0E9, 1.0E9, 0.0);
F_Fix(ADR(EdLo3), -1.0E9, 1.0E9, 0.0);
F_Fix(ADR(EdHi1), -1.0E9, 1.0E9, 0.0);
F_Fix(ADR(EdHi2), -1.0E9, 1.0E9, 0.0);
F_Fix(ADR(EdHi3), -1.0E9, 1.0E9, 0.0);
tSize := OpSize;
rSizeOk := F_Num(tSize, rSizeOk);
F_Back(ADR(OpSize), tSize, rSizeOk);
CtlSize := F_Num(CtlSize, 0.0);
F_Fix(ADR(rSizeOk), 0.0, 1.0E5, 800.0);
IF nCtl < 0 OR nCtl > CFG.nRcp THEN
    nCtl := 0;
END_IF
IF xOpDeliv THEN
    IF UserLevel < 2 THEN
        Answer(5);
    ELSE
        FOR iR := 1 TO CFG.nRcp DO
            aVer[iR] := 0; // the next pass fetches them
        END_FOR
        Answer(1);
    END_IF
END_IF

IF xOpLoad THEN
    IF Frozen THEN
        Answer(4);
    ELSIF OpSel < 1 OR OpSel > CFG.nRcp THEN
        Answer(6);
    ELSIF NOT F_InLim(OpSize, CFG.aRcp[OpSel].SizeMin, CFG.aRcp[OpSel].SizeMax) THEN
        Answer(3);
    ELSE
        nCtl := OpSel;
        CtlVer := aVer[nCtl];
        CtlSize := OpSize;
        Edited := FALSE;
        rF := CtlSize / CFG.aRcp[nCtl].Size;
        FOR iT := 1 TO 12 DO
            FOR j := 1 TO 3 DO
                aC[iT, j] := aM[nCtl, iT, j];
            END_FOR
            IF CFG.aRcp[nCtl].aS[iT].Phase >= 1 AND CFG.aRcp[nCtl].aS[iT].Phase <= CFG.nMat THEN
                aC[iT, 1] := aC[iT, 1] * rF; // masses are scaled; temperatures, rates and times are not
            END_IF
        END_FOR
        nEdOld := 0;
        Answer(1);
    END_IF
END_IF

// the editor
xOk := nCtl > 0;
IF xOk THEN
    xOk := EdStep >= 1 AND EdStep <= CFG.aRcp[nCtl].nStep;
END_IF
IF xOk THEN
    aE[1] := EdP1;
    aE[2] := EdP2;
    aE[3] := EdP3;
    IF xEdSave THEN
        FOR j := 1 TO CFG.aRcp[nCtl].aS[EdStep].nP DO
            xOk := xOk AND F_InLim(aE[j], CFG.aRcp[nCtl].aS[EdStep].Lo[j], CFG.aRcp[nCtl].aS[EdStep].Hi[j]);
        END_FOR
        IF Frozen THEN
            Answer(4);
        ELSIF NOT xOk OR xEdBad THEN
            Answer(2);
        ELSE
            FOR j := 1 TO CFG.aRcp[nCtl].aS[EdStep].nP DO
                aC[EdStep, j] := aE[j];
            END_FOR
            Edited := TRUE;
            Answer(1);
        END_IF
        nEdOld := 0;
        xEdBad := FALSE;
    END_IF
    IF nEdOld <> EdStep THEN
        nEdOld := EdStep;
        xEdBad := FALSE;
        EdP1 := F_Num(aC[EdStep, 1], 0.0);
        EdP2 := F_Num(aC[EdStep, 2], 0.0);
        EdP3 := F_Num(aC[EdStep, 3], 0.0);
        EdLo1 := CFG.aRcp[nCtl].aS[EdStep].Lo[1];
        EdHi1 := CFG.aRcp[nCtl].aS[EdStep].Hi[1];
        EdLo2 := CFG.aRcp[nCtl].aS[EdStep].Lo[2];
        EdHi2 := CFG.aRcp[nCtl].aS[EdStep].Hi[2];
        EdLo3 := CFG.aRcp[nCtl].aS[EdStep].Lo[3];
        EdHi3 := CFG.aRcp[nCtl].aS[EdStep].Hi[3];
    END_IF
ELSE
    IF xEdSave THEN
        Answer(6);
    END_IF
    EdStep := 0;
    nEdOld := 0;
END_IF

// is the control recipe valid? Looked at in every pass, so that nothing that changed it behind the editor gets into a batch
Ok := nCtl > 0;
Mass := 0.0;
Dest := 0;
FOR k := 1 TO CFG.nMat DO
    aNeed[k] := 0.0;
END_FOR
IF Ok THEN
    Ok := F_InLim(CtlSize, CFG.aRcp[nCtl].SizeMin, CFG.aRcp[nCtl].SizeMax);
    FOR iT := 1 TO CFG.aRcp[nCtl].nStep DO
        xOk := TRUE;
        FOR j := 1 TO CFG.aRcp[nCtl].aS[iT].nP DO
            xOk := xOk AND F_InLim(aC[iT, j], CFG.aRcp[nCtl].aS[iT].Lo[j], CFG.aRcp[nCtl].aS[iT].Hi[j]);
        END_FOR
        k := CFG.aRcp[nCtl].aS[iT].Phase;
        IF NOT xOk THEN
            Ok := FALSE;
        ELSIF k <= CFG.nMat THEN
            aNeed[k] := aNeed[k] + aC[iT, 1];
            Mass := Mass + aC[iT, 1];
            Ok := Ok AND aC[iT, 1] >= 5.0 * CFG.aMat[k].TolMin AND aC[iT, 2] <= aC[iT, 1]; // what the phase would refuse in the middle of the batch
        ELSIF k = CFG.phAgitate THEN
            Ok := Ok AND Mass >= 152.0; // the agitator needs 150 kg
        ELSIF k = CFG.phTransfer THEN
            Dest := REAL_TO_INT(aC[iT, 1]);
            Ok := Ok AND (aC[iT, 1] = 1.0 OR aC[iT, 1] = 2.0);
        END_IF
    END_FOR
    Ok := Ok AND Mass <= CFG.aRcp[nCtl].SizeMax * 1.01 AND Mass >= CFG.aRcp[nCtl].SizeMin * 0.99;
END_IF

IF xOpToMst THEN
    IF UserLevel < 2 THEN
        Answer(5);
    ELSIF NOT Ok THEN
        Answer(2);
    ELSE
        rF := CFG.aRcp[nCtl].Size / CtlSize;
        xOk := TRUE;
        FOR iT := 1 TO CFG.aRcp[nCtl].nStep DO // back to the nominal size, and still within the limits there
            IF CFG.aRcp[nCtl].aS[iT].Phase <= CFG.nMat THEN
                xOk := xOk AND F_InLim(aC[iT, 1] * rF, CFG.aRcp[nCtl].aS[iT].Lo[1], CFG.aRcp[nCtl].aS[iT].Hi[1]);
            END_IF
        END_FOR
        IF xOk THEN
            FOR iT := 1 TO CFG.aRcp[nCtl].nStep DO
                FOR j := 1 TO 3 DO
                    aM[nCtl, iT, j] := aC[iT, j];
                END_FOR
                IF CFG.aRcp[nCtl].aS[iT].Phase <= CFG.nMat THEN
                    aM[nCtl, iT, 1] := aC[iT, 1] * rF;
                END_IF
            END_FOR
            aVer[nCtl] := aVer[nCtl] MOD 32000 + 1;
            CtlVer := aVer[nCtl];
            Edited := FALSE;
            Answer(1);
        ELSE
            Answer(2);
        END_IF
    END_IF
END_IF
METHOD PRIVATE Answer
VAR_INPUT
    N : INT;
END_VAR
Msg := N;
Evt.Put(MT, CFG.phProcedure, SEL(N = 1, 10, 11), INT_TO_REAL(N));
END_METHOD
END_FUNCTION_BLOCK
