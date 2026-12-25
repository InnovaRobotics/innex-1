# Hardware-Software Interface Control Document (ICD)

This reference records the physical, electrical and serial interfaces between Mechanical, Electrical and Software on INNEX-1. Values nobody has confirmed on the assembled rover are marked **not confirmed**.

## 1. Mechanical sensor mounts and stowed envelope

Competition inspection enforces a stowed envelope of `1.50 m x 0.75 m x 0.75 m` (`R1`), after which deployable parts can extend up to `2.50 m`.

The Ouster OS1-128 mounts on a fixed front-left corner bracket. That mount places the `os_sensor` base at `(+0.600, +0.285, +0.660) m` in `base_link`, giving a `0.70 m` optical origin (`0.698 m` on OS1 Rev 7), a `0.718 m` bare top and a `0.734 m` top with the Rev 7 thermal cap (`<= 0.750 m` stowed limit), with an outer lateral edge of `+0.328 m` (`<= 0.375 m` half-width limit). It keeps no moving parts and no intrusion into the bed, opens an unobstructed `278 deg` horizontal field of view, and pulls the nearest level-ground LiDAR hit in to `1.80 m` (at `-21.2 deg` vertical FOV). `lidar_odometry_node` and `hazard_detector` strip rear-right chassis self-hits with a `base_link` body crop box.

| Item | Value in URDF / docs | Engineering constraint | Status |
| --- | --- | --- | --- |
| Ouster OS1-128 mount (`os_sensor`) | Base `(+0.600, +0.285, +0.660) m`, `rpy = (0, 0, 0)` | Stowed height `<= 0.750 m` and half-width `<= 0.375 m` (`R1`) | Pose (`±5 mm`, `±1 deg`) and revision (`Rev 7` vs `Rev 8`): not confirmed |
| Front OAK-D Pro (`oak_front`) | `(+0.576, 0.000, +0.695) m`, yaw `0 deg`, pitch `15 deg` down | Rigid dust-sealed bracket (`R18`: no air blowers) | Count of 2 units, pose, and IMU chip (`BNO086` vs `BMI270`, `R7`): not confirmed |
| Rear OAK-D Pro (`oak_rear`) | `(-0.528, 0.000, +0.695) m`, yaw `180 deg`, pitch `15 deg` down | Covers reverse travel, beacon and berm | Unit 2 allocation, pose, and IMU chip (`BNO086` vs `BMI270`, `R7`): not confirmed |
| E-stop and energy logger | Highest practical point (`R4`, `R6`) | Judge-accessible, stowed height `<= 0.750 m` | Top height and `(x, y, z)` clearance: not confirmed |
| Wheel geometry | Six paddle wheels, `r = 0.153 m`, `track = 0.675 m` | Feeds wheel odometry and `innex_drive_bridge` | Measured outer radius and track width: not confirmed |

Exact URDF values: front OAK-D is `+0.5755 m` in `x` (detecting flat ground from `0.76 m` ahead of the lens, for near-field craters at `0.8` to `2.5 m` and the AprilTag beacon). Rear OAK-D is `-0.5275 m` in `x`. Wheel width is `0.125 m`, front axle is `+0.5385 m`, and rear axle is `-0.5140 m`. Ouster URDF models `Rev 7` geometry and `±21.2 deg` vertical FOV.

## 2. Electrical and Teensy 4.1 pinout

The firmware uses these pins: pin `1` drives the three Sabertooths, pin `9` senses motor power, eight pins read four wheel encoders, five run the digging belt driver, two run the ladder lift, four run the gate actuator and read its Halls, and one switches the two vibration motors. No ladder-up switches are fitted.

From the Gimson Robotics `GR-WM4-V3` datasheet (`60:1` bronze worm gearbox, `3.8 A` rated load, `13 A` max gearbox torque, `22.6 A` stall at `24 V`), each motor fits a dual Honeywell `SS460S` Hall quadrature encoder (`V3 ENC1`, `3.3` to `24 V` DC, `< 11 mA`; Red `+VCC`, Black `GND`, White Ch A, Yellow Ch B). Output resolution is `6` pulses per channel per motor revolution (`12 PPR` combined), giving **`360 PPR` per channel at the output shaft** (`720` pulses combined, or **`1,440` counts per wheel revolution** when every edge of both channels is counted).

