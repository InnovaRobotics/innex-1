# Teleop and rover control

Every command that turns a wheel, lowers the bucket ladder, opens the gate or shakes the bed passes through this subsystem. Teleop and rover control translate velocity and mechanism commands from either the operator's gamepad or the autonomy stack into physical motor signals, count wheel encoder pulses for [Localisation](localisation.md), and bring the rover to a stop whenever any link, computer or cable fails.

[`innex_teleop`](../../src/innex_teleop/README.md) reads the wired gamepad on the laptop and says on `/teleop/status` whether it is sending movement, [`innex_drive_bridge`](../../src/innex_drive_bridge/README.md) converts `/cmd_vel` into USB serial wheel frames on the Jetson, and [`teensy_drive`](../../firmware/teensy_drive/README.md) parses those frames on the Teensy 4.1.

**Status:** `innex_teleop`, `innex_drive_bridge`, and `teensy_drive` are built in `src/` and `firmware/`, and the firmware drives the wheels, the digging belt, the ladder lift, the gate and the vibration motors; `command_mux` and `mechanism_actions` are specified in [Chunk 1 of Software interfaces](../interfaces.md#chunk-1-platform-control-and-mechanisms).

## Command path

A motion command starts either at the operator's gamepad on the mission control laptop or inside the autonomy software on the Jetson. Both publish the same message type: `geometry_msgs/msg/TwistStamped` on `/cmd_vel` in the `base_link` frame, specifying forward linear speed (in m/s) and yaw turn rate (in rad/s).

An onboard **command multiplexer (mux)** sits ahead of the drive bridge so each motor or actuator accepts input from one source at a time, with dedicated single-publisher input topics (`/cmd_vel/teleop` from the gamepad, `/cmd_vel/nav` from Nav2, and `/cmd_vel/excavate` from the excavation Action). If two producers published straight to the drive bridge or shared one velocity topic simultaneously, the wheels would alternate rapidly between whichever message arrived last. A single selector prevents conflicting commands, lets an operator stop command override autonomy immediately, and blocks stray gamepad packets during a hands-free attempt.

From the selector, `innex_drive_bridge` converts body velocity into left and right wheel angular speed **setpoints** (in milliradians per second) and sends them at 50 Hz over USB serial to the Teensy 4.1. A setpoint specifies an absolute target (`500 mrad/s`) instead of a relative change (`+50 mrad/s`). Absolute targets keep wheel speeds predictable across dropped packets, because the next message states the exact target speed without accumulating missed steps.

## Serial packet format

A raw USB byte stream has no built-in message boundaries, and electrical noise from motor power cables can corrupt bits in transit. If the Teensy misinterpreted shifted bytes as a high-speed wheel target, the rover could move unexpectedly. [`PROTOCOL.md`](../../firmware/teensy_drive/PROTOCOL.md) prevents this by packing every command into a fixed 24-byte little-endian frame (`DR` version 2). Below is one command frame (`seq = 2`, left wheel `500`, right wheel `-500`, belt `1000`) split into its fields:

```text
44 52   02   00   02 00 00 00   f4 01 00 00   0c fe ff ff   00 00   e8 03   00 00   e4 2e
^^^^^   ^^   ^^   ^^^^^^^^^^^   ^^^^^^^^^^^   ^^^^^^^^^^^   ^^^^^   ^^^^^   ^^^^^   ^^^^^
 "DR"   v2  flags     seq       left mrad/s   right mrad/s  lift    belt    gate    CRC-16
```

Reading from left to right: `44 52` (ASCII `DR`) and version `02` mark the frame header; the flags byte carries Start and vibration; `seq` is an unsigned 32-bit counter that increments with every packet; two signed 32-bit integers hold the wheel targets and three signed 16-bit integers the mechanisms; and `e4 2e` is a **CRC-16** checksum computed across bytes 0 to 21. If line noise flips a bit, the checksum fails and `DriveCore` on the Teensy disarms immediately. After any timeout, `DriveCore` rejects non-zero targets until it receives a valid all-zero frame, preventing sudden motion if a cable connects while a sender is active. The Teensy answers with a 32-byte status frame, which the bridge publishes as `/mechanism_state`.

## Stop at three layers

No single computer can detect its own freeze. If Linux hangs on the Jetson, a software timer inside the Jetson stops alongside it; if Wi-Fi drops in the arena, releasing a button on the laptop never reaches the rover. INNEX-1 therefore enforces stopping across three independent layers, where each layer catches failures in everything upstream of it:

1. Enable button on the laptop (`innex_teleop`): holding LB/L1 is the only thing that lets the rover move. One node publishes `/cmd_vel` and `/mechanism_cmd` with every gamepad message, and both are zero while LB is up. It counts LB only after it has seen the sticks, triggers and buttons at rest, so a stick that is already pushed moves nothing. The [`innex_teleop` README](../../src/innex_teleop/README.md#controls) lists every control.
2. Drive bridge on the Jetson (`innex_drive_bridge`, 500 ms watchdog): if no `/cmd_vel` arrives within 500 ms on the Jetson's monotonic clock, the bridge sends `(0, 0)` frames at 50 Hz. This catches a disconnected laptop, a dropped Wi-Fi link or a crashed teleop node. After a timeout, a serial fault, a backwards timestamp or a bridge restart, it waits for a centred stick before it moves the wheels again.
3. Firmware on the Teensy 4.1 (`teensy_drive`, 250 ms watchdog): if 250 ms pass on `millis()` (the Teensy's monotonic millisecond counter) without a valid, advancing serial frame, `DriveCore` sets every target to zero and disarms. A hardware watchdog resets the Teensy if the program itself stops for 250 ms. Each Sabertooth 2x32 also enforces its own hardware serial timeout (`200 ms`, stored on each board with DEScribe) on the UART line from the Teensy. The Teensy sends packets every 20 ms, zeros included, so silence always means a fault. Together, this layer catches a frozen Jetson, a crashed bridge, a loose USB cable or corrupted serial data.

The E-stop works separately from all three, by cutting motor power. The Teensy reads whether that power is on from pin 9. After power-up or an E-stop, it waits for one second of motor power and then a fresh press of Start with everything let go, so a stick or button held during the release does not move the rover.

A timer that requires regular input and disables outputs when input stops is called a **watchdog**. On any fault or timeout, every layer sets outputs to zero instead of holding the previous value. Never disable or lengthen a watchdog timeout (see [Rover safety](../safety.md#during-a-run)). Accounting for the 500 ms bridge timeout, serial transmission and motor deceleration, stopping from the last valid command takes roughly 600 ms (about 24 cm at INNEX-1's 0.4 m/s top speed).

Simulation models Layer 2 with `cmd_vel_watchdog`, which sits ahead of Gazebo's `DiffDrive` plugin and sends zero after 500 ms of silence. See [Simulation](simulation.md#the-gazebo-drive-plugin).

## Command freshness

Suppose Wi-Fi stalls for two seconds while the operator steers clear of a boulder, queuing twenty velocity messages in a buffer. Replaying that two-second backlog once the link recovers would drive the rover along outdated commands into the obstacle.

Three mechanisms prevent delayed replay. First, `innex_drive_bridge` (and `cmd_vel_watchdog` in simulation) subscribes to `/cmd_vel` with best-effort QoS and a queue depth of 1, discarding older buffered packets so only the most recent command is processed. Second, the bridge times silence on the Jetson's own monotonic clock. Third, it spots a link that slows down without going silent. The difference between a command's time stamp and its arrival is the delay plus the fixed difference between the two computers' clocks. The bridge remembers the smallest difference it has seen, and treats a command more than 250 ms worse than that as late. Late commands do not keep the rover moving, but a late stop still counts. The two clocks never have to agree. On the USB link, `DriveCore` checks the 32-bit sequence number and ignores duplicate or out-of-order frames without resetting its 250 ms watchdog. After one second with no accepted frame it forgets the last number, so a rebooted Jetson can drive again without a Teensy power cycle, starting with a zero command.

## Skid-steer kinematics

INNEX-1 has six fixed paddle wheels and no steering linkages. Like a tracked vehicle, a **skid-steer** rover turns by driving its left three wheels and right three wheels at different speeds. Equal speeds drive straight; equal and opposite speeds turn on the spot.

Given forward velocity `v`, yaw rate `omega` (positive turning left under REP 103) and track width `track` between left and right wheel centres, each side's linear wheel speed is:

```text
left wheel speed  = v - (track / 2) * omega
right wheel speed = v + (track / 2) * omega
```

Dividing linear speed by the wheel radius gives angular velocity in radians per second. Because the front and rear axles sit half a metre ahead of and behind the middle axle, turning a rigid six-wheel chassis drags the front and rear tyres sideways across the surface. That lateral resistance reduces the actual turn rate relative to the `0.675 m` geometric track (in simulation, Gazebo uses a calibrated `0.717 m` effective wheel separation to match true yaw; on loose sand, slip increases further). [Localisation](localisation.md) covers how the gyroscope and LiDAR compensate for wheel slip.

## Quadrature encoders

To measure wheel rotation, each Gimson drive motor carries a Hall-effect **quadrature encoder**. A single-channel pulse sensor can measure rotation speed, whereas determining whether the wheel rolled forwards or backwards requires a second channel.

A quadrature encoder outputs two square-wave channels offset by a quarter cycle (90 degrees). When the wheel rotates forwards, channel A rises before channel B; in reverse, channel B rises before channel A. The Teensy counts every edge on the front and rear wheel of each side, 1440 counts a wheel turn, and keeps a running total for each side. Teensy 4.1 pins are damaged by 5 V, so the encoders run from 3.3 V only.

The counts also hold the wheel speed. A fixed motor power slows as the load rises and stalls in soft sand. When a side falls behind its commanded speed, the Teensy adds power until it catches up. The [firmware README](../../firmware/teensy_drive/README.md#wheel-speed) gives the limits and what happens when an encoder fails.

## Excavation and dump actuators

The bucket ladder lowers into the sand, runs its 24 V BLDC belt drive to collect regolith, and raises clear of the surface.

You dig with the rover standing still. How far a short push of the stick moves it depends on the load, and a few centimetres with the ladder down offers the buckets more sand than they can carry. So you start the belt and then lower the ladder in place, in short taps, because dry sand slides into the hole the buckets leave. While the belt is commanded, the bridge holds the rover straight and at most 0.05 m/s, which limits the harm from a bumped stick.

The Teensy runs the belt at one speed, or at half that speed in reverse to clear a jam, and watches the driver's speed pulses. A jammed belt stops and stays stopped until you let go of the trigger, so nothing drives the gearbox into the jam again on its own. The [firmware README](../../firmware/teensy_drive/README.md#digging-belt-and-ladder-lift) gives the limits, and the [teleop README](../../src/innex_teleop/README.md#digging) the order of work.

The bed is fixed at a 10.6° slant, low at the rear, so dumping at the berm takes three steps:

1. Open the gate at the low end of the bed.
2. Shake the sand out with the two vibration motors.
3. Close the gate.

All watchdog timeouts and single-source rules apply equally to the bucket ladder, the gate and the vibration motors: if commands stop arriving, every one of them stops at once. The lift actuators and the gate actuator stop at their own end switches, and the Teensy stops the gate after 5 s and the motors after 60 s of one command. The motors run only with the wheels at rest and after a fresh press, so shaking never starts again on its own. The [firmware README](../../firmware/teensy_drive/README.md#gate-and-vibration) gives the rules, and the [teleop README](../../src/innex_teleop/README.md#dumping) the order of work.

## Hardware E-stop

The latching red E-stop button disconnects battery power physically from all motor controllers and active subsystems. Treat it as an emergency hardware cut-off, never as normal braking; a rover that needs the E-stop to halt cleanly has a defect in its software stop path. Because resetting the E-stop must never resume motion automatically, the Teensy must detect when motor power drops and remain disarmed until a separate start command arrives.

## Further reading

- [Software interfaces: Chunk 1 (Platform, control and mechanisms)](../interfaces.md#chunk-1-platform-control-and-mechanisms) and [Competition rules](../rules.md#e-stop)
- [`innex_teleop` README](../../src/innex_teleop/README.md), [`innex_drive_bridge` README](../../src/innex_drive_bridge/README.md) and [`teensy_drive` PROTOCOL.md](../../firmware/teensy_drive/PROTOCOL.md)
- [Quality of service settings](https://docs.ros.org/en/jazzy/Concepts/Intermediate/About-Quality-of-Service-Settings.html)
- [ros2_control diff_drive_controller](https://control.ros.org/jazzy/doc/ros2_controllers/diff_drive_controller/doc/userdoc.html)
- [Teensy USB serial](https://www.pjrc.com/teensy/td_serial.html) and [PlatformIO unit testing](https://docs.platformio.org/en/latest/advanced/unit-testing/index.html)
