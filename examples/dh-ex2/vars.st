VAR_INPUT // what the page or a test writes: other code may not write a plain VAR
    // set values
    TOUT_FALLBACK : REAL := 0.0;
    TOUT_FILT_T : REAL := 900.0;
    DHW_ENABLE : BOOL := TRUE;
    DHW_SP : REAL := 58.0;
    DHW_PID_P : REAL := 60.0;
    DHW_PID_I : REAL := 15.0;
    DHW_HI_LIM : REAL := 65.0;
    DHW_LO_LIM : REAL := 50.0;
    DHW_ALM_DLY : REAL := 300.0;
    SUM_START : REAL := 16.0;
    SUM_STOP : REAL := 18.0;
    SUM_DLY : REAL := 3600.0;
    HEAT_ENABLE : BOOL := TRUE;
    CRV_N20 : REAL := 58.0;
    CRV_0 : REAL := 41.0;
    CRV_P20 : REAL := 20.0;
    TS_MIN : REAL := 18.0;
    TS_MAX : REAL := 70.0;
    HEAT_PID_P : REAL := 40.0;
    HEAT_PID_I : REAL := 60.0;
    HEAT_HI_LIM : REAL := 80.0;
    HEAT_LO_LIM : REAL := 8.0;
    HEAT_ALM_DLY : REAL := 600.0;
    // operator of the plant model
    SIM_TOUT : REAL := -5.0; // outdoor temperature, degC
    SIM_TAP : REAL := 0.0; // hot water tapping, l/min
    SIM_SPEED : REAL := 1.0; // 1 = real time
    SIM_P1_TRIP : BOOL; // motor protection tripped
    SIM_P2_TRIP : BOOL;
END_VAR
VAR_OUTPUT // measurements and status
    TE2B : REAL; // outdoor temperature, raw
    TE2B_F : REAL; // filtered
    TE1 : REAL; // hot water
    TE2A : REAL; // heating supply
    HEAT_SP : REAL;
    TV1 : REAL; // valve commands, %
    TV2 : REAL;
    P1_RUN : BOOL;
    P2_RUN : BOOL;
    P1_ON : BOOL; // the pump really runs
    P2_ON : BOOL;
    SUMMER : BOOL;
    TE2B_FAULT : BOOL;
    TE1_FAULT : BOOL;
    TE2A_FAULT : BOOL;
    P1_FAULT : BOOL;
    P2_FAULT : BOOL;
    DHW_TEMP_ALM : BOOL;
    HEAT_TEMP_ALM : BOOL;
    ALARM_SUM : BOOL;
END_VAR
VAR
    TS : REAL; // seconds since the last cycle
    rOut : REAL;
    rTout : REAL; // the temperatures the program works with: the last good value until it is too old
    rT1 : REAL;
    rT2 : REAL;
    xLost0 : BOOL; // no good value of TE2B, TE1, TE2A for 2 s
    xLost1 : BOOL;
    xLost2 : BOOL;
    xEn1 : BOOL;
    xEn2 : BOOL;
    xP2Off : BOOL; // P2 has been tripped for 1 s in all: the integral of TC2 is cleared
    fbCycle : FB_CYCLE;
    fbTe2b : FB_SENSOR;
    fbTe1 : FB_SENSOR;
    fbTe2a : FB_SENSOR;
    fbOutFilt : FB_LAG1;
    fbPI1 : FB_PI;
    fbPI2 : FB_PI;
    fbAlm1 : FB_DELAY;
    fbAlm2 : FB_DELAY;
    fbSumDly : FB_DELAY;
    fbP2Dly : FB_STAND;
    fbSummer : RS;
    fbCurve : FB_CURVE3;
    fbPlant : FB_DH_PLANT;
END_VAR
