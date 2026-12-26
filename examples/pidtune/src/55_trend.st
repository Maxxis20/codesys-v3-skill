// The trend of one test as two lines for the pop-up. 240 points; when they are full every second one goes and the interval doubles, so the whole
// test is always in the picture. Take() in every pass, the block itself once a cycle.
FUNCTION_BLOCK FB_Trend
VAR_INPUT
    X0 : INT; // the drawing areas on the page: left edge, width, middle and half of the height of the error and of the output
    W : INT;
    YE : INT;
    HE : INT;
    YU : INT;
    HU : INT;
END_VAR
VAR_IN_OUT
    H : ST_TuneHmi;
END_VAR
VAR_OUTPUT
    Win : REAL := 120.0; // s that the width covers
    pE : POINTER TO ARRAY[0..239] OF VisuElems.VisuElemBase.VisuStructPoint; // what the page draws
    pU : POINTER TO ARRAY[0..239] OF VisuElems.VisuElemBase.VisuStructPoint;
END_VAR
VAR
    aE : ARRAY[0..239] OF REAL; // PV minus set value, % of span
    aU : ARRAY[0..239] OF REAL; // %
    ptE : ARRAY[0..239] OF VisuElems.VisuElemBase.VisuStructPoint;
    ptU : ARRAY[0..239] OF VisuElems.VisuElemBase.VisuStructPoint;
    n : INT;
    nTest : DINT;
    rInt : LREAL := 0.5; // s between two points
    rAcc : LREAL;
    xNew : BOOL := TRUE;
END_VAR
VAR_TEMP
    tN : INT; // a client can write n: only the checked copy is an index
    tInt : LREAL;
    i : INT;
    j : INT;
END_VAR
pE := ADR(ptE);
pU := ADR(ptU);
tN := n;
IF tN < 0 OR tN > 239 THEN
    tN := 0;
    n := tN;
END_IF
IF xNew THEN
    xNew := FALSE;
    tInt := rInt;
    IF NOT F_InL(tInt, 0.5, 1.0E6) THEN
        tInt := 0.5;
    END_IF
    Win := LREAL_TO_REAL(tInt * 240.0);
    FOR i := 0 TO 239 DO // points that are not there yet lie on the newest one
        j := MIN(i, MAX(tN - 1, 0));
        ptE[i].iX := X0 + DINT_TO_INT(INT_TO_DINT(j) * W / 239);
        ptU[i].iX := ptE[i].iX;
        ptE[i].iY := YE - REAL_TO_INT(F_Draw(aE[j] / MAX(H.Guard, 1.0)) * HE);
        ptU[i].iY := YU - REAL_TO_INT(F_Draw((aU[j] - H.Ctr) / 25.0) * HU);
    END_FOR
END_IF

METHOD Take
VAR_INPUT
    TS : REAL;
END_VAR
VAR_IN_OUT
    Dat : ST_TuneHmi;
END_VAR
VAR
    tN : INT;
    tInt : LREAL;
    tAcc : LREAL;
    i : INT;
END_VAR
IF Dat.nTest <> nTest THEN
    nTest := Dat.nTest;
    n := 0;
    rInt := 0.5;
    rAcc := 0.5;
    aE[0] := Dat.PvSp;
    aU[0] := Dat.Out;
    xNew := TRUE;
END_IF
IF Dat.Live THEN
    tN := n;
    tInt := rInt;
    tAcc := rAcc;
    IF tN < 0 OR tN > 239 THEN
        tN := 0;
    END_IF
    IF NOT F_InL(tInt, 0.5, 1.0E6) THEN
        tInt := 0.5;
    END_IF
    IF NOT F_InL(tAcc, 0.0, tInt) THEN
        tAcc := 0.0;
    END_IF
    tAcc := tAcc + TS;
    IF tAcc >= tInt - 0.001 THEN
        tAcc := 0.0;
        aE[tN] := Dat.PvSp;
        aU[tN] := Dat.Out;
        tN := tN + 1;
        xNew := TRUE;
        IF tN > 239 THEN
            FOR i := 0 TO 119 DO
                aE[i] := aE[2 * i];
                aU[i] := aU[2 * i];
            END_FOR
            tN := 120;
            tAcc := tInt; // the point left out was this old
            tInt := tInt * 2.0;
        END_IF
    END_IF
    n := tN;
    rInt := tInt;
    rAcc := tAcc;
END_IF
END_METHOD
END_FUNCTION_BLOCK

// A point of the drawing: -1 to 1, the middle for what is no number
FUNCTION F_Draw : REAL
VAR_INPUT
    rX : REAL;
END_VAR
IF F_IsNum(ADR(rX)) THEN
    F_Draw := LIMIT(-1.0, rX, 1.0);
ELSE
    F_Draw := 0.0;
END_IF
END_FUNCTION
