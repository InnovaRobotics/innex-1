uint8 GATE_UNKNOWN=0
uint8 GATE_CLOSED=1
uint8 GATE_PART_OPEN=2
uint8 GATE_OPEN=3

std_msgs/Header header
bool armed
bool motor_power_ok
bool estop_latched
bool chain_stalled
bool chain_alarm
bool vibration_on
bool ladder_at_up
uint8 gate_state        # one of the GATE_ values
uint32 belt_pulses      # forward only; returns to 0 when the Teensy restarts
uint16 battery_mv       # 0 if not measured
