# Software interfaces

This reference records the agreed ROS 2 topics, services, Actions, coordinate frames, and hardware packet formats across INNEX-1. The architecture is organised into four implementation chunks so subsystems can be built and verified independently against ROS 2 Jazzy and Gazebo Harmonic.

| Chunk | Scope | Subsystem guide | Implementation status |
| --- | --- | --- | --- |
| Chunk 1 | Teleop mux, drive bridge (`DR` v1 -> v2), mechanism Actions | [Teleop and rover control](system/teleop-and-control.md) | `innex_teleop`, `innex_drive_bridge` (`DR` v1), and `teensy_drive` built; `command_mux`, `mechanism_actions`, and `DR` v2 planned |
| Chunk 2 | Ouster IMU/LiDAR, `kiss_icp`, `apriltag_ros`, dual EKF | [Localisation](system/localisation.md) | Agreed design; Ouster and OAK-D hardware drivers in progress |
| Chunk 3 | Single OAK-D pipeline, `hazard_detector`, boulder and crater costmap layers | [Sensors](system/sensors.md), [Perception](system/perception.md) | `innex_video` H.264 built; depth and `hazard_detector` planned |
| Chunk 4 | Nav2 (`SmacPlannerHybrid` + RPP) and `mission_executive` | [Navigation and mission](system/navigation-and-mission.md) | Agreed design |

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
            tag["apriltag_ros +<br/>beacon_pose_node"]
            kiss["kiss_icp"]
            ekfs["ekf_local + ekf_global<br/>(map -> odom -> base_link)"]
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
    bridge -->|"/wheel/odom"| ekfs
    bridge -->|"/mechanism_state"| mech
    ouster -->|"/ouster/imu"| ekfs
    ouster -->|"/ouster/points"| kiss
    ouster -->|"/ouster/points, /ouster/imu"| haz
    kiss -->|"/lidar/odom"| ekfs
    oak -->|"5 Hz RGB"| tag
    tag -->|"/localisation/beacon_pose"| ekfs
    oak -->|"10 Hz depth"| haz
    ekfs -->|"TF + /odometry/*"| nav
    haz -->|"/perception/*"| nav
    nav -->|"/cmd_vel/auto"| mux
    miss -->|"/navigate_to_pose"| nav
    miss -->|"/excavate, /dump"| mech
    mech -->|"/mechanism_cmd/auto"| mux
    oak -->|"H.264 video"| fb
    ekfs -->|"/odometry/global, /tf"| fb
    nav -->|"1 Hz costmap"| fb
    miss -->|"/mission/stage"| fb
    fb -->|"WebSocket (Wi-Fi)"| fox
```

## Chunk 1: Platform, control and mechanisms

This boundary connects teleop and autonomy to the physical rover (`innex_drive_bridge` and `teensy_drive`) and to Gazebo Harmonic (`innex_sim`). Everything above this boundary uses identical topics, frames and QoS profiles in simulation and on hardware.

### Command path and mode switching

```mermaid
flowchart LR
    teleop["innex_teleop"] -->|"/cmd_vel/teleop"| mux["command_mux<br/>(autonomy_mode: false/true)"]
    auto_vel["Nav2 / Excavate"] -->|"/cmd_vel/auto"| mux
    teleop_m["Manual mechanism teleop"] -->|"/mechanism_cmd/teleop"| mux
    actions["mechanism_actions<br/>(/excavate, /dump)"] -->|"/mechanism_cmd/auto"| mux
    launcher["Laptop launcher"] -->|"/autonomy_mode (SetBool)"| mux

    mux -->|"/cmd_vel"| bridge["innex_drive_bridge<br/>(or cmd_vel_watchdog in sim)"]
    mux -->|"/mechanism_cmd"| bridge
    mux -.->|"/autonomy_mode (latched Bool)"| actions

    bridge <-->|"DR v2 / ST v2 (50 Hz USB)"| teensy["Teensy 4.1 DriveCore<br/>(250 ms watchdog + E-stop latch)"]
    bridge -->|"/wheel/odom"| loc["Chunk 2: Localisation"]
    bridge -->|"/mechanism_state"| actions