Teensy 4.1 pins are strictly **`3.3 V` maximum** (not `5 V` tolerant), so the encoders run from `3.3 V` only. The firmware counts them on pin interrupts with PJRC's `Encoder` library, which turns on the Teensy's pull-up resistors. The firmware reads **4 encoded wheels**, the front and rear on each side. `ladder_at_up` needs two ladder-up switches in series on pin `19`; because none are fitted, it always reads `false`. The bed is fixed and needs no switches. The gate actuator stops on its own end switches, and the Teensy counts its Halls only to report the gate state.

Per the [PJRC Teensy 4.1 PWM reference](https://www.pjrc.com/teensy/td_pulse.html), pins `20`, `21`, `26` and `27` do not support hardware PWM. PWM signals go only to PWM-capable pins (`22`, `23`, `28`, `29`). Pins `22` and `23` are on separate timers, so they run at different frequencies. Pin `28` shares its timer only with pin `29` ([Teensy core `1.59`](https://github.com/PaulStoffregen/cores/blob/1.59/teensy4/pwm.c)), so the gate's `18 kHz` changes no other frequency. Leave pins `24` and `25` empty.

BLD-510S board revision: the [belt driver](https://files.omc-stepperonline.com/BLD-510S_user_manual.pdf) comes as `V2.0` or `V2.4`, and the two read `EN` in opposite ways. `V2.0` runs the motor while `EN` is joined to `GND`, and `V2.4` runs it while `EN` is open. Check the driver's label or circuit board for `V2.0` or `V2.4`, build the matching `EN` circuit, and prove it with step 6 of the [belt and lift check](../firmware/teensy_drive/BENCH-CHECKS.md#belt-and-lift-check). Choose `V2.0` if you can. On `V2.4`, a broken wire at the driver's `EN` terminal lets the motor run, and only `SV` at zero holds it still.

| Function | Teensy 4.1 pin(s) | Signal | Status |
| --- | --- | --- | --- |
| Sabertooth UART TX (`S1`) | Pin `1` (`Serial1` TX) + `GND` | `3.3 V` UART `115200` 8N1 through `330 Ω` per board | Direct `3.3 V` vs galvanic isolation: not confirmed |
| Wheel encoders (`ENC1` to `ENC4`) | LF `2, 3`; LR `4, 33`; RF `7, 8`; RR `30, 31` | `3.3 V` only; A first, B second | `1,440` counts/turn and side signs: not confirmed |
| Switched E-stop sense (`motor_power_ok`) | Pin `9` | Active-HIGH `<= 3.3 V`, `10 kΩ` pull-down | Teensy latch vs latching relay: not confirmed |
| Ladder-up switches (none fitted) | Pin `19` (proposed) | Two switches in series, `3.3 V` max | Not fitted; pin, polarity and pull-up: not confirmed |
| Digging belt driver (`BLD-510S`) | `SV`: `22` (`1 kHz`); `EN`: `20`; `F/R`: `21`; `PG`: `5`; `ALM`: `27` | High = speed/run/reverse; via isolating board | Revision (`V2.0` vs `V2.4`) and check: not confirmed |
| Ladder lift (Cytron `MDD10A`) | `PWM`: `23` (`18 kHz`); `DIR`: `26` | `3.3 V` logic; `DIR` low raises | Actuator model, stroke and current: not confirmed |
| Gate actuator (second `MDD10A`) | `PWM`: `28` (`18 kHz`); `DIR`: `32` | `3.3 V` logic; `DIR` low opens | One actuator vs two (`29, 34, 16, 17` free): not confirmed |
| Gate actuator Halls | Pins `14`, `15` | `5 V` Halls via `SN74AHC14N` at `3.3 V` | Quadrature and counts/stroke: not confirmed |
| Vibration motors (two `NFP-BL4260-SF`) | Pin `6` | High is on, via `74AHCT125` and `IRLZ44N` | Model, blue wire and fuse check: not confirmed |
| Teensy logic power | `VIN` (`5 V` buck) or USB | Common ground unless isolated by design | `VUSB-to-VIN` trace state: not confirmed |

Wiring notes for the table above:

- Sabertooth `S1`: daisy-chained to all three boards (`S1` high threshold is `2.7` to `5 V`). The `330 Ω` series resistor at each board limits current into an unpowered board. Leave `S2` and the Sabertooth `5V` terminal unconnected.
- Wheel encoders: Red `+VCC` to `3.3 V` only, Black to `GND`, White (Ch A) to the first pin, Yellow (Ch B) to the second.
- Switched E-stop sense: tapped downstream of the red E-stop on the `24 V` motor bus via opto-isolator or clamped divider (`<= 3.3 V`). The external `10 kΩ` pull-down makes an open wire read `LOW`. The rover does not drive until this wire is fitted.
- Ladder-up switches: prefer normally-closed wiring, so an open wire reads as not up.
- Digging belt driver: `24 V` BLDC driver rated `8.3 A` continuous / `13 A` peak at `24 V`. Set its `R-CS` pot for `6 A` to protect the gearbox. `PG` gives 6 pulses a motor turn, and `ALM` is low during an alarm. All five signals cross the isolating board.
- Ladder lift: both lift actuators in parallel on one channel, with one `10 A` fuse for the pair: with a fuse each, one side can stop alone and twist the ladder. Fit `10 kΩ` from `PWM` and `DIR` to ground at the driver. The [MDD10A](https://www.cytron.io/p-10amp-5v-30v-dc-motor-driver-2-channels) takes `3.3 V` logic.
- Gate actuator: one central `24 V` linear actuator with end switches, on a `5 A` fuse. Fit `10 kΩ` from `PWM` and `DIR` to ground at the driver. An `MDD10A` has one supply input and the lift's board runs from `12 V`, so the gate needs its own board on the `24 V` bus.
- Gate actuator Halls: power the Halls from `5 V`. Each output goes through `2.2 kΩ` to `5 V` and an `SN74AHC14N` powered at `3.3 V`, whose inputs take `5 V`.
- Vibration motors (`24 V`): one low-side `IRLZ44N` switches both motors, driven through a `74AHCT125` at `5 V`, on a fused `5 A` feed after the E-stop. Fit `10 kΩ` to ground at the buffer input and at the MOSFET gate, and an `SMBJ33A` with `470 µF` (`50 V`) at the switch. Tie each motor's blue wire to its black wire for full speed, and leave green and yellow open. Do not feed them from an `MDD10A`, because a reversed supply destroys their built-in driver.
- Teensy logic power: cut the `VUSB-to-VIN` pad if powering from a dedicated `5 V` buck.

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

Use a `PC817C` or another optocoupler with a current transfer ratio of at least 200%. Fit `10 kΩ` from pins `20`, `21` and `22` to Teensy ground, so each stays low while the Teensy boots, resets or is unplugged. Solder the `2.2 kΩ` resistor across the driver's own `SV` and `GND` terminals, so a broken `SV` wire reads as zero speed.

## 3. Sabertooth 2x32 EEPROM and DIP checklist

Configure all three Sabertooth 2x32 boards in Dimension Engineering **DEScribe** (start from **File > New** for factory values, then click **Upload Settings to Device** on each board) and verify DIP switches before any powered wheel test:

1. Set DIP switches per board: DIP `1` OFF, DIP `2` OFF (Serial mode); DIP `3` OFF (LiPo Battery Protect on rover; ON on bench power supply only); DIP `4` ON (Packet Serial); DIP `5` ON on Board 1 (`128`) and OFF on Boards 2 and 3 (`129`, `130`); DIP `6` ON (unless Electrical wires active-low `A1`/`A2` interlocks).
2. Set **Motor Outputs > Current Limit** to **`9 A`** per channel (`M1` and `M2`) in EEPROM to protect the GR-WM4 bronze worm gearbox (`13 A` peak gearbox rating, `22.6 A` stall).
3. Set **Serial and USB > Baud Rate** to **`115200`** baud on all three boards.
4. Set **Serial and USB > Serial Timeout** to **`200 ms`** in EEPROM, matching [Control interfaces](interfaces/control.md) and [Teleop and rover control](system/teleop-and-control.md) so the Sabertooth timeout sits inside the `250 ms` Teensy watchdog with jitter margin at `50 Hz` (`20 ms` frames). A new board has no timeout, and the firmware does not set one, so a board without this setting keeps its wheels turning if `S1` breaks. The value survives a power cut. DEScribe may show this field in seconds (`0.2`).
5. Set **Serial and USB > Alternate Address** to `129` (Board 2) and `130` (Board 3), and verify all three boards stop cleanly on `S1` disconnect during the block test.
6. Tick the option that restricts Packet Serial to CRC-protected packets. The firmware sends no other kind, so the board then ignores noise.
7. Set the battery to lithium, `6` cells, `3.0 V` per cell, with a minimum of `18 V` and a maximum of `30 V`. Automatic cell counting can read a part-used 6S pack as 5S.
8. Set battery compensation to a fixed `18.0 V`, so the wheels run at the same speed on a full and a low battery. The firmware's speed estimate depends on this value.
9. Set ramping to custom `0 s` and deadband to custom `0`, and turn the exponential map off. The Teensy does the only ramp.
10. Remove USB and battery power until the LED goes off. Reconnect, download the settings and compare them with this list.

The rover digs standing still, with the ladder lowering in place. The teleop linear speed cap is `0.25 m/s` (prototype estimate, not confirmed on blocks).

## 4. Jetson to Teensy serial frames

[`firmware/teensy_drive/PROTOCOL.md`](../firmware/teensy_drive/PROTOCOL.md) is the only owner of the `DR` v2 (24-byte) and `ST` v2 (32-byte) frame layouts, CRC-16 parameters and arming rules.

## 5. Power, E-stop, energy logger and communications

The `24 V` (`6S` LiPo) drive and mechanism bus wires strictly in order: **Battery -> Energy logger (`R6`, judge-readable at highest practical point) -> Red latching E-stop (`R4`, `>= 40 mm`) -> Motor and actuator controllers**, with the `motor_power_ok` sense line tapped downstream of the E-stop.

The GL.iNet GL-A1300 router sits in the arena corner on mains power with Ethernet to mission control, while the Jetson Orin Nano Super connects through its onboard Wi-Fi card and external antennas (`192.168.8.10`). Onboard compute and sensors (Jetson Orin Nano Super at `25 W`, Ouster OS1-128 at `14` to `20 W`, and two OAK-D Pro cameras at `2.5` to `7.5 W` typical, up to `15 W` peak each with IR) draw an estimated `15` to `20 Wh` over a 20-minute run.

**OAK-D Pro USB power budget:** Each OAK-D Pro can draw up to `15 W` peak with its infrared dot projector and flood LED active, while each double USB-A stack on the Jetson Orin Nano Developer Kit shares a `3 A` (`15 W`) VBUS limit. The two OAK-D Pro cameras must plug into **separate** double USB-A stacks on the Jetson Orin Nano (one camera per stack) or receive power from an external `5 V` supply so USB VBUS never browns out during excavation.

Under the Draft 2027 Rulebook (**Power Meters / Data Loggers 2-3** for energy-logger placement, matching `R6`, and **E-STOP 4** and **E-STOP 7** for E-stop scope, matching `R4`), running the Ouster OS1-128 and two OAK-D Pro cameras off the separate `4S` compute battery bypasses both the red E-stop and the competition energy logger. Whether the `4S` battery needs its own logger and whether those sensors must sit on the switched E-stop bus is **not confirmed**.
