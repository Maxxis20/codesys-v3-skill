// The model time that everything works with. No block reads a clock: a pass is TS = 0.1 s of the plant, whatever the wall says.
TYPE ST_Time :
STRUCT
    TS : REAL := 0.1; // s in a pass
    MT : LREAL; // s since the cold start
END_STRUCT
END_TYPE

// The time base. Normal: real time x Warp (1 to 50) in passes of 0.1 s. Step = TRUE is for tests: as many passes as fit into Most ms of a cycle
// until RunTo, then the plant stands still and a test can look at it and change it.
FUNCTION_BLOCK FB_TIME
VAR_INPUT
    Warp : INT := 1;
    Step : BOOL;
    Most : TIME := T#3MS;
    RunTo : LREAL; // s
END_VAR
VAR_OUTPUT RETAIN
    Tm : ST_Time;
END_VAR
VAR
    tNow : TIME;
    tOld : TIME;
    xInit : BOOL;
    rAcc : LREAL;
END_VAR
tNow := TIME();
Warp := LIMIT(1, Warp, 50);
F_FixL(ADR(rAcc), 0.0, 5.0, 0.0);
F_FixL(ADR(Tm.MT), 0.0, 1.0E10, 0.0);
IF xInit AND NOT Step THEN
    rAcc := MIN(rAcc + TIME_TO_LREAL(tNow - tOld) / 1000.0 * Warp, 5.0); // a slow cycle loses time, it does not pile up
END_IF
tOld := tNow;
xInit := TRUE;
METHOD Tick : BOOL // TRUE: do one pass now
IF Step THEN
    Tick := F_IsNumL(ADR(RunTo)) AND_THEN (RunTo > Tm.MT + 0.05) AND_THEN (TIME() - tNow < Most);
ELSE
    Tick := rAcc >= 0.0999;
    IF Tick THEN
        rAcc := rAcc - 0.1;
    END_IF
END_IF
IF Tick THEN
    Tm.TS := 0.1;
    Tm.MT := Tm.MT + 0.1;
END_IF
END_METHOD
END_FUNCTION_BLOCK

// FALSE for NaN, infinity and everything from 2^40 on, by the bits: comparing a NaN gives nonsense, or stops a controller
FUNCTION F_IsNum : BOOL
VAR_INPUT
    pX : POINTER TO DWORD; // ADR of the REAL
