# Sensors

While the rover drives across the pit, its cameras, LiDAR and inertial sensor turn the arena into timestamped measurements. Those measurements go to [Perception](perception.md) to find hazards, to [Localisation](localisation.md) to estimate the rover's pose, and to [Comms](comms.md) as compressed video for the operator. The six wheel encoders enter the software through [Teleop and rover control](teleop-and-control.md).

The sensor mounts and axes are defined in [`innex_description`](../../src/innex_description/README.md). [`innex_video`](../../src/innex_video/README.md) runs the physical OAK-D Pro cameras, publishing H.264 video and 5 Hz colour images. [`innex_sim`](../../src/innex_sim/README.md) publishes simulated cameras, depth images and `/ouster/points` in Gazebo Harmonic. For exact topic names, rates and QoS settings, see [Perception and sensor interfaces](../interfaces/perception.md).

## Measurement metadata

Say the rover is turning at 0.4 rad/s and a LiDAR scan takes 250 ms to reach the software. The rover turns nearly 6 degrees in that time. If the software records the arrival time instead of the time the laser fired, it places every boulder in that scan 6 degrees off. A rock four metres away shifts by 40 cm on the map.

Every sensor message therefore includes a **timestamp** showing when the sensor captured the scene. On the OAK-D Pro cameras, `video_relay` shifts DepthAI's hardware capture clock onto the ROS clock instead of using arrival time. It also reads the camera's lens measurements (focal length and image centre) from the camera's own memory, so the software can turn pixels into accurate angles.

A message also includes a **frame**, which says where the sensor is mounted on the rover and which way it faces. `robot_state_publisher` broadcasts those positions from the shared robot model (see [Simulation](simulation.md)). If the front camera is bolted 5 cm left of its model position, every AprilTag position and depth point carries that same 5 cm offset.

Last, a message includes a **covariance**, which states how spread out the sensor's error usually is. Localisation uses it to weigh competing readings ([Localisation](localisation.md)). If a noisy detector reports a tiny covariance, one poor frame pulls the pose off course.

## Stereo depth on sand

A stereo camera measures depth by matching a patch of pixels in the left image to the same patch in the right image. Distance comes from how far the patch shifted sideways between the two lenses. That works well on textured boulders and wooden walls.

Flat sand breaks ordinary stereo, because one patch of sand looks much like the patch ten centimetres beside it. With nothing distinct to match, passive stereo leaves empty gaps across the floor.

Each Luxonis OAK-D Pro uses **active stereo** instead. An infrared laser projector casts a pattern of dots onto the sand ahead of the rover. Even on plain sand, the matcher can pair those dots across the two lenses and compute depth. The dots dim with distance and bright overhead light, so active stereo works best within a few metres of the rover.

![The front of an OAK-D Pro, a wide flat camera with one lens at each end and one in the middle.](../images/oak-d-pro.png)
*The OAK-D Pro. The two outer lenses are the stereo pair, and the middle one takes the colour video. The dot projector is beside the middle lens. Image: Luxonis.*

## LiDAR field of view

