# Teleop and rover control

When you push the left stick forward on the gamepad, the rover drives forward across the pit. When Wi-Fi drops halfway round a boulder, the rover stops on its own. Every command that turns a wheel or moves a mechanism passes through this subsystem.

Three packages do the work. [`innex_teleop`](../../src/innex_teleop/README.md) reads the wired gamepad on the laptop and reports on `/teleop/status` whether it's sending movement. [`innex_drive_bridge`](../../src/innex_drive_bridge/README.md) runs on the Jetson and passes those commands to the Teensy 4.1 microcontroller over USB. [`teensy_drive`](../../firmware/teensy_drive/README.md) runs on the Teensy, drives the motor controllers, reads the wheel encoders and enforces the hardware stops.

For exact topic names, message types, QoS settings and limits, see [Control interfaces](../interfaces/control.md).

## Command path

Hold the LB button on the gamepad and push a stick. `innex_teleop` reads the stick position and sends two ROS messages over Wi-Fi: a drive command on `/cmd_vel` (forward speed in m/s and turn rate in rad/s) and a mechanism command on `/mechanism_cmd` (belt, lift, gate, vibration and Start). Only `innex_teleop` publishes these two topics.

![Five boxes in a row from left to right. The Gamepad connects by USB to innex_teleop on the Laptop, which sends commands over Wi-Fi to innex_drive_bridge on the Jetson. The Jetson connects by USB to teensy_drive on the Teensy, which sends serial commands to the Motor controllers for the six wheels.](../images/command-path.svg)
*Each arrow shows one link in the path from the gamepad to the six wheels. The laptop is plugged into the router by Ethernet, and the router sends the Wi-Fi. Belt, lift, gate and vibration commands take the same path as far as the Teensy. The Teensy also sends status frames back up the USB cable at 50 Hz (not drawn).*

On the Jetson, `innex_drive_bridge` turns the requested forward speed and turn rate into one target speed for the left wheels and one for the right wheels, in milliradians per second.

Each message gives the exact target speed, such as `500 mrad/s`, instead of a change like `+50 mrad/s`. If one message is lost on Wi-Fi or USB, the next message still states the right speed, so missed updates don't add up into an error.

## Serial packet format

A USB cable carries a plain stream of bytes with no built-in markers to show where one command ends and the next begins. Electrical noise from the motor wires can also flip a bit on the way. If the Teensy misread shifted or corrupted bytes as a fast wheel target, the rover could lurch on its own.

To prevent that, every command goes in a fixed 24-byte frame (`DR` version 2). Here's one frame (`seq = 2`, left wheel `500`, right wheel `-500`, belt `1000`):

```text
44 52   02   00   02 00 00 00   f4 01 00 00   0c fe ff ff   00 00   e8 03   00 00   e4 2e
^^^^^   ^^   ^^   ^^^^^^^^^^^   ^^^^^^^^^^^   ^^^^^^^^^^^   ^^^^^   ^^^^^   ^^^^^   ^^^^^
 "DR"   v2  flags     seq       left mrad/s   right mrad/s  lift    belt    gate    CRC-16
```

The Teensy uses two fields to reject bad frames. The `seq` counter increases by one every frame, so the Teensy ignores duplicates and frames that arrive out of order. The final two bytes are a **CRC-16** checksum worked out from bytes 0 to 21. If noise flips a bit anywhere in the frame, the checksum won't match and the Teensy disarms at once.

The Teensy replies at 50 Hz with a 32-byte status frame (`ST` version 2). `innex_drive_bridge` publishes the newest values on `/mechanism_state` at 10 Hz. [`PROTOCOL.md`](../../firmware/teensy_drive/PROTOCOL.md) holds the full byte tables and rules.

## Stop at three layers

No single computer can detect its own freeze. If the Jetson hangs, a timer running on the Jetson stops with it. If Wi-Fi drops, letting go of LB on the laptop never reaches the rover.

The rover only moves while the operator holds LB/L1 on the gamepad. Letting go of LB makes `innex_teleop` send zeros. If a connection fails after that, three parts each stop the wheels when messages stop arriving, and each uses its own timer. The three rows of the diagram show one failure each.

![Three rows on one time axis starting at a dashed vertical line labelled Last message. Row 1: Wi-Fi drops, no commands arrive, the drive bridge stops the rover at 500 ms. Row 2: Jetson stops, no serial frames arrive, the Teensy stops the rover at 250 ms. Row 3: Teensy stops, no motor commands arrive, the motor controllers stop the wheels at 200 ms.](../images/lost-connection.svg)
*Each row is a separate failure, measured from the last message that part received. The lower bars are shorter because those links run faster.*

Say Wi-Fi drops while you're driving forward. No `/cmd_vel` or `/mechanism_cmd` messages reach the Jetson. `innex_drive_bridge` measures the time since the last message on its own clock (one that only counts forward and never jumps when the system time changes). After 500 ms, it stops the rover by sending zero wheel speeds and zero mechanism commands to the Teensy at 50 Hz.

Now say the Jetson itself freezes or `innex_drive_bridge` crashes. No serial frames travel down the USB cable. After 250 ms without a valid, advancing frame, the Teensy sets every target to zero and disarms. A separate hardware timer on the Teensy also resets the chip if its own loop stops for 250 ms.

Last, say the Teensy stops sending motor commands over the wire to the three Sabertooth motor controllers. Those controllers need a packet every 20 ms, even when the rover is stopped. Each controller has its own 200 ms timeout saved in its memory, so the wheels stop when packets stop arriving.

