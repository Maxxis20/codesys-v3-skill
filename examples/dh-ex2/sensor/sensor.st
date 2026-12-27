// Test bench: each controller beside a twin with a plant of its own that nobody disturbs. For B.T[].nBad passes the sensors TE1 and TE2A of the first give rBad;
// in the nWild passes before that they read rWild too much. sensor.sh puts BRK and BAD into the controllers.
// GVL B
{attribute 'qualified_only'}
VAR_GLOBAL
    {attribute 'symbol' := 'readwrite'}
    T : ARRAY[1..3] OF ST_Twin;
    {attribute 'symbol' := 'readwrite'}
    TwSt : FB_DhSt;
    {attribute 'symbol' := 'readwrite'}
    TwFbd : FB_DhFbd;
    {attribute 'symbol' := 'readwrite'}
    TwLd : FB_DhLd;
END_VAR

TYPE ST_Twin :
STRUCT
    nBad : INT; // passes to go
    nWild : INT;
    rBad : REAL := 500.0;
    rWild : REAL;
    xClear : BOOL;
    D1 : REAL; // largest difference to the twin: valve 1, valve 2, temperature 1 and 2
    D2 : REAL;
    D3 : REAL;
    D4 : REAL;
    tOff1 : REAL; // s with more than 1 % between the valves
    tOff2 : REAL;
    xFlt : BOOL; // a sensor fault was seen
    xZero : BOOL; // both valves were shut with it
END_STRUCT
END_TYPE

FUNCTION F_Bad : BOOL
VAR_IN_OUT
    T : ST_Twin;
END_VAR
VAR_INPUT
    rTrue : REAL;
END_VAR
VAR_OUTPUT
    rVal : REAL;
END_VAR
F_Bad := T.nWild > 0 OR T.nBad > 0;
rVal := SEL(T.nWild > 0, T.rBad, rTrue + T.rWild);
END_FUNCTION

FUNCTION F_Cmp : BOOL
VAR_IN_OUT
    T : ST_Twin;
END_VAR
VAR_INPUT
    V1 : REAL;
    W1 : REAL;
    V2 : REAL;
    W2 : REAL;
    P1 : REAL;
    Q1 : REAL;
    P2 : REAL;
    Q2 : REAL;
    xF : BOOL;
    TS : REAL;
END_VAR
IF T.xClear THEN
    T.xClear := FALSE;
    T.D1 := 0.0;
    T.D2 := 0.0;
    T.D3 := 0.0;
    T.D4 := 0.0;
    T.tOff1 := 0.0;
    T.tOff2 := 0.0;
    T.xFlt := FALSE;
    T.xZero := FALSE;
END_IF
T.D1 := MAX(T.D1, ABS(V1 - W1));
T.D2 := MAX(T.D2, ABS(V2 - W2));
T.D3 := MAX(T.D3, ABS(P1 - Q1));
T.D4 := MAX(T.D4, ABS(P2 - Q2));
IF ABS(V1 - W1) > 1.0 THEN
    T.tOff1 := T.tOff1 + TS;
END_IF
IF ABS(V2 - W2) > 1.0 THEN
    T.tOff2 := T.tOff2 + TS;
END_IF
T.xFlt := T.xFlt OR xF;
T.xZero := T.xZero OR (xF AND V1 = 0.0 AND V2 = 0.0);
IF T.nWild > 0 THEN
    T.nWild := T.nWild - 1;
ELSIF T.nBad > 0 THEN
    T.nBad := T.nBad - 1;
END_IF
END_FUNCTION

PROGRAM PLC_PRG
G.DhSt.BRK := F_Bad(T := B.T[1], rTrue := G.DhSt.fbPlant.TE1, rVal => G.DhSt.BAD1);
F_Bad(T := B.T[1], rTrue := G.DhSt.fbPlant.TE2A, rVal => G.DhSt.BAD2);
G.DhFbd.BRK := F_Bad(T := B.T[2], rTrue := G.DhFbd.fbPlant.TE1, rVal => G.DhFbd.BAD1);
F_Bad(T := B.T[2], rTrue := G.DhFbd.fbPlant.TE2A, rVal => G.DhFbd.BAD2);
G.DhLd.BRK := F_Bad(T := B.T[3], rTrue := G.DhLd.fbPlant.TE1, rVal => G.DhLd.BAD1);
F_Bad(T := B.T[3], rTrue := G.DhLd.fbPlant.TE2A, rVal => G.DhLd.BAD2);
DH_ALL();
B.TwSt();
B.TwFbd();
B.TwLd();
F_Cmp(T := B.T[1], V1 := G.DhSt.TV1, W1 := B.TwSt.TV1, V2 := G.DhSt.TV2, W2 := B.TwSt.TV2, P1 := G.DhSt.fbPlant.TE1, Q1 := B.TwSt.fbPlant.TE1,
    P2 := G.DhSt.fbPlant.TE2A, Q2 := B.TwSt.fbPlant.TE2A, xF := G.DhSt.TE1_FAULT AND G.DhSt.TE2A_FAULT, TS := G.DhSt.TS);
F_Cmp(T := B.T[2], V1 := G.DhFbd.TV1, W1 := B.TwFbd.TV1, V2 := G.DhFbd.TV2, W2 := B.TwFbd.TV2, P1 := G.DhFbd.fbPlant.TE1, Q1 := B.TwFbd.fbPlant.TE1,
    P2 := G.DhFbd.fbPlant.TE2A, Q2 := B.TwFbd.fbPlant.TE2A, xF := G.DhFbd.TE1_FAULT AND G.DhFbd.TE2A_FAULT, TS := G.DhFbd.TS);
F_Cmp(T := B.T[3], V1 := G.DhLd.TV1, W1 := B.TwLd.TV1, V2 := G.DhLd.TV2, W2 := B.TwLd.TV2, P1 := G.DhLd.fbPlant.TE1, Q1 := B.TwLd.fbPlant.TE1,
    P2 := G.DhLd.fbPlant.TE2A, Q2 := B.TwLd.fbPlant.TE2A, xF := G.DhLd.TE1_FAULT AND G.DhLd.TE2A_FAULT, TS := G.DhLd.TS);
END_PROGRAM