END_VAR
F_IsNum := (pX^ AND DWORD#16#7F800000) < DWORD#16#53800000;
END_FUNCTION

FUNCTION F_IsNumL : BOOL
VAR_INPUT
    pX : POINTER TO ARRAY[0..1] OF DWORD; // ADR of the LREAL
END_VAR
F_IsNumL := (pX^[1] AND DWORD#16#7FF00000) < DWORD#16#42700000;
END_FUNCTION

// X, or Keep if X is no number
FUNCTION F_Num : REAL
VAR_INPUT
    X : REAL;
    Keep : REAL;
END_VAR
F_Num := Keep;
IF F_IsNum(ADR(X)) THEN
    F_Num := X;
END_IF
END_FUNCTION

// Puts a corrected value into a pin that clients write: only when it differs from what was read there, and only while the pin still holds that. A value that a client types
// meanwhile stays for the next pass. The bits are compared: one of the two may be no number
FUNCTION F_Back : BOOL
VAR_INPUT
    pPin : POINTER TO DWORD;
    Seen : REAL; // read from the pin before Now was worked out from it
    Now : REAL;
END_VAR
VAR
    pSeen : POINTER TO DWORD;
    pNow : POINTER TO DWORD;
END_VAR
pSeen := ADR(Seen);
pNow := ADR(Now);
F_Back := pNow^ <> pSeen^ AND_THEN pPin^ = pSeen^;
IF F_Back THEN
    pPin^ := pNow^;
END_IF
END_FUNCTION

// A number that a block remembers: outside its limits or no number, it becomes Def. TRUE = it was repaired
FUNCTION F_Fix : BOOL
VAR_INPUT
    pX : POINTER TO REAL;
    LoLim : REAL;
    HiLim : REAL;
    Def : REAL;
END_VAR
F_Fix := NOT F_IsNum(pX) OR_ELSE pX^ < LoLim OR_ELSE pX^ > HiLim;
IF F_Fix THEN
    pX^ := Def;
END_IF
END_FUNCTION

FUNCTION F_FixL : BOOL
VAR_INPUT
    pX : POINTER TO LREAL;
    LoLim : LREAL;
    HiLim : LREAL;
    Def : LREAL;
END_VAR
F_FixL := NOT F_IsNumL(pX) OR_ELSE pX^ < LoLim OR_ELSE pX^ > HiLim;
IF F_FixL THEN
    pX^ := Def;
END_IF
END_FUNCTION

// A number, and within its limits
FUNCTION F_InLim : BOOL
VAR_INPUT
    X : REAL;
    LoLim : REAL;
    HiLim : REAL;
END_VAR
F_InLim := F_IsNum(ADR(X)) AND_THEN (X >= LoLim - 0.0001 AND X <= HiLim + 0.0001);
END_FUNCTION

// On-delay in model seconds. The pass in which X comes counts as 0 s.
FUNCTION_BLOCK FB_DLY
VAR_INPUT
    X : BOOL;
    DLY : LREAL;
    TS : REAL;
END_VAR
VAR_OUTPUT
    Q : BOOL;
    ET : LREAL;
END_VAR
VAR
    xOld : BOOL;
END_VAR
F_FixL(ADR(ET), 0.0, 1.0E9, 0.0);
IF NOT X OR NOT xOld THEN
    ET := 0.0;
ELSIF ET < DLY THEN
    ET := ET + TS;
END_IF
xOld := X;
Q := X AND ET >= DLY - 0.0005;
END_FUNCTION_BLOCK

// A limit switch or a running feedback that was there, goes missing, and no command explains it: for less than 1 s it still counts. Without this one lost
// reading held a batch or switched a pump off and on again
FUNCTION_BLOCK FB_SURE
VAR_INPUT
    X : BOOL;
    Stay : BOOL; // the command still asks for this state; if not, X counts at once
    TS : REAL;
END_VAR
VAR_OUTPUT
    Q : BOOL;
END_VAR
VAR
    tLost : LREAL; // s
END_VAR
F_FixL(ADR(tLost), 0.0, 1000.0, 1000.0);
tLost := SEL(X, MIN(tLost + TS, 1000.0), 0.0);
Q := X OR (Q AND Stay AND tLost < 0.95);
END_FUNCTION_BLOCK

// The event log: a ring of the last 200, kept over a restart. aSrc: phase 1..20 (list CFG), 100 + device number, 0 the unit. Plain arrays, so that a
// client reads the whole log in five reads.
// Codes: 1 state changed (new state), 2 command refused (command x 100 + reason), 3 hold cause, 4 an -ing state ran into its limit,
// 5 manual operation of an owned device in HELD, 6 manual refused: the device belongs to a running phase, 7 command against an interlock
// refused, 8 operator decision (1 accept x 10 + reason), 9 alarm, 10 edit refused, 11 edit taken, 12 batch start, 13 batch end (result),
// 14 clean, 15 clean expired or used, 16 power back: phase HELD, 17 dosed by hand and booked (kg), 18 dosed by hand, not booked: the weight does
// not fit (kg on the scale, kg by the valve), 19 the weight changed during the hold: question (kg at the hold, kg now), 20 "the material is in the
// vessel" (the same two), 21 "the scale is wrong" (the same two), 22 broken off without an answer, 23 product released, 24 a dosing valve does not shut,
// 25 kg used and where the number comes from, 26 material that nobody has ordered (kg, line; line 0: by the scale), 27 kg through a valve that shut late
FUNCTION_BLOCK FB_EVTS
VAR_OUTPUT RETAIN
    aMT : ARRAY[0..199] OF LREAL; // s, model time
    aSrc : ARRAY[0..199] OF INT;
    aCode : ARRAY[0..199] OF INT;
    aVal : ARRAY[0..199] OF REAL;
    aVal2 : ARRAY[0..199] OF REAL;
    N : DINT; // events so far; the newest is at (N - 1) MOD 200
END_VAR
VAR
    k : DINT;
    nLook : INT;
END_VAR
METHOD Scrub // ten entries in a pass: what is no number any more, or cannot be, becomes 0
VAR
    j : INT;
END_VAR
FOR j := 1 TO 10 DO
    nLook := (LIMIT(0, nLook, 199) + 1) MOD 200;
    IF N < 0 OR N > 2000000000 THEN // written from outside
        N := 0;
    END_IF
    F_FixL(ADR(aMT[nLook]), 0.0, 1.0E10, 0.0);
    F_Fix(ADR(aVal[nLook]), -1.0E9, 1.0E9, 0.0);
    F_Fix(ADR(aVal2[nLook]), -1.0E9, 1.0E9, 0.0);
END_FOR
END_METHOD
METHOD Put
VAR_INPUT
    MT : LREAL;
    Src : INT;
    Code : INT;
    Val : REAL;
END_VAR
Put2(MT, Src, Code, Val, 0.0);
END_METHOD
METHOD Put2
VAR_INPUT
    MT : LREAL;
    Src : INT;
    Code : INT;
    Val : REAL;
    Val2 : REAL;
END_VAR
IF N < 0 OR N > 2000000000 THEN
    N := 0;
END_IF
k := N MOD 200;
aMT[k] := MT;
aSrc[k] := Src;
aCode[k] := Code;
aVal[k] := Val;
aVal2[k] := Val2;
N := N + 1;
END_METHOD
END_FUNCTION_BLOCK
