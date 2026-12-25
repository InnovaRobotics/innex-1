# teensy_drive

This firmware runs on the Teensy 4.1. It takes drive and mechanism commands from the Jetson over USB, sends motor power to the three Sabertooth 2x32 boards from pin 1, drives the digging belt, the ladder lift, the gate and the two vibration motors, and reports its state back.

It moves real wheels, a digging belt, a ladder, a gate and two vibration motors. Read [Rover safety](../../docs/safety.md) before you connect motor power.

The wheels, belt, lift, gate and vibration motors move only when all of these are true:

- Pin 9 has read high for one second, which means the motors have power.
- The operator has pressed Start since the Teensy started or the motors lost power.
- The Jetson has sent a neutral command since the last stop or fault.
- A valid command arrived in the last 250 ms.

The LED is on while the Teensy sends power to any wheel. To test that on a bare Teensy with no motors connected, join pin 9 to 3.3 V, wait a second and press Start. Remove that wire before you fit the Teensy to the rover, because it hides a pressed E-stop.

![The top and bottom of a Teensy 4.1, a narrow green circuit board with a USB socket at one end and a row of numbered pins along each long edge.](../../docs/images/teensy41.jpg)
*The top and bottom of a Teensy 4.1. The numbers printed on the bottom are the pin numbers used on this page. [Photo](https://commons.wikimedia.org/wiki/File:Teensy_4.1.jpg): SpencerWF, CC0.*

For numbered hardware tests, see [BENCH-CHECKS.md](BENCH-CHECKS.md).

## Wheel speed

Each side ramps to its target and gets a fixed power for that speed. The encoders on its front and rear wheel then show how far the side has fallen behind, and the Teensy adds up to 1200 units (full power is 2047) until the side reaches its target. It follows the wheel that moved further, only ever adds power in the commanded direction, and starts again from nothing at zero speed.

If neither encoder counts forward for 0.2 s while the side is 100 counts behind, the side uses fixed power until its speed is back at zero. The Teensy then reports an encoder fault for that side. It does the same when one encoder stays still while the other turns a whole wheel turn. The fault lasts until the Teensy restarts. A side whose wheels can't turn gets the same treatment: from rest, that takes about 10 Nm a wheel at 0.05 m/s and 12.5 Nm at full stick in the motor model.

The encoders run from 3.3 V only. PJRC's `Encoder` library (1.4.4, part of `framework-arduinoteensy` 1.159.0) counts every edge on pin interrupts, turns on the Teensy's pull-up resistors and keeps a 32-bit total, which takes weeks of driving to overflow.

## Digging belt and ladder lift

The belt runs while the operator holds a trigger, and the lift moves while the operator holds Y or A. `lib/LadderCore/` contains the rules. Both switch off at once, with no ramp down, when the Teensy disarms.

The belt ramps to its one dig speed over 0.7 s, or to half that speed in reverse. To change direction it switches off, waits until it has had no speed pulse for 0.3 s, sets the direction pin and switches on 20 ms later.

The belt driver sends speed pulses, six for each turn of its motor. From 0.7 s after a start, the Teensy counts them in windows of 500 ms. Fewer than 15 in a window is a stall: the belt switches off and stays off until the trigger has been at rest for 0.3 s. Nothing retries on its own, because driving into a jam wears the gearbox.

Each status frame carries the pulses counted while the direction is forward (coasting included), the stall flag and the driver's alarm. The alarm pin reads low during an alarm and has a pull-up, so a broken alarm wire reads as no alarm. The stall check still stops a jammed belt.

The lift ramps up over 0.3 s and waits 0.2 s before it changes direction. Nothing measures where the ladder is: each actuator stops at its own end switches.

The dig speed is `kDigDuty` in `src/main.cpp`. The [belt and lift check](BENCH-CHECKS.md#belt-and-lift-check) sets it.

## Gate and vibration

The bed is fixed and slanted. The gate at its low end opens while the operator holds X and closes while they hold B, and the two vibration motors run while they hold RB. `lib/Deposition/` holds the rules. Both switch off at once, with no ramp down, when the Teensy disarms.

The gate ramps to full power over 0.15 s and switches off after 5 s of one command. The actuator stops at its own end switches. It changes direction with no pause, unlike the lift, because the [MDD10A](https://www.farnell.com/datasheets/4726000.pdf) takes a change of `DIR` while it drives (its locked anti-phase mode does this at the PWM rate), and the ramp starts again from zero.

The motors run only while both wheels are commanded to zero, and only if the Teensy has seen RB released since the last stop or wheel command. So a moved stick, a dropout or an E-stop needs a fresh press. They switch off after 60 s of one press. They don't wait for the gate, so a failed gate sensor can't cancel a dump.

`gate_percent` in the status frame reports how far open the gate is. It's for display only and never changes an output. It reads unknown until one command has counted a whole stroke, from one end switch to the other. It goes back to unknown if the gate is driven and the count stops short of an end, because a jam and a broken Hall wire look the same. The stroke in counts is `kGateStrokeCounts` in `src/main.cpp`. The [gate and vibration check](BENCH-CHECKS.md#gate-and-vibration-check) sets it.

## Build and test on Ubuntu 24.04

Install PlatformIO in a local virtual environment on your development machine (never on the Jetson):

```bash
sudo apt update && sudo apt install -y python3-venv build-essential
python3 -m venv ~/.venvs/innex-pio
~/.venvs/innex-pio/bin/pip install platformio==6.1.18
```

Run the tests on your machine without a board:

```bash
cd firmware/teensy_drive
~/.venvs/innex-pio/bin/pio test -e native
```

Compile the Teensy 4.1 firmware image (`.pio/build/teensy41/firmware.hex`) without flashing:

```bash
~/.venvs/innex-pio/bin/pio run -e teensy41
```

CI runs both commands on every pull request. In ROS 2 CI, `src/innex_drive_bridge/test/test_protocol.py` also compiles `lib/DriveCore/DriveCore.cpp` with `g++` on every pull request to verify wire and speed-limit compatibility against the Python host encoder.

## Files

| File | Purpose |
| --- | --- |
| `PROTOCOL.md` | `DR` and `ST` v2 frame layouts, CRC-16, and arming rules |
| `BENCH-CHECKS.md` | Numbered bench procedures for wheels, encoders, watchdog, belt, lift, gate and vibration |
| `lib/DriveCore/DriveCore.h` | `Core` interface, `250` ms timeout, and `+/-1650` mrad/s cap |
| `lib/DriveCore/DriveCore.cpp` | Frame parser, CRC-16, sequence check, timeout, E-stop latch, and status frame |
| `lib/DriveOutput/` | Speed ramp, encoder correction, motor power check, and the 60 bytes sent every 20 ms |
| `lib/Sabertooth/` | One Sabertooth motor packet |
| `lib/LadderCore/` | Belt ramp, stall latch and reverse rule, and the lift ramp and pause |
| `lib/Deposition/` | Gate ramp, time limit and reported opening, and the vibration rules |
| `src/main.cpp` | `setup()`, the hardware watchdog, and the non-blocking `loop()` that joins the parts |
| `test/test_drive_core/` | Arming, E-stop latch, timeout, wraparound, and corruption |
| `test/test_drive_output/`, `test/test_sabertooth/` | Ramp, correction rules, power check, and packets compared with the vendor's library |
| `test/test_motor_model/` | The correction against a model of the motors: sand, failed encoders, reversal and stopping |
| `test/test_ladder_core/` | Belt and lift rules: ramp, stall, release, reverse, lift pause and clock wraparound |
| `test/test_deposition/` | Gate and vibration rules: ramp, limits, fresh press, jam, broken Hall wire and clock wraparound |
| `test/test_main_loop/` | The whole program with a fake Arduino: USB frames in, pins, pin 1 bytes and status frames out |
