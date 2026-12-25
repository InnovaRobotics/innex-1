# Glossary

## Action
<!-- subtitle: Goal, feedback and result interface | aliases: actions -->

A ROS 2 interface for a long-running task, such as a dump sequence. A client sends a goal, receives progress feedback while the task runs, gets a final result when it finishes, and can cancel the goal partway through. See [ROS 2 Jazzy actions](https://docs.ros.org/en/jazzy/Concepts/Basic/About-Actions.html).

## Active stereo
<!-- subtitle: Infrared-projected depth sensing -->

A pair of cameras that measures distance by matching the same scene from two slightly different spots, helped by an infrared dot pattern projected onto the ground. Plain sand looks the same everywhere, so those dots give the cameras features to match. INNEX-1 uses OAK-D Pro cameras for depth sensing. See [Sensors](system/sensors.md#stereo-depth-on-sand).

## AprilTag
<!-- subtitle: Square visual fiducial marker | aliases: AprilTags -->

A square black-and-white visual marker that camera software detects to report the marker's ID and 3D pose relative to the lens. The arena beacon has one. See [Localisation](system/localisation.md) and the [AprilTag library](https://github.com/AprilRobotics/apriltag).

## Berm
<!-- subtitle: Construction target pile | aliases: regolith -->

The pile of sand the rover builds inside the construction target area (about 1.5 m by 0.9 m). The rulebook refers to the sand as "regolith". See [Scoring](rules.md#scoring).

## BLDC motor
<!-- subtitle: Brushless direct current motor | aliases: BLDC -->

A brushless direct current motor. Because an electronic controller must energise its coils in sequence, you cannot drive it with a plain brushed motor driver. INNEX-1 uses a 24 V geared BLDC motor on the bucket ladder. See [Teleop and rover control](system/teleop-and-control.md).

## Bridge
<!-- subtitle: Protocol and format translator -->

Software that translates messages between two systems with different protocols or formats. In simulation, `ros_gz_bridge` connects Gazebo Harmonic and ROS 2; on the rover, [`innex_drive_bridge`](../src/innex_drive_bridge/README.md) converts `/cmd_vel` and `/mechanism_cmd` into 24-byte USB serial frames for the Teensy, and `foxglove_bridge` streams allow-listed topics to Foxglove over a WebSocket. See [`ros_gz_bridge`](https://github.com/gazebosim/ros_gz/blob/jazzy/ros_gz_bridge/README.md) and [`foxglove_bridge`](https://index.ros.org/p/foxglove_bridge/).

## Costmap
<!-- subtitle: 2D traversability penalty grid | aliases: costmaps -->

A 2D grid overlaid on the arena floor where every cell stores a numerical cost for driving across it. Planners search the costmap to find a low-cost route around boulders, craters and walls. See [Navigation and mission](system/navigation-and-mission.md) and [Nav2 documentation](https://docs.nav2.org/).

## Covariance
<!-- subtitle: Measurement uncertainty matrix | aliases: covariances, variance -->

A grid of numbers that describes how uncertain a position or measurement is, and whether errors in two numbers (such as heading and sideways position) tend to happen together. Smaller numbers mean the estimate is tighter. INNEX-1's localisation nodes attach a covariance to `/lidar/odom` and `/odometry/global`. See [Localisation](system/localisation.md) and [Sensors](system/sensors.md).

## CRC-16
<!-- subtitle: 16-bit frame checksum -->

A short 16-bit check number calculated from a message's bytes and sent at the end of the message. If motor noise flips a bit on the USB cable, the recalculated check number won't match and the Teensy drops the bad command. See [Drive serial protocol](../firmware/teensy_drive/PROTOCOL.md).

## Crop box
<!-- subtitle: 3D body-frame point filter -->

A 3D bounding filter in `base_link` that strips sensor returns hitting the rover's own chassis or bucket ladder. See [Perception](system/perception.md#spatial-filters).

## DDS
<!-- subtitle: Data Distribution Service -->

The networking layer ROS 2 uses so nodes can find each other and pass messages. Nodes normally find each other by sending one message to every device on the network (**multicast**), and that often fails over Wi-Fi. So the laptop and the Jetson each get the other's IP address from `config/network.env` when you load `scripts/env.sh`. See [Comms](system/comms.md) and [ROS 2 discovery concepts](https://docs.ros.org/en/jazzy/Concepts/Basic/About-Discovery.html).

## Decision margin
<!-- subtitle: AprilTag detection confidence -->

A score reported by `apriltag_ros` measuring how clearly the black-and-white cells in a detected tag stand out from the background. `arena_pose_node` drops sightings with a decision margin below 40. See [Localisation interfaces](interfaces/localisation.md).

## E-stop
<!-- subtitle: Latching hardware emergency cut-off -->

Emergency stop, a latching red hardware button required by the rules. One push halts all motion, disconnects batteries from all controllers and isolates active subsystems, and resetting the button must never restart motion automatically. See [E-stop](rules.md#e-stop).

## EKF
<!-- subtitle: Extended Kalman filter | aliases: extended Kalman filter, Kalman filter -->

A common robotics algorithm that combines several noisy sensor readings over time, giving more weight to the readings with smaller error. INNEX-1 doesn't use an EKF; it uses [LiDAR odometry](system/localisation.md#lidar-odometry) and the median of recent AprilTag sightings instead. See [Nav2 `robot_localization` setup](https://docs.nav2.org/jazzy/configuration_and_development/first_time_robot_setup_guide/odom/setup_robot_localization/).

## Encoder
<!-- subtitle: Hall-effect quadrature rotation sensor | aliases: encoders, quadrature encoder, quadrature encoders -->

A sensor that tracks wheel or motor rotation. INNEX-1's wheel motors have Hall-effect quadrature encoders whose two pulse channels are a quarter cycle apart so the Teensy can read both speed and direction. See [Teleop and rover control](system/teleop-and-control.md).

## Fiducial
<!-- subtitle: Calibrated reference marker | aliases: fiducials -->

A physical marker with known geometry that a sensor detects to compute pose. AprilTags are visual fiducials for cameras; retroreflective strips work as fiducials for a LiDAR. See [Localisation](system/localisation.md).

## Foxglove
<!-- subtitle: Operator video and telemetry viewer -->

The mission-control visualisation client that connects over WebSocket to `foxglove_bridge` to display H.264 camera streams and read-only telemetry. See [Comms and mission control](system/comms.md).

## Frame
<!-- subtitle: 3D coordinate system | aliases: coordinate frame, coordinate frames -->

A 3D coordinate system attached to a physical object or place, such as the arena (`map`), continuous local motion (`odom`), the rover body (`base_link`) or a camera lens. Every spatial measurement needs a frame to have meaning. See [System design](system-design.md#frames) and [REP 105](https://www.ros.org/reps/rep-0105.html).

## Hands-free
<!-- subtitle: Unassisted autonomous operation -->

The state during an autonomy attempt in which nobody in mission control touches any laptop, gamepad or control, and no commands, orientation data or obstacle positions are sent to the rover. See [Hands-free rules](rules.md#hands-free-rules).

## ICP
<!-- subtitle: Iterative closest point | aliases: iterative closest point -->

Iterative closest point, an algorithm that aligns two 3D point clouds by repeatedly shifting and rotating one scan until its surfaces match the other. LiDAR odometry uses ICP variants to track rover motion against rigid features such as the arena walls. See [Localisation](system/localisation.md).

## IMU
<!-- subtitle: Inertial measurement unit | aliases: IMUs, gyroscope -->

Inertial measurement unit, a sensor containing a gyroscope (measuring rotation rate) and an accelerometer (measuring linear acceleration). Some IMUs also contain a magnetometer (compass), which the competition bans. See [Sensors](system/sensors.md).

## Inflation
<!-- subtitle: Costmap obstacle safety buffer -->

Expanding lethal obstacle cells outward on a 2D costmap by the rover's inscribed radius and a decay buffer so planned paths keep physical clearance. See [Navigation and mission](system/navigation-and-mission.md#costmap-inflation).

## Keepout zone
<!-- subtitle: Planner-level off-limits polygon -->

A map-level polygon instructing Nav2 not to route through restricted regions. See [Perception](system/perception.md#spatial-filters).

## Launch file
<!-- subtitle: Multi-node startup configuration | aliases: launch files -->

An XML, Python or YAML file that starts a group of ROS 2 nodes and their parameters in one command, such as `moon_yard.launch.xml` starting Gazebo, the watchdog, the bridge and the rover model. See [ROS 2 Jazzy launch concepts](https://docs.ros.org/en/jazzy/Concepts/Basic/About-Launch.html).

## LiDAR
<!-- subtitle: Light detection and ranging -->

Light detection and ranging, a sensor that fires laser pulses and times their reflections to measure 3D distances. INNEX-1 carries an Ouster OS1-128. See [Sensors](system/sensors.md) and the [Ouster OS1 Rev 7 datasheet](https://data.ouster.io/downloads/datasheets/datasheet-rev7-v3p1-os1.pdf).

## LiDAR odometry
<!-- subtitle: Scan-matching motion estimation -->

Estimating rover motion by matching each 3D LiDAR scan to earlier ones (for example via ICP). Because rigid walls do not slip when tyres spin in sand, LiDAR odometry tracks motion across the arena without relying on wheel traction. See [Localisation](system/localisation.md).

## Message
<!-- subtitle: Typed ROS 2 data structure -->

One typed unit of data published on a ROS 2 topic. For example, `geometry_msgs/msg/TwistStamped` contains linear and angular velocities alongside a timestamp and coordinate frame. See [ROS 2 Jazzy interfaces](https://docs.ros.org/en/jazzy/Concepts/Basic/About-Interfaces.html).

## Mux
<!-- subtitle: Command source multiplexer | aliases: multiplexer, command multiplexer -->

Multiplexer, software that selects one of several command sources and forwards only that source at a time. When a rover mixes teleop and autonomy, a mux prevents conflicting commands from reaching the motors together. See [`twist_mux`](https://index.ros.org/p/twist_mux/).

## Negative obstacle
<!-- subtitle: Depression or crater below ground -->

A drop below ground level (such as a crater) detected from below-ground stereo points and missing-return shadow gaps. See [Perception](system/perception.md#boulders-and-craters).

## Node
<!-- subtitle: Single-purpose ROS 2 process -->

A running ROS 2 process responsible for one focused job, such as reading a camera or running a route planner. Nodes communicate over topics, services and actions. See [ROS 2 Jazzy nodes](https://docs.ros.org/en/jazzy/Concepts/Basic/About-Nodes.html).

## Odometry
<!-- subtitle: Incremental motion integration | aliases: wheel odometry -->

An estimate of how far and in what direction the rover has moved, computed by summing successive small motions (from wheel encoders, a gyroscope or consecutive LiDAR scans). Because small errors accumulate, odometry drifts over time until corrected by a fixed landmark. See [Localisation](system/localisation.md).

## Packet Serial
<!-- subtitle: Addressed Sabertooth UART protocol -->

A binary message format with a check byte that lets the Teensy 4.1 control several Sabertooth 2x32 motor controllers over one shared wire. Each controller listens for its own address number. See [System design](system-design.md#hardware).

## Point cloud
<!-- subtitle: 3D surface sample set | aliases: point clouds -->

A collection of 3D coordinates measured on surfaces around the rover. Both the Ouster LiDAR and the OAK-D Pro stereo cameras produce point clouds. See [Perception](system/perception.md) and [OAK-D Pro specifications](https://docs.luxonis.com/hardware/products/OAK-D%20Pro).

## Pose
<!-- subtitle: 3D position and orientation -->

The rover's position (`x`, `y`, `z`) and orientation (heading, roll and pitch) expressed in a specific coordinate frame. See [Localisation](system/localisation.md).

## QoS
<!-- subtitle: Quality of service | aliases: quality of service -->

Per-topic ROS 2 delivery rules, such as whether a dropped message is sent again (`RELIABLE` or `BEST_EFFORT`) and how many old messages are kept. If a sender and receiver pick incompatible rules, ROS 2 doesn't connect them and logs no error. See [Quality of service](system/sensors.md#quality-of-service) and [ROS 2 Jazzy QoS settings](https://docs.ros.org/en/jazzy/Concepts/Intermediate/About-Quality-of-Service-Settings.html).

## Real-time factor
<!-- subtitle: Simulation speed ratio | aliases: RTF -->

The ratio of simulated time to wall-clock time in Gazebo. A value of `1.0` matches real time; `0.5` runs at half real speed. See [Simulation](system/simulation.md#real-time-factor) and [Gazebo Harmonic sensors](https://gazebosim.org/docs/harmonic/sensors/).

## Reeds-Shepp
<!-- subtitle: Forward-and-reverse path curves -->

A family of shortest smooth curves that allow both forward and reverse driving segments for vehicles with a finite turning radius, used by Nav2's `SmacPlannerHybrid`. See [Navigation and mission](system/navigation-and-mission.md#driving-directions).

## REP 103 and REP 105
<!-- subtitle: ROS coordinate conventions | aliases: REP 103, REP 105 -->

ROS Enhancement Proposals that establish coordinate conventions. REP 103 specifies SI units and body axes (x forward, y left, z up); REP 105 specifies the standard `map`, `odom` and `base_link` frame chain. See [REP 103](https://www.ros.org/reps/rep-0103.html) and [REP 105](https://www.ros.org/reps/rep-0105.html).

## Setpoint
<!-- subtitle: Absolute controller target | aliases: setpoints -->

An exact target value sent to a motor or actuator, such as "spin the left wheel at 1,000 mrad/s", rather than "spin a little faster". Because each command is complete on its own, a dropped packet doesn't make the speed drift. See [Teleop and rover control](system/teleop-and-control.md).

## Skid steer
<!-- subtitle: Differential six-wheel steering | aliases: skid-steer -->

A six-wheel drivetrain with no steering linkages that turns by driving its left and right sides at different speeds, dragging front and rear tyres sideways across the ground. See [Teleop and rover control](system/teleop-and-control.md).

## Teleop
<!-- subtitle: Remote gamepad operation | aliases: teleoperation -->

Teleoperation, driving the rover remotely from mission control with a gamepad. See [Teleop and rover control](system/teleop-and-control.md).

## TF
<!-- subtitle: ROS 2 transform library (tf2) | aliases: tf2 -->

The ROS 2 transform library (`tf2`), which maintains the tree of coordinate frames and converts points, poses and velocities between any two connected frames. See [Localisation](system/localisation.md) and [ROS 2 Jazzy tf2 concepts](https://docs.ros.org/en/jazzy/Concepts/Intermediate/About-Tf2.html).

## Topic
<!-- subtitle: Named publish-subscribe stream -->

A named publish-subscribe stream of ROS 2 messages, such as `/cmd_vel` for velocity commands. See [ROS 2 Jazzy topics](https://docs.ros.org/en/jazzy/Concepts/Basic/About-Topics.html).

## URDF and xacro
<!-- subtitle: Unified Robot Description Format | aliases: URDF, xacro -->

URDF (Unified Robot Description Format) is an XML file describing the rover's links, joints, masses and sensor frames. Xacro is a macro language that expands into URDF so parts and dimensions stay reusable. See [Simulation](system/simulation.md) and [ROS 2 Jazzy URDF tutorials](https://docs.ros.org/en/jazzy/Tutorials/Intermediate/URDF/URDF-Main.html).

## VGICP
<!-- subtitle: Voxelised generalised iterative closest point -->

A fast scan-matching algorithm from `small_gicp` that divides the map into 3D cubes (voxels) and aligns each new LiDAR scan point against a small flat patch in the nearest cube. `lidar_odometry_node` runs it 10 times a second to track how far the rover moved. See [LiDAR odometry](system/localisation.md#lidar-odometry) and [`small_gicp`](https://github.com/koide3/small_gicp).

## Voxel
<!-- subtitle: 3D grid cube | aliases: voxels -->

A single cube in a 3D grid that groups nearby sensor points together. `lidar_odometry_node` stores one surface patch per 0.3 m voxel so matching stays fast enough to run 10 times a second. See [LiDAR odometry](system/localisation.md#lidar-odometry).

## Watchdog
<!-- subtitle: Safety deadline timer | aliases: watchdogs -->

A timer that checks for regular input and triggers a safe fallback (stopping all motor outputs) whenever input stops arriving within its deadline. Simulation (`cmd_vel_watchdog`, 500 ms), the Jetson drive bridge (`innex_drive_bridge`, 500 ms) and the Teensy (`teensy_drive`, 250 ms) each enforce independent watchdogs. See [Teleop and rover control](system/teleop-and-control.md#stop-at-three-layers).
