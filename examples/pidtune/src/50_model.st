// Dead time. The calls come at the same TS. The first call fills the line.
FUNCTION_BLOCK FB_Dead
VAR_INPUT
    X : REAL;
    Dead : REAL; // s, at most 60 at 0.1 s; 0 = none
    TS : REAL := 0.1;
END_VAR
VAR_OUTPUT
    Y : REAL;
END_VAR
VAR
    aX : ARRAY[0..600] OF REAL;
    n : INT;
    xInit : BOOL;
    gX : REAL;
    gDead : REAL;
    gTS : REAL := 0.1;
END_VAR
VAR_TEMP
    tN : INT; // a client can write n: only the checked copy is an index
    k : INT;
    tX : REAL;
    tY : REAL;
END_VAR
tX := F_Read(ADR(X), ADR(gX));
IF NOT xInit THEN
    xInit := TRUE;
    FOR k := 0 TO 600 DO
        aX[k] := tX;
    END_FOR
END_IF
tN := n;
IF tN < 0 OR tN > 600 THEN
    tN := 0;
END_IF
tN := (tN + 1) MOD 601;
n := tN;
aX[tN] := tX;
k := LIMIT(0, REAL_TO_INT(LIMIT(0.0, F_Read(ADR(Dead), ADR(gDead)) / MAX(F_Read(ADR(TS), ADR(gTS)), 0.001), 600.0)), 600);
tY := aX[(tN - k + 601) MOD 601];
IF NOT F_In(tY, -1000.0, 1000.0) THEN // spoiled in the line
    tY := tX;
END_IF
Y := tY;
END_FUNCTION_BLOCK

// Plant: first order plus dead time, tau dy/dt = K u(t - L) + Bias - y, y in % of span. For the bench only.
FUNCTION_BLOCK FB_Fopdt
VAR_INPUT
    U : REAL; // %
    K : REAL := 1.0;
    Tau : REAL := 60.0; // s
    Dead : REAL := 10.0; // s
    Bias : REAL;
    TS : REAL := 0.1;
    GF : REAL := 1.0; // test: every move of the output from now on counts GF times; 0 = the valve is stuck
    Noise : REAL; // test: +- % of span on the measured value
    Load : REAL; // test: disturbance, % of span
END_VAR
VAR_OUTPUT
    Y : REAL; // measured value
    rTrue : LREAL; // without noise
END_VAR
VAR
    fbDead : FB_Dead;
    xInit : BOOL;
    rUOld : REAL;
    rUEff : LREAL; // the output that the plant feels
    nRnd : UDINT := 12345;
    aGood : ARRAY[1..8] OF REAL := [1.0, 60.0, 10.0, 0.0, 0.1, 1.0, 0.0, 0.0];
END_VAR
VAR_TEMP
    tY : REAL;
    tOld : REAL;
    tEff : LREAL;
    tTrue : LREAL;
END_VAR
F_Guard(ADR(K), ADR(aGood[1]));
F_Guard(ADR(Tau), ADR(aGood[2]));
F_Guard(ADR(Dead), ADR(aGood[3]));
F_Guard(ADR(Bias), ADR(aGood[4]));
F_Guard(ADR(TS), ADR(aGood[5]));
F_Guard(ADR(GF), ADR(aGood[6]));
F_Guard(ADR(Noise), ADR(aGood[7]));
F_Guard(ADR(Load), ADR(aGood[8]));
fbDead(X := U, Dead := Dead, TS := TS);
tY := fbDead.Y;
tOld := rUOld;
tEff := rUEff;
tTrue := rTrue;
IF NOT xInit OR_ELSE NOT (F_In(tOld, -1000.0, 1000.0) AND F_InL(tEff, -10000.0, 10000.0) AND F_InL(tTrue, -10000.0, 10000.0)) THEN // spoiled from outside: the plant starts settled again
    xInit := TRUE;
    tOld := tY;
    tEff := tY;
    tTrue := K * tEff + Bias;
