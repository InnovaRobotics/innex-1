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
| [`src/innex_description`](src/innex_description/README.md) | Six-wheel URDF/xacro robot model, sensor mounts and Gazebo plugins |
| [`src/innex_sim`](src/innex_sim/README.md) | Gazebo Harmonic Moon Yard arena, simulated sensors and `500 ms` `/cmd_vel` watchdog |
| [`src/innex_teleop`](src/innex_teleop/README.md) | Gamepad driver and `/cmd_vel` publisher with dead-man enable button |
| [`src/innex_drive_bridge`](src/innex_drive_bridge/README.md) | Jetson node translating `/cmd_vel` into `18`-byte USB serial wheel frames with a `500 ms` watchdog |
| [`src/innex_video`](src/innex_video/README.md) | Hardware H.264 camera streaming from front and rear OAK-D Pro units to Foxglove |
| [`firmware/teensy_drive`](firmware/teensy_drive/README.md) | Teensy 4.1 serial receiver, sequence checker and `250 ms` hardware watchdog |
