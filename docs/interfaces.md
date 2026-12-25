# Software interfaces

This index maps each subsystem to the reference page that defines its ROS 2 topics, message types, QoS profiles and limits.

| Subject | Reference | Subsystem guide |
| --- | --- | --- |
| Teleop, drive bridge, `innex_interfaces` and Teensy serial | [Control interfaces](interfaces/control.md) | [Teleop and rover control](system/teleop-and-control.md) |
| Ouster IMU/LiDAR, LiDAR odometry, `apriltag_ros` and arena position | [Localisation interfaces](interfaces/localisation.md) | [Localisation](system/localisation.md) |
| Cameras, LiDAR and hazard detection | [Perception interfaces](interfaces/perception.md) | [Sensors](system/sensors.md), [Perception](system/perception.md) |
| Navigation and mission | No nodes, so no topics. [What exists in code](interfaces/perception.md#limits-and-gaps) | [Navigation and mission](system/navigation-and-mission.md) |

The bytes that cross the USB cable to the Teensy are in [`PROTOCOL.md`](../firmware/teensy_drive/PROTOCOL.md).

## What reaches the laptop

- `foxglove_bridge` sends `/oak_front/video`, `/oak_rear/video`, `/oak_front/apriltag/detections`, `/oak_rear/apriltag/detections`, `/tf`, `/tf_static`, `/drive/status`, `/teleop/status`, `/mechanism_state`, `/link/kbps` and `/link/average_kbps`. The exact regex whitelist is in [`video.launch.xml`](../src/innex_video/launch/video.launch.xml).
- Never whitelist `/ouster/points`, raw camera images or depth clouds.
- `foxglove_bridge` is read-only: `client_topic_whitelist`, `service_whitelist` and `param_whitelist` are set to `['(?!)']`.
- The operator imports [`config/foxglove_operator.json`](../config/foxglove_operator.json). A test fails if it names a topic that `foxglove_bridge` doesn't send, or a sentence that `innex_drive_bridge` or `innex_teleop` doesn't use. Two scripts in the layout publish each picture's age inside Foxglove only, on `/foxglove_script/front_age` and `/foxglove_script/rear_age`.

## What happens when a part fails

Each subsystem launches behind a boolean argument in `innex_bringup`. A launch file can mark a node with `on_exit="shutdown"`, which stops everything else in the launch when that node exits. On the rover, only `innex_drive_bridge` has that mark. In simulation, `cmd_vel_watchdog`, Gazebo and its main bridge have it. A fault in a camera, video relay, teleop node or autonomy node never stops the drive nodes.

| Fault | Affected path | Behaviour |
| --- | --- | --- |
| Front or rear OAK-D drops | Video relay, AprilTag, near-field depth | The remaining camera and Ouster stay live; teleop driving and watchdogs stay active |
| Ouster LiDAR drops | `lidar_odometry_node`, mid-range perception | `/lidar/odom` and `/odometry/global` stop, with no fallback to the wheels |
| AprilTag unseen across the far end of the pit | `arena_pose_node` | LiDAR odometry tracks the position; new sightings replace the 30-sighting median over at least 6 s at 5 Hz once the tag returns to view, and covariance doesn't show how long the tag has been out of view |
| LiDAR odometry restarts in a run | `arena_pose_node` | It drops its old sightings, and `/odometry/global` stops until the tag has been accepted 3 more times |
| Wi-Fi drops during teleop | Laptop to Jetson `/cmd_vel` and `/mechanism_cmd` | `innex_drive_bridge` zeros wheels and mechanisms after 500 ms without an on-time command and waits for a zero command before resuming; `BEST_EFFORT` depth 1 discards stale packets on reconnect |
| Teensy USB unplugged or missing at start | USB serial `DR` frames | Teensy disarms; `innex_drive_bridge` stays running, tries the port every `0.5 s` and waits for a zero `/cmd_vel` and neutral `/mechanism_cmd` after reconnect; a USB-powered Teensy restarts and also waits for Start |
| Jetson freezes or `innex_drive_bridge` exits | USB serial `DR` frames | Teensy `DriveCore` disarms after 250 ms, backed by the Sabertooth `200 ms` UART serial timeout; if the bridge exits, the launch stops and the [`innex-rover` service](jetson.md#start-the-rover-at-boot) restarts every program, waiting for a zero command |
| Teensy firmware stops responding | Teensy `loop()` | WDOG3 resets the Teensy after 250 ms; it starts E-stop latched, so nothing moves until Start |
| Physical red E-stop pressed and released | Motor power bus | Motor bus drops immediately; `DriveCore` latches `estop_latched` and prevents motion until motor power has been steady for 1 s and a fresh press of Start arrives with every target zero |
| High wheel slip or stalled bucket ladder | Drive traction or digging belt | LiDAR odometry and the gyro avoid wheel-only heading drift; a belt stall stops the belt and latches `chain_stalled` until the trigger rests for 0.3 s |
