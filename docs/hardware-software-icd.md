# Hardware-Software Interface Control Document (ICD)

This interface control document defines the physical, electrical, and serial boundaries between Mechanical, Electrical, and Software on INNEX-1. Mechanical and Electrical leads must confirm or amend every value marked **TBC** and sign off by **22 January 2027** (one week before the **29 January 2027 PDR**) so the URDF, Teensy firmware, EasyEDA schematic, and [Software interfaces](interfaces.md) freeze together.

## 1. Mechanical sensor mounts and stowed envelope (Mechanical sign-off)

Competition inspection enforces a stowed envelope of `1.50 m x 0.75 m x 0.75 m` (`R1`), after which deployable parts can extend up to `2.50 m`. The URDF baseline (`innex_1.urdf.xacro`) replaces the earlier `0.940 m` riser and folding-mast trade with a fixed front-left corner bracket for the Ouster OS1-128. That mount places the `os_sensor` base at `(+0.600, +0.285, +0.660) m` in `base_link`, giving a `0.70 m` optical origin (`0.698 m` on OS1 Rev 7), a `0.718 m` bare top, and a `0.734 m` top with the Rev 7 thermal cap (`<= 0.750 m` stowed limit), with an outer lateral edge of `+0.328 m` (`<= 0.375 m` half-width limit). It keeps zero moving parts and zero intrusion into the bed, opens an unobstructed `278 deg` horizontal field of view, and pulls the nearest level-ground LiDAR hit in to `1.80 m` (at `-21.2 deg` vertical FOV), while `lidar_odometry_node` and `hazard_detector` strip rear-right chassis self-hits with a `base_link` body crop box.

| Item | Baseline in URDF / docs | Engineering constraint | Value to sign off |
| --- | --- | --- | --- |
| Ouster OS1-128 mount (`os_sensor`) | Fixed front-left corner bracket: base `(+0.600, +0.285, +0.660) m` in `base_link`, `rpy = (0, 0, 0)`; `0.70 m` optical origin; `0.718 m` bare top (`0.734 m` with Rev 7 thermal cap); `1.80 m` nearest ground hit | Stowed height `<= 0.750 m` and half-width `<= 0.375 m` (`R1`). Electrical SDR cites Ouster `Rev 8`, whereas URDF and `docs/system/sensors.md` model `Rev 7` geometry and vertical FOV (`±21.2 deg`). | Sign off fixed corner bracket, assembled `(x, y, z, r, p, y)` in `base_link` (`±5 mm`, `±1 deg`), and physical Ouster revision (`Rev 7` vs `Rev 8`) [TBC] |
| Front OAK-D Pro (`oak_front`) | `(+0.576, 0.000, +0.695) m` (exact `+0.5755 m`), yaw `0 deg`, pitch `15 deg` down | Sees flat ground from `0.76 m` ahead of the lens, for near-field craters (`0.8` to `2.5 m`), and the AprilTag beacon; rigid dust-sealed bracket (`R18`: no air blowers). Electrical BOM lists QTY `1`, whereas Software requires `2` units. | Confirm physical count of **2** OAK-D Pro units, exact `(x, y, z, r, p, y)` (`±5 mm`, `±1 deg`), and IMU chip (`BNO086` vs `BMI270`, `R7`) [TBC] |
| Rear OAK-D Pro (`oak_rear`) | `(-0.528, 0.000, +0.695) m` (exact `-0.5275 m`), yaw `180 deg`, pitch `15 deg` down | Covers reverse travel, AprilTag beacon, and the berm for zero-arena-camera teleop. | Confirm unit 2 allocation, exact `(x, y, z, r, p, y)` (`±5 mm`, `±1 deg`), and IMU chip (`BNO086` vs `BMI270`, `R7`) [TBC] |
| E-stop and energy logger | Highest practical point (`R4`, `R6`) | Must remain judge-accessible while keeping total stowed height `<= 0.750 m`. | Top height and `(x, y, z)` stowed clearance check [TBC] |
| Wheel geometry | Six paddle wheels, `r = 0.153 m`, width `0.125 m`, `track = 0.675 m` (front axle `+0.5385 m`, rear axle `-0.5140 m`) | Feeds wheel odometry and `innex_drive_bridge` skid-steer kinematics. | Measured outer radius and track width [TBC] |

## 2. Electrical and Teensy 4.1 pinout (Electrical sign-off, INX-170)

