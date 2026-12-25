# Hardware-Software Interface Control Document (ICD)

This interface control document defines the physical, electrical, and serial boundaries between Mechanical, Electrical, and Software on INNEX-1. Mechanical and Electrical leads must confirm or amend every value marked **TBC** and sign off by **22 January 2027** (one week before the **29 January 2027 PDR**) so the URDF, Teensy firmware, EasyEDA schematic, and [Software interfaces](interfaces.md) freeze together.

## 1. Mechanical sensor mounts and stowed envelope (Mechanical sign-off)

Competition inspection enforces a stowed envelope of `1.50 m x 0.75 m x 0.75 m` (`R1`), after which deployable parts can extend up to `2.50 m`. The URDF baseline (`innex_1.urdf.xacro`) replaces the earlier `0.940 m` riser and folding-mast trade with a fixed front-left corner bracket for the Ouster OS1-128. That mount places the `os_sensor` base at `(+0.600, +0.285, +0.660) m` in `base_link`, giving a `0.70 m` optical origin (`0.698 m` on OS1 Rev 7), a `0.718 m` bare top, and a `0.734 m` top with the Rev 7 thermal cap (`<= 0.750 m` stowed limit), with an outer lateral edge of `+0.328 m` (`<= 0.375 m` half-width limit). It keeps zero moving parts and zero intrusion into the dump bed, opens an unobstructed `278 deg` horizontal field of view, and pulls the nearest level-ground LiDAR hit in to `1.80 m` (at `-21.2 deg` vertical FOV), while `lidar_odometry_node` and `hazard_detector` strip rear-right chassis self-hits with a `base_link` body crop box.

| Item | Baseline in URDF / docs | Engineering constraint | Value to sign off |
| --- | --- | --- | --- |
| Ouster OS1-128 mount (`os_sensor`) | Fixed front-left corner bracket: base `(+0.600, +0.285, +0.660) m` in `base_link`, `rpy = (0, 0, 0)`; `0.70 m` optical origin; `0.718 m` bare top (`0.734 m` with Rev 7 thermal cap); `1.80 m` nearest ground hit | Stowed height `<= 0.750 m` and half-width `<= 0.375 m` (`R1`). Electrical SDR cites Ouster `Rev 8`, whereas URDF and `docs/system/sensors.md` model `Rev 7` geometry and vertical FOV (`±21.2 deg`). | Sign off fixed corner bracket, assembled `(x, y, z, r, p, y)` in `base_link` (`±5 mm`, `±1 deg`), and physical Ouster revision (`Rev 7` vs `Rev 8`) [TBC] |
| Front OAK-D Pro (`oak_front`) | `(+0.576, 0.000, +0.695) m` (exact `+0.5755 m`), yaw `0 deg`, pitch `15 deg` down | Covers near-field craters (`0.8` to `2.5 m`), AprilTag beacon, and bucket ladder; rigid dust-sealed bracket (`R18`: no air blowers). Electrical BOM lists QTY `1`, whereas Software requires `2` units. | Confirm physical count of **2** OAK-D Pro units, exact `(x, y, z, r, p, y)` (`±5 mm`, `±1 deg`), and IMU chip (`BNO086` vs `BMI270`, `R7`) [TBC] |
| Rear OAK-D Pro (`oak_rear`) | `(-0.528, 0.000, +0.695) m` (exact `-0.5275 m`), yaw `180 deg`, pitch `15 deg` down | Covers reverse travel, AprilTag beacon, and dump chute/berm for zero-arena-camera teleop. | Confirm unit 2 allocation, exact `(x, y, z, r, p, y)` (`±5 mm`, `±1 deg`), and IMU chip (`BNO086` vs `BMI270`, `R7`) [TBC] |
| E-stop and energy logger | Highest practical point (`R4`, `R6`) | Must remain judge-accessible while keeping total stowed height `<= 0.750 m`. | Top height and `(x, y, z)` stowed clearance check [TBC] |
| Wheel geometry | Six paddle wheels, `r = 0.153 m`, width `0.125 m`, `track = 0.675 m` (front axle `+0.5385 m`, rear axle `-0.5140 m`) | Feeds wheel odometry and `innex_drive_bridge` skid-steer kinematics. | Measured outer radius and track width [TBC] |

## 2. Electrical and Teensy 4.1 pinout (Electrical sign-off, INX-170)

The firmware on `main` uses two of the pins in this section: pin `1` drives the three Sabertooths, and pin `9` senses motor power. The encoder, limit-switch, and actuator interfaces are **planned**.

