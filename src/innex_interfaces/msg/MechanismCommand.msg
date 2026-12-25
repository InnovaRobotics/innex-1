# Signed normalised commands in [-1.0, 1.0]; 0.0 stops the actuator.
std_msgs/Header header
float32 ladder_lift     # positive raises, negative lowers
float32 ladder_chain    # positive digs, negative clears a jam
float32 gate            # positive opens, negative closes
bool vibration
bool rearm              # a fresh press of Start: clears the stop that follows an E-stop
