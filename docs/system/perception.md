# Perception

As the rover drives towards a boulder or a crater, its software has to turn 3D point clouds and depth images into a map of hazards. Perception reads scans and depth images from [Sensors](sensors.md), detects boulders, craters and pit walls, and publishes them for [Navigation and mission](navigation-and-mission.md).

Perception doesn't work out where the rover is in the arena. [Localisation](localisation.md) supplies that pose, and perception publishes obstacles in the rover's body frame (`base_link`) so each hazard stays tied to the rover instead of a moving camera. The code is in [`src/innex_perception/`](../../src/innex_perception/), and all topic names and exact thresholds are in [Perception and sensor interfaces](../interfaces/perception.md).

A **point cloud** is a list of 3D points, one for each place where a laser beam hit something. Drawn together, the points show the shapes around the sensor.

![A street junction drawn only with dots. Buildings, trees and cars are clear, and rings of dots spread out over the road.](../images/point-cloud.jpg)
*A street measured by an Ouster OS1. The rings on the road are the lowest beams, which hit the ground as the sensor turns. [Image](https://commons.wikimedia.org/wiki/File:Ouster_OS1-64_lidar_point_cloud_of_intersection_of_Folsom_and_Dore_St,_San_Francisco.png): Daniel L. Lu, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).*

## Boulders and craters

The two side views below show what happens when LiDAR beams strike a boulder and when they pass over a crater.

![A LiDAR on the left sends beams down at the sand. The beams that meet a boulder all return from its front face, above the ground. The beams that pass over the near edge of a crater return from its far wall, below the ground, and leave a gap in the returns from the sand.](../images/boulder-crater.svg)
*The thin grey lines are sensor beams, and the bright white dots are where they hit. The boulder blocks the sand behind it, while the crater leaves a gap before its far wall.*

In the top view, beams hit flat sand in front of the boulder, then climb its front face and return white dots above the ground line. Behind the boulder, the rock blocks every beam, leaving the sand hidden. Obstacles that rise above the floor are called **positive obstacles**.

To separate boulders from the sand, `hazard_detector` first estimates where the flat sand lies around the rover. It takes Ouster points in a ring from `1.0 m` to `6.0 m` away and fits a flat plane to them. It then lowers the weight of points that sit far from that plane, such as boulders, and fits the plane a second time. This two-step method is called **iteratively reweighted least squares (IRLS)**.

If the LiDAR plane goes stale for more than a second, the node falls back to a slow tilt estimate from the 6-axis gyroscope and accelerometer. Once it has a ground plane, it keeps points sitting at least `0.08 m` above it (up to `1.10 m`) as boulders.

In the bottom view, a crater works the opposite way. Because the LiDAR and cameras view the floor at a shallow angle, the near lip blocks the beam from reaching the crater floor. The white dots stop on the flat sand at the near rim, vanish across the gap, and start again on the far inner wall below the ground line. Drops below ground level are called **negative obstacles**.

Empty gaps on sand have more than one cause: a crater, the shadow behind a boulder, a dark patch that absorbs infrared light, or ground beyond the projector's range. Missing a real crater risks a 30-point penalty if a wheel drops in, while marking every gap as a crater blocks clear sand.

`hazard_detector` therefore uses two separate rules to publish `/perception/craters`.

The first rule looks for points below the ground plane. Depth points lower than `-0.055 m` (or LiDAR points lower than `-0.060 m`) count as a crater if enough of them cluster together in the same small square. Standard 2D costmap layers ignore points below ground, so the node flips their height to `z = +0.20 m` before publishing them.

The second rule looks for the empty gap itself. It scans up each column of a downsampled depth image. When valid sand vanishes across a gap of `0.25 m` to `1.00 m` and returns further out, the node checks the height just before the gap.

If that near edge rises above the sand, it's a boulder shadow, and the node ignores it. If the near edge sits flat on the sand, the node places crater points across the gap.

Viewing distance decides which sensor detects each hazard. Inside `1.80 m` of the front-left Ouster mount, the lowest LiDAR beam passes above flat ground ([LiDAR field of view](sensors.md#lidar-field-of-view)). The front and rear OAK-D Pro cameras cover that near sand and the shadow behind the rover's back-right corner.

## Occupancy and memory

Suppose a boulder two metres ahead hides the patch of sand behind it. Treating every hidden cell as clear drives the rover straight into craters sitting in that shadow. Treating every hidden cell as blocked traps the rover where it stands.

Costmaps solve this by giving each cell on the arena floor one of three states: **free** (confirmed flat sand), **hazard** (a confirmed boulder, crater or wall) and **unknown** (not yet measured). That split lets a planner prefer confirmed free cells while advancing up to the edge of unknown space as sensors uncover more of the pit.

Hazards also need careful memory. Once a boulder passes beside the middle axle, neither camera detects it, and it sits inside the LiDAR's blind ring. Dropping detections straight away lets the rear wheels clip the rock during a turn. Keeping them forever causes the opposite problem: a brief cloud of digging dust blocks a clear lane for the rest of the run.

A positive-obstacle layer can clear dust by tracing a straight line from the sensor to each new ground hit and clearing every cell along that line. That's why `/perception/clearing/*` stays stamped in each sensor's own frame.

A crater layer can't clear cells that way. A line from the sensor to flat sand behind a crater passes straight over the crater and erases it. A crater layer therefore marks craters without continuous clearing, and only clears a small area locally if stale marks block a goal.

## Spatial filters

Three filtering ideas act at different points in the stack:

- A **crop box** drops 3D points inside a fixed box around the rover. `hazard_detector` uses one for the chassis and a second moving box for the bucket ladder (tracking `ladder_lift_joint` from `/joint_states`), so software never mistakes the 15 cm overhanging ladder for a boulder.
- An **image mask** blanks fixed 2D pixel regions before stereo matching or tag detection, hiding a bracket at the edge of a lens.
- A **keepout zone** is a planner-level polygon marking off-limits areas. Competition rules forbid hard-coding the arena's `7.9 m × 4.4 m` dimensions, so static rectangular fences can't represent the pit walls. Wall positions must come from live sensor returns.

## Arena walls

Any 360-degree Ouster scan inside the Moon Yard hits the wooden pit walls. `hazard_detector` keeps wall handling behind one parameter, `allow_wall_obstacles` (see [Perception and sensor interfaces](../interfaces/perception.md#positive-obstacles-boulders-and-walls)). Live wall returns enter `/perception/boulders` without hard-coding arena size, and the stage can be switched off in one line if the final 2027 rulebook restricts wall sensing ([Organiser clarifications](../rules.md#organiser-clarifications-provisional)).

## Further reading

- [Perception and sensor interfaces](../interfaces/perception.md) and [Competition rules: Autonomy penalties](../rules.md#autonomy-penalties)
- [`src/innex_perception` README](../../src/innex_perception/README.md)
- [Ouster OS1 Rev 7 datasheet, version 3p1](https://data.ouster.io/downloads/datasheets/datasheet-rev7-v3p1-os1.pdf)
- [OAK-D Pro specifications](https://docs.luxonis.com/hardware/products/OAK-D%20Pro) and [DepthAI v3](https://docs.luxonis.com/software-v3/depthai/)

Autonomy track: Previous [Sensors](sensors.md) · Next [Localisation](localisation.md)