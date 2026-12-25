# Drive serial protocol v2

`innex_drive_bridge` (`src/innex_drive_bridge/innex_drive_bridge/protocol.py`) and `DriveCore` (`lib/DriveCore/`) exchange fixed-size little-endian frames over Teensy USB serial. The Jetson sends a 24-byte `DR` command frame and the Teensy sends a 32-byte `ST` status frame, each at 50 Hz.

## Command frame

| Offset | Size | Meaning |
|---|---|---|
| 0 | 2 | ASCII `DR` (`0x44 0x52`) |
| 2 | 1 | Protocol version (`2`) |
| 3 | 1 | Flags: bit 0 `rearm` (a fresh press of Start), bit 1 vibration. Other bits are 0 |
| 4 | 4 | Unsigned 32-bit sequence number |
| 8 | 4 | Signed 32-bit left wheel target (`-1650` to `1650` mrad/s) |
| 12 | 4 | Signed 32-bit right wheel target (`-1650` to `1650` mrad/s) |
| 16 | 2 | Signed 16-bit ladder lift (`-1000` to `1000`) |
| 18 | 2 | Signed 16-bit ladder chain (`-1000` to `1000`) |
| 20 | 2 | Signed 16-bit gate (`-1000` to `1000`) |
| 22 | 2 | CRC-16/CCITT-FALSE over bytes 0 to 21 |

Targets are absolute setpoints, and positive wheel values mean forward on both sides. `1650` mrad/s is the prototype cap (estimate, to be confirmed on blocks).

## Status frame

| Offset | Size | Meaning |
|---|---|---|
| 0 | 2 | ASCII `ST` (`0x53 0x54`) |
| 2 | 1 | Protocol version (`2`) |
| 3 | 1 | Flags: bit 0 armed, 1 motor power steady for 1 s, 2 E-stop latched, 3 timeout, 4 chain stalled, 5 chain alarm, 6 vibration on, 7 ladder at up |
| 4 | 4 | Sequence number of the last accepted command |
| 8 | 4 | Signed 32-bit left wheel encoder total, `1440` counts a wheel turn, positive forward |
| 12 | 4 | Signed 32-bit right wheel encoder total, as for the left |
| 16 | 4 | Unsigned 32-bit belt pulses |
| 20 | 2 | Reserved (`0`) |
| 22 | 1 | How far open the gate is: 0 closed, 100 open, 255 not known |
| 23 | 1 | Reserved (`0`) |
| 24 | 2 | Battery in millivolts, 0 if not measured |
| 26 | 2 | Fault code: bit 0 left encoder fault, bit 1 right encoder fault. Other bits are 0 |
| 28 | 2 | Reserved (`0`) |
| 30 | 2 | CRC-16/CCITT-FALSE over bytes 0 to 29 |

Each side's total follows its front encoder, or its rear encoder once the front is faulty, without a jump. A fault bit stays set until the Teensy restarts; [Wheel speed](README.md#wheel-speed) says when it is set.

The chain is the digging belt. Its pulse count increases with the belt driver's speed pulses while the direction is forward, six to a motor turn, and returns to 0 when the Teensy restarts. Flag 4 is set from a stall until the trigger has rested, and flag 5 while the driver raises its alarm; [Digging belt and ladder lift](README.md#digging-belt-and-ladder-lift) gives the rules. Flag 6 is set while the vibration motors are on. The gate opening comes from the gate actuator's Hall counts and is for display only; [Gate and vibration](README.md#gate-and-vibration) gives the rules. The firmware has no source for the battery or flag 7, so they are 0. The Teensy writes a status frame only while the Jetson has the port open and the frame fits in the USB buffer, so it never waits.

CRC-16 parameters: polynomial `0x1021`, initial value `0xffff`, no reflection, no final XOR (`123456789` gives `0x29b1`). `test/protocol_vectors.txt` holds example frames that the Python and C++ tests share. It also keeps the version 1 frames, which this firmware rejects.

## Safety rules in `DriveCore`

A frame is neutral when both wheel targets, the lift, the chain, the gate and vibration are all zero.

- `DriveCore` arms only on a neutral frame, at startup and after any stop.
- Every target is zero while `DriveCore` is not armed, so the wheels, belt, lift, gate and vibration motors all stop together.
- The E-stop latch is set at startup and whenever motor power is lost. While it is set, every target stays zero.
- The latch clears when `rearm` has been seen at 0 since motor power became good, and then arrives at 1 in a neutral frame. A Start that was held through a restart or a power cut does nothing.
- If `250` ms (`kTimeoutMs`) pass on `millis()` without an accepted frame, every target drops to `0` and `DriveCore` disarms.
- Sequence comparison uses `uint32_t(incoming - previous)` and accepts values in `1 .. 2^31 - 1`, ignoring duplicates and out-of-order frames without refreshing the `250` ms timer.
- After `1000` ms (`kForgetSequenceMs`) with no accepted frame, `DriveCore` clears the previous sequence number. The bridge numbers frames from the Jetson's uptime, so a Jetson reboot makes them small again. The first frame must still be neutral.
- Any frame with a bad header, bad CRC or out-of-range target disarms `DriveCore` immediately; partial frames expire after a `250` ms inter-byte gap.

`main.cpp` also starts the Teensy's WDOG3 hardware watchdog with a 250 ms timeout and feeds it once every 20 ms, after the outputs are written. If `loop()` stops, the watchdog resets the Teensy, which starts latched.