The firmware uses these pins in this section: pin `1` drives the three Sabertooths, pin `9` senses motor power, eight pins read four wheel encoders, five run the digging belt driver, two run the ladder lift, four run the gate actuator and read its Halls, and one switches the two vibration motors. The ladder-up switches are **planned**.

From the Gimson Robotics `GR-WM4-V3` datasheet (`60:1` bronze worm gearbox, `3.8 A` rated load, `13 A` max gearbox torque, `22.6 A` stall at `24 V`), each motor fits a dual Honeywell `SS460S` Hall quadrature encoder (`V3 ENC1`, `3.3` to `24 V` DC, `< 11 mA`; Red `+VCC`, Black `GND`, White Ch A, Yellow Ch B). Output resolution is `6` pulses per channel per motor revolution (`12 PPR` combined), giving **`360 PPR` per channel at the output shaft** (`720` pulses combined, or **`1,440` counts per wheel revolution** when every edge of both channels is counted).

Teensy 4.1 pins are strictly **`3.3 V` maximum** (not `5 V` tolerant), so the encoders run from `3.3 V` only. The firmware counts them on pin interrupts with PJRC's `Encoder` library, which turns on the Teensy's pull-up resistors. The Electrical SDR assumes 6 encoded motors (12 lines). The firmware reads **4 encoded wheels**, the front and rear on each side, on the pin map in the table. The Electrical SDR also lists **zero limit switches**. `ladder_at_up` needs two ladder-up switches in series on pin `19`. They are not fitted, so it reads false. The bed is fixed, so it needs no switches. The gate actuator stops on its own end switches, and the Teensy counts its Halls only to report the gate state.

