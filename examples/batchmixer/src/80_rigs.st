// For the tests only: separate copies of the unit and its plant, each with its own time, one for each test lane. A copy stands still until a test
// moves RunTo. For a real plant: delete this file, the call of RIGCALL in PLC_PRG and the lines for Cold there.

// Every change of the outputs, with time and true content. The last 2000.
FUNCTION_BLOCK FB_REC
VAR_INPUT
    RST : BOOL;
    MT : LREAL;
    M : DWORD;
    Kg : LREAL;
END_VAR
VAR_OUTPUT
    N : DINT; // the newest is at (N - 1) MOD 2000
    aTime : ARRAY[0..1999] OF LREAL;
    aM : ARRAY[0..1999] OF DWORD;
    aKg : ARRAY[0..1999] OF REAL;
END_VAR
VAR
    k : DINT;
    mOld : DWORD := 16#FFFFFFFF;
END_VAR
IF RST OR N < 0 OR N > 2000000000 THEN
    N := 0;
    mOld := 16#FFFFFFFF;
END_IF
IF M <> mOld THEN
    k := N MOD 2000;
    aTime[k] := MT;
    aM[k] := M;
    aKg[k] := LREAL_TO_REAL(Kg);
    N := N + 1;
    mOld := M;
END_IF
END_FUNCTION_BLOCK

FUNCTION_BLOCK FB_RIG
VAR_INPUT
    Cold : BOOL; // test: as after the first download; the block clears it. Not TRUE at the start, or a restart test tests nothing
    NoClock : BOOL; // test: the wall clock is not known
    WallAdd : DINT; // test: the wall clock of this copy goes wrong by so many s; 0 again after a restart
END_VAR
VAR_IN_OUT
    Rec : FB_REC; // outside: a large record does not belong beside retained blocks
END_VAR
VAR_OUTPUT
    Clock : FB_TIME := (Step := TRUE);
    Pl : FB_PLANT;
    U : FB_UNIT;
END_VAR
VAR
    M : DWORD;
END_VAR
IF Cold THEN // over the used blocks goes the picture of blocks that were never called
    Clock := VIRGIN.Clock;
    Pl := VIRGIN.Pl;
    U := VIRGIN.U;
    Rec(RST := TRUE, MT := 0.0, M := 0, Kg := 0.0);
    Clock.Step := TRUE;
    Clock.RunTo := 0.0;
    WallAdd := 0;
    NoClock := FALSE;
    Cold := FALSE;
END_IF
Clock();
WHILE Clock.Tick() DO
    Pl(Cmd := U.Cmd, TS := Clock.Tm.TS);
    U(F := Pl.F, Tm := Clock.Tm, Stamp := G.Wall.Stamp, Wall := SEL(G.Wall.Secs > 0 AND NOT NoClock, 0, DINT_TO_UDINT(UDINT_TO_DINT(G.Wall.Secs) + WallAdd)));
    M := 0;
    M.0 := U.Cmd.C[1];
    M.1 := U.Cmd.F[1];
    M.2 := U.Cmd.C[2];
    M.3 := U.Cmd.F[2];
    M.4 := U.Cmd.F[3];
    M.5 := U.Cmd.Outlet;
    M.6 := U.Cmd.Pump;
    M.7 := U.Cmd.Ag;
    M.8 := U.Cmd.Steam;
    M.9 := U.Cmd.Heat > 0.0;
    M.10 := U.Cmd.Cool > 0.0;
    M.11 := U.Cmd.CSup;
    M.12 := U.Cmd.CPmp;
    M.13 := U.Cmd.CRet;
    M.14 := U.Cmd.CRPmp;
    M.15 := U.Cmd.P1;
    M.16 := U.Cmd.P2;
    Rec(RST := FALSE, MT := Clock.Tm.MT, M := M, Kg := Pl.Mass);
END_WHILE
END_FUNCTION_BLOCK

// GVL VIRGIN
// Tests only. Never called: the picture of a cold start
{attribute 'qualified_only'}
VAR_GLOBAL
    Clock : FB_TIME;
    Pl : FB_PLANT;
    U : FB_UNIT;
END_VAR

// GVL RIGS
// Tests only
{attribute 'qualified_only'}
{attribute 'symbol' := 'readwrite'}
VAR_GLOBAL
    X : ARRAY[1..4] OF FB_RIG;
    Rec : ARRAY[1..4] OF FB_REC;
END_VAR

PROGRAM RIGCALL
VAR
    i : INT;
END_VAR
FOR i := 1 TO 4 DO
    RIGS.X[i](Rec := RIGS.Rec[i]);
END_FOR
END_PROGRAM
