# Localisation

Before the rover can steer past a boulder or back up to the berm, its software needs two numbers: where the rover is on the arena floor, and which way it faces. Together, that position and heading are the rover's **pose**. No single sensor gives a good pose for a whole run on sand, so localisation combines four: the wheel encoders, a gyroscope, the LiDAR and a camera.

The judges place the rover at a random spot in the start zone, facing north, east, south or west ([The run](../rules.md#the-run)). GPS and compasses aren't allowed ([Not allowed](../rules.md#not-allowed)), so the rover has no arena position when it starts. Before hands-free autonomy begins, the operator can drive inside the start zone by remote control to point the front camera at the arena beacon, which gives the starting pose.

For exact topic names, message types, QoS settings and limits, see [Localisation interfaces](../interfaces/localisation.md). The code is in [`src/innex_localisation/`](../../src/innex_localisation/).

## Wheel odometry and the gyroscope

Encoders on the wheel motors count shaft turns. Multiplying those counts by wheel circumference gives a first guess at distance driven. Adding small motions together like this is called **odometry**. On loose sand, paddle tyres sink and drag sideways during skid-steer turns ([Skid-steer kinematics](teleop-and-control.md#skid-steer-kinematics)), so the wheels turn further than the rover moves. The encoders count wheel rotation, so they don't detect slip, and the error grows with every turn.

The Ouster OS1-128 contains a 6-axis inertial measurement unit (**IMU**) with no magnetometer ([Compass compliance](sensors.md#compass-compliance)). Its **gyroscope** measures turn rate directly, so tyre slip doesn't affect it. A still gyroscope doesn't read quite zero, though, and over several minutes that tiny offset turns into a wrong heading. Whenever the wheels have been still for 0.5 s, `lidar_odometry_node` averages the gyroscope's readings to find that offset, then subtracts it from then on.

A gyroscope measures how far the rover has turned since it started. It doesn't measure which way the rover faced at the start.

## LiDAR odometry

Say the wheels spin in loose sand and the rover stays where it is. The encoders report that it drove forward. The LiDAR measures the same distance to the walls as before, which shows that it didn't move.

This is the idea behind **LiDAR odometry**: compare each new scan with the earlier ones, and work out how far the rover moved from how the walls and boulders shifted. `lidar_odometry_node` does this 10 times a second, once for each turn of the Ouster.

The node starts with a guess at the movement: the turn from the gyroscope and the forward distance from the wheels. It uses the guess twice. The first use is to correct the scan. The Ouster takes 0.1 s to turn once, and the rover moves during that time, so the points in one scan are measured from slightly different places. The Ouster records when it measured each point, so the node can shift them all to where they'd be if the LiDAR had measured them at the same moment, at the end of the turn.

Next, the node drops points on the ground, above the walls and on the rover itself. It places the remaining points on a map built from the earlier scans, using the guess for where the rover is.

![Two views from above. Under First guess, the rover and its scan are turned by the same angle, so the scan points cross the walls in the map. Under After matching, the points lie on the walls and the boulder.](../images/scan-matching.svg)
*The lines are the walls and boulder in the map. The dots are the new scan. The error in the guess is drawn larger than usual.*

The guess is never exact, because the wheels slip and the gyroscope has a small error. On the left, it has the rover turned 7 degrees from its real heading and a little out of place. The LiDAR measures every point from the rover, so the whole scan is drawn with the same 7 degree error, and its points sit at an angle to the walls. The walls haven't moved, so that angle is the error in the guess.

The node then turns and moves the scan until the points lie on the walls, as on the right. It turns and moves the rover's pose by the same amount, which corrects the guess. Last, it adds the scan to the map.

The method for lining up the points is called **VGICP**, from the [`small_gicp`](https://github.com/koide3/small_gicp) library. The letters stand for voxelised generalised iterative closest point, and each part of the name is one part of the method:

- Iterative closest point: match each scan point to the nearest part of the map, move the scan to bring the pairs closer together, and repeat until it stops improving.
- Generalised: match each point to a small flat patch of wall instead of a single point. Two scans hit different spots on the same wall. Matching point to point would shift the scan along the wall to line up those spots, even if the rover hadn't moved.
- Voxelised: divide the map into 0.3 m cubes, called voxels, and store one patch for each cube. Finding the nearest patch is then quick enough to do 10 times a second.

The node doesn't accept a match that's far from the guess unless the points line up much better there. This stops a poor match from moving the rover to the wrong place. Sometimes the guess is wrong for a good reason, such as a boulder pushing the rover sideways, which the wheels can't measure. If the last scan showed the rover moving in a way the wheels missed, the node also tries a guess that adds the same movement again, and keeps whichever match is better.

The code uses the walls as the LiDAR finds them and contains no arena dimensions, because the rules forbid hard-coding them. Read [Navigation and sensing](../rules.md#navigation-and-sensing) before you use the walls for anything new. You can read the maths top to bottom in [`lidar_odometry.py`](../../src/innex_localisation/innex_localisation/lidar_odometry.py).

LiDAR odometry has two limits. Each match has a small error, and these add up over a long drive. The pit is also a rectangle, so its walls look the same from both ends, and a scan can't show which end the rover is at. The arena beacon fixes both.

## Arena beacon

The beacon is a flat matte board carrying a 2×2 grid of four **AprilTags** (`tag36h11`, IDs `0` to `3`) on a frame near the start zone, facing the construction zone. It never moves, and its place in the arena is known, so a front or rear camera image of it is enough to work out where the rover is.

An AprilTag is a printed black-and-white marker, a little like a QR code. The pattern of white cells gives its ID. The width of each black square is a setting, so `apriltag_ros` can work out the distance and angle from the camera to each visible tag using its size and shape in the image.

![The same AprilTag twice. From in front, it's a black square with a pattern of white cells. From 71 degrees to the side, it looks a third as wide and the cells are hard to tell apart.](../images/apriltag.svg)
*Tag 0 from the 2×2 beacon board (IDs 0 to 3).*

The board gets harder to read at the far end of the pit. From the excavation zone, the beacon is roughly 6.6 m away and the camera views it from about 71 degrees to one side, so each square looks small and narrow. When neither camera can find the board, LiDAR odometry keeps the position up to date.

`lidar_odometry_node` tracks how far the rover has moved since it started, and each good camera image of the beacon gives one estimate of the rover's position in the arena (combining all accepted tags visible in that image). Together, they give the place in the arena where LiDAR odometry started. `arena_pose_node` takes the median of the last 30 images, so one bad image has almost no effect. It waits for 3 distinct images before it publishes anything. After a long gap, those 30 are mostly old, so the node needs new images to replace them before the position is right again. At 5 camera images a second, 30 good images take at least 6 seconds, so keep the board in view for that long before the rover dumps.

Warning: the tag's coordinates in [`arena_pose.yaml`](../../src/innex_localisation/config/arena_pose.yaml) match the simulator. Measure the real beacon and change them before you trust `/odometry/global` on the rover. An error in `tag_position` shifts every arena coordinate by the same distance, and an error in `tag_facing` rotates them all around the tag.

## Coordinate frames

A **coordinate frame** is an origin and a set of axes to measure positions from. Using one frame for everything causes a problem when the tag comes into view. Suppose the rover drives 3 m across the obstacle zone and picks up 25 cm of sideways drift on loose sand. Halfway past a boulder, the front camera detects the tag and shifts the arena position 25 cm sideways in one update.

With a single frame, the rover's position moves 25 cm off its path in an instant. The path follower corrects this with a sharp turn, which can steer the rover into the boulder. Ignoring the tag avoids the jump, but then the route to the berm is planned from a position that's 25 cm wrong.

The answer is to keep two positions, one for steering and one for planning. Each is measured in its own frame, and ROS has standard names for them ([REP 105](https://www.ros.org/reps/rep-0105.html)). The frame fixed to the rover is called `base_link`.

- `odom` starts where the rover was when `lidar_odometry_node` started. The position in `odom` drifts slowly but never jumps, so steering uses it.
- `map` is fixed to the arena. The position in `map` jumps when the tag corrects it, but that removes the drift, so planning uses it.

![Graph of sideways position against distance driven: drift builds to 25 cm until the tag is seen, then the position in map jumps back to the true path while the position in odom carries on smoothly](../images/map-odom.svg)
*Drift builds to 25 cm until the tag is seen. The position in `map` jumps back to the true path, while the position in `odom` carries on smoothly.*

A **transform** says where one frame is relative to another, and **TF** is the ROS 2 library that shares them. TF links the frames in a line: `map` to `odom`, then `odom` to `base_link`. Each link needs exactly one publisher, because two would send conflicting positions. On INNEX-1, `lidar_odometry_node` is the only publisher of `odom -> base_link`, and `arena_pose_node` is the only publisher of `map -> odom`. Wheel odometry publishes neither.

## Common problems

- Lost scans: one LiDAR scan is about 3 MB, and Fast DDS, which carries ROS messages between programs, drops it without an error unless the sender loaded `scripts/env.sh`. `lidar_odometry_node` counts the gaps and logs a warning.
- Silent wheel topic: LiDAR odometry keeps running without `/wheel/odom`, but it stops updating the gyroscope offset until wheel messages return.
- Tag out of view: each pose includes a **covariance**, a measure of how uncertain it is. It doesn't grow while the beacon is out of view, so a small covariance doesn't mean the pose is fresh. Check `/oak_front/apriltag/detections` and `/oak_rear/apriltag/detections` when you need a recent sighting.
- Restart during a run: if `lidar_odometry_node` restarts, its frame resets to a new origin. `arena_pose_node` stops publishing `/odometry/global` and `map -> odom` until it accepts 3 new tag sightings.

## Further reading

- [Localisation interfaces](../interfaces/localisation.md) and [Competition rules](../rules.md#navigation-and-sensing)
- [REP 103](https://www.ros.org/reps/rep-0103.html) and [REP 105](https://www.ros.org/reps/rep-0105.html)
- [apriltag_ros](https://index.ros.org/p/apriltag_ros/)
