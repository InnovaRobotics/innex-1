# System design

INNEX-1 digs sand from the excavation zone, carries it across an obstacle zone filled with boulders and craters, and dumps it onto a pile (a **berm**) in the construction zone. A run lasts up to 20 minutes, and the team ends it when it chooses.

Right before the timer starts, the judges place the rover at a random spot in the start zone and spin a direction wheel so its front arrow faces north, east, south or west. One trip has four steps: drive past the boulders and craters, lower the bucket ladder at the front to scoop sand into the bed, drive back to the construction zone, and empty the sand onto the berm.

In remote control (**teleop**), an operator sits outside the arena in mission control and drives with a gamepad while watching live video from the rover's cameras. During autonomous attempts, the rover must drive itself while the operator watches status data without touching any controls.

## From the operator's thumb to the wheels

Say you sit in mission control and push the left stick forward. The gamepad is plugged into your laptop by USB. Your laptop runs the program that reads the stick and turns your movement into a speed command.

![Hardware block diagram. On the left, the gamepad connects down to the laptop by USB, and the laptop connects down to the router by Ethernet. A Wi-Fi link crosses from the router to the Jetson on the rover. Above the Jetson, a USB link connects to the Teensy. Below the Jetson, a USB link connects to two cameras and an Ethernet link connects to the LiDAR. To the right of the Teensy, arrows lead to the belt driver for the bucket ladder, the actuator drivers for the lift, gate and vibration motors, and three Sabertooths for the six wheels.](images/hardware-connections.svg)
*Every command travels from the gamepad on the left, across the Wi-Fi link, and down through the Jetson and Teensy to the motors on the right.*

Follow the line from the **Laptop** in the figure. An Ethernet cable carries your command to a Wi-Fi **Router** placed in one corner of the arena. From there, a Wi-Fi signal carries it to the **Jetson**, the main computer on the rover.

The rover has two computers because they do different jobs. The Jetson runs Linux and ROS 2, which handles camera video, LiDAR scans, and working out where the rover is. If Linux freezes or a program crashes, the rover can't wait for it to recover while the wheels keep turning.

So the Jetson sends drive commands over USB to a smaller, simpler board called the **Teensy**. The Teensy connects directly to the motor drivers: three **Sabertooth** controllers for the six wheels, a **Belt driver** for the bucket ladder, and **Actuator drivers** for lifting the ladder, opening the rear gate and running the bed's vibration motors. If valid commands stop arriving at the Teensy, it cuts every motor output to zero within 250 ms.

## From the sensors back to the screen

Now follow a picture or a laser scan the other way, starting at the bottom of the figure. Two **cameras** plug into the Jetson by USB, one facing forward and one facing back. The **LiDAR** connects to the Jetson by Ethernet and spins to measure distances all around the rover.

The Jetson compresses the camera video so it fits through the Wi-Fi link, then sends it back across the router and Ethernet cable to Foxglove on your laptop. Raw LiDAR scans are too large for that Wi-Fi link, so they stay on the Jetson.

The next figure omits the wires and shows how the software is split into seven subsystems.

![Subsystem data-flow diagram. Sensors send data to Perception and Localisation, and video to Comms. Comms sends gamepad commands to Control, which drives the wheels and digging parts. Navigation takes obstacles from Perception and position from Localisation, and sends drive commands to Control.](images/subsystem-loop.svg)
*Data flow between the seven subsystems. Arrows point from the subsystem that publishes data to the one that receives it.*

[Sensors](system/sensors.md) turns the real world around the rover into camera images, 3D laser scans and motion measurements. From there, the data splits three ways:

- [Perception](system/perception.md) reads the scans and marks boulders, craters and walls.
- [Localisation](system/localisation.md) combines motion measurements, LiDAR scans and sightings of a marker near the start zone to track where the rover is in the arena.
- [Comms and mission control](system/comms.md) compresses camera video and sends it over Wi-Fi to your laptop, and sends your gamepad commands back to the rover.

In teleop, those gamepad commands go straight into [Teleop and rover control](system/teleop-and-control.md), which converts them into wheel and mechanism targets for the Teensy. If commands stop arriving from the laptop, the Jetson bridge stops the rover after 500 ms; if the Jetson stops sending commands, the Teensy stops it after 250 ms; if the Teensy stops sending commands, the Sabertooths stop it after 200 ms.

In an autonomous run, [Navigation and mission](system/navigation-and-mission.md) takes the obstacles from Perception and the rover's position from Localisation, plans a route and sends drive commands to Control.

## Competition rules

Seven rules from the UK Lunabotics rulebook affect how we design the rover:

