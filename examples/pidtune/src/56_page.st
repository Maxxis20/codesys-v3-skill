// Texts of the pop-up and of the plant page

FUNCTION F_ModeText : STRING(15)
VAR_INPUT
    nMode : INT;
END_VAR
CASE nMode OF
    0: F_ModeText := 'OFF';
    1: F_ModeText := 'MANUAL';
    2: F_ModeText := 'AUTO';
    3: F_ModeText := 'CASCADE';
ELSE
    F_ModeText := '?';
END_CASE
END_FUNCTION

// The headline of the step box
FUNCTION F_StepText : STRING(79)
VAR_IN_OUT
    H : ST_TuneHmi;
END_VAR
CASE H.nStep OF
    0: F_StepText := '0  Idle';
    1: F_StepText := '1  Check';
    2: F_StepText := '2  Settle';
    3: F_StepText := CONCAT(CONCAT('3  Relay: cycle ', INT_TO_STRING(H.Cycle)), CONCAT(CONCAT(', alike ', INT_TO_STRING(H.Good)), ' of 3'));
    4: F_StepText := SEL(H.Upset, '4  Result', '4  Result, disturbed');
    9: F_StepText := '9  Aborted';
END_CASE
IF H.Ask THEN
    F_StepText := 'Start the test?';
END_IF
END_FUNCTION

// The line below it: a reason if there is one, else what the step waits for
FUNCTION F_StepNext : STRING(120)
VAR_IN_OUT
    H : ST_TuneHmi;
END_VAR
IF H.Ask THEN
    F_StepNext := CONCAT(CONCAT(CONCAT('Output steps by +-', F_Dec(H.D0, 0)), ' %, PV may swing by up to +-'), CONCAT(F_Dec(H.Guard, 0), ' % of span.'));
ELSIF H.Info <> '' THEN
    F_StepNext := H.Info;
ELSE
    CASE H.nStep OF
        0: F_StepNext := SEL(H.Fresh, 'next: Start. The loop must be steady and in Auto', SEL(H.Upset, 'the result still waits for Apply', 'the result still waits for Apply; a trip disturbed it'));
        1: F_StepNext := 'next: loop in Auto, PV good, room for the relay';
        2: F_StepNext := 'next: PV steady at the set value';
        3: F_StepNext := 'next: three cycles alike';
        4: F_StepNext := SEL(H.Upset, 'next: apply the proposal, or discard it', 'a trip disturbed the relay test: better discard it and repeat');
        9: F_StepNext := 'next: close';
    END_CASE
END_IF
END_FUNCTION

FUNCTION F_KeyText : STRING(20)
VAR_IN_OUT
    H : ST_TuneHmi;
END_VAR
IF H.Live THEN
    F_KeyText := 'Abort';
ELSIF H.nStep = 4 THEN
    F_KeyText := 'Discard result';
ELSIF H.nStep = 9 THEN
    F_KeyText := 'Close message';
ELSE
    F_KeyText := 'Start';
END_IF
END_FUNCTION

// The click on that button. Start only asks; the answer has a button of its own, so a double click or a second browser cannot give it.
// A click on Abort that comes just after the end of the test does not throw the result or the reason away.
FUNCTION F_KeyPress : BOOL
VAR_IN_OUT
    H : ST_TuneHmi;
END_VAR
IF H.Live THEN
    H.OpAbort := TRUE;
ELSIF H.nStep = 4 OR H.nStep = 9 THEN
    IF H.StepT >= INT_TO_REAL(G.Warp) THEN // one real second
        H.OpAbort := TRUE;
    END_IF
ELSE
    H.Ask := TRUE;
END_IF
F_KeyPress := TRUE;
END_FUNCTION

// Yes
FUNCTION F_YesPress : BOOL
VAR_IN_OUT
    H : ST_TuneHmi;
END_VAR
IF H.Ask THEN
    H.OpStart := TRUE;
    H.Ask := FALSE;
END_IF
F_YesPress := TRUE;
END_FUNCTION

FUNCTION F_Unit : STRING(30)
VAR_INPUT
    rX : REAL;
    n : INT;
    sUnit : STRING(7);
END_VAR
F_Unit := CONCAT(CONCAT(F_Dec(rX, n), ' '), SEL(sUnit = '', sUnit, '%'));
END_FUNCTION

// +12 %
FUNCTION F_Change : STRING(20)
VAR_INPUT
    rX : REAL;
END_VAR
F_Change := CONCAT(CONCAT(SEL(rX >= 0.0, '', '+'), F_Dec(rX, 0)), ' %');
END_FUNCTION