```

`command_mux` is a single ~60-line node on the Jetson with one boolean state, `autonomy_mode`, which starts `false` (teleop). It has no external dependencies on separate safety or status nodes.

- When `autonomy_mode` is `false`, `command_mux` forwards `/cmd_vel/teleop` to `/cmd_vel` and `/mechanism_cmd/teleop` to `/mechanism_cmd`, and ignores both `auto` topics.
- When `autonomy_mode` is `true`, `command_mux` forwards `/cmd_vel/auto` to `/cmd_vel` and `/mechanism_cmd/auto` to `/mechanism_cmd`, and ignores both `teleop` topics to enforce [Hands-free rules](rules.md#hands-free-rules).
- On every transition of `autonomy_mode`, `command_mux` immediately publishes a zero `TwistStamped` on `/cmd_vel` and a zero `MechanismCommand` on `/mechanism_cmd`.
- During pure teleop development (before any autonomy node publishes), `innex_teleop` can continue publishing directly to `/cmd_vel`; `command_mux` slots in once a second publisher exists.

`command_mux` is the sole publisher on `/cmd_vel` and `/mechanism_cmd` whenever autonomy is enabled (`ros2 topic info /cmd_vel -v` reports one publisher).

### Topics and services

| Interface | ROS type | Producer | Consumer | QoS | Notes |
|---|---|---|---|---|---|
| `/cmd_vel/teleop` | `geometry_msgs/msg/TwistStamped` | `innex_teleop` | `command_mux` | Pub: `RELIABLE`, depth 10; Sub: `BEST_EFFORT`, depth 1 | `frame_id: base_link`; silent when LB is released |
| `/cmd_vel/auto` | `geometry_msgs/msg/TwistStamped` | Nav2, `Excavate` | `command_mux` | Pub: `RELIABLE`, depth 1; Sub: `BEST_EFFORT`, depth 1 | `frame_id: base_link`; Nav2 sets `enable_stamped_cmd_vel: true` |
| `/cmd_vel` | `geometry_msgs/msg/TwistStamped` | `command_mux` | `innex_drive_bridge` / `cmd_vel_watchdog` | Pub: `RELIABLE`, depth 1; Sub: `BEST_EFFORT`, depth 1 | 500 ms steady-clock watchdog on subscriber |
| `/mechanism_cmd/teleop` | `innex_interfaces/msg/MechanismCommand` | Manual mechanism teleop | `command_mux` | Sub: `BEST_EFFORT`, depth 1 | Streamed at 20 to 50 Hz while enable button is held |
| `/mechanism_cmd/auto` | `innex_interfaces/msg/MechanismCommand` | `mechanism_actions` | `command_mux` | Sub: `BEST_EFFORT`, depth 1 | Streamed at 20 to 50 Hz while an Action runs |
| `/mechanism_cmd` | `innex_interfaces/msg/MechanismCommand` | `command_mux` | `innex_drive_bridge` / `sim_mechanism_bridge` | Pub: `RELIABLE`, depth 1; Sub: `BEST_EFFORT`, depth 1 | Silence for 500 ms stops every actuator where it sits |
| `/autonomy_mode` (service) | `std_srvs/srv/SetBool` | Laptop launcher GUI / CLI | `command_mux` | Default service QoS | `true` enables hands-free; `false` cuts off autonomy and returns to teleop |
| `/autonomy_mode` (topic) | `std_msgs/msg/Bool` | `command_mux` | `mechanism_actions`, `mission_executive`, Foxglove | `RELIABLE`, `TRANSIENT_LOCAL`, depth 1 | Latched mode state; active Actions and Nav2 abort when this flips to `false` |
| `/mechanism_state` | `innex_interfaces/msg/MechanismState` | `innex_drive_bridge` / `sim_mechanism_bridge` | `mechanism_actions`, `mission_executive`, Foxglove | `RELIABLE`, `VOLATILE`, depth 10 | Limit switches, `teensy_armed`, `estop_latched`, optional ladder position and chain stall flag |
| `/wheel/odom` | `nav_msgs/msg/Odometry` | `innex_drive_bridge` / Gazebo `DiffDrive` | Local EKF (Chunk 2) | `RELIABLE`, `VOLATILE`, depth 10 | `frame_id: odom`, `child_frame_id: base_link`; `publish_tf: false` once EKF runs |
| `/joint_states` | `sensor_msgs/msg/JointState` | `innex_drive_bridge` / Gazebo `JointStatePublisher` | `robot_state_publisher` | `RELIABLE`, `VOLATILE`, depth 10 | Wheel, bucket ladder, dump bed and dump door joint positions |

### Custom types (`innex_interfaces`)

Keep `innex_interfaces` to four small files for Chunk 1:

```text
# MechanismCommand.msg
# Signed normalised commands in [-1.0, 1.0]; 0.0 stops the actuator.
std_msgs/Header header
float32 ladder_lift     # negative lowers, positive raises
float32 ladder_chain    # positive digs, 0.0 stops
float32 dump_bed        # positive raises, negative lowers
float32 dump_door       # positive opens, negative closes
```

```text
# MechanismState.msg
std_msgs/Header header
bool teensy_armed
bool motor_power_ok
bool estop_latched
bool ladder_at_up
bool ladder_at_down
bool chain_stalled
bool bed_at_down
bool bed_at_up
bool door_at_closed
bool door_at_open
float32 ladder_position   # 0.0 stowed to 1.0 lowered; NaN if limit switches only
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
float32 hold_duration_s
float32 max_duration_s
bool enable_vibration
---
bool success
string reason            # completed, timeout, canceled, estop
float32 elapsed_s
---
uint8 STAGE_OPENING_DOOR=0
uint8 STAGE_RAISING_BED=1
uint8 STAGE_HOLDING=2
uint8 STAGE_LOWERING_BED=3
uint8 STAGE_CLOSING_DOOR=4
uint8 stage
float32 elapsed_s
```

Action invariants:

- One node (`mechanism_actions`) serves both `/excavate` and `/dump`, watches `/autonomy_mode`, and aborts cleanly if `autonomy_mode` flips to `false` or `estop_latched` becomes `true`.
- `/excavate` runs the chain only when `ladder_at_down` is true and returns `success = true` only after `ladder_at_up` is true (required by UK Lunabotics hands-free excavation rules).
- `/dump` follows the five-step sequence (open door, raise bed, hold, lower bed, close door) with per-stage timeouts.
- Both Actions accept cancellation immediately (`CancelResponse.ACCEPT`) and zero all mechanism outputs within one 20 Hz tick.

### Teensy serial protocol v2 (50 Hz bidirectional)

Retains every `DriveCore` safety rule from v1 (explicit all-zero arming frame, advancing `uint32` sequence, 250 ms timeout, CRC-16/CCITT-FALSE, sliding-window resync) and extends both directions with fixed-size little-endian frames.

Jetson to Teensy (`DR` v2, 30 bytes):

| Offset | Size | Field | Meaning |
|---|---|---|---|
| 0 | 2 | Magic | ASCII `DR` (`0x44 0x52`) |
| 2 | 1 | Version | `2` |
| 3 | 1 | Flags | Bit 0: `rearm_ack` (clears `estop_latched` only when all targets are zero and `motor_power_ok` is true) |
| 4 | 4 | `seq` | Advancing `uint32` sequence number |
| 8 | 4 | `left_mrad_s` | Signed `int32` left wheel target |
| 12 | 4 | `right_mrad_s` | Signed `int32` right wheel target |
| 16 | 2 | `ladder_lift_cmd` | Signed `int16` (`-1000` to `1000`) |
| 18 | 2 | `ladder_chain_cmd` | Signed `int16` (`-1000` to `1000`) |
| 20 | 2 | `dump_bed_cmd` | Signed `int16` (`-1000` to `1000`) |
| 22 | 2 | `dump_door_cmd` | Signed `int16` (`-1000` to `1000`) |
| 24 | 4 | Reserved | `0` (available for vibration motor if fitted) |
| 28 | 2 | `crc16` | CRC-16/CCITT-FALSE over bytes 0 to 27 |

Teensy to Jetson (`ST` v2, 26 bytes):

| Offset | Size | Field | Meaning |
|---|---|---|---|
| 0 | 2 | Magic | ASCII `ST` (`0x53 0x54`) |
| 2 | 1 | Version | `2` |
| 3 | 1 | Status flags | Bit 0: `armed`; Bit 1: `motor_power_ok`; Bit 2: `estop_latched`; Bit 3: `timeout_fault`; Bit 4: `chain_stalled` |
| 4 | 4 | `ack_seq` | Last accepted Jetson `seq` |
| 8 | 4 | `enc_left_ticks` | Signed `int32` cumulative left wheel ticks |
| 12 | 4 | `enc_right_ticks` | Signed `int32` cumulative right wheel ticks |
| 16 | 2 | `limit_switches` | Bitmask: `ladder_up`, `ladder_down`, `bed_down`, `bed_up`, `door_closed`, `door_open` |
| 18 | 2 | `ladder_pos_mrad` | `uint16` (`0` to `1000`, or `0xFFFF` if unmeasured) |
| 20 | 2 | `chain_current_ma` | `uint16` mA (`0xFFFF` if unmeasured) |
| 22 | 2 | `fault_code` | Non-zero enum on CRC, range or driver fault |
| 24 | 2 | `crc16` | CRC-16/CCITT-FALSE over bytes 0 to 23 |

Firmware hardware rules:

- Drive all three Sabertooth 2x32 boards over one Teensy hardware UART TX in Packet Serial mode (addresses 128, 129, 130). Resend Command 14 (200 ms serial timeout) whenever `motor_power_ok` transitions from false to true, because Command 14 does not persist across power cycles.
- Detect motor-bus power loss on the Teensy (`motor_power_ok == false`), latch `estop_latched = true` in `DriveCore`, and refuse non-zero targets after E-stop release until `motor_power_ok` is true and an all-zero frame with `rearm_ack` arrives (see [E-stop](rules.md#e-stop)).

### Simulation parity (`innex_sim`)

- Bridge Gazebo `DiffDrive` odometry to `/wheel/odom`, and gate Gazebo's `/model/innex_1/tf` bridge behind a launch argument (`publish_sim_odom_tf`, `true` for teleop-only tests and `false` whenever `ekf_node` runs).
- Actuate the ladder lift, dump bed and dump door joints in Gazebo Harmonic with `gz::sim::systems::JointPositionController` (`<use_velocity_commands>true</use_velocity_commands>` and `<cmd_max>`), bridged via `ros_gz_bridge` (`std_msgs/msg/Float64` <-> `gz.msgs.Double`).
- Run `sim_mechanism_bridge` with the same 500 ms steady-clock watchdog as `cmd_vel_watchdog`: integrate active `/mechanism_cmd` into bounded joint position targets, hold position on zero or timeout, and publish `/mechanism_state` from `/joint_states`.

### Operator laptop launcher

Keep Foxglove strictly read-only (`client_topic_whitelist`, `service_whitelist` and `param_whitelist` set to `['(?!)']`). Run a separate four-button launcher window on the mission control laptop (`Start Excavate`, `Start Dump`, `Start Full Autonomy`, `ABORT / TELEOP`) that calls `/autonomy_mode` and triggers or cancels Actions outside the hands-free window.

### Open hardware checks before coding Teensy v2

- Confirm how many of the six Gimson motor encoders wire into Teensy 4.1's four hardware `QuadEncoder` channels, and record ticks per wheel revolution (`INX-170`).
- Confirm motor controllers and limit-switch/sensor feedback for the bucket ladder BLDC, ladder lift, dump bed and dump door.
- Confirm the switched motor-bus sense pin on Teensy (`motor_power_ok`) downstream of the red E-stop.
- Update `kPrototypeLimitMrad` from the block test (`INX-142`).

## Chunk 2: Localisation

Localisation combines wheel forward speed, the Ouster 6-axis gyroscope, LiDAR odometry and AprilTag beacon fixes into the REP 105 transform chain (`map -> odom -> base_link`). It uses three Ubuntu 24.04 `apt` packages (`ros-jazzy-ouster-ros`, `ros-jazzy-apriltag-ros`, `ros-jazzy-robot-localization`), `PRBonn/kiss-icp` for LiDAR odometry, and one ~80-line custom Python node (`beacon_pose_node`). It adds zero custom types to `innex_interfaces`.

### Architecture and transform ownership

```mermaid
flowchart LR
    wheel["innex_drive_bridge / Gazebo"] -->|"/wheel/odom (vx)"| ekf_l["ekf_local<br/>(world_frame: odom, 2D)"]
    wheel -->|"/wheel/odom (vx)"| ekf_g["ekf_global<br/>(world_frame: map, 2D)"]
    imu["ouster_ros / Gazebo IMU"] -->|"/ouster/imu (vyaw, 6-axis)"| ekf_l
    imu -->|"/ouster/imu (vyaw, 6-axis)"| ekf_g
    ouster["ouster_ros (512x10)"] -->|"/ouster/points"| kiss["kiss_icp<br/>(max_range: 10 m, voxel 0.15-0.25 m)"]
    kiss -->|"/lidar/odom (odom1)"| ekf_l
    kiss -->|"/lidar/odom (odom1)"| ekf_g

    oak["OAK-D front & rear<br/>(5 Hz RGB + CameraInfo)"] --> tag["apriltag_ros<br/>(36h11, PnP)"]
    tag --> beacon["beacon_pose_node<br/>(distance/angle covariance)"]
    beacon -->|"/localisation/beacon_pose"| ekf_g

    ekf_l -->|"TF: odom -> base_link<br/>/odometry/local"| nav["Chunk 4: Nav2 controller"]
    ekf_g -->|"TF: map -> odom<br/>/odometry/global"| plan["Chunk 4: Nav2 planner & Mission"]
