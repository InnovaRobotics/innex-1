# teensy_drive

This firmware runs on the Teensy 4.1. It takes drive and mechanism commands from the Jetson over USB, sends motor power to the three Sabertooth 2x32 boards from pin 1, drives the digging belt, the ladder lift, the gate and the two vibration motors, and reports its state back.

It moves real wheels, a digging belt, a ladder, a gate and two vibration motors. Read [Rover safety](../../docs/safety.md) before you connect motor power.

The wheels, belt, lift, gate and vibration motors move only when all of these are true:

- Pin 9 has read high for one second, which means the motors have power.
- The operator has pressed Start since the Teensy started or the motors lost power.
- The Jetson has sent a neutral command since the last stop or fault.
- A valid command arrived in the last 250 ms.

The LED is on while the Teensy sends power to any wheel. To see it on a bare Teensy with no motors connected, join pin 9 to 3.3 V, wait a second and press Start. Remove that wire before you fit the Teensy to the rover, because it hides a pressed E-stop.

## Wheel speed

Each side ramps to its target and gets a fixed power for that speed. The encoders on its front and rear wheel then show how far the side has fallen behind, and the Teensy adds up to 1200 units (full power is 2047) until it catches up. It follows the wheel that moved further, only ever adds power in the commanded direction, and starts again from nothing at zero speed.

If neither encoder counts forward for 0.2 s while the side is 100 counts behind, the side uses fixed power until its speed is back at zero. The Teensy then reports an encoder fault for that side. It does the same when one encoder stays still while the other turns a whole wheel turn. The fault lasts until the Teensy restarts. A side whose wheels cannot turn gets the same treatment: from rest, that takes about 10 Nm a wheel at 0.05 m/s and 12.5 Nm at full stick in the motor model.

The encoders run from 3.3 V only. PJRC's `Encoder` library (1.4.4, part of `framework-arduinoteensy` 1.159.0) counts every edge on pin interrupts, turns on the Teensy's pull-up resistors and keeps a 32-bit total, which takes weeks of driving to overflow.

## Digging belt and ladder lift

The belt runs while the operator holds a trigger, and the lift moves while the operator holds Y or A. `lib/LadderCore/` holds the rules. Both switch off at once, with no ramp down, when the Teensy disarms.

The belt ramps to its one dig speed over 0.7 s, or to half that speed in reverse. To change direction it switches off, waits until it has had no speed pulse for 0.3 s, sets the direction pin and switches on 20 ms later.

The belt driver sends speed pulses, six for each turn of its motor. From 0.7 s after a start, the Teensy counts them in windows of 500 ms. Fewer than 15 in a window is a stall: the belt switches off and stays off until the trigger has been at rest for 0.3 s. Nothing retries on its own, because driving into a jam wears the gearbox.

Each status frame carries the pulses counted while the direction is forward (coasting included), the stall flag and the driver's alarm. The alarm pin reads low during an alarm and has a pull-up, so a broken alarm wire reads as no alarm. The stall check still stops a jammed belt.

The lift ramps up over 0.3 s and waits 0.2 s before it changes direction. Nothing measures where the ladder is: each actuator stops at its own end switches.

