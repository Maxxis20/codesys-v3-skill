FUNCTION_BLOCK FB_PLAINPID // PID with a bumpless start from the last output and the present error, and nothing else
VAR_INPUT
    Pv : REAL;
    Sp : REAL;
    Bad : BOOL;
    Auto : BOOL;
    OutMan : REAL; // in Man and while tracking
    Hold : BOOL; // on Bad: hold, else Safe
    Safe : REAL;
    Cool : BOOL;
    Kp : REAL;
    Ti : REAL;
    Td : REAL;
    Ts_ : REAL := 1.0; // s of a call
END_VAR
VAR_OUTPUT
    Out : REAL;
END_VAR
VAR
    rI : LREAL;
    rD : LREAL;
    rOld : REAL;
    xWas : BOOL;
    xBadOld : BOOL;
    e : LREAL;
    u : LREAL;
END_VAR
e := SEL(Cool, Sp - Pv, Pv - Sp);
IF xBadOld AND NOT Bad THEN
    rOld := Pv;
END_IF
xBadOld := Bad;
IF Td > 0.0 AND NOT Bad THEN
    rD := rD + (Kp * Td * SEL(Cool, rOld - Pv, Pv - rOld) / Ts_ - rD) * Ts_ / (Td / 10.0 + Ts_);
ELSE
    rD := 0.0;
END_IF
rOld := Pv;
IF NOT Auto THEN
    Out := OutMan;
    xWas := FALSE;
ELSIF Bad THEN
    IF NOT Hold THEN
        Out := Safe;
    END_IF
    xWas := FALSE;
ELSE
    IF NOT xWas THEN
        rD := 0.0;
        rI := Out - Kp * e;
    ELSIF NOT (Out >= 100.0 AND e > 0.0) AND NOT (Out <= 0.0 AND e < 0.0) THEN
        rI := rI + Kp / Ti * Ts_ * e;
    END_IF
    u := Kp * e + rI + rD;
    Out := LREAL_TO_REAL(LIMIT(0.0, u, 100.0));
    xWas := TRUE;
END_IF
END_FUNCTION_BLOCK
