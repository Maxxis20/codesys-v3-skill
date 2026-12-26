// Colours of the pages, 16#FFrrggbb. nStyle 1 = high performance: grey, colour only for what is not normal; 2 = traditional.
// What: 0 off, 1 on, 2 half (travelling), 3 interlocked, 4 fault, 5 medium alarm, 6 low alarm / manual, 7 simulated, 8 card, 9 page,
// 10 water, 11 pipe, 12 marker without a warning, 13 good interlock, 14 lines
FUNCTION LibColor : DWORD
VAR_INPUT
    What : INT;
    nStyle : INT;
END_VAR
CASE What OF
    0: LibColor := SEL(nStyle = 2, DWORD#16#FFF4F5F6, DWORD#16#FFB9C1C8);
    1: LibColor := SEL(nStyle = 2, DWORD#16#FF4A5058, DWORD#16#FF2E9E4F);
    2: LibColor := SEL(nStyle = 2, DWORD#16#FFA3AAB1, DWORD#16#FF8FD0A3);
    3: LibColor := SEL(nStyle = 2, DWORD#16#FFF4F5F6, DWORD#16#FFE8820C);
    4: LibColor := DWORD#16#FFC4121F;
    5: LibColor := DWORD#16#FFE8820C;
    6: LibColor := DWORD#16#FFF2D024;
    7: LibColor := DWORD#16#FF2F6FD0;
    8: LibColor := SEL(nStyle = 2, DWORD#16#FFE9EBEC, DWORD#16#FFFFFFFF);
    9: LibColor := SEL(nStyle = 2, DWORD#16#FFDADDDF, DWORD#16#FFEEF2F5);
    10: LibColor := SEL(nStyle = 2, DWORD#16#FF8B98A5, DWORD#16#FF4F9EDE);
    11: LibColor := SEL(nStyle = 2, DWORD#16#FF9AA1A8, DWORD#16#FF6F8AA3);
    12: LibColor := SEL(nStyle = 2, DWORD#16#FFFFFFFF, DWORD#16#FFF2D024);
    13: LibColor := SEL(nStyle = 2, DWORD#16#FFF4F5F6, DWORD#16#FF2E9E4F);
ELSE
    LibColor := DWORD#16#FF22272D;
END_CASE
END_FUNCTION

// The number of the colour (LibColor) for a motor or valve, from its Status word
FUNCTION LibStateColor : INT
VAR_INPUT
    Status : WORD;
    xValve : BOOL;
END_VAR
IF Status.1 THEN
    LibStateColor := 4;
ELSIF Status.2 THEN
    LibStateColor := 3;
ELSIF Status.8 AND xValve THEN
    LibStateColor := 2;
ELSIF Status.0 THEN
    LibStateColor := 1;
END_IF
END_FUNCTION

// Black or white letters on that colour
FUNCTION LibInk : DWORD
VAR_INPUT
    What : INT;
END_VAR
LibInk := SEL(What = 1 OR What = 4 OR What = 7, DWORD#16#FF22272D, DWORD#16#FFFFFFFF);
END_FUNCTION

FUNCTION LibMotorState : STRING(60)
VAR_INPUT
    Tripped : BOOL;
    FaultCode : INT;
    FirstOut : INT;
    Status : WORD;
END_VAR
IF Tripped THEN
    LibMotorState := CONCAT('TRIPPED, first cause ', INT_TO_STRING(FirstOut));
ELSIF FaultCode > 0 THEN
    LibMotorState := CONCAT('FAULT: ', LibMotorText(FaultCode));
ELSIF Status.2 THEN
    LibMotorState := SEL(FirstOut > 0, 'Interlocked', CONCAT('Interlocked, first cause ', INT_TO_STRING(FirstOut)));
ELSIF Status.0 THEN
    LibMotorState := 'Running';
ELSIF Status.8 THEN
    LibMotorState := 'Stopped, start limit reached';
ELSE
    LibMotorState := 'Stopped';
END_IF
END_FUNCTION

FUNCTION LibValveState : STRING(60)
VAR_INPUT
    FaultCode : INT;
    FirstOut : INT;
    Status : WORD;
END_VAR
IF FaultCode > 0 THEN
    LibValveState := CONCAT('FAULT: ', LibValveText(FaultCode));
ELSIF Status.2 THEN
    LibValveState := SEL(FirstOut > 0, 'Interlocked', CONCAT('Interlocked, first cause ', INT_TO_STRING(FirstOut)));
ELSIF Status.8 THEN
    LibValveState := 'Travelling';
ELSIF Status.0 THEN
    LibValveState := 'Open';
ELSE
    LibValveState := 'Closed';
END_IF
END_FUNCTION

// One word for a measurement
FUNCTION LibAnalogState : STRING(20)
VAR_INPUT
    Bad : BOOL;
    HH : BOOL;
    H : BOOL;
    L : BOOL;
    LL : BOOL;
END_VAR
LibAnalogState := 'Normal';
IF Bad THEN
    LibAnalogState := 'BAD SIGNAL';
ELSIF HH THEN
    LibAnalogState := 'High-high';
ELSIF LL THEN
    LibAnalogState := 'Low-low';
ELSIF H THEN
    LibAnalogState := 'High';
ELSIF L THEN
    LibAnalogState := 'Low';
END_IF
END_FUNCTION

FUNCTION LibMode : STRING(12)
VAR_INPUT
    Mode : INT;
    Kind : INT; // 1 motor, 2 valve, 4 controller
END_VAR
CASE Mode OF
    0: LibMode := 'Off';
    1: LibMode := 'Manual';
    2: LibMode := 'Auto';
    3: LibMode := SEL(Kind = 4, 'Local', 'Cascade');
END_CASE
END_FUNCTION

// Texts of the interlocks for a faceplate: motor 1..4 safety, 5..8 process, 9..12 permissives; valve 1..4
TYPE LibTexts : ARRAY[1..12] OF STRING(40);
END_TYPE
