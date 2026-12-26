// Fault codes in words, for alarm lists and faceplates
FUNCTION LibMotorText : STRING(60)
VAR_INPUT
    Code : INT;
END_VAR
CASE Code OF
    1: LibMotorText := 'No feedback after start';
    2: LibMotorText := 'Feedback still there after stop';
    3: LibMotorText := 'Feedback lost while running';
    4: LibMotorText := 'Overload relay';
ELSE
    LibMotorText := '';
END_CASE
END_FUNCTION

FUNCTION LibValveText : STRING(60)
VAR_INPUT
    Code : INT;
END_VAR
CASE Code OF
    1: LibValveText := 'Did not open';
    2: LibValveText := 'Did not close';
    3: LibValveText := 'Both limit switches';
    4: LibValveText := 'Left its end position';
ELSE
    LibValveText := '';
END_CASE
END_FUNCTION
