# Control interfaces

The topics, message types, action definitions, timeouts and limits for teleop, the drive bridge and the Teensy firmware. To learn how a stick movement reaches the wheels and why the rover stops in layers, read [Teleop and rover control](../system/teleop-and-control.md).

## Topics

Only `innex_teleop` publishes `/cmd_vel` and `/mechanism_cmd`.

| Topic | Type | Publisher | Subscriber | QoS | Rate and notes |
| --- | --- | --- | --- | --- | --- |
| `/joy` | `sensor_msgs/msg/Joy` | `game_controller_node` (`joy`) | `teleop` | Default | On change and about 20 Hz while steady; `deadzone: 0.0` in [`joy.yaml`](../../src/innex_teleop/config/joy.yaml) |
| `/cmd_vel` | `geometry_msgs/msg/TwistStamped` | `teleop` | `innex_drive_bridge` (or `cmd_vel_watchdog` in sim) | Pub/Sub: `BEST_EFFORT`, depth 1 | `frame_id: base_link`; one per `/joy`, zero while LB is up |
| `/mechanism_cmd` | `innex_interfaces/msg/MechanismCommand` | `teleop` | `innex_drive_bridge` | Pub/Sub: `BEST_EFFORT`, depth 1 | One per `/joy`, zero while LB is up |
| `/teleop/status` | `std_msgs/msg/String` | `teleop` | Foxglove | `RELIABLE`, `VOLATILE`, depth 10 | 5 Hz; one of four status sentences |
| `/drive/status` | `diagnostic_msgs/msg/DiagnosticArray` | `innex_drive_bridge` | Foxglove | `RELIABLE`, `VOLATILE`, depth 10 | 5 Hz plus state changes; values include `dry_run`, `watchdog_state`, `serial_fault`, `command_age_s`, `last_seq` |
| `/mechanism_state` | `innex_interfaces/msg/MechanismState` | `innex_drive_bridge` | Foxglove | `RELIABLE`, `VOLATILE`, depth 10 | 10 Hz; after 250 ms without a status frame every field is false or zero, except `gate_percent`, which is `255` |
| `/wheel/odom` | `nav_msgs/msg/Odometry` | Gazebo `DiffDrive` | `lidar_odometry_node` | `RELIABLE`, `VOLATILE`, depth 10 | 50 Hz in simulation only; `innex_drive_bridge` doesn't publish this topic |
| `/joint_states` | `sensor_msgs/msg/JointState` | Gazebo `JointStatePublisher` | `robot_state_publisher` | `RELIABLE`, `VOLATILE`, depth 10 | Wheel, bucket ladder and gate joint positions in simulation |

