# Localisation

Before the rover can steer past a boulder or back up to the berm, its software needs two numbers: where the rover sits on the arena floor, and which way it faces. Together, that position and heading are the rover's **pose**. Localisation works out that pose from four inputs in layers, because no single sensor tracks it well across a run on sand.

The judges place the rover at a random spot in the start zone, facing north, east, south or west ([The run](../rules.md#the-run)). GPS and compasses aren't allowed ([Not allowed](../rules.md#not-allowed)), so the rover has no arena position when it starts. Before hands-free autonomy begins, the operator can drive inside the start zone by remote control to point the front camera at the arena beacon and fix the starting pose.

For exact topic names, message types, QoS settings and limits, see [Localisation interfaces](../interfaces/localisation.md). The code is in [`src/innex_localisation/`](../../src/innex_localisation/).

## Wheel odometry and the gyroscope

Encoders on the wheel motors count shaft turns. Multiplying those counts by wheel circumference gives a first guess at distance driven. Adding small motions together like this is called **odometry**. On loose sand, paddle tyres sink and drag sideways during skid-steer turns ([Skid-steer kinematics](teleop-and-control.md#skid-steer-kinematics)), so the wheels turn further than the rover moves. Every turn adds a little more error, and the encoders can't detect it.

The Ouster OS1-128 contains a 6-axis inertial measurement unit (**IMU**) with no magnetometer ([Compass compliance](sensors.md#compass-compliance)). Its **gyroscope** measures turn rate directly, so tyre slip doesn't affect it. A still gyroscope doesn't read quite zero, though, and over several minutes that tiny offset turns into a wrong heading. Whenever the wheels have been still for 0.5 s, `lidar_odometry_node` averages the gyroscope's readings to find that offset, then subtracts it from then on.

Without a compass, the gyroscope has no fixed north. It only tracks turns relative to the starting heading.

## LiDAR odometry

Spinning tyres don't move the walls. If the rover compares the latest 3D LiDAR scan with the wall surfaces it has already mapped, it can measure how far it actually moved. `lidar_odometry_node` runs this step 10 times a second, once for each turn of the Ouster.

It starts with a guess: the turn from the gyroscope and the forward distance from the wheels. Because the Ouster takes 0.1 s to rotate, a moving rover smears each scan across that tenth of a second. The Ouster records when it measured each point, so the node uses its guess to undo the smear.

Next, the node drops points on the ground, above the walls and on the rover itself. It slides the remaining points over a local map of small surface patches until they fit, then adds the scan to that map. This matcher is **VGICP** (voxelised generalised iterative closest point), from the `small_gicp` library. Because each point matches a surface patch instead of a single neighbour, points on a flat wall can slide along the patch without dragging the fit backward.

![Two views from above: under First guess, new LiDAR scan points sit at an angle to the walls and boulder in the map; under After matching, the scan has shifted until the points lie on them](../images/scan-matching.svg)
*In the first guess, the new scan points sit at an angle to the mapped walls and boulder; after matching, they lie on them.*

When tyres slip, the guess is wrong, so the fit has to be free to move away from it. The further it moves, the better the match must be. A boulder can also push the rover sideways while the wheels report nothing. If the last scan showed such a slide, the node tries a second fit that assumes the slide carried on, and keeps the better of the two.

The code uses the walls as the LiDAR finds them and contains no arena dimensions, because the rules forbid hard-coding them. Read [Navigation and sensing](../rules.md#navigation-and-sensing) before you use the walls for anything new. You can read the maths top to bottom in [`lidar_odometry.py`](../../src/innex_localisation/innex_localisation/lidar_odometry.py).

Two limits remain. Tiny alignment errors add up over long drives, and a rectangular pit looks the same when rotated 180 degrees. Wall scans alone can't tell the start end from the excavation end.

## Arena beacon

To tie the rover's local motion to the arena and cancel long-term drift, localisation uses one fixed landmark: a square **AprilTag** mounted on the beacon frame near the start zone, facing the construction zone.

An AprilTag is a printed black-and-white marker of known size (a **fiducial**). The width of the black square is a setting, so `apriltag_ros` can work out the distance and angle from the camera to the tag using the square's size and shape in the image. Flat tags get harder to read at the far end of the pit: from the excavation zone, the beacon sits roughly 6.6 m away, and the camera views the tag from about 71 degrees to one side, so the square looks narrow. LiDAR odometry bridges the gaps between sightings.

`lidar_odometry_node` tracks how far the rover has moved since it started, and each good tag sighting gives the rover's position in the arena. Together, they give the place in the arena where LiDAR odometry started. `arena_pose_node` works that out from each good sighting and takes the median of the last 30, so one bad sighting has almost no effect. It waits for 3 sightings before it publishes anything. After a long gap, the old sightings have to be replaced before the median settles on the new position. At 5 camera images a second, 30 good sightings take at least 6 seconds, so keep the tag in view for that long before the rover dumps.

Warning: the tag's coordinates in [`arena_pose.yaml`](../../src/innex_localisation/config/arena_pose.yaml) match the simulator. Measure the real beacon and change them before you trust `/odometry/global` on the rover. An error in `tag_position` shifts every arena coordinate by the same distance, and an error in `tag_facing` swings them all around the tag.

## Coordinate frames

Mixing smooth local motion with occasional beacon fixes breaks steering if everything shares one frame. Suppose the rover drives 3 m across the obstacle zone and picks up 25 cm of sideways drift on loose sand. Halfway past a boulder, the front camera detects the tag and shifts the arena position 25 cm sideways in one update.

With a single frame, the rover's position moves 25 cm off its path in an instant. The path follower corrects this with a sharp turn, which can steer the rover into the boulder. Ignoring the tag avoids the jump but leaves the route planner 40 cm off target at the berm.

[REP 105](https://www.ros.org/reps/rep-0105.html) solves both problems by chaining two frames above `base_link`, the frame attached to the rover:

- `map` stays fixed to the arena.
- `odom` starts where `lidar_odometry_node` began and drifts smoothly without jumping.

![Graph of sideways position against distance driven: drift builds to 25 cm until the tag is seen, then the position in map jumps back to the true path while the position in odom carries on smoothly](../images/map-odom.svg)
*Drift builds to 25 cm until the tag is seen. The position in `map` jumps back to the true path, while the position in `odom` carries on smoothly.*

This chain also fits a rule of **TF** (ROS 2's transform library): every frame has one parent. If both nodes published `map -> base_link`, listeners would receive conflicting transforms. On INNEX-1, `lidar_odometry_node` is the only publisher of `odom -> base_link`, and `arena_pose_node` is the only publisher of `map -> odom`. Wheel odometry publishes neither.

## Failures you meet first

- Lost scans: one LiDAR scan is about 3 MB, and Fast DDS drops it silently unless the sender loaded `scripts/env.sh`. `lidar_odometry_node` counts the gaps and logs a warning.
- Silent wheel topic: LiDAR odometry keeps running without `/wheel/odom`, but it stops updating the gyroscope offset until wheel messages return.
- Tag out of view: each pose carries a **covariance**, a measure of how uncertain it is. It doesn't grow while the tag is hidden, so a small covariance doesn't mean the pose is fresh. Check `/oak_front/apriltag/detections` when you need a recent sighting.
- Restart during a run: if `lidar_odometry_node` restarts, its frame resets to a new origin. `arena_pose_node` stops publishing `/odometry/global` and `map -> odom` until it accepts 3 new tag sightings.

## Further reading

- [Localisation interfaces](../interfaces/localisation.md) and [Competition rules](../rules.md#navigation-and-sensing)
- [REP 103](https://www.ros.org/reps/rep-0103.html) and [REP 105](https://www.ros.org/reps/rep-0105.html)
- [small_gicp](https://github.com/koide3/small_gicp) and [apriltag_ros](https://index.ros.org/p/apriltag_ros/)

Autonomy track: Previous [Perception](perception.md) · Next [Navigation and mission](navigation-and-mission.md)
