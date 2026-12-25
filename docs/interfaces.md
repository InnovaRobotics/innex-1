# Software interfaces

This reference records the agreed ROS 2 topics, services, Actions, coordinate frames, and hardware packet formats across INNEX-1. The architecture is organised into four implementation chunks so subsystems can be built and verified independently against ROS 2 Jazzy and Gazebo Harmonic.

| Chunk | Scope | Subsystem guide | Implementation status |
| --- | --- | --- | --- |
| Chunk 1 | Teleop mux, drive bridge, mechanism Actions | [Teleop and rover control](system/teleop-and-control.md) | `innex_interfaces`, `innex_teleop`, `innex_drive_bridge` and `teensy_drive` (`DR`/`ST` v2, wheel, belt, lift, gate and vibration outputs), `innex_control` skeleton, and `innex_bringup` built; `command_mux`, `mechanism_actions` and `sim_mechanism_bridge` planned |
| Chunk 2 | Ouster IMU/LiDAR, LiDAR odometry, `apriltag_ros`, arena position | [Localisation](system/localisation.md) | `innex_localisation` (`lidar_odometry_node`, `arena_pose_node`, `apriltag_ros`, `localisation.launch.xml`), Gazebo `/wheel/odom`, `/ouster/imu`, `/sim/ground_truth_pose`, and MCAP replay fixtures built; `ouster_ros` launch still open |
| Chunk 3 | Single OAK-D pipeline, `hazard_detector`, boulder and crater costmap layers | [Sensors](system/sensors.md), [Perception](system/perception.md) | `innex_video` (H.264 + RGB), Gazebo OAK-D `rgbd_camera` depth, and `innex_perception` skeleton built; hardware depth and `hazard_detector` planned |
| Chunk 4 | Nav2 (`SmacPlannerHybrid` + RPP) and `mission_executive` | [Navigation and mission](system/navigation-and-mission.md) | `innex_navigation` skeleton built; Nav2 config and `mission_executive` planned |

## Physical architecture overview

```mermaid
flowchart LR
    subgraph laptop["Mission control laptop"]
        joy["innex_teleop<br/>(gamepad + LB enable)"]
        ui["4-button launcher<br/>(Start / ABORT)"]
        fox["Foxglove<br/>(read-only)"]
    end

    subgraph jetson["Jetson Orin Nano Super (ROS 2 Jazzy)"]
        subgraph c1["Chunk 1: Control and mechanisms"]
            mux["command_mux<br/>(autonomy_mode)"]
            bridge["innex_drive_bridge<br/>(500 ms watchdog)"]
            mech["mechanism_actions<br/>(/excavate, /dump)"]
        end
        subgraph c2["Chunk 2: Localisation"]
            ouster["ouster_ros<br/>(512x10, IMU|PCL)"]
            oak["OAK-D camera nodes<br/>(H.264 + RGB + depth)"]
            tag["apriltag_ros"]
            lidar["lidar_odometry_node"]
            arena["arena_pose_node"]
        end
        subgraph c3["Chunk 3: Perception"]
            haz["hazard_detector<br/>(boulders, craters, walls)"]
        end
        subgraph c4["Chunk 4: Nav and mission"]
            nav["Nav2<br/>(Smac Reeds-Shepp + RPP)"]
            miss["mission_executive"]
        end
        fb["foxglove_bridge<br/>(read-only, <= 4,000 kbps)"]
    end

    subgraph teensy["Teensy 4.1"]
        core["DriveCore<br/>(250 ms watchdog, E-stop latch)"]
    end

    joy -->|"/cmd_vel/teleop, /mechanism_cmd/teleop (Wi-Fi)"| mux
    ui -->|"/autonomy_mode, /mission/start (Wi-Fi)"| mux
    ui -->|"/mission/start"| miss
    mux -->|"/cmd_vel, /mechanism_cmd"| bridge
    bridge <-->|"USB serial v2 (50 Hz, CRC-16)"| core
    bridge -->|"/wheel/odom"| lidar
    bridge -->|"/mechanism_state"| mech
    ouster -->|"/ouster/points, /ouster/imu"| lidar
    ouster -->|"/ouster/points, /ouster/imu"| haz
    lidar -->|"/lidar/odom"| arena
    oak -->|"5 Hz RGB"| tag
    tag -->|"detections, /tf"| arena
    oak -->|"10 Hz depth"| haz
    arena -->|"/odometry/global"| nav
    haz -->|"/perception/*"| nav
    nav -->|"/cmd_vel/nav"| mux
    miss -->|"/navigate_to_pose"| nav
    miss -->|"/excavate, /dump"| mech
    mech -->|"/cmd_vel/excavate, /mechanism_cmd/auto"| mux
    oak -->|"H.264 video"| fb
    arena -->|"/odometry/global"| fb
    nav -->|"1 Hz costmap"| fb
    miss -->|"/mission/stage"| fb
    fb -->|"WebSocket (Wi-Fi)"| fox
```

## Chunk 1: Platform, control and mechanisms

This boundary connects teleop and autonomy to the physical rover (`innex_drive_bridge` and `teensy_drive`) and to Gazebo Harmonic (`innex_sim`). Everything above this boundary uses identical topics, frames and QoS profiles in simulation and on hardware.

### Command path and mode switching

```mermaid
flowchart LR
    teleop["innex_teleop"] -->|"/cmd_vel/teleop, /mechanism_cmd/teleop"| mux["command_mux<br/>(autonomy_mode: false/true)"]
    nav_vel["Nav2 velocity_smoother"] -->|"/cmd_vel/nav"| mux
    exc_vel["mechanism_actions (/excavate)"] -->|"/cmd_vel/excavate"| mux
    actions["mechanism_actions<br/>(/excavate, /dump)"] -->|"/mechanism_cmd/auto"| mux
    launcher["Laptop launcher"] -->|"/autonomy_mode (SetBool)"| mux

    mux -->|"/cmd_vel"| bridge["innex_drive_bridge<br/>(or cmd_vel_watchdog in sim)"]
    mux -->|"/mechanism_cmd"| bridge
    mux -.->|"/autonomy_mode (latched Bool)"| actions

    bridge <-->|"DR v2 / ST v2 (50 Hz USB)"| teensy["Teensy 4.1 DriveCore<br/>(250 ms watchdog + E-stop latch)"]
    bridge -->|"/wheel/odom"| loc["Chunk 2: Localisation"]
    bridge -->|"/mechanism_state"| actions
```