The dig speed is `kDigDuty` in `src/main.cpp`. The [belt and lift check](#belt-and-lift-check) sets it.

## Gate and vibration

The bed is fixed and slanted. The gate at its low end opens while the operator holds X and closes while they hold B, and the two vibration motors run while they hold RB. `lib/Deposition/` holds the rules. Both switch off at once, with no ramp down, when the Teensy disarms.

The gate ramps to full power over 0.15 s and switches off after 5 s of one command. The actuator stops at its own end switches. It changes direction with no pause, unlike the lift, because the [MDD10A](https://www.farnell.com/datasheets/4726000.pdf) takes a change of `DIR` while it drives (its locked anti-phase mode does this at the PWM rate), and the ramp starts again from zero.

The motors run only while both wheels are commanded to zero, and only if the Teensy has seen RB released since the last stop or wheel command. So a moved stick, a dropout or an E-stop needs a fresh press. They switch off after 60 s of one press. They do not wait for the gate, so a failed gate sensor cannot cancel a dump.

`gate_percent` in the status frame says how far open the gate is. It is for display only and never changes an output. It reads unknown until one command has counted a whole stroke, from one end switch to the other. It goes back to unknown if the gate is driven and the count stops short of an end, because a jam and a broken Hall wire look the same. The stroke in counts is `kGateStrokeCounts` in `src/main.cpp`. The [gate and vibration check](#gate-and-vibration-check) sets it.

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
| `lib/LadderCore/` | Belt ramp, stall latch and reverse rule, and the lift ramp and pause |
| `lib/Deposition/` | Gate ramp, time limit and reported opening, and the vibration rules |
| `src/main.cpp` | `setup()`, the hardware watchdog, and the non-blocking `loop()` that joins the parts |
| `test/test_drive_core/` | Arming, E-stop latch, timeout, wraparound, and corruption |
| `test/test_drive_output/`, `test/test_sabertooth/` | Ramp, correction rules, power check, and packets compared with the vendor's library |
| `test/test_motor_model/` | The correction against a model of the motors: sand, failed encoders, reversal and stopping |
| `test/test_ladder_core/` | Belt and lift rules: ramp, stall, release, reverse, lift pause and clock wraparound |
| `test/test_deposition/` | Gate and vibration rules: ramp, limits, fresh press, jam, broken Hall wire and clock wraparound |
| `test/test_main_loop/` | The whole program with a fake Arduino: USB frames in, pins, pin 1 bytes and status frames out |

## First test on blocks

Wire the boards and enter their settings from [sections 2 and 3 of the interface document](../../docs/hardware-software-icd.md#3-sabertooth-2x32-eeprom-and-dip-checklist-electrical--firmware). Keep every Teensy pin at 3.3 V or below.

One person stays at the E-stop, the wheels are off the ground, and each run lasts 5 seconds. Stop at the first step that fails.

Start the [drive bridge](../../src/innex_drive_bridge/README.md) with `dry_run: false`. On the Jetson, [stop the rover service](../../docs/jetson.md#start-the-rover-at-boot) first. Then, from `~/innex-1`, run:

```bash
source scripts/env.sh jetson
ros2 run innex_drive_bridge drive_bridge --ros-args \
  --params-file "$(ros2 pkg prefix --share innex_drive_bridge)/config/drive_bridge.yaml" -p dry_run:=false
```

The Teensy needs Start after it powers up and after each E-stop. Run [`innex_teleop`](../../src/innex_teleop/README.md), press Start with LB up and everything else let go, and then close it. `scripts/bench_drive.py` sends one second of zeros, five seconds of motion, then zeros again. Ctrl+C stops it early.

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

No ROS topic carries the encoder totals. To read them, stop the drive bridge (on the Jetson, the rover service too), source the workspace and run this:

```bash
python3 -c 'import serial
from innex_drive_bridge.protocol import take_state
s = take_state(bytearray(serial.Serial("/dev/innex_teensy", timeout=1).read(320)))
print("left", s.left_ticks, "right", s.right_ticks, "fault", s.fault_code)'
```

1. Read the totals. Turn each front wheel forward one turn by hand: that side rises by about 1440. Then turn each rear wheel forward two turns: the first shows the Teensy that the front encoder is still, and the second adds about 1440. If a side counts down, change its sign (`kLeftForward` or `kRightForward`) in `src/main.cpp`. If the worm gearbox does not let you turn a wheel, drive with only that wheel's board fused and count its turns. Restart the Teensy.
2. Drive 5 seconds and mark how far a tyre travels. Unplug one encoder and drive again. The tyre travels the same distance, within 10%.
3. Unplug both encoders on one side and drive again. Any surge on that side ends within 1.5 s, then the wheels turn at their normal speed.
4. With the belt driver's fuse out, start `innex_teleop`. Hold LB, then the right trigger, which limits the rover to 0.05 m/s. Push the stick fully forward for 1 s and let go, ten times. A mark on a tyre travels 4 to 5.5 cm each time.
5. Later, on sand: drive for 2 minutes while DEScribe records the current from one board. The average is below 3 A going straight, and each motor case stays below 80 °C.

## Hardware watchdog test

The tests on your machine cannot show that WDOG3 resets a stuck Teensy. Do this once on the bench, and again after any change to `startWatchdog()`.

1. Make a test build in which `loop()` stops when you tell it to, for example with `while (true) {}` while a spare pin is joined to ground. Do not commit it.
2. Disconnect the motors and wire a lamp to one motor output in place of a motor.
3. With a person at the E-stop, press Start, drive until the lamp is lit, and make the program stop.
4. Check that the lamp goes out within 0.3 s, the bridge reopens the Teensy within 2 s, and nothing moves until Start. The boards stop their own motors after 200 ms of silence, so the lamp alone does not prove the watchdog. The Teensy coming back does.
5. Upload the normal firmware, and check that the upload works while the watchdog is running.

## Belt and lift check

Wire the belt driver, its isolating board and the lift as in [section 2 of the interface document](../../docs/hardware-software-icd.md#2-electrical-and-teensy-41-pinout-electrical-sign-off-inx-170). Each input needs its 10 kΩ resistor to ground: pins 20, 21 and 22 on the isolating board beside the belt driver, and `PWM` and `DIR` at the lift driver. The two actuators share one 10 A fuse.

Set the belt driver before you power the motor:

- Turn `R-CS` to 6 on its 0 to 10 scale. This limits the motor to 6 A. The driver can give 13 A, which can break the gearbox.
- Turn `R-SL` to 10 and leave `BK` open.
- Over RS-485, set 2 pole pairs and a 120 degree Hall angle (register `8000H`) and external control. The driver switches to internal control after any write, so select external control last.

One person stays at the E-stop, and the wheels are off the ground. Start the bridge and `innex_teleop` as for the first test on blocks. Belt runs last 5 seconds and lift runs 2 seconds, except steps 13 and 16 (60 s), 15 (50 s), 17 (120 s) and 19 (90 s). Unplug and refit wires with motor power off. Stop at the first step that fails.

To read the belt's pulse count, run `ros2 topic echo /mechanism_state --field belt_pulses`.

1. Read the labels: belt driver revision (`V2.0` or `V2.4`), actuator model, pulley teeth, bucket count and width. Pass: you have written them all down.
2. With power off and both units unplugged, test the isolating board with a multimeter. Pass: no continuity between Teensy ground and driver ground.
3. Take the belt off. Unplug the Teensy and power the driver. Pass: the motor does not move for 30 s, and the driver's `+5V` reads 4.75 to 5.25 V.
4. Plug in the Teensy, then restart it ten times by unplugging its USB. Pass: nothing moves.
5. With the triggers at rest, enable the driver by hand: on `V2.0` join `EN` to driver ground, on `V2.4` take the wire off `EN`. Pass: the motor is still. If it turns, set `R-SL` to 0 and repeat, then check in step 8 that the speed still follows the duty. Put the `EN` wiring back before step 6.
6. Prove the `EN` circuit. Make a test build that holds the speed at 10%: in `loop()`, replace the belt's `analogWrite` with `analogWrite(kBeltSpeedPin, 26);`. Do not commit it. Pass: still with the right trigger at rest, turning with it pulled. While it turns, pull the Teensy `EN` wire, then repeat with the board's Teensy ground wire and the USB cable. Pass: it stops every time.
7. Upload the normal firmware. Turn the gearbox output one full turn by hand, or mark it and run it slowly if it will not turn. Pass: the pulse count rises by 600, within 6.
8. Set `kDigDuty` to 26 (10%) and raise it in steps of 13 (5%), uploading each time. For each, note the pulses counted per second. Pass: a steady rise and no alarm. Choose the value that gives your belt speed: 144 pulses a second gives 3.3 belt turns a minute with a 48 tooth pulley. Reverse runs at half the value, and needs at least 40 pulses a second to stay clear of the stall check.
9. Let go of the trigger. Pass: the count stops within 1 s. Run again, let go and pull the left trigger while the motor coasts. Pass: it stops before it turns back.
10. Unplug the Teensy's USB while the belt runs. Pass: the belt stops at once, and does not restart until you let go of everything. Then do the [hardware watchdog test](#hardware-watchdog-test) with the belt running. Pass: the belt stops, and nothing moves until Start.
11. Press the E-stop while the belt runs, then release it with the trigger held. Pass: nothing moves until you let go, press Start and pull again.
12. With power off, unplug one Hall wire, then pull the trigger. Pass: the belt stays still and `/drive/status` reports a belt alarm or a stall. Refit the wire.
13. Fit the belt and run it for 60 s without sand. Pass: the buckets clear the frame and move the digging way, the belt stays central and the supply current is below 2 A. If the buckets move the other way, change `belt.reverse()` to `!belt.reverse()` where `src/main.cpp` writes `kBeltReversePin`, and swap the levels that `test/test_main_loop/test_main.cpp` expects on pin 21.
14. Check the current limit with a strap round the pulley, tied to a spring scale fixed to the bench. Nobody holds the strap. Run for 2 s at most, and tighten between runs. Pass: the torque (scale force times pulley radius) stays below 20 Nm and the belt stalls.
15. Take the actuators off the ladder and run both together for one full stroke each way. Pass: they move the same way, their end switches stop them, and with the `DIR` wire unplugged both Y and A raise. Write down the difference between them and the running and stall currents.
16. Fit them to the ladder. Run a full stroke, stopping five times on the way. Pass: the two sides differ by less than 5 mm, and the 12 V supply stays between 11 and 14.5 V.
17. Tap A ten times for 0.3 s and measure the movement at the buckets. Then dig in a sand box: belt on, tap down, five belt turns, raise. Weigh the sand. Pass: no stall, and at least 0.9 kg with 7 buckets.
18. Force one jam by overfeeding. Pass: the belt stalls, and letting go, reversing and digging again all work.
19. Repeat step 17 at 5 belt turns a minute. Pass: the sand still lands in the bed. If it does, make this the dig speed.

## Gate and vibration check

Wire the gate driver, its Halls and the vibration switch as in [section 2 of the interface document](../../docs/hardware-software-icd.md#2-electrical-and-teensy-41-pinout-electrical-sign-off-inx-170). `PWM` and `DIR` at the gate driver, the buffer input and the MOSFET gate each need their 10 kΩ resistor to ground.

A named person holds the E-stop for every step, and the wheels are off the ground. Keep your hands clear of the gate. Start the bridge and `innex_teleop` as for the first test on blocks, and hold LB to use X, B and RB. Unplug and refit wires with motor power off, unless the step says otherwise. Stop at the first step that fails.

1. With motor power off and pins 14 and 15 unplugged from the Teensy, power the actuator's Halls and the `SN74AHC14N`. Measure both inverter outputs. Pass: each reads 0 to 0.3 V or 3.0 to 3.4 V, and never above 3.4 V.
2. Wire a lamp to the gate driver's output in place of the actuator. With motor power on, restart the Teensy ten times, force ten watchdog resets (as in the [hardware watchdog test](#hardware-watchdog-test)) and upload the firmware twice. Pass: the lamp never lights and the Teensy starts every time.
3. Connect the actuator, not yet fitted to the gate. Hold X for 5 s. Pass: the rod stops at its end switch and the current falls to about zero. If the rod moves the way that closes the gate, swap its two power wires.
4. Make a test build that reports the Hall count: in `loop()`, replace `belt.forward_pulses()` with `uint32_t(gate_halls.read())`. Do not commit it. Press Start and hold B for 5 s. Restart the Teensy, press Start, hold X for 5 s and read `ros2 topic echo /mechanism_state --field belt_pulses`. Do this three times and measure the travel with callipers. Pass: the count rises steadily and the three results agree within 1%. A count near 4294967295 means it falls while the gate opens: swap the two Hall wires. A count that stays near 0 means the channels are not in quadrature: record this, because the gate then always reads unknown. Set `kGateStrokeCounts` to the count, and upload the normal firmware.
5. Fit the gate without the actuator. Pull it up with a luggage scale at the centre, then 50 mm to each side. Pass: below 100 N and no jam.
6. Fit the actuator so that its closed end switch trips with a 2 to 3 mm gap under the gate. Open and close the empty gate ten times. Pass: the open and closed positions each vary by less than 1 mm, and `/mechanism_state` reads `gate_percent` 100 when open and 0 when closed.
7. Wire a lamp in place of the vibration motors. Hold RB so that the lamp lights, then stop it with RB still held. Do this once for each stop: restart the Teensy, force a watchdog reset, upload the firmware, unplug pin 6, and press and release the E-stop. Pass: the lamp goes off each time. Except after you refit pin 6, it stays off until you let go of everything, press Start if `/drive/status` asks, and press RB again.
8. Clamp one motor to the bench, cover its weight and tie its blue wire to its black wire. Limit a bench supply to 24 V and 2 A. Run it for 3 s. Pass: it runs. If it does not, stop and test the blue wire on its own, with 0 to 5 V only. The 24 V supply on the blue wire destroys the motor's driver.
9. Fit both motors to the empty bed and run them for 5 s. Pass: nothing touches, no fastener moves, and the bed clears its surroundings by 5 mm.
10. Run the motors and measure the vibration on the bed, the chassis, the camera bracket and the LiDAR bracket, 10 s each. Use an Android phone with phyphox that samples at 400 Hz or more: a slower phone reads the 83 Hz shake as a false low frequency. Pass: below 1 g peak on both sensor brackets.
11. With the bed at 10.6° and 5 kg of dry sand, shake in 5 s runs and weigh what falls out. Repeat with 7 kg. Pass: 95% is out within 30 s of shaking.
12. Repeat step 11 with one motor, then with both motors and damp sand. Record the times. They set how long the operator shakes.
13. Close the gate on a 10 mm ridge of sand. Pass: it closes, or stops without bending anything.