From the Gimson Robotics `GR-WM4-V3` datasheet (`60:1` bronze worm gearbox, `3.8 A` rated load, `13 A` max gearbox torque, `22.6 A` stall at `24 V`), each motor fits a dual Honeywell `SS460S` Hall quadrature encoder (`V3 ENC1`, `3.3` to `24 V` DC, `< 11 mA`; Red `+VCC`, Black `GND`, White Ch A, Yellow Ch B). Output resolution is `6` pulses per channel per motor revolution (`12 PPR` combined), giving **`360 PPR` per channel at the output shaft** (`720` pulses combined, or **`1,440` counts per wheel revolution** in `4x` hardware quadrature decoding).

Teensy 4.1 pins are strictly **`3.3 V` maximum** (not `5 V` tolerant). Its `QuadEncoder` hardware supports **four** channels (`ENC1` to `ENC4`, 8 lines) on valid crossbar pins `0, 1, 2, 3, 4, 5, 7, 8, 30, 31, 33, 36, 37` (pin `6` is invalid; `{0, 5, 37}` share `XBAR1_IN17` and `{1, 36}` share `XBAR1_IN16` and cannot pair). The Electrical SDR assumes 6 encoded motors (12 lines), which exceeds Teensy 4.1 hardware encoder capacity; Electrical must lock **4 encoded wheels (2 left + 2 right)** on the collision-free pin map in the table before PCB layout. The Electrical SDR also lists **zero limit switches**, while Software requires **6 limit switches** (`ladder_up`, `ladder_down`, `bed_down`, `bed_up`, `door_closed`, `door_open`) for planned `DR`/`ST` v2 firmware to verify `ladder_at_up` and stop `/excavate` and `/dump` safely at travel ends.

Per the PJRC Teensy 4.1 PWM reference, pins `20`, `21`, `26`, and `27` do not support hardware PWM. The proposed pinout assigns hardware PWM signals strictly to PWM-capable pins (`22`, `23`, `24`, `25`, `28`) and reserves non-PWM pins (`20`, `21`, `26`, `27`, `32`, `34`) for plain digital `EN` and `DIR` control.

**BLD-510S enable-polarity warning:** StepperOnline `BLD-510S` board revision `V2.0` enables the motor when `EN` is pulled to `GND`, whereas revision `V2.4` enables the motor when `EN` is floating or disconnected (a broken `EN` wire turns the excavation chain on instead of stopping it). Electrical must confirm the exact physical `BLD-510S` board revision before choosing pull-up or pull-down resistors and failsafe wiring.

| Function | Proposed Teensy 4.1 pin(s) | Signal and electrical rule | Sign-off required |
| --- | --- | --- | --- |
| Sabertooth UART TX (`S1`) | Pin `1` (`Serial1` TX) + `GND` | `3.3 V` UART `115200` 8N1 daisy-chained to all three Sabertooth `S1` terminals (`S1` high threshold is `2.7` to `5 V`), through `330 Ω` in series at each board. The resistor limits the current into a board that has no power. Leave `S2` and the Sabertooth `5V` terminal unconnected. | Baseline for the first build is the direct `3.3 V` connection with a shared `0 V` return. Confirm this, or Electrical's proposed galvanic isolation on `S1` (verifying `115200` baud propagation delay), before EasyEDA layout [TBC] |
| Wheel encoders (`ENC1` to `ENC4`, planned) | `ENC1`: `2, 3`; `ENC2`: `4, 33`; `ENC3`: `7, 8`; `ENC4`: `30, 31` | Power encoders at `3.3 V` or step `5 V` outputs down to `<= 3.3 V`. Zero XBAR conflicts across all eight pins. | Lock **4 wheels (2 left + 2 right)** instead of Electrical SDR's 6-motor / 12-line assumption, and confirm `GR-WM4-V3` (`1,440` ticks/rev) on bench [TBC] |
| Switched E-stop sense (`motor_power_ok`) | Pin `9` (digital input, read by the firmware on `main`) | Tapped downstream of the red E-stop on the `24 V` motor bus via opto-isolator or clamped divider (`<= 3.3 V`), active-HIGH with an external `10 kΩ` pull-down (open wire reads `LOW`). The rover does not drive until this wire is fitted. | Confirm SDR Decision `D5` (Teensy latch via pin `9` vs hardware latching relay with start button) [TBC] |
| Limit switches (6 inputs, planned) | Pins `14, 15, 16, 17, 18, 19` (proposed) | `ladder_up`, `ladder_down`, `bed_down`, `bed_up`, `door_closed`, `door_open` (`3.3 V` max; prefer normally-closed fail-safe wiring so an open wire triggers a stop; move pins `18`/`19` if `Wire` I2C is needed for `INA226`). | Add all **6 limit switches** to the Electrical schematic (SDR lists zero), and confirm final pins, polarity, and pull-ups [TBC] |
| Excavation chain driver (`BLD-510S`, planned) | PWM/SV: pin `22` (`FlexPWM4.0`); `EN`: pin `20` (GPIO); `DIR`: pin `21` (GPIO) | `24 V` BLDC driver rated `8.3 A` continuous / `13 A` peak at `24 V`. Expects `5 V` level-shifted `1` to `2 kHz` PWM on `SV` (pin `22` sits on its own timer; pins `20`/`21` lack hardware PWM and serve digital `EN`/`DIR` only). Sense chain stall from `BLD-510S` fault/current output or external `INA226` shunt (`<= 3.3 V` or I2C), not Sabertooth `S2`. | Confirm `BLD-510S` hardware revision (`V2.0` GND-enable vs `V2.4` floating-enable broken-wire hazard), `5 V` level shifting on `SV`/`EN`/`DIR`, pull resistors, and stall-sensing channel [TBC] |
| Actuator drivers (two Cytron `MDD10A`, planned) | PWM: pins `23, 24, 25, 28` (hardware PWM); `DIR`: pins `26, 27, 32, 34` (GPIO) | Two dual-channel `MDD10A` brushed DC drivers for ladder lift, dump bed, and dump door linear actuators (plus optional vibration motor MOSFET or spare channel). Pins `26` and `27` lack hardware PWM on Teensy 4.1 and carry `DIR` only. | Confirm `MDD10A` `3.3 V` logic compatibility, final PWM vs `DIR` pin map, and whether a vibration motor MOSFET is fitted [TBC] |
| Teensy logic power | `VIN` (`5 V` buck) or USB | Cut the `VUSB-to-VIN` pad if powering from a dedicated `5 V` buck; maintain common ground across Teensy, drivers, and encoders unless isolated by design. | Confirm `VUSB-to-VIN` trace state [TBC] |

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