```

- `ekf_local` (`robot_localization` `ekf_node`, `world_frame: odom`, `two_d_mode: true`) is the sole publisher of `odom -> base_link` on `/tf`. It fuses continuous velocity inputs only (`vx` from `/wheel/odom`, `vyaw` from `/ouster/imu`, and `/lidar/odom` from `kiss_icp`), so local steering past obstacles never jumps.
- `ekf_global` (`robot_localization` `ekf_node`, `world_frame: map`, `two_d_mode: true`) is the sole publisher of `map -> odom` on `/tf`. It fuses the same continuous inputs plus `/localisation/beacon_pose` (`x`, `y`, `yaw`), smoothing out camera jitter on AprilTag sightings and coasting on local motion whenever the beacon is out of view.
- `ekf_global` sets `initial_estimate_covariance` high (for example `10.0` on `x`, `y` and `yaw`) instead of `robot_localization`'s `1e-9` default. The first clean beacon sighting snaps `map -> odom` to the random start-zone pose immediately, and downstream readiness checks tell whether the rover is localised by checking covariance on `/odometry/global`.
- `kiss_icp` runs as a first-class `odom1` input on `/lidar/odom` with `publish_odom_tf: false`, `max_range: 10.0` and a `0.15` to `0.25 m` voxel size to keep CPU use low on the 25 W Jetson Orin Nano Super. Keeping it as `odom1` inside the EKF preserves a live fallback on wheels and gyroscope if digging dust blinds the LiDAR or if wall rules change.

### Topics and frames

| Interface | ROS type | Producer | Consumer | QoS | Notes |
|---|---|---|---|---|---|
| `/ouster/imu` | `sensor_msgs/msg/Imu` | `ouster_ros` / Gazebo IMU | `ekf_local`, `ekf_global`, `hazard_detector` | Sensor data (`BEST_EFFORT`, depth 5) | `frame_id: os_imu`; 6-axis only (`vyaw` fused in EKF; gravity roll/pitch used for cloud levelling; no magnetometer) |
| `/ouster/points` | `sensor_msgs/msg/PointCloud2` | `ouster_ros` / Gazebo `gpu_lidar` | `kiss_icp`, Perception (Chunk 3) | Sensor data (`BEST_EFFORT`, depth 5) | `lidar_mode: 512x10`; `proc_mask: IMU\|PCL` on hardware; never bridged to Foxglove |
| `/oak_front/rgb/image_raw` and `camera_info` (plus `/oak_rear/...`) | `sensor_msgs/msg/Image`, `CameraInfo` | OAK-D camera node / Gazebo | `apriltag_ros` | Sensor data (`BEST_EFFORT`, depth 5) | Stays local on the Jetson; low rate (for example 5 Hz) suffices for beacon fixes |
| `/localisation/beacon_pose` | `geometry_msgs/msg/PoseWithCovarianceStamped` | `beacon_pose_node` | `ekf_global` | `RELIABLE`, `VOLATILE`, depth 5 | `frame_id: map`; rejects `hamming > 0` or steep viewing angles; scales covariance with distance |
| `/lidar/odom` | `nav_msgs/msg/Odometry` | `kiss_icp` | `ekf_local`, `ekf_global` (`odom1`) | `RELIABLE`, `VOLATILE`, depth 10 | `publish_odom_tf: false`; cropped to 10 m and voxel-downsampled |
| `/odometry/local` | `nav_msgs/msg/Odometry` | `ekf_local` | Nav2 local controller, diagnostics | `RELIABLE`, `VOLATILE`, depth 10 | `frame_id: odom`, `child_frame_id: base_link` |
| `/odometry/global` | `nav_msgs/msg/Odometry` | `ekf_global` | Nav2 planner, Mission Executive, Foxglove | `RELIABLE`, `VOLATILE`, depth 10 | `frame_id: map`, `child_frame_id: base_link`; covariance reports localisation readiness |

### Foxglove monitoring (within 4,000 kbps)

- Whitelist `/odometry/global`, `/tf`, `/tf_static`, `/robot_description` (sent once), a read-only `visualization_msgs/msg/MarkerArray` of beacon-relative zone outlines (human display only, never fed to Nav2), and a 1 Hz throttled `/global_costmap/costmap` (~150 to 200 kbps).
- Never whitelist `/ouster/points`, raw camera images or depth clouds.

### Required sim and driver updates

- Add a Gazebo Harmonic `<sensor type="imu">` on an `os_imu` link inside `src/innex_description/urdf/sensors/ouster_os1.xacro`, and bridge `/ouster/imu` in `src/innex_sim/config/bridge.yaml`.
- Configure `ros-jazzy-ouster-ros` with `lidar_mode: 512x10`, `proc_mask: IMU|PCL`, and `pub_static_tf: true` (so the Ouster's factory-calibrated `os_sensor -> os_lidar` and `os_sensor -> os_imu` transforms broadcast automatically).
- Use `ros-jazzy-apriltag-ros` (`family: 36h11`, `pose_estimation_method: "pnp"`) rather than DepthAI's AprilTag node, because on RVC2 (OAK-D Pro Myriad X) cameras DepthAI runs AprilTag detection on the host CPU anyway while `apriltag_ros` gives full sim-to-real parity.

### Open checks for Chunk 2

- Confirm physical beacon mount coordinates and AprilTag edge size (`INX-153`, `INX-159`), and benchmark `ouster_ros` (`512x10`, `proc_mask: IMU|PCL`) + `kiss_icp` + `apriltag_ros` + the single OAK-D pipeline (see Chunk 3) on the real Jetson Orin Nano Super (`INX-195`).

## Chunk 3: Perception to costmap

Perception turns raw Ouster 3D scans and front/rear OAK-D Pro stereo depth images into clean `sensor_msgs/msg/PointCloud2` streams for Nav2's built-in costmap layers. It uses one lightweight custom node (`hazard_detector`), zero custom Nav2 C++ plugins, and zero custom message types in `innex_interfaces`.

```mermaid
flowchart LR
    subgraph oak["Single OAK-D pipeline (front & rear)"]
        oak_h264["On-chip H.264"] -->|"/oak_*/video"| fox["foxglove_bridge"]
        oak_rgb["5 Hz RGB"] -->|"/oak_*/rgb/image_raw"| tag["apriltag_ros (Chunk 2)"]
        oak_d["10 Hz StereoDepth"] -->|"/oak_*/depth/image_raw"| haz
    end

    ouster["ouster_ros"] -->|"/ouster/points"| haz["hazard_detector<br/>1. Body/ladder crop<br/>2. Wall stage toggle<br/>3. IMU level + median ground_z<br/>4. Boulders vs inverted craters + JPL gap"]
    ouster -->|"/ouster/imu (gravity roll/pitch)"| haz
    js["/joint_states"] --> haz

    haz -->|"/perception/boulders<br/>(marking: true)"| vox["Nav2 voxel_layer<br/>(boulders + live walls)"]
    haz -->|"/perception/clearing<br/>(clearing: true)"| vox
    haz -->|"/perception/craters<br/>(marking: true)"| crat["Nav2 crater_layer<br/>(ObstacleLayer)"]
    haz -->|"/perception/ground_clear<br/>(clearing: true, flat sand < 2.5 m)"| crat

    vox --> inf["Nav2 inflation_layer"]
    crat --> inf
