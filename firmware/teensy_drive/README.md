# teensy_drive

This firmware runs on the Teensy 4.1. It takes wheel speeds from the Jetson over USB and sends motor power to the three Sabertooth 2x32 boards from pin 1.

It turns real wheels. Read [Rover safety](../../docs/safety.md) before you connect motor power.

The wheels move only when all of these are true:

- Pin 9 has read high for one second, which means the motors have power.
- The Jetson has sent a zero command since the last stop or fault.
- A valid command arrived in the last 250 ms.

The LED is on while the Teensy sends power to any wheel. To see it on a bare Teensy with no motors connected, join pin 9 to 3.3 V. Remove that wire before you fit the Teensy to the rover, because it hides a pressed E-stop.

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
| `PROTOCOL.md` | 18-byte `DR` v1 frame layout, CRC-16, and arming rules |
| `lib/DriveCore/DriveCore.h` | `Core` interface, `250` ms timeout, and `+/-1000` mrad/s cap |
| `lib/DriveCore/DriveCore.cpp` | Frame parser, CRC-16, sequence check, and watchdog |
| `lib/DriveOutput/` | Speed ramp, motor power check, and the 60 bytes sent every 20 ms |
| `lib/Sabertooth/` | One Sabertooth motor packet |
| `src/main.cpp` | `setup()` and the non-blocking `loop()` that joins the parts |
| `test/test_drive_core/` | Arming, timeout, wraparound, and corruption |
| `test/test_drive_output/`, `test/test_sabertooth/` | Ramp, power check, and packets compared with the vendor's library |
| `test/test_main_loop/` | The whole program with a fake Arduino: USB frames in, pin 1 bytes out |

## First test on blocks

Wire the boards and enter their settings from [sections 2 and 3 of the interface document](../../docs/hardware-software-icd.md#3-sabertooth-2x32-eeprom-and-dip-checklist-electrical--firmware). Keep every Teensy pin at 3.3 V or below.

One person stays at the E-stop, the wheels are off the ground, and each run lasts 5 seconds. Stop at the first step that fails.

Start the [drive bridge](../../src/innex_drive_bridge/README.md) with `dry_run: false`. For each run, send a zero command, then five seconds of movement, then zero again:

```bash
zero() { ros2 topic pub --once /cmd_vel geometry_msgs/msg/TwistStamped '{header: {frame_id: base_link}}'; }
run() { zero; timeout 5 ros2 topic pub -r 20 /cmd_vel geometry_msgs/msg/TwistStamped "{header: {frame_id: base_link}, twist: {linear: {x: $1}, angular: {z: $2}}}"; zero; }
run 0.153 0.0
```

| Command | Left wheels | Right wheels |
|---|---|---|
| `run 0.11475 -0.11333` | 1000 mrad/s | 500 mrad/s |
| `run 0.0153 -0.04533` | 200 mrad/s | 0 |
| `run 0.0153 0.04533` | 0 | 200 mrad/s |
| `run 0.153 0.0` | 1000 mrad/s | 1000 mrad/s |

1. Leave motor power off and join pin 9 to 3.3 V. Send left 1000 and right 500 mrad/s. Check with a logic analyser that pin 1 sends the bytes in `test_exact_bytes_every_20_ms`.
2. Fit one board's fuse. Send 200 mrad/s to the left side, then to the right. Only that board's matching wheel turns, and it turns forward. If a wheel turns backward, swap its two motor leads. Repeat for each board.
3. Fit all the fuses and send 1000 mrad/s to both sides. Measure the wheel speed. The target is 9.5 rpm. `kPowerPerMrad` in `DriveOutput.h` is an estimate, so correct it from this measurement.
4. While the wheels turn, pull S1 from one board. Its wheels stop within 0.3 s and the others keep turning. Repeat for each board. A board that keeps turning has no stored timeout.
5. While the wheels turn, unplug the Teensy's USB. All the wheels stop at once.
6. Remove the pin 9 link and connect the real sense wire. Press the E-stop while the wheels turn, then release it with the stick held. Nothing moves until the stick returns to the centre.