A timer that checks for regular input and turns outputs off when input stops is called a **watchdog**. Never disable or lengthen one (see [Rover safety](../safety.md#during-a-run)).

After any timeout, fault or restart, the rover doesn't start moving again just because messages return. The drive bridge waits until you let go of the sticks and buttons and send an all-zero command. After power-up or an E-stop, the Teensy also waits for motor power to stay steady for 1 s and for a fresh press of Start with everything released.

In simulation, `cmd_vel_watchdog` applies the same 500 ms timeout ahead of Gazebo's `DiffDrive` plugin. Exact timers and exceptions are in [Control interfaces](../interfaces/control.md#timeouts-and-limits).

## Command freshness

Say Wi-Fi stalls for two seconds while you steer past a boulder. If twenty old drive commands queued up and then arrived all at once, the rover would replay two-second-old turns straight into the rock.

First, ROS is set not to resend lost messages on `/cmd_vel` and `/mechanism_cmd`, and to keep only the newest one waiting. Older queued commands are thrown away before they reach `innex_drive_bridge`.

Even if packets keep arriving, a slow link is still dangerous. The bridge checks how long each command took, without needing the laptop and Jetson clocks to match.

Suppose the laptop clock runs 3 seconds ahead of the Jetson clock. When the laptop stamps a command at `10.000 s` and it takes `5 ms` to arrive, the Jetson receives it at `7.005 s`. The difference (`arrival - stamp`) is `-2.995 s`. Because that's the first message, the bridge stores `-2.995 s` as its best offset.

Next, Wi-Fi stalls and a command stamped `10.050 s` takes `400 ms` to arrive, landing at `7.450 s`. Now the difference is `-2.600 s`. Compare that with the best offset: `-2.600 - (-2.995)` is `0.395 s`, or `395 ms` late. The 3-second clock gap cancels out completely.

Any movement command more than `250 ms` late is ignored and doesn't reset the `500 ms` stop timer. A late stop command still counts, so the bridge applies it right away.

## Skid-steer kinematics

INNEX-1 has six fixed paddle wheels and no steering joints. A **skid-steer** rover turns by driving its left three wheels and right three wheels at different speeds. Equal speeds go straight; equal and opposite speeds turn on the spot.

For forward velocity `v`, yaw rate `omega` (positive when turning left, the ROS standard) and track width `track` between the left and right wheel centres:

```text
left wheel speed  = v - (track / 2) * omega
right wheel speed = v + (track / 2) * omega
```

Dividing each wheel's linear speed by the wheel radius gives its turn rate in radians per second. Because the front and rear axles sit half a metre from the middle axle, turning drags those tyres sideways across the sand. That sideways drag lowers the real turn rate compared with the `0.675 m` geometric track. [Localisation](localisation.md) covers how the gyroscope and LiDAR measure what the wheels miss.

## Quadrature encoders

Each wheel motor carries a **quadrature encoder** that counts wheel rotation. A single pulse wire can measure speed, not direction. A quadrature encoder sends two square waves shifted by a quarter turn (90 degrees), so the Teensy can determine which way the wheel spins from which wave rises first.

The Teensy counts every edge on the front and rear wheels of each side (`1440` counts per wheel turn). The encoders run from `3.3 V` only, because `5 V` damages Teensy 4.1 pins.

The Teensy also uses those counts to keep the wheels at the target speed. A fixed motor power slows down in soft sand, so when a side is slower than its target, the Teensy adds power until it reaches the target. The [firmware README](../../firmware/teensy_drive/README.md#wheel-speed) gives the limits and encoder-fault rules.

## Excavation and dump actuators

You dig with the rover standing still. Moving even a few centimetres with the ladder lowered fills the buckets with more sand than they can carry. You start the belt first and lower the ladder in short taps. While the belt runs, `innex_drive_bridge` stops the rover from turning and limits it to `0.05 m/s` until the belt is off and the sticks are centred.

The Teensy runs the belt at one dig speed, or half speed in reverse to clear a jam, and reads speed pulses from the belt driver. If the belt jams, it stops and stays off until you let go of the trigger for `0.3 s`. Nothing retries into a jam.

The bed is fixed at a `10.6°` slope, low at the rear, so dumping takes three steps:

1. Open the gate at the low end of the bed.
2. Run the two vibration motors to shake the sand out.
3. Close the gate.

Every watchdog applies to the ladder, gate and vibration motors too. The lift and gate actuators stop at their own end switches, and the Teensy cuts the gate after `5 s` and the vibration motors after `60 s` of one command. The vibration motors run only while both wheel targets are zero and after a fresh press of RB, so shaking never restarts on its own.

## Hardware E-stop

The red latching E-stop disconnects battery power directly from every motor controller. Use it as an emergency cut-off, not normal braking.

The Teensy reads pin `9` to check whether motor power is present. After power-up or an E-stop, it stays disarmed until motor power has been steady for `1 s` and you press Start with LB up and every stick, trigger and button let go. A button held through an E-stop release can't move the rover.

## Further reading

- [Control interfaces](../interfaces/control.md) and [Competition rules](../rules.md#e-stop)
- [`innex_teleop` README](../../src/innex_teleop/README.md), [`innex_drive_bridge` README](../../src/innex_drive_bridge/README.md) and [`teensy_drive` PROTOCOL.md](../../firmware/teensy_drive/PROTOCOL.md)
- [Quality of service settings](https://docs.ros.org/en/jazzy/Concepts/Intermediate/About-Quality-of-Service-Settings.html)
- [Teensy USB serial](https://www.pjrc.com/teensy/td_serial.html) and [PlatformIO unit testing](https://docs.platformio.org/en/latest/advanced/unit-testing/index.html)
