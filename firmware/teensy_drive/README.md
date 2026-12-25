# teensy_drive

This firmware runs on the Teensy 4.1. It takes drive and mechanism commands from the Jetson over USB, sends motor power to the three Sabertooth 2x32 boards from pin 1, and reports its state back. It applies the stop rules to the mechanism commands but drives no mechanism output.

It turns real wheels. Read [Rover safety](../../docs/safety.md) before you connect motor power.

The wheels move only when all of these are true:

- Pin 9 has read high for one second, which means the motors have power.
- The operator has pressed Start since the Teensy started or the motors lost power.
- The Jetson has sent a neutral command since the last stop or fault.
- A valid command arrived in the last 250 ms.

The LED is on while the Teensy sends power to any wheel. To see it on a bare Teensy with no motors connected, join pin 9 to 3.3 V, wait a second and press Start. Remove that wire before you fit the Teensy to the rover, because it hides a pressed E-stop.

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
| `lib/DriveOutput/` | Speed ramp, motor power check, and the 60 bytes sent every 20 ms |
| `lib/Sabertooth/` | One Sabertooth motor packet |
| `src/main.cpp` | `setup()`, the hardware watchdog, and the non-blocking `loop()` that joins the parts |
| `test/test_drive_core/` | Arming, E-stop latch, timeout, wraparound, and corruption |
| `test/test_drive_output/`, `test/test_sabertooth/` | Ramp, power check, and packets compared with the vendor's library |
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

1. Leave motor power off, join pin 9 to 3.3 V and press Start. Send left 1000 and right 500 mrad/s. Check with a logic analyser that pin 1 sends the bytes in `test_exact_bytes_every_20_ms`.
2. Fit one board's fuse. Send 200 mrad/s to the left side, then to the right. Only that board's matching wheel turns, and it turns forward. If a wheel turns backward, swap its two motor leads. Repeat for each board.
3. Fit all the fuses and send 1000 mrad/s to both sides. Measure the wheel speed. The target is 9.5 rpm. `kPowerPerMrad` in `DriveOutput.h` is an estimate, so correct it from this measurement.
4. While the wheels turn, pull S1 from one board. Its wheels stop within 0.3 s and the others keep turning. Repeat for each board. A board that keeps turning has no stored timeout.
5. While the wheels turn, unplug the Teensy's USB. All the wheels stop at once.
6. Remove the pin 9 link and connect the real sense wire. Start `innex_teleop`, press Start and turn the wheels. Press the E-stop, then release it with the stick and Start held. Nothing moves until you let go of everything, press Start again and push the stick.

## Hardware watchdog test

The tests on your machine cannot show that WDOG3 resets a stuck Teensy. Do this once on the bench, and again after any change to `startWatchdog()`.

1. Make a test build in which `loop()` stops when you tell it to, for example with `while (true) {}` while a spare pin is joined to ground. Do not commit it.
2. Disconnect the motors and wire a lamp to one motor output in place of a motor.
3. With a person at the E-stop, press Start, drive until the lamp is lit, and make the program stop.
4. Check that the lamp goes out within 0.3 s, the bridge reopens the Teensy within 2 s, and nothing moves until Start. The boards stop their own motors after 200 ms of silence, so the lamp alone does not prove the watchdog. The Teensy coming back does.
5. Upload the normal firmware, and check that the upload works while the watchdog is running.
