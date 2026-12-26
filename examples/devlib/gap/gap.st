// Test bench: a client writes "no number" into the pins of a block while the block works. The blocks are called many times in each task cycle, so that
// most writes fall into a call. Counted is every call after which an output is no number. Not part of the example: a project of its own (gap.sh)
FUNCTION F_IsNum : BOOL
VAR_INPUT
    pVal : POINTER TO DWORD;
END_VAR
F_IsNum := (pVal^ AND DWORD#16#7F800000) <> DWORD#16#7F800000;
END_FUNCTION

// GVL G
{attribute 'qualified_only'}
VAR_GLOBAL
    {attribute 'symbol' := 'readwrite'}
    P : DevLib.LibPid;
    {attribute 'symbol' := 'readwrite'}
    A : DevLib.LibAnalog;
    {attribute 'symbol' := 'readwrite'}
    nPid : UDINT; // calls that left an output that is no number
    {attribute 'symbol' := 'readwrite'}
    nAna : UDINT;
    {attribute 'symbol' := 'readwrite'}
    nJump : UDINT; // calls that moved the measured value by more than 1, with a steady signal
    {attribute 'symbol' := 'readwrite'}
    nJumpP : UDINT; // calls that moved the output of the controller by more than 1, with no error
    {attribute 'symbol' := 'readwrite'}
    B : DevLib.LibAnalog; // stands at high-high
    {attribute 'symbol' := 'readwrite'}
    M : DevLib.LibMotor; // one start in the history, the next one is blocked
    {attribute 'symbol' := 'readwrite'}
    V : DevLib.LibValve; // on its way for a long time
    {attribute 'symbol' := 'readwrite'}
    K : DevLib.LibMotor; // their buttons are pressed and counted
    {attribute 'symbol' := 'readwrite'}
    W : DevLib.LibValve;
    {attribute 'symbol' := 'readwrite'}
    xPress : BOOL; // test 6: only these two, so that many presses fall into a call
    {attribute 'symbol' := 'readwrite'}
    xCountB : BOOL; // the block is where it should be: count
    {attribute 'symbol' := 'readwrite'}
    xCountM : BOOL;
    {attribute 'symbol' := 'readwrite'}
    xCountV : BOOL;
    {attribute 'symbol' := 'readwrite'}
    nHH : UDINT; // calls without high-high
    {attribute 'symbol' := 'readwrite'}
    nMot : UDINT; // calls that would have allowed a start, or made a fault
    {attribute 'symbol' := 'readwrite'}
    nVal : UDINT; // calls that made a fault
    {attribute 'symbol' := 'readwrite'}
    nRepl : UDINT; // cycles in which a guard had replaced something
    {attribute 'symbol' := 'readwrite'}
    nCycle : UDINT;
    {attribute 'symbol' := 'readwrite'}
    N : DINT := 5000;
    {attribute 'symbol' := 'readwrite'}
    tUsed : LREAL; // ms, time of the calls in one cycle
END_VAR

PROGRAM PLC_PRG
VAR
    i : DINT;
    rOld : REAL := 50.0;
    rOldP : REAL;
    t0 : LTIME;
END_VAR
t0 := LTIME();
FOR i := 1 TO SEL(G.xPress, G.N, DINT#0) DO
    G.P(TS := 0.01);
    IF NOT F_IsNum(ADR(G.P.Out)) OR NOT F_IsNum(ADR(G.P.Sp)) OR NOT F_IsNum(ADR(G.P.PvUsed)) THEN
        G.nPid := G.nPid + 1;
    ELSE
        IF ABS(G.P.Out - rOldP) > 1.0 THEN
            G.nJumpP := G.nJumpP + 1;
        END_IF
        rOldP := G.P.Out;
    END_IF
    G.A(TS := 0.01);
    IF NOT F_IsNum(ADR(G.A.Pv)) THEN
        G.nAna := G.nAna + 1;
        rOld := 50.0;
    ELSE
        IF ABS(G.A.Pv - rOld) > 1.0 AND G.nCycle > 100 THEN
            G.nJump := G.nJump + 1;
        END_IF
        rOld := G.A.Pv;
    END_IF
    G.B(TS := 0.01);
    G.M(TS := 0.01);
    G.V(TS := 0.01);
    IF G.xCountB AND NOT G.B.AlmHH THEN
        G.nHH := G.nHH + 1;
    END_IF
    IF G.xCountM AND (G.M.Fault OR NOT G.M.StartInh) THEN
        G.nMot := G.nMot + 1;
        G.M.OpReset := G.M.Fault;
    END_IF
    IF G.xCountV AND G.V.Fault THEN
        G.nVal := G.nVal + 1;
        G.V.OpReset := TRUE;
    END_IF
END_FOR
IF G.xPress THEN
    FOR i := 1 TO 2 * G.N DO
        G.K(TS := 0.01);
        G.W(TS := 0.01);
    END_FOR
END_IF
G.tUsed := LTIME_TO_LREAL(LTIME() - t0) / 1.0E6;
IF G.P.ParLim OR G.A.ParLim THEN
    G.nRepl := G.nRepl + 1;
END_IF
G.nCycle := G.nCycle + 1;
END_PROGRAM
