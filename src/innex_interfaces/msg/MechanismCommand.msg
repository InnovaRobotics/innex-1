# Signed normalised commands in [-1.0, 1.0]; 0.0 stops the actuator.
std_msgs/Header header
float32 ladder_lift     # negative lowers, positive raises
float32 ladder_chain    # positive digs, 0.0 stops
float32 dump_bed        # positive raises, negative lowers
float32 dump_door       # positive opens, negative closes
