# INNEX-1

INNEX-1 is the University of Leicester lunar excavation rover for UK Lunabotics 2027. The rover crosses an obstacle-strewn arena, collects regolith simulant (artificial lunar sand) in the excavation zone, hauls it back to the construction zone, and deposits it onto a berm (raised protective mound).

This documentation serves two readers: InnovaRobotics engineers building and testing the rover, and anyone learning how a modern ROS 2 mobile robot works from first principles. Every technical page starts from the physical problem before introducing coordinate frames, sensors, filters, or software packages.

## How the documentation is organised

The rover software runs on ROS 2 Jazzy aboard an NVIDIA Jetson Orin Nano Super, paired with a Teensy 4.1 microcontroller for motor control and Gazebo Harmonic for simulation.

Start with [System design](docs/system-design.md) and [Software interfaces](docs/interfaces.md) for the hardware layout, ROS 2 topic contracts, and [simulation](docs/system/simulation.md) setup. From there, the documentation splits into three subsystem tracks: [Teleop and rover control](docs/system/teleop-and-control.md) covers skid-steer mixing, serial packets, watchdogs, and E-stop safety; the Autonomy track walks from [Sensors](docs/system/sensors.md) through [Perception](docs/system/perception.md) and [Localisation](docs/system/localisation.md) to [Navigation and mission](docs/system/navigation-and-mission.md); and [Comms and mission control](docs/system/comms.md) covers the dual-band Wi-Fi link budget and H.264 operator video.

If you are setting up a workstation for the first time, follow [ONBOARDING.md](ONBOARDING.md) from a clean machine to your first pull request.

## Find what you need

| If you want to | Read |
|---|---|
| Set up a workstation and run the simulation | [ONBOARDING.md](ONBOARDING.md) |
| Understand the end-to-end rover design | [System design](docs/system-design.md) |
| Inspect ROS 2 topics, services, and state machines | [Software interfaces](docs/interfaces.md) |
| Run the Gazebo Harmonic Moon Yard simulation | [Robot model and simulation](docs/system/simulation.md) |
| Learn teleop, skid-steer mixing, and motor watchdogs | [Teleop and rover control](docs/system/teleop-and-control.md) |
| Start the Autonomy track (sensors -> perception -> localisation -> Nav2) | [Sensors](docs/system/sensors.md) |
| Check the radio link budget and video pipeline | [Comms and mission control](docs/system/comms.md) |
| Work safely near the rover | [Rover safety](docs/safety.md) |
| Configure or connect to the Jetson | [Jetson](docs/jetson.md) |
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
| [`src/innex_bringup`](src/innex_bringup/README.md) | Top-level simulation and hardware XML launch files with independent boolean pod toggles |
| [`src/innex_teleop`](src/innex_teleop/README.md) | Gamepad driver and the node that publishes drive and mechanism commands while LB is held |
| [`src/innex_drive_bridge`](src/innex_drive_bridge/README.md) | Jetson node translating `/cmd_vel` into `18`-byte USB serial wheel frames with a `500 ms` watchdog |
| [`src/innex_video`](src/innex_video/README.md) | Hardware H.264 and rectified RGB camera streaming from front and rear OAK-D Pro units to Foxglove |
| [`src/innex_linkmeter`](src/innex_linkmeter/README.md) | Link-budget throughput monitor for checking the `4,000 kbps` average limit |
| [`src/innex_ladder`](src/innex_ladder/README.md) | Standalone bucket-ladder teleop prototype and fake-actuator test harness |
| [`src/innex_control`](src/innex_control/README.md) | Pod 1 package for Chunk 1 (`command_mux`, `mechanism_actions` and `sim_mechanism_bridge`) |
| [`src/innex_localisation`](src/innex_localisation/README.md) | Pod 2 package for Chunk 2 (LiDAR odometry, `apriltag_ros` per-camera launch/config, arena position, `localisation.launch.xml`) |
| [`src/innex_perception`](src/innex_perception/README.md) | Pod 3 package for Chunk 3 (`hazard_detector` for boulders, craters and walls) |
| [`src/innex_navigation`](src/innex_navigation/README.md) | Pod 4 package for Chunk 4 (Nav2 configuration and `mission_executive`) |
| [`firmware/teensy_drive`](firmware/teensy_drive/README.md) | Teensy 4.1 serial receiver, sequence checker and `250 ms` hardware watchdog |
