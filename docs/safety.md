# Rover safety

These rules apply to everyone who works on or near the rover.

## Before you command a motor

Check that:

1. A person has the E-stop within reach.
2. The rover is on blocks with its wheels off the ground. Or nobody and nothing is in the test area.
3. Everyone nearby knows the motors are about to move.
4. Everyone agrees how long the run lasts. If nobody sets a duration, use 5 seconds.

## During a run

- If anything unexpected happens, press the E-stop.
- Keep your hands away from the wheels and the excavator.
- Press the E-stop before anyone touches the digging belt or the ladder, for example to clear a jam by hand.
- Send commands faster than the rover-side timeout (500 ms on the Jetson, 250 ms on the Teensy; see [Stop at three layers](system/teleop-and-control.md#stop-at-three-layers)). Never send one command and leave it running.
- Do not disable or lengthen the rover-side timeout.
- When the run ends, send a zero command.

## After power-up or an E-stop

The rover stays still until the operator presses Start. Before you press it:

1. Do the checks in [Before you command a motor](#before-you-command-a-motor).
2. Keep LB up, and let go of every stick, trigger and other button.

A held Start does nothing. Let go of it and press it again.

## Flashing

1. Flash the Jetson or the Teensy only when someone asks and a second person is present.
2. Before you flash the Teensy, put the rover on blocks with its wheels off the ground, or disconnect battery power from all motor controllers. Uninitialised pins during a reset do not keep motor controllers off.

## If something goes wrong

1. Press the E-stop.
2. If there is fire or smoke, do these steps in order:
   a. Leave the area.
   b. Set off the fire alarm.
   c. From a safe place, call 999.
3. Tell a lead what happened, even if nobody was hurt.