- Software can't hard-code the arena's dimensions. The 2027 draft also forbids using arena walls, though the organiser clarification expects mapping walls live as obstacles to be allowed in the final rulebook. See [Navigation and sensing](rules.md#navigation-and-sensing).
- GPS receivers and compasses are banned. We use only turn rate and acceleration, and ignore or turn off any compass chip. See [Not allowed](rules.md#not-allowed).
- The average wireless data rate must be 4,000 kbps or less. We keep raw LiDAR scans on the Jetson and compress camera video before sending it over Wi-Fi. See [Communications](rules.md#communications).
- Using no arena cameras scores up to 120 points in the draft example. We use the front and rear rover cameras for all operator views. See [Scoring](rules.md#scoring).
- During an autonomous attempt, nobody in mission control can touch controls or send orientation data or obstacle positions to the rover. The rover drives and senses on its own until the team announces the attempt has ended. See [Hands-free rules](rules.md#hands-free-rules).
- One push of the red E-stop button must cut battery power to all motor controllers and active subsystems, and resetting it must never restart motion on its own. After a reset, the Teensy waits for steady motor power and a fresh press of Start with every control released. See [E-stop](rules.md#e-stop).
- Berm points divide sand volume per minute by rover mass and total energy used. We keep the rover light, limit compute power and make trips fast to raise the score. See [Scoring](rules.md#scoring).

## Frames

Every distance or velocity needs a starting point and directions to make sense. That reference is called a **frame**. INNEX-1 follows the standard ROS rules: [REP 103](https://www.ros.org/reps/rep-0103.html) (metres, radians, x forward, y left, z up) and [REP 105](https://www.ros.org/reps/rep-0105.html) (`map`, `odom` and `base_link`).

`base_link` is on the ground under the middle axle and moves with the rover; [`innex_description`](../src/innex_description/README.md#frames) defines its geometry and sensor mounts. `map` is at the south-west interior corner of the pit at sand level; [`innex_sim`](../src/innex_sim/README.md#arena-frame) defines the zone coordinates used in simulation. [Localisation](system/localisation.md#coordinate-frames) explains why `odom` is between them.

## Hardware

| Part | Role | Location |
| --- | --- | --- |
| Mission control laptop | Reads gamepad and runs Foxglove | Mission control |
| GL.iNet GL-A1300 router | Wi-Fi link to rover (see [Router](router.md)) | Arena corner (provisional) |
| Jetson Orin Nano Super | Main computer, ROS 2 Jazzy, 25 W mode (see [Jetson](jetson.md)) | On the rover |
| Teensy 4.1 | Motor signals, encoder counts and 250 ms watchdog | On the rover |
| Six Gimson GR-WM4 motors | Six-wheel skid-steer drive with rotation encoders | Wheels |
| Three Sabertooth 2x32 controllers | Drive the six wheel motors | On the rover |
| 24 V geared BLDC motor | Drives the bucket ladder | Front |
| Two vibration motors and one 24 V linear actuator | Shake the bed and open the rear gate | Rear |
| Two Luxonis OAK-D Pro cameras | Colour video, compressed H.264 stream and depth | Front and rear |
| Ouster OS1-128 LiDAR | 360-degree 3D scans and gyroscope/accelerometer | Front-left corner |
| Latching E-stop and energy logger | Cuts power on push and records energy | On the rover |
| LiPo batteries | Power for drive, mechanisms and compute | On the rover |

## Physical specifications

| Property | Value |
| --- | --- |
| Target rover mass | `58.5 kg` |
| Rear tyres to front of bucket ladder | `1.37 m` |
| Chassis length | `1.060 m` |
| Ladder in front of the chassis | `0.150 m` |
| Rear tyres behind the chassis | `0.161 m` |
| Outer width across tyres | `0.80 m` |
| Wheel centre-to-centre width (track) | `0.675 m` |
| Stowed inspection box | `150 × 75 × 75 cm` |
| Max linear speed on rover | `0.25 m/s` (`1,650 mrad/s` prototype cap) |
| Max linear speed in Gazebo | `0.4 m/s` |

## Subsystems

| Subsystem | Question it answers |
| --- | --- |
| [Teleop and rover control](system/teleop-and-control.md) | How does a command move the wheels, and how does the rover stop safely? |
| [Comms and mission control](system/comms.md) | How do video and commands fit inside the 4,000 kbps limit? |
| [Sensors](system/sensors.md) | What does each sensor measure and where does it sit? |
| [Perception](system/perception.md) | How are boulders, craters and walls found? |
| [Localisation](system/localisation.md) | Where is the rover in the arena? |
| [Navigation and mission](system/navigation-and-mission.md) | What does planning a route and running one digging cycle involve? |
| [Robot model and simulation](system/simulation.md) | How do you test without the real rover? |