`/cmd_vel` and `/mechanism_cmd` use `BEST_EFFORT` with depth 1 so a stalled Wi-Fi link discards old packets instead of replaying them later. Each `/cmd_vel` message must contain the current time in `header.stamp`. `innex_drive_bridge` uses that stamp to detect commands that arrive late, as described in [Command freshness](../system/teleop-and-control.md#command-freshness).

`/teleop/status` reports one of four sentences about the laptop side: `Gamepad missing`, `Hold LB to move`, `Let go of the sticks and buttons`, or `Live`. `/drive/status` reports one sentence about the rover side, including missing Teensy replies, missing motor power, waiting for Start, belt stalls, belt driver alarms, vibration motors that stay off with RB held, and wheel encoder faults.

## Message and action definitions

`innex_interfaces` defines two messages and two actions. The messages are used on `/mechanism_cmd` and `/mechanism_state`. No node in the repository serves `/excavate` or `/dump`.

### `MechanismCommand.msg`

```text
# Signed normalised commands in [-1.0, 1.0]; 0.0 stops the actuator.
std_msgs/Header header
float32 ladder_lift     # positive raises, negative lowers
float32 ladder_chain    # positive digs, negative clears a jam
float32 gate            # positive opens, negative closes
bool vibration
bool rearm              # a fresh press of Start: clears the stop that follows an E-stop
```

`innex_drive_bridge` clamps out-of-range values to `[-1.0, 1.0]` and stops every mechanism if any field is not a number.

### `MechanismState.msg`

```text
uint8 GATE_UNKNOWN=255

std_msgs/Header header
bool armed
bool motor_power_ok
bool estop_latched
bool chain_stalled
bool chain_alarm
bool vibration_on
bool ladder_at_up
uint8 gate_percent 255  # 0 closed, 100 open, or GATE_UNKNOWN
uint32 belt_pulses      # forward only; returns to 0 when the Teensy restarts
uint16 battery_mv       # 0 if not measured
```

No ladder-up limit switch or battery voltage divider is fitted, so `ladder_at_up` stays `false` and `battery_mv` stays `0`. `gate_percent` is for display only and never alters an output.

### `Excavate.action` and `Dump.action`

No node in the repository serves `/excavate` or `/dump`.

```text
# Excavate.action
float32 max_duration_s
float32 drive_speed_mps
float32 chain_duty
---
bool success
string reason            # completed, timeout, stalled, canceled, estop
float32 elapsed_s
---
uint8 STAGE_LOWERING=0
uint8 STAGE_DIGGING=1
uint8 STAGE_RAISING=2
uint8 STAGE_RECOVERING=3
uint8 stage
float32 elapsed_s
uint8 stall_count
```

```text
# Dump.action
float32 vibrate_duration_s
float32 max_duration_s
---
bool success
string reason            # completed, timeout, canceled, estop
float32 elapsed_s
---
uint8 STAGE_OPENING=0
uint8 STAGE_VIBRATING=1
uint8 STAGE_CLOSING=2
uint8 stage
float32 elapsed_s
```

## Timeouts and limits

Every layer zeros its outputs when commands stop. Never disable or lengthen a watchdog timeout (see [Rover safety](../safety.md#during-a-run)).

| Parameter or limit | Value | Where it is set | Notes |
| --- | --- | --- | --- |
| Teleop max linear speed | `0.25 m/s` | `scripts/teleop.py` | Estimate until checked on blocks |
| Teleop max turn rate | `0.70 rad/s` | `scripts/teleop.py` | Estimate until checked on blocks |
| Teleop stick deadzone | `10%` | `scripts/teleop.py` | Driver `deadzone` stays `0.0` in `joy.yaml` |
| Drive bridge silence timeout | `500 ms` | `command_watchdog.py` | Separate timer for wheels and mechanisms; requires a zero command before resuming |
| Drive bridge late-command limit | `250 ms` | `command_watchdog.py` | Measured relative to the shortest offset seen (`CLOCK_DRIFT = 0.0005`); late stops still count |
| Speed limit while belt runs | `0.05 m/s`, straight | `innex_drive_bridge` | Holds until the belt is off and the sticks are centred |
| Serial send rate | `50 Hz` | `drive_bridge.yaml` | Configurable from `20` to `100 Hz` |
| Serial reconnect interval | `0.5 s` | `innex_drive_bridge` | On missing port or disconnect; sends a zero frame on startup and shutdown |
| `/mechanism_state` stale timeout | `250 ms` | `innex_drive_bridge` | Clears all fields to false or zero and sets `gate_percent` to `255` |
| Wheel speed cap | `1650 mrad/s` | `protocol.py`, `DriveCore.h` | Prototype estimate (`0.25 m/s` straight at `r = 0.153 m`); scales both sides together during a turn |
| Wheel radius | `0.153 m` | `drive_bridge.yaml` | CAD estimate until measured on the rover |
| Track width | `0.675 m` | `drive_bridge.yaml` | CAD estimate until measured on the rover |
| Wheel encoder resolution | `1440` counts/turn | `firmware/teensy_drive` | Front and rear per side, powered at `3.3 V` only |
| Teensy command timeout | `250 ms` | `DriveCore.h` | Disarms and zeroes all targets; requires a neutral frame to re-arm |
| Teensy sequence forget time | `1000 ms` | `DriveCore.h` | Accepts smaller sequence numbers after a Jetson reboot |
| Teensy WDOG3 reset | `250 ms` | `main.cpp` | Resets the Teensy if `loop()` stops; starts E-stop latched |
| Motor power steady / drop | `1.0 s` high / `60 ms` low | `DriveOutput` | Pin `9`; dropping low disarms and sets `estop_latched` |
| Sabertooth UART timeout | `200 ms` | Board EEPROM (DEScribe) | Must be stored on each board; the firmware doesn't set it |
| Gate continuous command limit | `5 s` | `Deposition` | Actuator also has internal end switches |
| Vibration continuous command limit | `60 s` | `Deposition` | Requires both wheel targets zero and a fresh RB press |

## Serial protocol

[`firmware/teensy_drive/PROTOCOL.md`](../../firmware/teensy_drive/PROTOCOL.md) is the only owner of the `DR` v2 (24-byte) and `ST` v2 (32-byte) frame layouts, CRC-16 parameters and `DriveCore` arming rules.

## Hardware and wiring

See [Hardware-Software ICD](../hardware-software-icd.md) for Teensy 4.1 pin assignments, isolating board wiring, Sabertooth 2x32 DEScribe settings and sensor mounts.

## Simulation parity

In Gazebo Harmonic, `DiffDrive` publishes `/wheel/odom` at 50 Hz. Its TF bridge is controlled by `publish_sim_odom_tf`, which is `false` when `lidar_odometry_node` runs (so only one node publishes `odom -> base_link`) and `true` in `moon_yard.launch.xml`.

Ahead of Gazebo's `DiffDrive` plugin, `cmd_vel_watchdog` enforces a 500 ms steady-clock silence timer that sends zero velocity when `/cmd_vel` goes quiet. Unlike `innex_drive_bridge`'s `CommandWatchdog`, it doesn't perform late-command rejection, backwards-stamp checks or `needs_zero` latching.

The bed is a fixed joint. `ladder_lift_joint` and `gate_joint` use Gazebo Harmonic's `JointPositionController` holding `0.0` at spawn, with `gate_joint` travelling from `0` (closed) to `0.045 m` (open).
