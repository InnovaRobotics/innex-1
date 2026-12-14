std_msgs/Header header
bool teensy_armed
bool motor_power_ok
bool estop_latched
bool ladder_at_up
bool ladder_at_down
bool chain_stalled
bool bed_at_down
bool bed_at_up
bool door_at_closed
bool door_at_open
float32 ladder_position   # 0.0 stowed to 1.0 lowered; NaN if limit switches only
