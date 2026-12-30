fbCycle(SPEED := SIM_SPEED, TS => TS);
// inputs: no I/O modules, the temperatures are those of the plant model in the last cycle
TE2B := fbPlant.TE2B;
TE1 := fbPlant.TE1;
TE2A := fbPlant.TE2A;

// A temperature out of its range, or no number: on with the last good value; after 2 s without a good one LOST stops the controller. The fault is the alarm
// outdoor temperature: range check, fallback, slow filter
fbTe2b(X := TE2B, LOW := -45.0, HIGH := 50.0, DELAY := 2.0, TS := TS, Y => rTout, FAULT => TE2B_FAULT, LOST => xLost0);
rOut := SEL(xLost0, rTout, TOUT_FALLBACK);
fbOutFilt(X := rOut, TAU := TOUT_FILT_T, MEAN := TRUE, TS := TS, Y => TE2B_F);

// "not inside" for the limits of the alarms too: one that is no number for a single cycle does not start the delay again
// domestic hot water TC1. A fault of P1 is an alarm only: hot water flows through the exchanger without it
fbTe1(X := TE1, LOW := -20.0, HIGH := 120.0, DELAY := 2.0, TS := TS, Y => rT1, FAULT => TE1_FAULT, LOST => xLost1);
P1_RUN := DHW_ENABLE;
P1_FAULT := SIM_P1_TRIP;
xEn1 := P1_RUN AND NOT xLost1;
fbPI1(PV := rT1, SP := DHW_SP, EN_CTRL := xEn1, PBAND := DHW_PID_P, TI := DHW_PID_I, DZ := 0.5, TS := TS, Y => TV1);
fbAlm1(X := xEn1 AND NOT (TE1 >= DHW_LO_LIM AND TE1 <= DHW_HI_LIM), DELAY := DHW_ALM_DLY, TS := TS, Q => DHW_TEMP_ALM);

// heating TC2. Summer stop: reset dominant, overlapping limits give heating. A fault of P2 shuts TV2 in the same call (HOLD) and keeps the integral: a single wrong call of the contact costs nothing. When it has been there for 1 s in all, the integral is cleared too
fbTe2a(X := TE2A, LOW := -20.0, HIGH := 120.0, DELAY := 2.0, TS := TS, Y => rT2, FAULT => TE2A_FAULT, LOST => xLost2);
fbSumDly(X := NOT (TE2B_F <= SUM_STOP), DELAY := SUM_DLY, TS := TS);
fbSummer(SET := fbSumDly.Q, RESET1 := TE2B_F < SUM_START, Q1 => SUMMER);
P2_RUN := HEAT_ENABLE AND NOT SUMMER;
P2_FAULT := SIM_P2_TRIP;
fbCurve(X := TE2B_F, YN20 := CRV_N20, Y0 := CRV_0, YP20 := CRV_P20, TSMIN := TS_MIN, TSMAX := TS_MAX, Y => HEAT_SP);
fbP2Dly(X := P2_FAULT, DELAY := 1.0, CLEAR := 1.0, TS := TS, Q => xP2Off);
xEn2 := P2_RUN AND NOT xLost2 AND NOT xP2Off;
fbPI2(PV := rT2, SP := HEAT_SP, EN_CTRL := xEn2, PBAND := HEAT_PID_P, TI := HEAT_PID_I, DZ := 0.5, TS := TS, HOLD := P2_FAULT, Y => TV2);
fbAlm2(X := NOT (TE2A >= HEAT_LO_LIM AND TE2A <= HEAT_HI_LIM), DELAY := HEAT_ALM_DLY, TS := TS, Q => HEAT_TEMP_ALM);

// common alarm: no latching, no acknowledgement
ALARM_SUM := TE2B_FAULT OR TE1_FAULT OR DHW_TEMP_ALM OR TE2A_FAULT OR HEAT_TEMP_ALM OR P1_FAULT OR P2_FAULT;

// plant model: the temperatures of the next cycle
fbPlant(TV1 := TV1, TV2 := TV2, P1 := P1_RUN, P2 := P2_RUN, TOUT := SIM_TOUT, TAP := SIM_TAP, P1_TRIP := SIM_P1_TRIP,
    P2_TRIP := SIM_P2_TRIP, TS := TS, P1_ON => P1_ON, P2_ON => P2_ON);