```

### Single OAK-D pipeline and Gazebo depth parity

Only one process can open each USB OAK-D Pro device at a time. Extend `innex_video` into the single OAK-D camera node per device so one DepthAI v3 pipeline produces all three streams simultaneously:

- On-chip H.264 `CompressedVideo` on `/oak_{front,rear}/video` (for Foxglove).
- Low-rate rectified colour (`~5 Hz`) on `/oak_{front,rear}/rgb/image_raw` and `camera_info` (for `apriltag_ros` in Chunk 2).
- On-chip `StereoDepth` (`640x400`, `10 Hz`) on `/oak_{front,rear}/depth/image_raw` and `camera_info` (for `hazard_detector`).

In Gazebo Harmonic, switch `src/innex_description/urdf/sensors/oak_d_pro.xacro` from `<sensor type="camera">` to `<sensor type="rgbd_camera">` and bridge `depth_image` and `camera_info` in `src/innex_sim/config/bridge_cameras.yaml`. Do not bridge Gazebo's `/points` topic, because Gazebo Harmonic `gz-sensors` issue `#545` rotates `rgbd_camera` point clouds out of the ROS optical frame. Computing 3D points inside `hazard_detector` from `depth_image` plus `camera_info` avoids that bug and lets `hazard_detector` downsample 4 by 4 pixels before projection to save Jetson CPU.