The Ouster OS1-128 Rev 7 spans 42.4 degrees vertically, from 21.2 degrees above level to 21.2 degrees below it ([Rev 7 datasheet, version 3p1](https://data.ouster.io/downloads/datasheets/datasheet-rev7-v3p1-os1.pdf)). Older Ouster revisions span 45 degrees, so check the revision label on the unit.

![An Ouster OS1, a squat metal cylinder with a dark band round it.](../images/ouster-os1.png)
*The Ouster OS1. The laser beams leave through the dark band and sweep all the way round. Image: Ouster.*

When the LiDAR mounts level above the rover, its lowest beam points down at 21.2 degrees. That beam passes over the sand beside the wheels and first hits flat ground at a distance set by the mount height:

```text
nearest level-ground hit = LiDAR height / tan(21.2 degrees)
```

At 0.60 m high, the innermost ring hits flat ground about 1.55 m from the sensor. Raising the mount clears the rover's bodywork, but it also pushes that first hit further out and widens the blind ring around the wheels.

On INNEX-1, a fixed bracket on the front-left corner holds the Ouster with its optical centre `0.70 m` above the ground ([`innex_1.urdf.xacro`](../../src/innex_description/urdf/innex_1.urdf.xacro)). That height keeps the sensor inside the `0.75 m` stowed height limit ([Before we compete](../rules.md#before-we-compete)), with no moving parts and no intrusion into the bed.

From that corner, the LiDAR has a clear `278`-degree horizontal view and first hits flat ground `1.80 m` away. Its beams also strike the back-right corner of the rover, so `lidar_odometry_node` and `hazard_detector` crop out points inside the body box. The front and rear OAK-D Pro cameras are mounted about `0.70 m` high (`0.695 m` in the URDF), pitched 15 degrees down, to cover the near sand and the space behind the rover.

![Side view of the rover. A LiDAR 0.70 m above the ground sends its lowest beam down to flat ground 1.80 m away, leaving a gap in front of the wheels.](../images/lidar-height.svg)
*The lowest beam points 21.2 degrees down. Raising the LiDAR pushes the first ground hit further out and widens the gap beside the wheels.*

## Quality of service

Suppose a camera publishes 15 depth frames per second and high CPU load briefly stalls the obstacle detector. If ROS stores every missed frame and resends dropped packets in order, the detector ends up reading two-second-old images while the rover keeps driving.

In ROS 2 Jazzy, **quality of service (QoS)** settings decide whether a topic waits for missed packets or prefers fresh data. Sensor topics normally use `BEST_EFFORT`, which drops lost packets instead of waiting for resends, and keep only the latest 5 messages.

Uncompressed colour images on the Jetson (`1280x720`) are `2.76 MB` each. Fast DDS splits each large picture into small UDP packets to send it, and if a single packet is lost, the receiver drops the whole picture. Keeping those local image topics `RELIABLE` with a queue depth of 1 avoids losing a whole frame to one dropped packet without building up old frames.

One mismatch fails silently: a `BEST_EFFORT` publisher and a `RELIABLE` subscriber don't connect, and many ROS 2 commands print no error. Whenever a sensor topic stays silent, inspect both ends:

```bash
ros2 topic info --verbose /topic_name
```

## Compass compliance

Competition rules ban compasses completely, and judges ask teams to show how any onboard magnetometer is disabled or absent.

- The Ouster OS1-128 contains a 6-axis IMU (3-axis gyroscope and 3-axis accelerometer) with no magnetometer hardware inside, so inspectors can confirm compliance directly.
- Luxonis OAK-D Pro cameras often include a 9-axis BNO086 IMU with a magnetometer, though some batches fit a 6-axis BMI270. Check the IMU chip reported by each unit, and configure any OAK IMU driver to publish raw gyroscope and accelerometer channels or the magnetometer-free game rotation vector only.

## Further reading

- [Perception and sensor interfaces](../interfaces/perception.md) and [Competition rules: Navigation and sensing](../rules.md#navigation-and-sensing)
- [`innex_video` README](../../src/innex_video/README.md) and [`innex_description` README](../../src/innex_description/README.md)
- [OAK-D Pro specifications](https://docs.luxonis.com/hardware/products/OAK-D%20Pro) and [DepthAI v3](https://docs.luxonis.com/software-v3/depthai/)
- [Ouster OS1 Rev 7 datasheet, version 3p1](https://data.ouster.io/downloads/datasheets/datasheet-rev7-v3p1-os1.pdf) and [ouster-ros](https://github.com/ouster-lidar/ouster-ros)
- [Quality of service settings](https://docs.ros.org/en/jazzy/Concepts/Intermediate/About-Quality-of-Service-Settings.html)

Autonomy track: Next [Perception](perception.md)