Per the [PJRC Teensy 4.1 PWM reference](https://www.pjrc.com/teensy/td_pulse.html), pins `20`, `21`, `26`, and `27` do not support hardware PWM. PWM signals go only to PWM-capable pins (`22`, `23`, `28`, `29`). Pins `22` and `23` are on separate timers, so they run at different frequencies. Pin `28` shares its timer only with pin `29` ([Teensy core `1.59`](https://github.com/PaulStoffregen/cores/blob/1.59/teensy4/pwm.c)), so the gate's `18 kHz` changes no other frequency. Leave pins `24` and `25` empty.

**BLD-510S board revision.** The [belt driver](https://files.omc-stepperonline.com/BLD-510S_user_manual.pdf) comes as `V2.0` or `V2.4`, and the two read `EN` in opposite ways: `V2.0` runs the motor while `EN` is joined to `GND`, and `V2.4` runs it while `EN` is open. Look for `V2.0` or `V2.4` on the driver's label or circuit board (the manual does not say where it is printed), build the matching `EN` circuit, and prove it with step 6 of the [belt and lift check](../firmware/teensy_drive/README.md#belt-and-lift-check). Choose `V2.0` if you can. On `V2.4`, a broken wire at the driver's `EN` terminal lets the motor run, and only `SV` at zero holds it still.

| Function | Proposed Teensy 4.1 pin(s) | Signal and electrical rule | Sign-off required |
| --- | --- | --- | --- |
| Sabertooth UART TX (`S1`) | Pin `1` (`Serial1` TX) + `GND` | `3.3 V` UART `115200` 8N1 daisy-chained to all three Sabertooth `S1` terminals (`S1` high threshold is `2.7` to `5 V`), through `330 Ω` in series at each board. The resistor limits the current into a board that has no power. Leave `S2` and the Sabertooth `5V` terminal unconnected. | Baseline for the first build is the direct `3.3 V` connection with a shared `0 V` return. Confirm this, or Electrical's proposed galvanic isolation on `S1` (verifying `115200` baud propagation delay), before EasyEDA layout [TBC] |
| Wheel encoders (`ENC1` to `ENC4`) | Channels A, B. `ENC1` left front: `2, 3`; `ENC2` left rear: `4, 33`; `ENC3` right front: `7, 8`; `ENC4` right rear: `30, 31` | Red `+VCC` to `3.3 V` only, Black to `GND`, White (A) to the first pin, Yellow (B) to the second. | Lock **4 wheels (2 left + 2 right)** instead of Electrical SDR's 6-motor / 12-line assumption, and confirm `1,440` counts per wheel turn and the sign of each side on the bench [TBC] |
| Switched E-stop sense (`motor_power_ok`) | Pin `9` (digital input, read by the firmware on `main`) | Tapped downstream of the red E-stop on the `24 V` motor bus via opto-isolator or clamped divider (`<= 3.3 V`), active-HIGH with an external `10 kΩ` pull-down (open wire reads `LOW`). The rover does not drive until this wire is fitted. | Confirm SDR Decision `D5` (Teensy latch via pin `9` vs hardware latching relay with start button) [TBC] |
| Ladder-up switches (planned, none fitted) | Pin `19` (proposed) | Two switches in series (`3.3 V` max; prefer normally-closed wiring, so that an open wire reads as not up) | Add the switches to the Electrical schematic (SDR lists zero), and confirm the pin, polarity and pull-up [TBC] |
| Digging belt driver (`BLD-510S`) | `SV`: pin `22` (`1 kHz` PWM); `EN`: pin `20`; `F/R`: pin `21`; `PG`: pin `5`; `ALM`: pin `27` | `24 V` BLDC driver rated `8.3 A` continuous / `13 A` peak at `24 V`. Set its `R-CS` pot for `6 A` to protect the gearbox. High on `SV`, `EN` and `F/R` means speed, run and reverse. `PG` gives 6 pulses a motor turn, and `ALM` is low during an alarm. All five signals cross the isolating board | Confirm the board revision, build the isolating board and run the belt and lift check [TBC] |
| Ladder lift (one channel of a Cytron `MDD10A`) | PWM: pin `23` (`18 kHz`); `DIR`: pin `26` | Both lift actuators in parallel on one channel, with one `10 A` fuse for the pair: with a fuse each, one side can stop alone and twist the ladder. Fit `10 kΩ` from `PWM` and `DIR` to ground at the driver. Wire the actuators so that `DIR` low raises. The [MDD10A](https://www.cytron.io/p-10amp-5v-30v-dc-motor-driver-2-channels) takes `3.3 V` logic | Confirm the actuator model, stroke and current [TBC] |
| Gate actuator (one channel of a second Cytron `MDD10A`) | PWM: pin `28` (`18 kHz`); `DIR`: pin `32` | One central `24 V` linear actuator with end switches, on a `5 A` fuse. Fit `10 kΩ` from `PWM` and `DIR` to ground at the driver. Wire it so that `DIR` low opens. An `MDD10A` has one supply input and the lift's board runs from `12 V`, so the gate needs its own board on the `24 V` bus | Mechanical to confirm one actuator or two (`INX-241`). Pins `29`, `34`, `16` and `17` stay free for a second actuator until then [TBC] |
| Gate actuator Halls | Pins `14`, `15` | Power the Halls from `5 V`. Each output goes through `2.2 kΩ` to `5 V` and an `SN74AHC14N` powered at `3.3 V`, whose inputs take `5 V` | The actuator's datasheet names two channels and does not say they are in quadrature. Prove it, and measure the counts per stroke, with the [gate and vibration check](../firmware/teensy_drive/README.md#gate-and-vibration-check) [TBC] |
| Vibration motors (two `NFP-BL4260-SF`, `24 V`) | Pin `6`, high is on | One low-side `IRLZ44N` switches both motors, driven through a `74AHCT125` at `5 V`, on a fused `5 A` feed after the E-stop. Fit `10 kΩ` to ground at the buffer input and at the MOSFET gate, and an `SMBJ33A` with `470 µF` (`50 V`) at the switch. Tie each motor's blue wire to its black wire for full speed, and leave green and yellow open. Do not feed them from an `MDD10A`, because a reversed supply destroys their built-in driver | Confirm the motor, its blue wire and the fuse with the [gate and vibration check](../firmware/teensy_drive/README.md#gate-and-vibration-check) [TBC] |
| Teensy logic power | `VIN` (`5 V` buck) or USB | Cut the `VUSB-to-VIN` pad if powering from a dedicated `5 V` buck; maintain common ground across Teensy, drivers, and encoders unless isolated by design. | Confirm `VUSB-to-VIN` trace state [TBC] |

### Belt driver isolating board

The Teensy and the belt driver share no ground. A small board within `10 cm` of the driver passes every signal through an optocoupler, with long wires to the Teensy and short ones to the driver. Without it, motor current can return through the Teensy if the driver's power negative comes loose. Low at a Teensy pin means off, so a dead or restarting Teensy stops the belt.

```text
Teensy side                        Driver side (+5V and GND are the driver's own)
SV   pin 22 --560R--LED--GND       +5V --C opto E--+-- SV
                                                   2k2 to GND
EN   pin 20 --560R--LED--GND       V2.0: opto C -- EN, E -- GND
                                   V2.4: 2N3904 C -- EN, E -- GND,
                                         base --10k-- +5V, opto pulls the base to GND
F/R  pin 21 --560R--LED--GND       opto C -- F/R, E -- GND
PG   pin 5  --opto C, 10k to 3.3V  +5V --2k2--LED-- PG
ALM  pin 27 --opto C, 10k to 3.3V  +5V --2k2--LED-- ALM
     (the E of both optos to Teensy GND)
BK   not connected
```

Use a `PC817C` or another optocoupler with a current transfer ratio of at least 200%. Fit `10 kΩ` from pins `20`, `21` and `22` to Teensy ground, so that each stays low while the Teensy boots, resets or is unplugged. Solder the `2.2 kΩ` resistor across the driver's own `SV` and `GND` terminals, so that a broken `SV` wire reads as zero speed.

## 3. Sabertooth 2x32 EEPROM and DIP checklist (Electrical + Firmware)

Configure all three Sabertooth 2x32 boards in Dimension Engineering **DEScribe** (start from **File > New** for factory values, then click **Upload Settings to Device** on each board) and verify DIP switches before any powered wheel test (`INX-142`):

1. Set DIP switches per board: DIP `1` OFF, DIP `2` OFF (Serial mode); DIP `3` OFF (LiPo Battery Protect on rover; ON on bench power supply only); DIP `4` ON (Packet Serial); DIP `5` ON on Board 1 (`128`) and OFF on Boards 2 and 3 (`129`, `130`); DIP `6` ON (unless Electrical wires active-low `A1`/`A2` interlocks).
2. Set **Motor Outputs > Current Limit** to **`9 A`** per channel (`M1` and `M2`) in EEPROM to protect the GR-WM4 bronze worm gearbox (`13 A` peak gearbox rating, `22.6 A` stall).
3. Set **Serial and USB > Baud Rate** to **`115200`** baud on all three boards.
4. Set **Serial and USB > Serial Timeout** to **`200 ms`** in EEPROM, matching [Software interfaces](interfaces.md) and [Teleop and control](system/teleop-and-control.md) so the Sabertooth timeout sits cleanly inside the `250 ms` Teensy watchdog with safe jitter margin at `50 Hz` (`20 ms` frames). A new board has no timeout, and the firmware does not set one, so a board without this setting keeps its wheels turning if `S1` breaks. The value survives a power cut. DEScribe may show this field in seconds (`0.2`).
5. Set **Serial and USB > Alternate Address** to `129` (Board 2) and `130` (Board 3), and verify all three boards stop cleanly on `S1` disconnect during the block test.
6. Tick the option that restricts Packet Serial to CRC-protected packets. The firmware sends no other kind, so the board then ignores noise.
7. Set the battery to lithium, `6` cells, `3.0 V` per cell, with a minimum of `18 V` and a maximum of `30 V`. Automatic cell counting can read a part-used 6S pack as 5S.
8. Set battery compensation to a fixed `18.0 V`, so the wheels run at the same speed on a full and a low battery. The firmware's speed estimate depends on this value.
9. Set ramping to custom `0 s` and deadband to custom `0`, and turn the exponential map off. The Teensy does the only ramp.
10. Remove USB and battery power until the LED goes off. Reconnect, download the settings, and compare them with this list.

The rover digs standing still, with the ladder lowering in place. Electrical and Software must also confirm Electrical's `100 A` main-fuse load-sequencing rule with the belt driver limited to `6 A`, and lock the final teleop linear speed cap (`0.25 m/s` vs `0.4 m/s`, plus `kPrototypeLimitMrad` from the block test) [TBC]. Until then the joystick is limited to `0.25 m/s`.

## 4. Jetson to Teensy serial frames (`DR` v2 / `ST` v2, 50 Hz USB)

The bridge and the firmware exchange `DR` v2 and `ST` v2 frames. The firmware drives the wheels, the digging belt, the ladder lift, the gate and the vibration motors. The ladder-up switches are **planned**, and the battery voltage is not measured, so those status fields read as not known. Both directions use fixed little-endian frames with `CRC-16/CCITT-FALSE` (polynomial `0x1021`, init `0xFFFF`). Full byte tables live in [Software interfaces](interfaces.md#teensy-serial-protocol-v2-50-hz-bidirectional).

| Direction | Frame | Bytes | Payload summary | Safety rule |
| --- | --- | --- | --- | --- |
| Jetson -> Teensy | `DR` v2 | `24` | `DR`, `v2`, `flags` (bit 0 `rearm`, bit 1 vibration), `seq` (`u32`), `left/right_mrad_s` (`2×i32`), `ladder_lift`, `ladder_chain`, `gate` (`3×i16`, `-1000..1000`), `crc16` | Jetson watchdog zeros at `500 ms`; Teensy firmware disarms at `250 ms`, on CRC or range error, and ignores a stale `seq`. |
| Teensy -> Jetson | `ST` v2 | `32` | `ST`, `v2`, `flags`, `ack_seq` (`u32`), `left/right_ticks` (`2×i32`), `belt_pulses` (`u32`), `gate_percent`, `battery_mv`, `fault_code`, reserved bytes, `crc16` | Losing motor power latches `estop_latched`; every target stays zero until power has been steady for `1 s` and a fresh press of Start arrives with every target zero. |

## 5. Power, E-stop, energy logger and communications (Electrical sign-off, R4 to R6)

The `24 V` (`6S` LiPo) drive and mechanism bus wires strictly in order: **Battery -> Energy logger (`R6`, judge-readable at highest practical point) -> Red latching E-stop (`R4`, `>= 40 mm`) -> Motor and actuator controllers**, with the `motor_power_ok` sense line tapped downstream of the E-stop.

Under the provisional 4 November organiser clarification, the GL.iNet GL-A1300 router sits in the arena corner on mains power with Ethernet to mission control, while the Jetson Orin Nano Super connects through its onboard Wi-Fi card and external antennas (`192.168.8.10`). Removing the router from the rover saves `6.5 W` off the `4S` compute battery and replaces the onboard-router assumption in the Electrical SDR. Onboard compute and sensors (Jetson Orin Nano Super at `25 W`, Ouster OS1-128 at `14` to `20 W`, and two OAK-D Pro cameras at `2.5` to `7.5 W` typical, up to `15 W` peak each with IR) draw an estimated `15` to `20 Wh` over a 20-minute run.

**OAK-D Pro USB power budget:** Each OAK-D Pro can draw up to `15 W` peak with its infrared dot projector and flood LED active, while each double USB-A stack on the Jetson Orin Nano Developer Kit shares a `3 A` (`15 W`) VBUS limit. The two OAK-D Pro cameras must plug into **separate** double USB-A stacks on the Jetson Orin Nano (one camera per stack) or receive power from an external `5 V` supply so USB VBUS never browns out during excavation.

Under the Draft 2027 Rulebook (**Power Meters / Data Loggers 2-3** for energy-logger placement, matching `R6`, and **E-STOP 4** and **E-STOP 7** for E-stop scope, matching `R4`), running the Ouster OS1-128 and two OAK-D Pro cameras off the separate `4S` compute battery bypasses both the red E-stop and the competition energy logger. Electrical must resolve two compliance checks (with UK Lunabotics organiser sign-off where required) before PDR:

- Confirm whether the `4S` compute battery routes through the competition energy logger or uses a second energy logger so total run energy complies with `R6` and Draft 2027 **Power Meters / Data Loggers 2-3** [TBC].
- Confirm whether the Ouster OS1-128 and two OAK-D Pro cameras count as active subsystems that must sit on the switched E-stop bus under Draft 2027 **E-STOP 4** and **E-STOP 7** (`R4`), or can remain powered on the separate `4S` compute battery alongside the Jetson during an E-stop [TBC].

## 6. Pre-PDR sign-off (target: 22 January 2027)

| Discipline | Lead | Sections owned | Sign-off date |
| --- | --- | --- | --- |
| Mechanical | [Name TBC] | Section 1 (fixed front-left corner Ouster bracket, Ouster revision, 2 OAK-D Pro units and poses, wheel geometry, `0.75 m` envelope) | ____ / 01 / 2027 |
| Electrical | [Name TBC] | Sections 2, 3, 5 (4-wheel encoder pinout, `S1` isolation, ladder-up switches, gate and vibration wiring, `BLD-510S` V2.0/V2.4 + PWM/DIR pinout, `MDD10A` PWM/DIR pinout, `motor_power_ok`, Sabertooth `200 ms` EEPROM, arena-corner router, OAK-D USB stacks, `4S` E-stop/logger compliance) | ____ / 01 / 2027 |
| Software | Kj (Software Lead) | Sections 3, 4 (`DR` v2 / `ST` v2, URDF sync, `docs/interfaces.md` alignment) | ____ / 01 / 2027 |