`command_mux` is a single ~80-line node on the Jetson with one boolean mode, `autonomy_mode`, which starts `false` (teleop). It enforces [Safety rule 4](../REVIEW.md#safety) so every velocity topic has one publisher and only one source reaches `/cmd_vel` at any instant:

- When `autonomy_mode` is `false`, `command_mux` forwards `/cmd_vel/teleop` to `/cmd_vel` and `/mechanism_cmd/teleop` to `/mechanism_cmd`, and ignores `/cmd_vel/nav`, `/cmd_vel/excavate`, and `/mechanism_cmd/auto`.
- When `autonomy_mode` is `true`, `command_mux` ignores both `teleop` topics to enforce [Hands-free rules](rules.md#hands-free-rules), forwards `/mechanism_cmd/auto` to `/mechanism_cmd`, and selects one autonomous drive source for `/cmd_vel`: `/cmd_vel/excavate` while an `/excavate` Action is actively streaming drive commands (within a 500 ms activity window) and `/cmd_vel/nav` otherwise.
- On every transition of `autonomy_mode` or active drive source, `command_mux` immediately publishes a zero `TwistStamped` on `/cmd_vel` and a zero `MechanismCommand` on `/mechanism_cmd`.
- Without `command_mux`, `innex_teleop` publishes directly to `/cmd_vel` and `/mechanism_cmd`. `command_mux` goes in between when a second producer is added.

`command_mux` is the sole publisher on `/cmd_vel` and `/mechanism_cmd` whenever autonomy is enabled (`ros2 topic info /cmd_vel -v`, `/cmd_vel/nav`, and `/cmd_vel/excavate` each report one publisher).

### Topics and services

| Interface | ROS type | Producer | Consumer | QoS | Notes |
|---|---|---|---|---|---|
| `/cmd_vel/teleop` | `geometry_msgs/msg/TwistStamped` | `innex_teleop` | `command_mux` | Pub: `BEST_EFFORT`, depth 1; Sub: `BEST_EFFORT`, depth 1 | `frame_id: base_link`; one for every `/joy` message, zero while LB is up |
| `/cmd_vel/nav` | `geometry_msgs/msg/TwistStamped` | Nav2 `velocity_smoother` | `command_mux` | Pub: `RELIABLE`, depth 1; Sub: `BEST_EFFORT`, depth 1 | `frame_id: base_link`; Nav2 sets `enable_stamped_cmd_vel: true` |
| `/cmd_vel/excavate` | `geometry_msgs/msg/TwistStamped` | `mechanism_actions` (`/excavate`) | `command_mux` | Pub: `RELIABLE`, depth 1; Sub: `BEST_EFFORT`, depth 1 | `frame_id: base_link`; slow moves during `/excavate`, never with the ladder in the sand, keeping Chunk 1 testable without Nav2 |
| `/cmd_vel` | `geometry_msgs/msg/TwistStamped` | `command_mux` (`innex_teleop` without it) | `innex_drive_bridge` / `cmd_vel_watchdog` | Pub: `RELIABLE`, depth 1 (`innex_teleop`: `BEST_EFFORT`); Sub: `BEST_EFFORT`, depth 1 | 500 ms steady-clock watchdog on subscriber. `header.stamp` must hold the current time, because `innex_drive_bridge` ignores a movement command that arrives over 250 ms later than the quickest one. It obeys a late zero. While the belt is commanded, `innex_drive_bridge` sends no turn and at most 0.05 m/s, until the belt is off and the sticks are centred |
| `/mechanism_cmd/teleop` | `innex_interfaces/msg/MechanismCommand` | `innex_teleop` | `command_mux` | Pub: `BEST_EFFORT`, depth 1; Sub: `BEST_EFFORT`, depth 1 | One for every `/joy` message, zero while LB is up |
| `/mechanism_cmd/auto` | `innex_interfaces/msg/MechanismCommand` | `mechanism_actions` | `command_mux` | Sub: `BEST_EFFORT`, depth 1 | Streamed at 20 to 50 Hz while an Action runs |
| `/mechanism_cmd` | `innex_interfaces/msg/MechanismCommand` | `command_mux` (`innex_teleop` without it) | `innex_drive_bridge` / `sim_mechanism_bridge` | Pub: `RELIABLE`, depth 1 (`innex_teleop`: `BEST_EFFORT`); Sub: `BEST_EFFORT`, depth 1 | Silence for 500 ms stops every actuator where it sits. `innex_drive_bridge` then needs a neutral command, with `rearm` false, so a held button does nothing |
| `/teleop/status` | `std_msgs/msg/String` | `innex_teleop` | Foxglove | `RELIABLE`, `VOLATILE`, depth 10 | 5 Hz. One sentence: `Gamepad missing`, `Hold LB to move`, `Let go of the sticks and buttons` or `Live` |
| `/autonomy_mode` (service) | `std_srvs/srv/SetBool` | Laptop launcher GUI / CLI | `command_mux` | Default service QoS | `true` enables hands-free; `false` cuts off autonomy and returns to teleop |
| `/autonomy_mode` (topic) | `std_msgs/msg/Bool` | `command_mux` | `mechanism_actions`, `mission_executive`, Foxglove | `RELIABLE`, `TRANSIENT_LOCAL`, depth 1 | Latched mode state; active Actions and Nav2 abort when this flips to `false` |
| `/drive/status` | `diagnostic_msgs/msg/DiagnosticArray` | `innex_drive_bridge` | Foxglove, `innex_teleop` | Pub: `RELIABLE`, `VOLATILE`, depth 10; Sub (`innex_teleop`): `BEST_EFFORT`, depth 1 | 5 Hz plus state transitions. `innex_teleop` rumbles the gamepad if none arrives for 1 s while LB is held. `message` is one sentence that says why the rover can or cannot move, including no reply from the Teensy, no motor power and press Start. Values: `dry_run`, `watchdog_state`, `serial_fault`, `command_age_s`, `last_seq` |
| `/mechanism_state` | `innex_interfaces/msg/MechanismState` | `innex_drive_bridge` / `sim_mechanism_bridge` | `mechanism_actions`, `mission_executive`, Foxglove | `RELIABLE`, `VOLATILE`, depth 10 | Armed, motor power, E-stop latch, belt stall and alarm, gate state, belt pulses and battery voltage. `innex_drive_bridge` publishes at 10 Hz, and every field is false or zero after 250 ms without a status frame |
| `/wheel/odom` | `nav_msgs/msg/Odometry` | `innex_drive_bridge` / Gazebo `DiffDrive` | `lidar_odometry_node` | `RELIABLE`, `VOLATILE`, depth 10 | `frame_id: odom`, `child_frame_id: base_link`; only the forward distance between poses is used; must not publish TF, because `lidar_odometry_node` owns `odom -> base_link` |
| `/joint_states` | `sensor_msgs/msg/JointState` | `innex_drive_bridge` / Gazebo `JointStatePublisher` | `robot_state_publisher` | `RELIABLE`, `VOLATILE`, depth 10 | Wheel, bucket ladder and gate joint positions |

### Custom types (`innex_interfaces`)

Keep `innex_interfaces` to four small files for Chunk 1:

```text
# MechanismCommand.msg
# Signed normalised commands in [-1.0, 1.0]; 0.0 stops the actuator.
std_msgs/Header header
float32 ladder_lift     # positive raises, negative lowers
float32 ladder_chain    # positive digs, negative clears a jam
float32 gate            # positive opens, negative closes
bool vibration
bool rearm              # a fresh press of Start: clears the stop that follows an E-stop
```

```text
# MechanismState.msg
uint8 GATE_UNKNOWN=0
uint8 GATE_CLOSED=1
uint8 GATE_PART_OPEN=2
uint8 GATE_OPEN=3

std_msgs/Header header
bool armed
bool motor_power_ok
bool estop_latched
bool chain_stalled
bool chain_alarm
bool vibration_on
bool ladder_at_up
uint8 gate_state        # one of the GATE_ values
uint32 belt_pulses      # forward only; returns to 0 when the Teensy restarts
uint16 battery_mv       # 0 if not measured
```

```text
# Excavate.action (served on /excavate)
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
# Dump.action (served on /dump)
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

Action invariants:

- One node (`mechanism_actions`) serves both `/excavate` and `/dump`, watches `/autonomy_mode`, and aborts cleanly if `autonomy_mode` flips to `false` or `estop_latched` becomes `true`.
- `/excavate` starts the chain before it lowers the ladder in place, without driving, and returns `success = true` only after `ladder_at_up` is true (required by UK Lunabotics hands-free excavation rules).
- `/dump` opens the gate, runs the vibration motors for `vibrate_duration_s` and closes the gate, with a timeout for each stage. The bed is fixed, so sand leaves it by the slope and the vibration.
- The Teensy stops the gate after `5 s` and the vibration motors after `60 s` of one command. It runs the motors only after it has seen `vibration` false with both wheel targets zero, so `/dump` sends that first.
- Both Actions accept cancellation immediately (`CancelResponse.ACCEPT`) and zero all mechanism outputs within one 20 Hz tick.

### Teensy serial protocol v2 (50 Hz bidirectional)

The Jetson sends a `DR` command frame and the Teensy sends an `ST` status frame, each at 50 Hz. Both are fixed-size and little-endian, and end in a CRC-16/CCITT-FALSE over every byte before it. [`PROTOCOL.md`](../firmware/teensy_drive/PROTOCOL.md) gives the arming, timeout and resynchronisation rules.

Jetson to Teensy (`DR` v2, 24 bytes):

| Offset | Size | Field | Meaning |
|---|---|---|---|
| 0 | 2 | Magic | ASCII `DR` (`0x44 0x52`) |
| 2 | 1 | Version | `2` |
| 3 | 1 | Flags | Bit 0: `rearm` (a fresh press of Start); Bit 1: `vibration` |
| 4 | 4 | `seq` | Advancing `uint32` sequence number |
| 8 | 4 | `left_mrad_s` | Signed `int32` left wheel target, `-1650` to `1650` |
| 12 | 4 | `right_mrad_s` | Signed `int32` right wheel target, `-1650` to `1650` |
| 16 | 2 | `ladder_lift` | Signed `int16`, `-1000` to `1000` |
| 18 | 2 | `ladder_chain` | Signed `int16`, `-1000` to `1000` |
| 20 | 2 | `gate` | Signed `int16`, `-1000` to `1000` |
| 22 | 2 | `crc16` | CRC over bytes 0 to 21 |

Teensy to Jetson (`ST` v2, 32 bytes):

| Offset | Size | Field | Meaning |
|---|---|---|---|
| 0 | 2 | Magic | ASCII `ST` (`0x53 0x54`) |
| 2 | 1 | Version | `2` |
| 3 | 1 | Status flags | Bit 0: `armed`; 1: `motor_power_ok` (steady for 1 s); 2: `estop_latched`; 3: `timeout_fault`; 4: `chain_stalled`; 5: `chain_alarm`; 6: `vibration_on`; 7: `ladder_at_up` |
| 4 | 4 | `ack_seq` | Last accepted Jetson `seq` |
| 8 | 4 | `left_ticks` | Signed `int32` running total of left wheel encoder counts |
| 12 | 4 | `right_ticks` | Signed `int32` running total of right wheel encoder counts |
| 16 | 4 | `belt_pulses` | `uint32`, forward only |
| 20 | 2 | Reserved | `0` |
| 22 | 1 | `gate_state` | One of the `GATE_` values in `MechanismState` |
| 23 | 1 | Reserved | `0` |
| 24 | 2 | `battery_mv` | `uint16`, `0` means not measured |
| 26 | 2 | `fault_code` | `uint16`. Bit 0: left encoder fault; bit 1: right encoder fault. `0` means no fault |
| 28 | 2 | Reserved | `0` |
| 30 | 2 | `crc16` | CRC over bytes 0 to 29 |

The firmware drives the wheels, the digging belt, the ladder lift, the gate and the two vibration motors. `belt_pulses` counts the belt driver's speed pulses while the belt's direction is forward, six to a motor turn, and `chain_stalled` and `chain_alarm` report the belt ([rules](../firmware/teensy_drive/README.md#digging-belt-and-ladder-lift)). `gate_state` comes from the gate actuator's Hall counts and is for display only ([gate and vibration rules](../firmware/teensy_drive/README.md#gate-and-vibration)). A field with no source reads as not known: `battery_mv` is `0` and status flag 7 is clear.

Each wheel turn is `1440` counts, positive forward. A side's total follows its front encoder, or its rear encoder once the front is faulty, and the total does not jump at the change. A fault bit stays set until the Teensy restarts. `/drive/status` names the side with a fault when nothing more urgent stops the rover. No ROS topic carries the totals.

Firmware hardware rules:

- Drive all three Sabertooth 2x32 boards from Teensy pin 1 in Packet Serial mode (DIP switch 4 ON; addresses `128`, `129`, `130` assigned using DIP switch 5 and DEScribe alternate addresses). The firmware does this:
  - Every 20 ms it sends six 10-byte packets, one per motor, at 115200 baud. Motor 1 is the left wheel and motor 2 the right wheel on every board. The packets use the CRC form of the [USB Sabertooth Packet Serial protocol](https://www.dimensionengineering.com/datasheets/USBSabertoothPacketSerialReference.pdf), command `40`, with power from `-2047` to `2047`.
  - It sends zeros while stopped. A Sabertooth that hears nothing for `200 ms` stops its own motors.
  - Store that `200 ms` serial timeout on every board with DEScribe. A new board has no timeout, and the firmware does not set one. The stored value survives a power cut.
- Read the front and rear wheel encoder on each side at `3.3 V`: left front on pins `2`/`3`, left rear `4`/`33`, right front `7`/`8`, right rear `30`/`31`.
- Hold each side's speed with the encoders. Every 20 ms the Teensy adds power, in the commanded direction only, while the side lags:
  - It adds at most `1200` units, and the total stays within `2047`.
  - It follows the wheel that moved further, so one dead, reversed or slow encoder cannot keep the power up.
  - It starts again from nothing at zero speed and whenever the Teensy is not armed. Stopping is immediate.
  - If neither encoder counts forward for `0.2 s` while the side is `100` counts behind, the side uses fixed power until its speed is back at zero, and sets its fault bit.
  - It also sets the fault bit if one encoder stays still while the other turns a whole wheel turn.
- Treat motor power as on after pin 9 has been high for 1 s, and as off after 60 ms low. Without motor power the Teensy disarms and sets `estop_latched`.
- While `estop_latched` is set, every target is zero. It clears when `rearm` has been seen at 0 since motor power became good, then arrives at 1 with every target zero (see [E-stop](rules.md#e-stop)). Power-up sets it too.
- The i.MX RT1062 watchdog WDOG3 resets the Teensy if `loop()` stops for 250 ms.

### Simulation parity (`innex_sim`)

- Gazebo `DiffDrive` odometry bridges to `/wheel/odom`, and Gazebo's `/model/innex_1/tf` bridge sits behind `publish_sim_odom_tf`. It is off in `sim_autonomy.launch.xml`, where `lidar_odometry_node` publishes `odom -> base_link`, and on in `moon_yard.launch.xml`, which runs without localisation. `/sim/ground_truth_pose` provides ground-truth evaluation poses, and `scripts/fetch_fixtures.sh` downloads versioned MCAP bags (`fixtures-v2`) for fast offline replay tests.
- The bed is a fixed joint. `ladder_lift_joint` and `gate_joint` use Gazebo Harmonic's `gz::sim::systems::JointPositionController` (`<use_velocity_commands>true</use_velocity_commands>` holding stowed `0.0` at spawn). Command `gate_joint` only from `0` (closed) to `0.045` m (open). Bridge their `/model/innex_1/joint/*/0/cmd_pos` topics via `ros_gz_bridge` (`std_msgs/msg/Float64` <-> `gz.msgs.Double`) when adding `sim_mechanism_bridge`.
- Run `sim_mechanism_bridge` with the same 500 ms steady-clock watchdog as `cmd_vel_watchdog`: integrate active `/mechanism_cmd` into bounded joint position targets, hold position on zero or timeout, and publish `/mechanism_state` from `/joint_states`.

### Operator laptop launcher

Keep Foxglove strictly read-only (`client_topic_whitelist`, `service_whitelist` and `param_whitelist` set to `['(?!)']`). Run a separate four-button launcher window on the mission control laptop (`Start Excavate`, `Start Dump`, `Start Full Autonomy`, `ABORT / TELEOP`) that calls `/autonomy_mode` and triggers or cancels Actions outside the hands-free window.

### Open hardware checks

Mechanical and Electrical sign-offs in the following table lock the physical boundary ahead of PDR and the mechanism firmware:

| Boundary | Subsystem | Baseline in repo | Needed before PDR / hardware code |
|---|---|---|---|
| Wheel quadrature encoders | Drive / Teensy | Front and rear wheel on each side, powered from `3.3 V`, counted on interrupts by PJRC's `Encoder` library | Confirm `1440` counts per wheel turn and the sign of each side on the bench (`INX-242`) |
| Prototype wheel speed cap | Drive / Teensy | `kPrototypeLimitMrad = 1650` (`1.65 rad/s`) | Confirm final `kPrototypeLimitMrad` from the block test (`INX-142`) |
| Mechanism drivers and limits | Control / Teensy | `MechanismCommand` and `MechanismState` in `innex_interfaces` | Run the [belt and lift check](../firmware/teensy_drive/README.md#belt-and-lift-check) and the [gate and vibration check](../firmware/teensy_drive/README.md#gate-and-vibration-check). Confirm one gate actuator or two (`INX-241`), and the ladder-up limit-switch wiring (NO or NC, pull-ups) |
| E-stop bus sense and isolation | Electrical / Teensy | `motor_power_ok` and `estop_latched` in `ST` v2 | Confirm switched motor-bus sense pin downstream of the red E-stop and whether Jetson power runs on an isolated battery under the 2027 E-stop rule |
| Sensor mounts and beacon | Mechanical / Localisation | Fixed front-left corner Ouster (`0.66 m` base), OAK-D Pro at `0.70 m` pitched `15 deg` | Confirm assembled `base_link` extrinsics and calibration tolerances, physical beacon mount coordinates, and AprilTag edge size (`INX-153`, `INX-159`) |
| Arena network and Wi-Fi transport | Comms / Jetson | Router `192.168.8.1`, Jetson Wi-Fi `.10` / Ethernet `.11`, laptop Ethernet `.20`. Wi-Fi transport fixed at `rmw_fastrtps_cpp` with static unicast discovery via `scripts/env.sh` (`INX-226`). | Confirm the Ouster static Ethernet subnet |

## Chunk 2: Localisation

Localisation turns LiDAR scans, the Ouster's gyro, wheel distance and sightings of the arena tag into the rover's position. It uses two apt packages (`ros-jazzy-ouster-ros`, `ros-jazzy-apriltag-ros`), the [`small_gicp`](https://github.com/koide3/small_gicp) 1.0.1 Python package and two nodes of our own. It adds no custom types to `innex_interfaces`.

### Architecture and transform ownership

```mermaid
flowchart LR
    wheel["innex_drive_bridge / Gazebo"] -->|"/wheel/odom (distance)"| lidar["lidar_odometry_node"]
    ouster["ouster_ros (512x10) / Gazebo"] -->|"/ouster/imu (turn rate)"| lidar
    ouster -->|"/ouster/points"| lidar
    oak["OAK-D front & rear<br/>(5 Hz RGB + CameraInfo)"] --> tag["apriltag_ros<br/>(36h11, per-cam TF)"]
    lidar -->|"/lidar/odom"| arena["arena_pose_node"]
    tag -->|"front detections + TF"| arena
    arena -->|"/odometry/global"| plan["Chunk 4: Nav2 planner & Mission"]
```

- `lidar_odometry_node` matches each scan to a map of what the rover has seen since it started. It guesses the movement from the gyro and wheels first, then corrects the guess. It replaces the plan to use `kiss_icp` with two `robot_localization` filters. On simulated laps with sensor faults, KISS-ICP was more than 20 cm or 5 degrees out at some point in 64 of 132 runs, and this in none.
- `arena_pose_node` works out from the front camera's tag sightings where in the arena LiDAR odometry started. It uses the median of the last 30 sightings, so one bad sighting has no effect. It replaces `beacon_pose_node` and `ekf_global`. The tag's position is a setting and is not confirmed yet.
- Neither node knows the size of the arena.

`lidar_odometry_node` is the only publisher of `odom -> base_link`, and `arena_pose_node` is the only publisher of `map -> odom`. When running localisation against `moon_yard.launch.xml` directly, pass `publish_sim_odom_tf:=false`, or Gazebo publishes a second `odom -> base_link` from the wheels.

### Topics and frames

| Interface | ROS type | Producer | Consumer | QoS | Notes |
|---|---|---|---|---|---|
| `/ouster/imu` | `sensor_msgs/msg/Imu` | `ouster_ros` / Gazebo IMU | `lidar_odometry_node`, `hazard_detector` | Sensor data (`BEST_EFFORT`, depth 5) | `frame_id: os_imu`; 6-axis only (turn rate for LiDAR odometry; gravity roll/pitch used for cloud levelling; no magnetometer) |
| `/ouster/points` | `sensor_msgs/msg/PointCloud2` | `ouster_ros` / Gazebo `gpu_lidar` | `lidar_odometry_node`, Perception (Chunk 3) | Sensor data (`BEST_EFFORT`, depth 5) | `lidar_mode: 512x10`; `proc_mask: IMU\|PCL` on hardware; about 3 MB a scan, so the sender needs the Fast DDS profile that `scripts/env.sh` loads; the `t` field (nanoseconds after the stamp) is used when present; never bridged to Foxglove |
| `/oak_front/rgb/image_raw` and `camera_info` (plus `/oak_rear/...`) | `sensor_msgs/msg/Image`, `CameraInfo` | OAK-D camera node / Gazebo | `apriltag_ros` | Pub: `RELIABLE`, `KEEP_LAST` depth 1; Sub: `qos_profile: default` (`RELIABLE`) | Stays local on the Jetson (`~5 Hz`, rectified `1280x720` `bgr8`); `RELIABLE` depth 1 avoids Fast DDS 64 kB UDP fragment loss on `2.76 MB` frames and matches Gazebo `ros_gz_bridge` |
| `/oak_front/apriltag/detections` | `apriltag_msgs/msg/AprilTagDetectionArray` | `apriltag_ros` | `arena_pose_node` | `RELIABLE`, `VOLATILE`, depth 10 | A sighting counts with no corrected bits, a decision margin of at least 40, and a range of 0.4 to 6 m; its position comes from `/tf` with the same stamp |
| `/lidar/odom` | `nav_msgs/msg/Odometry` | `lidar_odometry_node` | `arena_pose_node`, Nav2 (`odom_topic`) | `RELIABLE`, `VOLATILE`, depth 10 | 10 Hz; `frame_id: odom`, `child_frame_id: base_link`; starts at zero where the node starts; stamped at the end of the scan when points carry times; `twist` is the mean speed over the last scan; the same pose goes out on `/tf` |
| `/lidar/odom_ms` | `std_msgs/msg/Float64` | `lidar_odometry_node` | Diagnostics | `RELIABLE`, `VOLATILE`, depth 10 | Milliseconds spent on each scan; must stay well under 100 |
| `/odometry/global` | `nav_msgs/msg/Odometry` | `arena_pose_node` | Nav2 planner, Mission Executive, Foxglove | `RELIABLE`, `VOLATILE`, depth 10 | `frame_id: map`, `child_frame_id: base_link`; sent with `map -> odom` on `/tf`; one message for each `/lidar/odom`; silent until the tag has been seen three times, and again after LiDAR odometry restarts |

The covariance of `/odometry/global` holds the spread of the last 30 sightings plus the error of LiDAR odometry. It is large when sightings disagree. It does not show how long ago the tag was last seen, and it cannot show an error in `tag_position`. A readiness check that needs a recent sighting must watch `/oak_front/apriltag/detections` as well.

### Foxglove monitoring (within 4,000 kbps)

- Whitelist `/drive/status`, `/teleop/status`, `/mechanism_state`, `/link/kbps`, `/link/average_kbps`, `/odometry/global`, `/tf`, `/tf_static`, `/robot_description` (sent once), a read-only `visualization_msgs/msg/MarkerArray` of beacon-relative zone outlines (human display only, never fed to Nav2), and a 1 Hz throttled `/global_costmap/costmap` (~150 to 200 kbps).
- Never whitelist `/ouster/points`, raw camera images or depth clouds.
- The operator imports the layout [`config/foxglove_operator.json`](../config/foxglove_operator.json). A test fails if it names a topic that `foxglove_bridge` does not send, or a sentence that `innex_drive_bridge` or `innex_teleop` does not use. Two scripts in the layout publish each picture's age inside Foxglove only, on `/foxglove_script/front_age` and `/foxglove_script/rear_age`.

### Required sim and driver updates

- Gazebo Harmonic publishes `/ouster/imu` from a 6-axis `<sensor type="imu">` on the `os_imu` link inside `src/innex_description/urdf/sensors/ouster_os1.xacro`, bridged in `src/innex_sim/config/bridge.yaml`.
- Configure `ros-jazzy-ouster-ros` with `lidar_mode: 512x10`, `proc_mask: IMU|PCL`, and `pub_static_tf: true` (so the Ouster's factory-calibrated `os_sensor -> os_lidar` and `os_sensor -> os_imu` transforms broadcast automatically).
- Run `apriltag_ros` (not DepthAI's host-CPU AprilTag node on RVC2 Myriad X) in each camera namespace (`/oak_front`, `/oak_rear`) with `family: 36h11`, `pose_estimation_method: "pnp"`, and `max_hamming: 0`:
  - Remap `image_rect` to `rgb/image_raw`, `camera_info` to `rgb/camera_info`, and `detections` to `apriltag/detections`.
  - Match `qos_profile` to the camera publisher: use `qos_profile: default` (`RELIABLE`) with our `RELIABLE` depth-1 `innex_video` and Gazebo `ros_gz_bridge` streams (if a `BEST_EFFORT` camera publisher is attached instead, set `qos_profile: sensor_data` so DDS never fails to connect silently).
  - Assign distinct TF child frame names per camera (`beacon_tag_front` and `beacon_tag_rear`, or per-camera bundle names `beacon_bundle_front` and `beacon_bundle_rear`) via `tag.ids` and `tag.frames` (or `tag_bundles.bundle_names`) so simultaneous front and rear sightings never violate TF's single-parent tree rule by both broadcasting `tag36h11:0`.
  - Adopt a multi-tag `36h11` `tag_bundles` layout on the beacon face to eliminate single-tag planar PnP yaw flipping (AprilTag issue `#71`; Mateos 2020). Note that Ubuntu 24.04 `apt` ships `ros-jazzy-apriltag-ros` `3.4.0`, which predates upstream PR `#60` (`tag_bundles`); enabling `tag_bundles` requires building `christianrauch/apriltag_ros` from source (post-`d1a4fe7`) until a `3.5.0+` Jazzy apt release lands, or using several individual `36h11` tags in `arena_pose_node` while on apt `3.4.0`. The node uses one tag today.

### Open checks for Chunk 2

- Confirm physical beacon mount coordinates and AprilTag edge size (`INX-153`, `INX-159`), then set `tag_position` and `tag_facing` in `src/innex_localisation/config/arena_pose.yaml` and `size` in `apriltag.yaml`. Until then, every arena position is only right in the simulator.
- Run `ouster_ros` (`512x10`, `proc_mask: IMU|PCL`) + `lidar_odometry_node` + `apriltag_ros` + `arena_pose_node` + the single OAK-D pipeline (see Chunk 3) on the real Jetson Orin Nano Super and record the load (`INX-195`). So far they have run only on recordings from the simulator.
- Set the Ouster driver's `timestamp_mode` to `TIME_FROM_ROS_TIME`, so that its scans and gyro share a clock with the wheels and cameras. Check the stamps on the rover.

## Chunk 3: Perception to costmap

Perception turns raw Ouster 3D scans and front/rear OAK-D Pro stereo depth images into clean `sensor_msgs/msg/PointCloud2` streams for Nav2's built-in costmap layers. It uses one lightweight custom node (`hazard_detector`), zero custom Nav2 C++ plugins, and zero custom message types in `innex_interfaces`.

```mermaid
flowchart LR
    subgraph oak["Single OAK-D pipeline (front & rear)"]
        oak_h264["On-chip H.264"] -->|"/oak_*/video"| fox["foxglove_bridge"]
        oak_rgb["5 Hz RGB"] -->|"/oak_*/rgb/image_raw"| tag["apriltag_ros (Chunk 2)"]
        oak_d["10 Hz StereoDepth"] -->|"/oak_*/depth/image_raw"| haz
    end

    ouster["ouster_ros"] -->|"/ouster/points"| haz["hazard_detector<br/>1. Body/ladder crop<br/>2. Wall stage toggle<br/>3. 360-deg Ouster IRLS ground plane (6-axis IMU fallback)<br/>4. Boulders vs inverted craters + JPL gap"]
    ouster -->|"/ouster/imu (6-axis tilt fallback)"| haz
    js["/joint_states"] --> haz

    haz -->|"/perception/boulders<br/>(base_link, marking: true)"| vox["Nav2 voxel_layer<br/>(boulders + live walls)"]
    haz -->|"/perception/clearing/{ouster,oak_front,oak_rear}<br/>(native sensor frames, clearing: true)"| vox
    haz -->|"/perception/craters<br/>(marking: true, clearing: false)"| crat["Nav2 crater_layer<br/>(ObstacleLayer + ClearCostmapAroundPose)"]

    vox --> inf["Nav2 inflation_layer"]
    crat --> inf
```

### Single OAK-D pipeline and Gazebo depth parity

Only one process can open each USB OAK-D Pro device at a time. Extend `innex_video` into the single OAK-D camera node per device so one DepthAI v3 pipeline produces all three streams simultaneously:

- On-chip H.264 `CompressedVideo` on `/oak_{front,rear}/video` (for Foxglove).
- Low-rate undistorted colour (`~5 Hz`, `1280x720` `bgr8`, `enableUndistortion=True`) on `/oak_{front,rear}/rgb/image_raw` and `camera_info` (for `apriltag_ros` in Chunk 2).
- On-chip `StereoDepth` (`640x400`, `10 Hz`) on `/oak_{front,rear}/depth/image_raw` and `camera_info` (for `hazard_detector`).
- Hardware capture timestamps and calibration: stamp every `CompressedVideo`, `Image`, and `CameraInfo` message from DepthAI's host-synced hardware capture clock (`frame.getTimestamp()` relative to `dai.Clock.now()`, shifted onto the ROS clock, never host callback arrival time `time.time_ns()`), and populate `CameraInfo` from factory EEPROM calibration (`device.readCalibration().getCameraIntrinsics(dai.CameraBoardSocket.CAM_A, width, height)`, refined per frame with `frame.getTransformation().getIntrinsicMatrix()` when valid, with zero distortion coefficients `D` and `P = [K | 0]` for undistorted streams).

In Gazebo Harmonic, `src/innex_description/urdf/sensors/oak_d_pro.xacro` uses `<sensor type="rgbd_camera">` and `src/innex_sim/config/bridge_cameras.yaml` bridges RGB `image`, `depth_image`, and `camera_info`. Gazebo's `/points` topic stays unbridged because Gazebo Harmonic `gz-sensors` issue `#545` rotates `rgbd_camera` point clouds out of the ROS optical frame. Computing 3D points inside `hazard_detector` from `depth_image` plus `camera_info` avoids that bug and lets `hazard_detector` downsample 4 by 4 pixels before projection to save Jetson CPU.

### Hazard filtering and crater detection inside `hazard_detector`

`hazard_detector` fuses `/ouster/points` (mid-range boulders and live walls beyond the 1.80 m LiDAR ground dead zone at the fixed front-left corner mount, `0.66 m` base / `0.70 m` optical origin) with both front and rear OAK-D depth images (near-field boulders and craters for forward digging and reverse berm alignment):

1. Body and ladder crop box: removes points inside INNEX-1's chassis, fixed front-left corner Ouster mount, and 15 cm overhanging bucket ladder in `base_link`, using `/joint_states` so the crop volume adjusts when the ladder lowers.
2. Modular wall stage: controlled by one parameter (`allow_wall_obstacles`, defaulting to `true` under the provisional 4 November clarification). Live wall hits pass straight into `/perception/boulders` without hard-coding arena dimensions anywhere; if the final 2027 rulebook restricts walls, wall handling sits in one auditable stage.
3. 360-degree Ouster IRLS ground plane with 6-axis IMU fallback: levelling clouds directly from raw accelerometer readings fails during driving because wheel-paddle impacts and forward acceleration tilt distant sand into fake boulders. Instead, `hazard_detector` fits a 2-step iteratively reweighted least-squares (IRLS) plane `z = a*x + b*y + c` directly in `base_link` over the 360-degree Ouster sand ring (`1.0` to `6.0 m`), rejects slopes past `0.26` or intercepts outside `[-0.15, +0.15] m`, smooths the plane over time, and shares it with both OAK-D streams so every output point stays strictly in `base_link` without rotating clouds. A slow 6-axis gyroscope and accelerometer complementary filter (never reading IMU orientation quaternions or any magnetometer) provides a tilt fallback only when the Ouster ground plane is stale or unavailable.
4. Positive obstacles (boulders and walls): points whose plane-relative height `h = z - (a*x + b*y + c)` sits in `[+0.08 m, +1.10 m]` publish to `/perception/boulders` in `base_link`.
5. Negative obstacles (craters, two geometric rules):
   - Below-ground Z-inversion: near-field points dipping below `h < -0.055 m` (at `1.5` to `2.0 m`, the OAK-D at `0.70 m` height sees `13` to `16 cm` of a `45 cm` crater's far inner slope) are flipped to `z = +0.20 m` and published to `/perception/craters`.
   - Column gap and near-rim check (JPL / CMU negative-obstacle geometry): scanning up each column of the downsampled depth image, whenever valid sand disappears across a horizontal gap wider than `~0.25 m` and returns farther away, check the near edge height right before the gap. If the near edge sits above ground (`h > +0.055 m`), it is a boulder shadow and ignored here; if the near edge sits flat at the ground plane, drop virtual crater points across the gap onto `/perception/craters`.

References for the crater geometry: Matthies and Rankin (NASA JPL, 1998/2007, negative-obstacle gap and upslope detection), Heckman et al. (CMU, IROS 2007, occlusion-edge labelling to separate boulder shadows from negative obstacles), and Purdue Lunabotics 2026 (crater point Z-inversion into standard Nav2 costmap layers).

### Separating boulder and crater clearing in Nav2

Nav2 uses two built-in `nav2_costmap_2d` layers with `track_unknown_space: true` (keeping `free`, `hazard` and `unknown` distinct):

- `voxel_layer` (`nav2_costmap_2d::VoxelLayer`) marks boulders and live walls from `/perception/boulders` (`marking: true, clearing: false`, `frame_id: base_link`) and clears temporary digging dust using three per-sensor clearing topics: `/perception/clearing/ouster`, `/perception/clearing/oak_front`, and `/perception/clearing/oak_rear` (`marking: false, clearing: true`). Each clearing cloud stays stamped in its own sensor frame (`os_sensor`, `oak_front_rgb_camera_optical_frame`, or `oak_rear_rgb_camera_optical_frame`) so Nav2 raytraces from each physical sensor origin rather than `z = 0` in `base_link`, and so the three sensors do not overwrite one another under `observation_persistence: 0`.
- `crater_layer` (`nav2_costmap_2d::ObstacleLayer`) marks inverted crater points from `/perception/craters` with `marking: true, clearing: false` and performs no continuous raytrace clearing. Because Nav2's `ObstacleLayer::raytraceFreespace` clears every costmap cell along the 2D line from the sensor origin to a clearing endpoint, clearing against flat-sand points beyond a crater erases the crater sitting in between. To recover from stale or false crater marks around a blocked pose without wiping the rest of the pit, use Nav2 Jazzy's `ClearCostmapAroundPose` recovery (`global_costmap/clear_around_pose_global_costmap`, Nav2 PR `#5309` / Jazzy backport `#5318`). If continuous crater clearing is ever added later, emit only column-monotone prefix flat-sand points that stop strictly before the first gap or drop in each depth-image column.

### Topics

| Interface | ROS type | Producer | Consumer | QoS | Notes |
|---|---|---|---|---|---|
| `/oak_front/depth/image_raw` and `camera_info` (plus `/oak_rear/...`) | `sensor_msgs/msg/Image`, `CameraInfo` | OAK-D camera node / Gazebo `rgbd_camera` | `hazard_detector` | Sensor data (`BEST_EFFORT`, depth 5) | Optical frame; `16UC1` (mm) or `32FC1` (m); never bridge Gazebo `/points` |
| `/perception/boulders` | `sensor_msgs/msg/PointCloud2` | `hazard_detector` | Nav2 `voxel_layer` (`marking: true, clearing: false`) | Sensor data (`BEST_EFFORT`, depth 5) | `frame_id: base_link`; body/ladder cropped; positive obstacles + live walls |
| `/perception/clearing/ouster` | `sensor_msgs/msg/PointCloud2` | `hazard_detector` | Nav2 `voxel_layer` (`marking: false, clearing: true`) | Sensor data (`BEST_EFFORT`, depth 5) | `frame_id: os_sensor`; downsampled Ouster ground rays to clear temporary dust |
| `/perception/clearing/oak_front` | `sensor_msgs/msg/PointCloud2` | `hazard_detector` | Nav2 `voxel_layer` (`marking: false, clearing: true`) | Sensor data (`BEST_EFFORT`, depth 5) | `frame_id: oak_front_rgb_camera_optical_frame`; downsampled front OAK-D ground rays |
| `/perception/clearing/oak_rear` | `sensor_msgs/msg/PointCloud2` | `hazard_detector` | Nav2 `voxel_layer` (`marking: false, clearing: true`) | Sensor data (`BEST_EFFORT`, depth 5) | `frame_id: oak_rear_rgb_camera_optical_frame`; downsampled rear OAK-D ground rays |
| `/perception/craters` | `sensor_msgs/msg/PointCloud2` | `hazard_detector` | Nav2 `crater_layer` (`marking: true, clearing: false`) | Sensor data (`BEST_EFFORT`, depth 5) | Below-ground points inverted to `z = +0.20 m` plus flat-rim gap detections; cleared only via `ClearCostmapAroundPose` recovery |

### Open checks for Chunk 3

- Tune `ground_z + 0.10 m` (boulders), `ground_z - 0.08 m` (craters) and `0.25 m` (column gap width) in `innex_sim` first, then calibrate on real loose sand with the assembled OAK-D mount pitch.
- Verify simultaneous H.264 + 5 Hz RGB + 400p 10 Hz `StereoDepth` USB throughput and Jetson CPU load with both physical OAK-D Pro units plugged in (`INX-195`).

## Chunk 4: Navigation and mission executive

Navigation uses `ros-jazzy-navigation2` with zero custom C++ plugins, and mission orchestration uses one ~150-line Python node (`mission_executive`) built on `ros-jazzy-nav2-simple-commander` (`BasicNavigator`) and standard `rclpy` Action clients. It adds zero custom types to `innex_interfaces`.

### Nav2 configuration choices

- Footprint: define INNEX-1's exact rectangular polygon in `global_costmap` and `local_costmap` (chassis length `1.21 m` plus `0.15 m` front bucket ladder and `0.675 m` track width, plus small padding) rather than a circular `robot_radius`.
- Mapless global costmap: omit `static_layer` and run `global_costmap` with `global_frame: map`, `robot_base_frame: base_link`, `rolling_window: true`, `track_unknown_space: true`, `resolution: 0.05` and a generic `14 m` by `14 m` window. This covers the entire arena from any corner without hard-coding pit dimensions.
- Costmap plugins: `["voxel_layer", "crater_layer", "inflation_layer"]` wired to the three Chunk 3 topics (`/perception/boulders`, `/perception/clearing`, `/perception/craters`).
- Planner: `nav2_smac_planner::SmacPlannerHybrid` with `motion_model_for_search: "REEDS_SHEPP"`, `allow_unknown: true`, and a low `reverse_penalty` (around `1.1`) so reversing across the obstacle zone to dump is preferred over high-slip 180-degree spot turns.
- Controller and recoveries: `nav2_regulated_pure_pursuit_controller::RegulatedPurePursuitController` with `allow_reversing: true`, `use_rotate_to_heading: true` (supported alongside reversing from Nav2 Jazzy PR `#4140`), and `use_cancel_deceleration: true` (Nav2 Jazzy PR `#4441`), paired with Nav2's built-in `behavior_server` recoveries (`ClearCostmapAroundPose`, short backup, wait) under strict retry and time limits.
- Speed and position: set `odom_topic: /lidar/odom` on every Nav2 server that has it. The controller limits each turn command from the speed on that topic, so an empty `twist` makes turns on the spot crawl. 10 Hz is enough at our speeds: see [Localisation](system/localisation.md#how-often-nav2-gets-a-position).
- Stamped velocity: set `enable_stamped_cmd_vel: true` explicitly on `controller_server`, `behavior_server` and `velocity_smoother` (Nav2 Jazzy defaults to `false`), and remap `velocity_smoother`'s output to `/cmd_vel/nav` so Nav2 is the sole publisher on that topic. Leave `collision_monitor` off initially and enable it in YAML later only if field tests call for a near-field stop polygon.

### Mission executive (`mission_executive`)

```mermaid
flowchart TD
    start["Laptop launcher: Start Full Autonomy<br/>(/autonomy_mode = true, /mission/start)"] --> ready["CHECK_READINESS<br/>(TF fresh, covariance ok, sensors live, no E-stop)"]
    ready -->|fail| fail["FAILED<br/>(stop and report on /mission/stage)"]
    ready -->|pass| dig_nav["TRAVEL_TO_DIG<br/>(NavigateToPose, 2-3 fallback entry poses)"]
    dig_nav --> dig["EXCAVATE<br/>(/excavate Action -> ladder_at_up)"]
    dig --> ret["RETURN_TO_BERM<br/>(NavigateToPose, Reeds-Shepp reverse)"]
    ret --> dump["DUMP<br/>(/dump Action: open, vibrate, close)"]
    dump --> decide{"Time and energy favour<br/>another cycle?"}
    decide -->|yes| dig_nav
    decide -->|no| done["DONE<br/>(stop safely)"]

    abort["Laptop launcher: ABORT / TELEOP<br/>(/autonomy_mode = false)"] -.->|"cancelTask() + cancel Actions"| fail
```

- Readiness check before moving: verifies `map -> odom -> base_link` TF is fresh, `/odometry/global` covariance is below threshold, `/ouster/points` and OAK-D depth are active, `/autonomy_mode` is `true`, and `estop_latched` is `false`.
- Excavation resilience: stores two to three beacon-relative candidate entry poses across the excavation zone so a random boulder sitting on the first coordinate does not fail the run.
- Abort handling: polls `/autonomy_mode` on every tick; when the operator clicks `ABORT / TELEOP` in the laptop launcher, `mission_executive` immediately calls `cancelTask()` on Nav2 and cancels any active `/excavate` or `/dump` goal.
- Cycle stopping check: tracks elapsed run time and completed cycles (minimum two full cycles for the 600-point full-autonomy tier) so the rover stops cleanly instead of starting a slow extra pass that hurts the mass and energy scoring denominators.

### Topics, services and Actions

| Interface | ROS type | Producer | Consumer | QoS | Notes |
|---|---|---|---|---|---|
| `/navigate_to_pose` (Action) | `nav2_msgs/action/NavigateToPose` | `mission_executive` | Nav2 `bt_navigator` | Standard Action QoS | Beacon-anchored poses in `map` frame |
| `/cmd_vel/nav` | `geometry_msgs/msg/TwistStamped` | Nav2 `velocity_smoother` | `command_mux` | Pub: `RELIABLE`, depth 1 | `enable_stamped_cmd_vel: true` across Nav2; sole publisher on this topic |
| `/cmd_vel/excavate` | `geometry_msgs/msg/TwistStamped` | `mechanism_actions` (`/excavate`) | `command_mux` | Pub: `RELIABLE`, depth 1 | Sole publisher for the slow moves of `/excavate`; arbitrated by `command_mux` |
| `/excavate` and `/dump` (Actions) | `innex_interfaces/action/Excavate`, `Dump` | `mission_executive` / laptop launcher | `mechanism_actions` | Standard Action QoS | Shared directly with Chunk 1 |
| `/mission/start` (Service) | `std_srvs/srv/Trigger` | Laptop launcher GUI (`Start Full Autonomy`) | `mission_executive` | Default service QoS | Starts the cycle once `/autonomy_mode` is `true` |
| `/mission/stage` | `std_msgs/msg/String` | `mission_executive` | Foxglove (read-only) | `RELIABLE`, `TRANSIENT_LOCAL`, depth 1 | Active stage and transition or failure reason |
| `/global_costmap/costmap` | `nav_msgs/msg/OccupancyGrid` | Nav2 `global_costmap` | Foxglove (read-only) | `RELIABLE`, `TRANSIENT_LOCAL`, depth 1 | `publish_frequency: 1.0` (~150 to 200 kbps) |

### Open checks for Chunk 4

- Calibrate the exact rectangular `footprint` polygon once the bucket ladder CAD is added to `innex_1.urdf.xacro`, and tune `inflation_radius` and `cost_scaling_factor` in `innex_sim`.
- Tune `SmacPlannerHybrid` `minimum_turning_radius` and `reverse_penalty` in `innex_sim` so reversing works cleanly while still allowing start-zone manoeuvring inside 2 m by 2 m.
- Set the cycle-continuation time and energy cutoff in `mission_executive` once real cycle durations and Wh per cycle are measured and the final 2027 scoring multipliers publish.

## Failure modes and degraded behaviour

Each pod package launches independently behind a plain boolean argument in `innex_bringup`, with zero startup readiness orchestrators. Only safety-critical drive stop paths (`cmd_vel_watchdog`, `innex_drive_bridge`) carry `on_exit="shutdown"`, so a fault in a camera, video relay, teleop node, or autonomy node never collapses the drive stack.

| Fault | Affected path | Expected degraded behaviour |
|---|---|---|
| Front or rear OAK-D drops | Video relay, AprilTag, near-field depth | Remaining camera and Ouster stay live; teleop driving and watchdogs stay active without shutting down bringup |
| Ouster LiDAR drops | `lidar_odometry_node`, mid-range perception | `/lidar/odom` and `/odometry/global` stop. There is no fallback to the wheels, so `mission_executive` must treat a silent topic as lost and abort the leg |
| AprilTag unseen across the far end of the pit | `arena_pose_node` | LiDAR odometry carries the position. New sightings correct it over about 4 s once the tag is back in view. The covariance does not show how long the tag has been out of view |
| LiDAR odometry restarts in a run | `arena_pose_node` | It drops its old sightings, and `/odometry/global` stops until the tag has been seen three more times |
| Wi-Fi drops during teleop | Laptop to Jetson `/cmd_vel` | `innex_drive_bridge` `500 ms` steady-clock watchdog commands zero wheels and latches `timed_out` until an explicit zero `/cmd_vel` re-arms motion; the mechanisms stop the same way on their own 500 ms timer; `BEST_EFFORT` depth-1 discards stale packets on reconnect. The gamepad rumbles while the driver holds LB |
| Teensy USB unplugged or missing at start | USB serial `DR` frames | Teensy disarms. `innex_drive_bridge` stays running, tries the port every `0.5 s`, and needs a zero `/cmd_vel` and a neutral `/mechanism_cmd` after it reconnects. A Teensy powered by USB restarts and also needs Start |
| Wi-Fi drops during hands-free autonomy | Laptop Foxglove and launcher | Autonomy continues onboard the Jetson because Foxglove is read-only and no laptop heartbeat is required during hands-free execution |
| Jetson freezes or `innex_drive_bridge` exits | USB serial `DR` frames | Teensy `DriveCore` `250 ms` watchdog disarms and zeroes motors, backed by the Sabertooth `200 ms` hardware UART serial timeout. If the bridge exits, the launch stops and the [`innex-rover` service](jetson.md#start-the-rover-at-boot) starts every program again. The rover then needs a zero command before it moves |
| Teensy firmware stops responding | Teensy `loop()` | WDOG3 resets the Teensy after 250 ms. It starts latched, so nothing moves until Start |
| Physical red E-stop pressed and released | Motor power bus | Motor bus drops immediately; `DriveCore` latches `estop_latched = true` and refuses motion until motor power has been steady for 1 s and a fresh press of Start arrives with every target zero |
| Digging dust or false crater marks block a goal | Nav2 `voxel_layer` and `crater_layer` | `/perception/clearing` raytraces temporary dust out of `voxel_layer`; `ClearCostmapAroundPose` clears local stale marks in `crater_layer` under strict retry limits before reporting `FAILED` |
| High wheel slip or stalled bucket ladder | Drive traction or `/excavate` Action | LiDAR odometry and the gyro prevent wheel-only heading drift; `/excavate` monitors `chain_stalled` and `max_duration_s`, retracts clear to `ladder_at_up`, and returns `stalled` or `timeout` |

## Full-stack footprint summary

Across all four chunks, the entire teleop and autonomy stack requires:

- Four small custom files in `innex_interfaces`: `MechanismCommand.msg`, `MechanismState.msg`, `Excavate.action`, `Dump.action`.
- Seven small custom ROS 2 nodes alongside `innex_drive_bridge` and `innex_video`: `teleop`, `command_mux`, `mechanism_actions`, `lidar_odometry_node`, `arena_pose_node`, `hazard_detector`, `mission_executive` (plus the four-button laptop launcher and `sim_mechanism_bridge` in Gazebo).
- Standard Ubuntu 24.04 ROS 2 Jazzy packages for everything else (`ouster_ros`, `apriltag_ros`, `navigation2`, `nav2_simple_commander`, `foxglove_bridge`, `joy`), plus the `small_gicp` Python package from PyPI.