Electrical and Software must also reconcile Electrical's `100 A` main-fuse load-sequencing rule against slow `/excavate` forward creep (`0.02` to `0.05 m/s` while the `BLD-510S` excavation chain draws `8.3 A` continuous / up to `13 A` peak at `24 V`) and lock the final teleop linear speed cap (`0.25 m/s` vs `0.4 m/s`, plus `kPrototypeLimitMrad` from the block test) [TBC]. Until then the joystick is limited to `0.15 m/s`.

## 4. Jetson to Teensy serial frames (`DR` v2 / `ST` v2, 50 Hz USB)

The bridge and the firmware exchange `DR` v2 and `ST` v2 frames. The firmware drives only the wheels: the mechanism drivers, wheel encoder feedback, and limit-switch telemetry are **planned**, and their status fields read as not known. Both directions use fixed little-endian frames with `CRC-16/CCITT-FALSE` (polynomial `0x1021`, init `0xFFFF`). Full byte tables live in [Software interfaces](interfaces.md#teensy-serial-protocol-v2-50-hz-bidirectional).

| Direction | Frame | Bytes | Payload summary | Safety rule |
| --- | --- | --- | --- | --- |
| Jetson -> Teensy | `DR` v2 | `24` | `DR`, `v2`, `flags` (bit 0 `rearm`, bit 1 vibration), `seq` (`u32`), `left/right_mrad_s` (`2×i32`), `ladder_lift`, `ladder_chain`, `gate` (`3×i16`, `-1000..1000`), `crc16` | Jetson watchdog zeros at `500 ms`; Teensy firmware disarms at `250 ms`, on CRC or range error, and ignores a stale `seq`. |
| Teensy -> Jetson | `ST` v2 | `32` | `ST`, `v2`, `flags`, `ack_seq` (`u32`), `left/right_ticks` (`2×i32`), `belt_pulses` (`u32`), `gate_state`, `battery_mv`, `fault_code`, reserved bytes, `crc16` | Losing motor power latches `estop_latched`; every target stays zero until power has been steady for `1 s` and a fresh press of Start arrives with every target zero. |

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
| Electrical | [Name TBC] | Sections 2, 3, 5 (4-wheel encoder pinout, `S1` isolation, 6 limit switches, `BLD-510S` V2.0/V2.4 + PWM/DIR pinout, `MDD10A` PWM/DIR pinout, `motor_power_ok`, Sabertooth `200 ms` EEPROM, arena-corner router, OAK-D USB stacks, `4S` E-stop/logger compliance) | ____ / 01 / 2027 |
| Software | Kj (Software Lead) | Sections 3, 4 (`DR` v2 / `ST` v2, URDF sync, `docs/interfaces.md` alignment) | ____ / 01 / 2027 |