END_IF
tEff := tEff + REAL_TO_LREAL(GF) * (tY - tOld);
tTrue := tTrue + (K * tEff + Bias + Load - tTrue) * MIN(TS / MAX(Tau, 0.1), 1.0);
rUOld := tY;
rUEff := tEff;
rTrue := tTrue;
nRnd := nRnd * 1103515245 + 12345;
Y := LREAL_TO_REAL(tTrue + Noise * (DWORD_TO_LREAL(SHR(UDINT_TO_DWORD(nRnd), 16) AND DWORD#16#7FFF) / 16383.5 - 1.0));
END_FUNCTION_BLOCK

// A complete loop: plant model, LibPid, its tuner. At a real plant the model goes and Pid.Pv comes from the input card.
FUNCTION_BLOCK FB_Loop
VAR_INPUT
    TS : REAL := 0.1;
    BadOn : BOOL; // test: the PV is bad
    NanOn : BOOL; // test: the PV is no number
    Ilk : BOOL; // an interlock drives the output to 0
END_VAR
VAR_IN_OUT
    Par : ST_LoopPar;
    Pid : DevLib.LibPid;
    H : ST_TuneHmi;
    Keep : ST_TuneKeep;
    Grp : INT;
    Evt : ST_TuneEvt;
END_VAR
VAR_OUTPUT
    Plant : FB_Fopdt;
    Tune : LibTune;
END_VAR
VAR
    xInit : BOOL;
    rU0 : REAL; // the output that belongs to the set value
    pPv : POINTER TO DWORD;
    gOut : REAL;
    Good : ST_LoopPar; // the last good numbers of Par
END_VAR
F_Guard(ADR(Par.K), ADR(Good.K));
F_Guard(ADR(Par.Tau), ADR(Good.Tau));
F_Guard(ADR(Par.Dead), ADR(Good.Dead));
F_Guard(ADR(Par.Bias), ADR(Good.Bias));
F_Guard(ADR(Par.Kp), ADR(Good.Kp));
F_Guard(ADR(Par.Ti), ADR(Good.Ti));
F_Guard(ADR(Par.Td), ADR(Good.Td));
F_Guard(ADR(Par.Sp), ADR(Good.Sp));
IF NOT Keep.xSet THEN // retained pins get their first value once, and only here
    Keep.xSet := TRUE;
    Pid.OpMode := 2;
    Pid.OpSp := Par.Sp;
    Pid.Kp := Par.Kp;
    Pid.Ti := Par.Ti;
    Pid.Td := Par.Td;
    Pid.Dir := Par.Dir;
    Pid.SpLo := 0.0;
    Pid.SpHi := 100.0;
    Pid.SpRate := 0.0;
END_IF
IF NOT xInit THEN // the model starts settled, and the controller with it: one pass of tracking
    rU0 := LIMIT(0.0, (Pid.OpSp - Par.Bias) / SEL(Par.K = 0.0, Par.K, 1.0), 100.0);
    IF Pid.OpMode = 1 THEN
        rU0 := F_Read(ADR(Pid.OpOut), ADR(gOut)); // by hand: the output that was set
    END_IF
END_IF
Plant(U := SEL(xInit, rU0, Pid.Out), K := Par.K, Tau := Par.Tau, Dead := Par.Dead, Bias := Par.Bias, TS := TS);
Pid.Pv := Plant.Y;
IF NanOn THEN
    pPv := ADR(Pid.Pv);
    pPv^ := DWORD#16#7FC00000;
END_IF
Pid.PvBad := BadOn;
// after a restart in a test the tuner gives the output, as at a real plant
Tune(Held := Ilk OR NOT xInit AND NOT Keep.xRun, HeldVal := SEL(xInit, rU0, 0.0), TS := TS, Par := Par.Tune, Pid := Pid, H := H, Keep := Keep, Grp := Grp, Evt := Evt);
Pid(TS := TS);
H.Unit := '%';
xInit := TRUE;
END_FUNCTION_BLOCK
