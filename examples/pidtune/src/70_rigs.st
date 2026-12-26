// For the tests only: separate copies of the loops, each with its own time. A copy stands still until a test moves RunTo, so they cost nothing in
// normal running. Without them: delete this file and the calls of Rigs in gen.py.

// Every pass of a loop, up to 8000 = 800 s, read by a test in one go. Outside the blocks: arrays do not belong into retained instances.
FUNCTION_BLOCK FB_Trace
VAR_INPUT
    N : DINT;
END_VAR
VAR_OUTPUT
    aPv : ARRAY[0..7999] OF REAL;
    aSp : ARRAY[0..7999] OF REAL;
    aOut : ARRAY[0..7999] OF REAL; // what the actuator gets
    aStep : ARRAY[0..7999] OF INT; // step, plus 100 while the tuner drives
END_VAR

METHOD Take
VAR_INPUT
    Pv : REAL;
    Sp : REAL;
    Out : REAL;
    nStep : INT;
    Drv : BOOL;
END_VAR
VAR
    k : DINT;
END_VAR
k := N; // a client can write N
IF k >= 0 AND k < 8000 THEN
    aPv[k] := Pv;
    aSp[k] := Sp;
    aOut[k] := Out;
    aStep[k] := nStep + SEL(Drv, 0, 100);
    N := k + 1;
END_IF
END_METHOD
END_FUNCTION_BLOCK

FUNCTION_BLOCK FB_Rig
VAR_INPUT
    Cold : BOOL := TRUE; // test: as after a full download; the block clears it
    nLoop : INT := 1; // entry of loops.json
    RunTo : LREAL; // s, the time of this copy
    Halt : INT; // above 0: stand still at this cycle of the relay, or when the test ends
    Par : ST_LoopPar; // of the entry; a test may change it after Cold
    H : ST_TuneHmi;
    Keep : ST_TuneKeep;
    Grp : INT;
    Evt : ST_TuneEvt;
END_VAR
VAR_IN_OUT
    Pid : DevLib.LibPid;
    Tr : FB_Trace;
END_VAR
VAR_OUTPUT
    MT : LREAL; // s since Cold
    A : FB_Loop;
END_VAR
VAR
    tBeg : TIME;
    n : INT;
END_VAR
IF Cold THEN // over the used blocks goes the picture of blocks that were never called
    Pid := Virgin.Pid;
    A := Virgin.Loop;
    H := Virgin.H;
    Keep := Virgin.Keep;
    Evt := Virgin.Evt;
    Par := Data.Loops[LIMIT(1, nLoop, 3)];
    Grp := 0;
    Tr.N := 0;
    MT := 0.0;
    RunTo := 0.0;
    Halt := 0;
    Cold := FALSE;
END_IF
Evt.sNow := Kept.Evt.sNow;
tBeg := TIME();
WHILE MT < RunTo - 0.05 AND TIME() - tBeg < T#8MS DO
    n := 0;
    REPEAT
        MT := MT + 0.1;
        A(TS := 0.1, Par := Par, Pid := Pid, H := H, Keep := Keep, Grp := Grp, Evt := Evt);
        Tr.Take(Pv := A.Plant.Y, Sp := Pid.Sp, Out := Pid.Out, nStep := H.nStep, Drv := A.Tune.Core.Drv);
        IF Halt > 0 AND (H.Cycle >= Halt AND H.nStep = 3 OR H.nStep = 0 OR H.nStep = 4 OR H.nStep = 9) THEN
            Halt := 0;
            RunTo := MT;
        END_IF
        n := n + 1;
    UNTIL n >= 20 OR MT >= RunTo - 0.05
    END_REPEAT
END_WHILE
END_FUNCTION_BLOCK

FUNCTION_BLOCK FB_DhRig
VAR_INPUT
    Cold : BOOL := TRUE;
    RunTo : LREAL;
    Halt : INT;
    nHalt : INT := 1; // the loop it looks at
    H : ARRAY[1..2] OF ST_TuneHmi;
    Keep : ARRAY[1..2] OF ST_TuneKeep;
    Par : ARRAY[1..2] OF ST_TunePar;
    Grp : INT;
    Evt : ST_TuneEvt;
END_VAR
VAR_IN_OUT
    Tr1 : FB_Trace;
    Tr2 : FB_Trace;
END_VAR
VAR_OUTPUT
    MT : LREAL;
    Dh : FB_DhTuned;
END_VAR
VAR
    tBeg : TIME;
    n : INT;
END_VAR
VAR_TEMP
    i : INT;
END_VAR
IF Cold THEN
    Dh := Virgin.Dh;
    FOR i := 1 TO 2 DO
        H[i] := Virgin.H;
        Keep[i] := Virgin.Keep;
        Par[i] := Data.Loops[3 + i].Tune;
    END_FOR
    Evt := Virgin.Evt;
    Grp := 0;
    Tr1.N := 0;
    Tr2.N := 0;
    MT := 0.0;
    RunTo := 0.0;
    Halt := 0;
    Cold := FALSE;
END_IF
Evt.sNow := Kept.Evt.sNow;
tBeg := TIME();
WHILE MT < RunTo - 0.05 AND TIME() - tBeg < T#8MS DO
    n := 0;
    REPEAT
        MT := MT + 0.1;
        Dh(TS := 0.1, Par1 := Par[1], Par2 := Par[2], H1 := H[1], H2 := H[2], Keep1 := Keep[1], Keep2 := Keep[2], Grp := Grp, Evt := Evt);
        Tr1.Take(Pv := Dh.TE1, Sp := Dh.DHW_SP, Out := Dh.TV1, nStep := H[1].nStep, Drv := Dh.T1.Core.Drv);
        Tr2.Take(Pv := Dh.TE2A, Sp := Dh.HEAT_SP, Out := Dh.TV2, nStep := H[2].nStep, Drv := Dh.T2.Core.Drv);
        i := LIMIT(1, nHalt, 2);
        IF Halt > 0 AND (H[i].Cycle >= Halt AND H[i].nStep = 3 OR H[i].nStep = 0 OR H[i].nStep = 4 OR H[i].nStep = 9) THEN
            Halt := 0;
            RunTo := MT;
        END_IF
        n := n + 1;
    UNTIL n >= 20 OR MT >= RunTo - 0.05
    END_REPEAT
END_WHILE
END_FUNCTION_BLOCK

// GVL Virgin
// Never called: the picture of a cold start
{attribute 'qualified_only'}
VAR_GLOBAL
    Pid : DevLib.LibPid;
    Loop : FB_Loop;
    Dh : FB_DhTuned;
    H : ST_TuneHmi;
    Keep : ST_TuneKeep;
    Evt : ST_TuneEvt;
END_VAR
