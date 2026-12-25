# teensy_drive

This firmware runs on the Teensy 4.1. It takes drive and mechanism commands from the Jetson over USB, sends motor power to the three Sabertooth 2x32 boards from pin 1, and reports its state back. It applies the stop rules to the mechanism commands but drives no mechanism output.

It turns real wheels. Read [Rover safety](../../docs/safety.md) before you connect motor power.

The wheels move only when all of these are true:

- Pin 9 has read high for one second, which means the motors have power.
- The operator has pressed Start since the Teensy started or the motors lost power.
- The Jetson has sent a neutral command since the last stop or fault.
- A valid command arrived in the last 250 ms.

The LED is on while the Teensy sends power to any wheel. To see it on a bare Teensy with no motors connected, join pin 9 to 3.3 V, wait a second and press Start. Remove that wire before you fit the Teensy to the rover, because it hides a pressed E-stop.

## Wheel speed

Each side ramps to its target and gets a fixed power for that speed. The encoders on its front and rear wheel then show how far the side has fallen behind, and the Teensy adds up to 1200 units (full power is 2047) until it catches up. It follows the wheel that moved further, only ever adds power in the commanded direction, and starts again from nothing at zero speed.

If neither encoder counts forward for 0.2 s while the side is 100 counts behind, the side uses fixed power until its speed is back at zero. The Teensy then reports an encoder fault for that side. It does the same when one encoder stays still while the other turns a whole wheel turn. The fault lasts until the Teensy restarts. A side whose wheels cannot turn gets the same treatment: from rest, that takes about 10 Nm a wheel at 0.05 m/s and 12.5 Nm at full stick in the motor model.

The encoders run from 3.3 V only. PJRC's `Encoder` library (1.4.4, part of `framework-arduinoteensy` 1.159.0) counts every edge on pin interrupts, turns on the Teensy's pull-up resistors and keeps a 32-bit total, which takes weeks of driving to overflow.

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
|---|---|
| `PROTOCOL.md` | `DR` and `ST` v2 frame layouts, CRC-16, and arming rules |
| `lib/DriveCore/DriveCore.h` | `Core` interface, `250` ms timeout, and `+/-1650` mrad/s cap |
| `lib/DriveCore/DriveCore.cpp` | Frame parser, CRC-16, sequence check, timeout, E-stop latch, and status frame |
| `lib/DriveOutput/` | Speed ramp, encoder correction, motor power check, and the 60 bytes sent every 20 ms |
| `lib/Sabertooth/` | One Sabertooth motor packet |
| `src/main.cpp` | `setup()`, the hardware watchdog, and the non-blocking `loop()` that joins the parts |
| `test/test_drive_core/` | Arming, E-stop latch, timeout, wraparound, and corruption |
| `test/test_drive_output/`, `test/test_sabertooth/` | Ramp, correction rules, power check, and packets compared with the vendor's library |
| `test/test_motor_model/` | The correction against a model of the motors: sand, failed encoders, reversal and stopping |
| `test/test_main_loop/` | The whole program with a fake Arduino: USB frames in, pin 1 bytes and status frames out |

## First test on blocks