### Hazard filtering and crater detection inside `hazard_detector`

`hazard_detector` fuses `/ouster/points` (mid-range boulders and live walls beyond the provisional 2.42 m LiDAR ground dead zone at the 0.94 m simulation riser) with both front and rear OAK-D depth images (near-field boulders and craters for forward digging and reverse berm alignment):

1. Body and ladder crop box: removes points inside INNEX-1's chassis and 15 cm overhanging bucket ladder in `base_link`, using `/joint_states` so the crop volume adjusts when the ladder lowers.
2. Modular wall stage: controlled by one parameter (`allow_wall_obstacles`, defaulting to `true` under the provisional 4 November clarification). Live wall hits pass straight into `/perception/boulders` without hard-coding arena dimensions anywhere; if the final 2027 rulebook restricts walls, wall handling sits in one auditable stage.
3. Gravity levelling and median ground height: rotates incoming clouds by the Ouster IMU's roll and pitch (gravity vector only, no compass) so chassis pitch over sand mounds does not create fake obstacles, then computes per-frame `ground_z` as the median height of nearby sand (`0.8` to `2.0 m` ahead) so tyre sinkage does not shift thresholds.
4. Positive obstacles (boulders and walls): points in `[ground_z + 0.10 m, ground_z + 1.20 m]` publish to `/perception/boulders`.
5. Negative obstacles (craters, two geometric rules):
   - Below-ground Z-inversion: near-field points dipping below `ground_z - 0.08 m` (at `1.5` to `2.0 m`, the OAK-D at `0.70 m` height sees `13` to `16 cm` of a `45 cm` crater's far inner slope) are flipped to `z = +0.20 m` and published to `/perception/craters`.
   - Column gap and near-rim check (JPL / CMU negative-obstacle geometry): scanning up each column of the downsampled depth image, whenever valid sand disappears across a horizontal gap wider than `~0.25 m` and returns farther away, check the near edge height right before the gap. If the near edge sits above ground (`> ground_z + 0.08 m`), it is a boulder shadow and ignored here; if the near edge sits flat at `ground_z`, drop virtual crater points across the gap onto `/perception/craters`.

References for the crater geometry: Matthies and Rankin (NASA JPL, 1998/2007, negative-obstacle gap and upslope detection), Heckman et al. (CMU, IROS 2007, occlusion-edge labelling to separate boulder shadows from negative obstacles), and Purdue Lunabotics 2026 (crater point Z-inversion into standard Nav2 costmap layers).

### Separating boulder and crater clearing in Nav2

Nav2 uses two built-in `nav2_costmap_2d` layers with `track_unknown_space: true` (keeping `free`, `hazard` and `unknown` distinct):

- `voxel_layer` (`nav2_costmap_2d::VoxelLayer`) marks boulders and live walls from `/perception/boulders` (`marking: true, clearing: false`) and clears temporary digging dust using downsampled rays on `/perception/clearing` (`marking: false, clearing: true`).
- `crater_layer` (`nav2_costmap_2d::ObstacleLayer`) marks inverted crater points from `/perception/craters` (`marking: true, clearing: false`) and clears them only using confirmed flat-sand OAK-D points on `/perception/ground_clear` (`|z - ground_z| < 0.05 m`, range `< 2.5 m`). Keeping craters out of the Ouster clearing layer prevents horizontal LiDAR beams passing overhead from erasing craters.

### Topics

| Interface | ROS type | Producer | Consumer | QoS | Notes |
|---|---|---|---|---|---|
| `/oak_front/depth/image_raw` and `camera_info` (plus `/oak_rear/...`) | `sensor_msgs/msg/Image`, `CameraInfo` | OAK-D camera node / Gazebo `rgbd_camera` | `hazard_detector` | Sensor data (`BEST_EFFORT`, depth 5) | Optical frame; `16UC1` (mm) or `32FC1` (m); never bridge Gazebo `/points` |
| `/perception/boulders` | `sensor_msgs/msg/PointCloud2` | `hazard_detector` | Nav2 `voxel_layer` (`marking: true, clearing: false`) | Sensor data (`BEST_EFFORT`, depth 5) | `frame_id: base_link`; body/ladder cropped; positive obstacles + live walls |
| `/perception/clearing` | `sensor_msgs/msg/PointCloud2` | `hazard_detector` | Nav2 `voxel_layer` (`marking: false, clearing: true`) | Sensor data (`BEST_EFFORT`, depth 5) | Downsampled Ouster + OAK-D rays to clear temporary dust |
| `/perception/craters` | `sensor_msgs/msg/PointCloud2` | `hazard_detector` | Nav2 `crater_layer` (`marking: true, clearing: false`) | Sensor data (`BEST_EFFORT`, depth 5) | Below-ground points inverted to `z = +0.20 m` plus flat-rim gap detections |
| `/perception/ground_clear` | `sensor_msgs/msg/PointCloud2` | `hazard_detector` | Nav2 `crater_layer` (`marking: false, clearing: true`) | Sensor data (`BEST_EFFORT`, depth 5) | Confirmed flat sand (`|z - ground_z| < 0.05 m`, `< 2.5 m`) only |

### Open checks for Chunk 3

- Tune `ground_z + 0.10 m` (boulders), `ground_z - 0.08 m` (craters) and `0.25 m` (column gap width) in `innex_sim` first, then calibrate on real loose sand with the assembled OAK-D mount pitch.
- Verify simultaneous H.264 + 5 Hz RGB + 400p 10 Hz `StereoDepth` USB throughput and Jetson CPU load with both physical OAK-D Pro units plugged in (`INX-195`).

## Chunk 4: Navigation and mission executive

Navigation uses `ros-jazzy-navigation2` with zero custom C++ plugins, and mission orchestration uses one ~150-line Python node (`mission_executive`) built on `ros-jazzy-nav2-simple-commander` (`BasicNavigator`) and standard `rclpy` Action clients. It adds zero custom types to `innex_interfaces`.

### Nav2 configuration choices

- Footprint: define INNEX-1's exact rectangular polygon in `global_costmap` and `local_costmap` (chassis length `1.21 m` plus `0.15 m` front bucket ladder and `0.675 m` track width, plus small padding) rather than a circular `robot_radius`.
- Mapless global costmap: omit `static_layer` and run `global_costmap` with `global_frame: map`, `robot_base_frame: base_link`, `rolling_window: true`, `track_unknown_space: true`, `resolution: 0.05` and a generic `14 m` by `14 m` window. This covers the entire arena from any corner without hard-coding pit dimensions.
- Costmap plugins: `["voxel_layer", "crater_layer", "inflation_layer"]` wired to the four Chunk 3 topics.
- Planner: `nav2_smac_planner::SmacPlannerHybrid` with `motion_model_for_search: "REEDS_SHEPP"`, `allow_unknown: true`, and a low `reverse_penalty` (around `1.1`) so reversing across the obstacle zone to dump is preferred over high-slip 180-degree spot turns.
- Controller and recoveries: `nav2_regulated_pure_pursuit_controller::RegulatedPurePursuitController` with `allow_reversing: true`, `use_rotate_to_heading: true` (supported alongside reversing from Nav2 Jazzy PR `#4140`), and `use_cancel_deceleration: true` (Nav2 Jazzy PR `#4441`), paired with Nav2's built-in `behavior_server` recoveries (costmap clear, short backup, wait) under strict retry and time limits.
- Stamped velocity: set `enable_stamped_cmd_vel: true` explicitly on `controller_server`, `behavior_server` and `velocity_smoother` (Nav2 Jazzy defaults to `false`), and remap `velocity_smoother`'s output to `/cmd_vel/auto`. Leave `collision_monitor` off initially and enable it in YAML later only if field tests call for a near-field stop polygon.

### Mission executive (`mission_executive`)

```mermaid
flowchart TD
    start["Laptop launcher: Start Full Autonomy<br/>(/autonomy_mode = true, /mission/start)"] --> ready["CHECK_READINESS<br/>(TF fresh, covariance ok, sensors live, no E-stop)"]
    ready -->|fail| fail["FAILED<br/>(stop and report on /mission/stage)"]
    ready -->|pass| dig_nav["TRAVEL_TO_DIG<br/>(NavigateToPose, 2-3 fallback entry poses)"]
    dig_nav --> dig["EXCAVATE<br/>(/excavate Action -> ladder_at_up)"]
    dig --> ret["RETURN_TO_BERM<br/>(NavigateToPose, Reeds-Shepp reverse)"]
    ret --> dump["DUMP<br/>(/dump Action: 5-step sequence)"]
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
| `/cmd_vel/auto` | `geometry_msgs/msg/TwistStamped` | Nav2 `velocity_smoother`, `Excavate` | `command_mux` | Pub: `RELIABLE`, depth 1 | `enable_stamped_cmd_vel: true` across Nav2 |
| `/excavate` and `/dump` (Actions) | `innex_interfaces/action/Excavate`, `Dump` | `mission_executive` / laptop launcher | `mechanism_actions` | Standard Action QoS | Shared directly with Chunk 1 |
| `/mission/start` (Service) | `std_srvs/srv/Trigger` | Laptop launcher GUI (`Start Full Autonomy`) | `mission_executive` | Default service QoS | Starts the cycle once `/autonomy_mode` is `true` |
| `/mission/stage` | `std_msgs/msg/String` | `mission_executive` | Foxglove (read-only) | `RELIABLE`, `TRANSIENT_LOCAL`, depth 1 | Active stage and transition or failure reason |
| `/global_costmap/costmap` | `nav_msgs/msg/OccupancyGrid` | Nav2 `global_costmap` | Foxglove (read-only) | `RELIABLE`, `TRANSIENT_LOCAL`, depth 1 | `publish_frequency: 1.0` (~150 to 200 kbps) |

### Open checks for Chunk 4

- Calibrate the exact rectangular `footprint` polygon once the bucket ladder CAD is added to `innex_1.urdf.xacro`, and tune `inflation_radius` and `cost_scaling_factor` in `innex_sim`.
- Tune `SmacPlannerHybrid` `minimum_turning_radius` and `reverse_penalty` in `innex_sim` so reversing works cleanly while still allowing start-zone manoeuvring inside 2 m by 2 m.
- Set the cycle-continuation time and energy cutoff in `mission_executive` once real cycle durations and Wh per cycle are measured and the final 2027 scoring multipliers publish.

## Full-stack footprint summary

Across all four chunks, the entire teleop and autonomy stack requires:

- Four small custom files in `innex_interfaces`: `MechanismCommand.msg`, `MechanismState.msg`, `Excavate.action`, `Dump.action`.
- Five small custom ROS 2 nodes alongside `innex_drive_bridge` and `innex_video`: `command_mux`, `mechanism_actions`, `beacon_pose_node`, `hazard_detector`, `mission_executive` (plus the four-button laptop launcher and `sim_mechanism_bridge` in Gazebo).
- Standard Ubuntu 24.04 ROS 2 Jazzy packages for everything else (`ouster_ros`, `apriltag_ros`, `robot_localization`, `navigation2`, `nav2_simple_commander`, `foxglove_bridge`, `teleop_twist_joy`, wrapped by `innex_teleop`) plus `PRBonn/kiss-icp`.
