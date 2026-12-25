# INNEX-1

INNEX-1 is the University of Leicester lunar excavation rover for UK Lunabotics 2027. It crosses an arena filled with boulders and craters, collects regolith simulant (artificial lunar sand) in the excavation zone, carries it back to the construction zone, and deposits it onto a berm (raised protective mound).

## Where to start

New here? Follow [ONBOARDING.md](ONBOARDING.md) to set up Ubuntu 24.04 with ROS 2 Jazzy and Gazebo Harmonic, then read [System design](docs/system-design.md) to see how the rover fits together. Use this table to jump straight to any topic.

## Find what you need

| If you want to | Read |
|---|---|
| Set up a computer and run the simulation | [ONBOARDING.md](ONBOARDING.md) |
| Understand the rover's hardware and software layout | [System design](docs/system-design.md) |
| Look up ROS 2 topics, services and Actions | [Software interfaces](docs/interfaces.md) |
| Run the Gazebo Harmonic Moon Yard simulation | [Robot model and simulation](docs/system/simulation.md) |
| Learn teleop, skid-steer mixing and motor watchdogs | [Teleop and rover control](docs/system/teleop-and-control.md) |
| Start the Autonomy track (sensors, perception, localisation, navigation) | [Sensors](docs/system/sensors.md) |
| Check the radio link budget and video pipeline | [Comms and mission control](docs/system/comms.md) |
| Work safely near the rover | [Rover safety](docs/safety.md) |
| Connect to or configure the Jetson | [Jetson](docs/jetson.md) |
| Check the competition rules | [Competition rules](docs/rules.md) |
| Look up a robotics or ROS 2 term | [Glossary](docs/glossary.md) |
| Set up an AI coding agent | [AI coding agents](docs/ai/overview.md) |
| Open a pull request | [CONTRIBUTING.md](CONTRIBUTING.md) |
| Choose a task | [Start here](https://linear.app/kjdotio/document/start-here-workstreams-and-how-we-work-92932ab7323b) in Linear |

## Packages

| Path | What it does |
|---|---|
| [`src/innex_interfaces`](src/innex_interfaces/package.xml) | Shared mechanism messages and `/excavate` and `/dump` Action definitions |
| [`src/innex_description`](src/innex_description/README.md) | Six-wheel URDF/xacro robot model, sensor mounts, placeholder mechanism joints and Gazebo plugins |
| [`src/innex_sim`](src/innex_sim/README.md) | Gazebo Harmonic Moon Yard arena, simulated Ouster IMU/LiDAR and OAK-D RGB-D sensors, `500 ms` `/cmd_vel` watchdog, ground-truth bridge and MCAP replay fixtures |
| [`src/innex_bringup`](src/innex_bringup/README.md) | Top-level simulation and hardware XML launch files with independent boolean toggles |
| [`src/innex_teleop`](src/innex_teleop/README.md) | Gamepad driver and node that publishes `/cmd_vel` and `/mechanism_cmd` while LB is held |
| [`src/innex_drive_bridge`](src/innex_drive_bridge/README.md) | Jetson node translating `/cmd_vel` and `/mechanism_cmd` into USB serial frames with a `500 ms` watchdog |
| [`src/innex_video`](src/innex_video/README.md) | Hardware H.264 and rectified RGB camera streaming from front and rear OAK-D Pro units to Foxglove |
| [`src/innex_linkmeter`](src/innex_linkmeter/README.md) | Link-budget throughput monitor for checking the `4,000 kbps` average limit |
| [`src/innex_control`](src/innex_control/README.md) | Package skeleton for control (empty launch file) |
| [`src/innex_localisation`](src/innex_localisation/README.md) | LiDAR odometry, per-camera `apriltag_ros` launch/config, arena pose estimation and `localisation.launch.xml` |
| [`src/innex_perception`](src/innex_perception/README.md) | `hazard_detector` for boulders, craters and walls |
| [`src/innex_navigation`](src/innex_navigation/README.md) | Package skeleton for navigation (no nodes yet) |
| [`firmware/teensy_drive`](firmware/teensy_drive/README.md) | Teensy 4.1 firmware that drives the wheels, digging belt and ladder lift, with a `250 ms` timeout and a hardware watchdog |