Wire the boards and enter their settings from [sections 2 and 3 of the interface document](../../docs/hardware-software-icd.md#3-sabertooth-2x32-eeprom-and-dip-checklist-electrical--firmware). Keep every Teensy pin at 3.3 V or below.

One person stays at the E-stop, the wheels are off the ground, and each run lasts 5 seconds. Stop at the first step that fails.

Start the [drive bridge](../../src/innex_drive_bridge/README.md) with `dry_run: false`. The Teensy needs Start after it powers up and after each E-stop. Run [`innex_teleop`](../../src/innex_teleop/README.md), press Start with LB up and everything else let go, and then close it. `scripts/bench_drive.py` sends one second of zeros, five seconds of motion, then zeros again. Ctrl+C stops it early.

```bash
python3 scripts/bench_drive.py 0.153 0.0
```

The two numbers are the forward speed in m/s and the turn to the left in rad/s:

| Numbers | Left wheels | Right wheels |
|---|---|---|
| `0.11475 -0.11333` | 1000 mrad/s | 500 mrad/s |
| `0.0153 -0.04533` | 200 mrad/s | 0 |
| `0.0153 0.04533` | 0 | 200 mrad/s |
| `0.153 0.0` | 1000 mrad/s | 1000 mrad/s |

1. Leave motor power off, join pin 9 to 3.3 V and press Start. Send left 1000 and right 500 mrad/s. Check with a logic analyser that, after two seconds, pin 1 sends the bytes in `test_exact_bytes_every_20_ms`. No wheel turns, so the Teensy reports an encoder fault. Restart it afterwards.
2. Fit one board's fuse. Send 200 mrad/s to the left side, then to the right. Only that board's matching wheel turns, and it turns forward. If a wheel turns backward, swap its two motor leads. Repeat for each board. The middle board's wheels have no encoders, so they speed up for about two seconds, then settle, and the Teensy reports an encoder fault.
3. Fit all the fuses and send 1000 mrad/s to both sides. Measure the wheel speed. The target is 9.5 rpm, which the encoders hold. `kPowerPerMrad` in `DriveOutput.h` is an estimate: to correct it, unplug all four encoders and measure the speed after the first two seconds.
4. While the wheels turn, pull S1 from one board. Its wheels stop within 0.3 s and the others keep turning. Repeat for each board. A board that keeps turning has no stored timeout.
5. While the wheels turn, unplug the Teensy's USB. All the wheels stop at once.
6. Remove the pin 9 link and connect the real sense wire. Start `innex_teleop`, press Start and turn the wheels. Press the E-stop, then release it with the stick and Start held. Nothing moves until you let go of everything, press Start again and push the stick.

## Encoder check

The same rules apply: a person stays at the E-stop, the wheels are off the ground, and each run lasts 5 seconds (step 5 is the exception). Unplug and plug encoders with motor power off. Restart the Teensy (unplug its USB) to clear a fault.

No ROS topic carries the encoder totals. To read them, stop the drive bridge, source the workspace and run this with the path of your Teensy:

```bash
python3 -c 'import serial
from innex_drive_bridge.protocol import take_state
s = take_state(bytearray(serial.Serial("/dev/serial/by-id/YOUR_TEENSY", timeout=1).read(320)))
print("left", s.left_ticks, "right", s.right_ticks, "fault", s.fault_code)'
```

1. Read the totals. Turn each front wheel forward one turn by hand: that side rises by about 1440. Then turn each rear wheel forward two turns: the first shows the Teensy that the front encoder is still, and the second adds about 1440. If a side counts down, change its sign (`kLeftForward` or `kRightForward`) in `src/main.cpp`. If the worm gearbox does not let you turn a wheel, drive with only that wheel's board fused and count its turns. Restart the Teensy.
2. Drive 5 seconds and mark how far a tyre travels. Unplug one encoder and drive again. The tyre travels the same distance, within 10%.
3. Unplug both encoders on one side and drive again. Any surge on that side ends within 1.5 s, then the wheels turn at their normal speed.
4. Start `innex_teleop`. Hold LB, then the right trigger, which limits the rover to 0.05 m/s. Push the stick fully forward for 1 s and let go, ten times. A mark on a tyre travels 4 to 5.5 cm each time.
5. Later, on sand: drive for 2 minutes while DEScribe records the current from one board. The average is below 3 A going straight, and each motor case stays below 80 °C.

## Hardware watchdog test

The tests on your machine cannot show that WDOG3 resets a stuck Teensy. Do this once on the bench, and again after any change to `startWatchdog()`.

1. Make a test build in which `loop()` stops when you tell it to, for example with `while (true) {}` while a spare pin is joined to ground. Do not commit it.
2. Disconnect the motors and wire a lamp to one motor output in place of a motor.
3. With a person at the E-stop, press Start, drive until the lamp is lit, and make the program stop.
4. Check that the lamp goes out within 0.3 s, the bridge reopens the Teensy within 2 s, and nothing moves until Start. The boards stop their own motors after 200 ms of silence, so the lamp alone does not prove the watchdog. The Teensy coming back does.
5. Upload the normal firmware, and check that the upload works while the watchdog is running.
