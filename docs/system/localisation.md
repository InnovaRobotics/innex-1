# Localisation

Before the rover can steer around a boulder or back up to the berm, its software needs two facts: where the rover sits on the arena floor and which way it faces. Together, that position and heading are the rover's **pose**. Localisation estimates the pose from wheel motion, a gyroscope, LiDAR scans and the beacon on the arena frame, along with a measure of how uncertain that estimate is.

[Navigation and mission](navigation-and-mission.md) uses the pose to plan and follow routes across the arena, and [Perception](perception.md) uses it to place detected boulders and craters onto the arena floor. To compute the estimate, localisation reads wheel encoder counts from [Teleop and rover control](teleop-and-control.md) alongside IMU data, camera images and LiDAR point clouds from [Sensors](sensors.md).

**Status:** `src/innex_localisation` has LiDAR odometry, tag detection and the arena position, tested on recordings from the simulator. Nobody has run it on the Jetson or the real rover. The Ouster driver's launch file is still open in [Chunk 2 in Software interfaces](../interfaces.md#chunk-2-localisation).

| Sensor layer | ROS 2 package / node | Topic | Role |
| --- | --- | --- | --- |
| Wheel encoders | `innex_drive_bridge` / Gazebo | `/wheel/odom` | First guess at distance driven |
| 6-axis IMU | `ouster_ros` | `/ouster/imu` | First guess at turn |
| LiDAR odometry | `lidar_odometry_node` | `/lidar/odom` | Position since the start |
| Arena beacon | `apriltag_ros` + `arena_pose_node` | `/odometry/global` | Position in the arena |

## Starting pose

The judges place the rover at a random spot and cardinal heading inside the 2 m by 2 m start zone ([The run](../rules.md#the-run)), and GPS and compasses are banned ([Not allowed](../rules.md#not-allowed)), so the rover starts with no knowledge of its arena coordinates.

Before announcing hands-free autonomy, the operator can drive inside the start zone by remote control to bring the single-face arena beacon into camera view and fix the starting pose.

## Sensor layers

No single sensor on INNEX-1 tracks the pose reliably across a full run on sand. Each source compensates for a limitation in the others, so localisation combines four inputs in layers.

### Wheel odometry

Quadrature encoders on the six wheel motors count shaft rotations; multiplying those counts by wheel circumference gives distance travelled. Summing small motion increments over time like this is called **odometry**.

On loose sand, counting wheel turns overestimates motion because paddle tyres sink and drag sideways during skid-steer turns (see [Skid-steer kinematics](teleop-and-control.md#skid-steer-kinematics)). Encoders cannot detect tyre slip, so every turn adds permanent drift.

### IMU gyroscope

Inside an inertial measurement unit (IMU), a **gyroscope** measures body angular velocity directly, giving turn rate regardless of tyre slip. A gyroscope that is standing still does not read quite zero, and over several minutes that small error turns into a wrong heading. Whenever the wheels have been still for half a second, `lidar_odometry_node` takes what the gyroscope reads as this error and subtracts it from then on. Without a compass, the IMU measures relative turns rather than arena north.

INNEX-1 reads the Ouster OS1-128's magnetometer-free 6-axis IMU directly (see [Compass compliance](sensors.md#compass-compliance)).

### LiDAR odometry

Spinning tyres do not move the walls. If the rover compares what the LiDAR sees now with what it saw before, it can tell how far it has really moved. `lidar_odometry_node` does this about 10 times a second, once for each turn of the Ouster.

It starts with a guess: the turn from the gyroscope and the distance from the wheels. The LiDAR takes 0.1 seconds to turn, and the rover moves in that time, so the scan is smeared. The node uses the guess to undo the smear. It then slides the scan over a map of everything seen so far until the two fit, and adds the scan to the map. The guess may be wrong when tyres slip, so the fit can move away from it, but only as far as the wheels and gyroscope can plausibly be wrong.

The map stores small patches of surface, and the fit matches each point to a patch. This is **VGICP** (voxelised generalised iterative closest point), from the `small_gicp` library. A point on a flat wall can slide along its patch at no cost. Matching single points to single points, as KISS-ICP does, turned the rover's heading back whenever it began to spin.

A boulder can push the rover sideways while the wheels report nothing. If the last scan showed such a slide, the node tries a second fit that assumes the slide carried on, and keeps the better of the two.

The walls are used as they are seen, and no arena dimension appears in the code. The maths is in [`lidar_odometry.py`](../../src/innex_localisation/innex_localisation/lidar_odometry.py) and reads from top to bottom.

Two limits remain: small alignment errors accumulate over long drives, and a rectangular pit looks identical when rotated 180 degrees, so wall scans alone cannot tell the start end from the excavation end.

### Arena beacon

To orient the rover to the arena zones and cancel long-term drift, localisation uses one fixed external reference: the beacon mounted on the frame near the start zone, facing the construction zone.

Markers of known physical size, called **fiducials**, sit on that single flat beacon face. Because an AprilTag detector knows the exact width of the printed black-and-white square, the tag's apparent size and perspective tilt in a camera image give the 3D distance and angle from the lens to the beacon. A single flat square tag suffers planar PnP perspective ambiguity at shallow angles or long range, which can flip estimated yaw between frames; arranging multiple `36h11` markers as a rigid bundle (`tag_bundles`) eliminates that flip, while per-camera child frame names (`beacon_tag_front`, `beacon_tag_rear`) keep front and rear detections from colliding on `/tf`. Retroreflective strips on the same face provide high-intensity returns for the Ouster LiDAR as well.

Camera AprilTag detections lose accuracy at the far end of the pit: from the centre of the excavation zone, the beacon sits roughly 6.6 m away at about 71 degrees off its face normal, where flat tags appear narrow. LiDAR odometry carries the position between sightings.

LiDAR odometry knows how the rover has moved since it started, and a tag sighting says where the rover is in the arena. Together they show where in the arena LiDAR odometry started. `arena_pose_node` works that out afresh from each good sighting and takes the median of the last 30, so one bad sighting has no effect. It needs three sightings before it publishes anything. When the tag comes back into view after a long gap, the correction takes about 4 seconds, so the rover must look at the tag for that long before it dumps.

The tag's place in the arena is a setting in `src/innex_localisation/config/arena_pose.yaml`. The organisers have not published the size of the beacon frame, so the value there matches the simulator and is **not confirmed**. An error in the position moves every arena position by the same amount, and an error in the direction swings them all round the tag.

## Coordinate frames

Combining continuous odometry with occasional beacon fixes creates a control problem if everything shares one coordinate frame. Suppose the rover publishes its pose in a single arena frame and drives 3 m across the obstacle zone, picking up 25 cm of sideways drift on loose sand. Halfway around a boulder, a camera detects the beacon, and localisation shifts the estimated position 25 cm sideways in one update.

To the path-following controller steering past that boulder, the rover appeared to jump 25 cm off its path in an instant. The controller reacts to that sudden position error with a sharp steering correction, which can drive the rover into the boulder it was passing. Ignoring the beacon avoids that sudden steering jump, at the cost of leaving the route planner 40 cm off target when lining up with the berm.

Short-range steering needs a smooth, continuous pose, while arena-wide planning needs drift-free global coordinates. [REP 105](https://www.ros.org/reps/rep-0105.html) provides both at once by chaining two fixed frames above `base_link`:

```mermaid
flowchart LR
    map["map<br/>fixed to arena"] -->|"beacon fix (can jump)"| odom["odom<br/>smooth local origin"]
    odom -->|"LiDAR odometry (continuous)"| base["base_link<br/>on rover"]
```

The transform from `odom` to `base_link` follows continuous motion. It drifts slowly over minutes and never jumps, giving local motion controllers a smooth trajectory to track. The transform from `map` to `odom` holds discrete corrections from the beacon: when a beacon sighting reveals 25 cm of accumulated drift, localisation shifts `map -> odom` by 25 cm, placing the rover at its true arena coordinates for the planner while `base_link` continues smoothly inside `odom`.

This two-step chain also satisfies a structural requirement in ROS 2's transform library (**TF**): every frame has one parent. If an odometry node and a beacon node both published `map -> base_link` directly, subscribers would receive conflicting transforms. Placing `odom` between them gives each link a single publisher.

On INNEX-1, `lidar_odometry_node` publishes `odom -> base_link` and `arena_pose_node` publishes `map -> odom`. The wheels publish neither.

## How often Nav2 gets a position

The LiDAR turns 10 times a second, so Nav2 gets 10 positions a second. The rover keeps moving between them, so the newest one is always a little behind. On eight simulated laps, at up to 0.38 m/s and 48 degrees a second, and assuming a 30 ms delay, it was typically 0.8 cm behind and 5 cm at worst. During fast spins the heading was up to 6 degrees behind, so turns on the spot need a modest speed limit.

A good position matters more than a fast one. In Gazebo, Nav2's own controller turned the rover 90 degrees and followed a 2.5 m weave at 0.3 m/s, twice with each source:

| Source | Rate | Position error at worst | Distance from the target at the end |
| --- | --- | --- | --- |
| `lidar_odometry_node` | 10 Hz | 0.5 cm | 7.5 to 7.6 cm (8 cm was allowed) |
| Wheel odometry | 50 Hz | 8.3 to 9.3 cm | 13.3 to 16.4 cm |

Nav2 also reads the rover's speed from `/lidar/odom`. With that left blank, the 90 degree turn took 15 seconds instead of 4.

## Failure modes

The estimate is only as good as the measurements fed into it. These failures matter most on a rover:

- Lost scans: one LiDAR scan is about 3 MB, and Fast DDS drops scans of that size without an error unless the sender has loaded `scripts/env.sh`. `lidar_odometry_node` counts the gaps and warns.
- A silent wheel topic: LiDAR odometry carries on without the wheels, but it stops learning the gyroscope's error until they return.
- A tag seen badly: a poor sighting is one vote among 30. If most of them are poor, the covariance of `/odometry/global` grows.
- A tag not seen for a long time: the covariance does not grow while the tag is out of view, so it cannot warn you.
- A restart in the run: if `lidar_odometry_node` restarts, it measures from a new place. `arena_pose_node` then publishes nothing until it has seen the tag three more times.
- Late timestamps: stamping a camera frame or LiDAR scan when a ROS callback runs instead of when the sensor captured it pairs the measurement with the wrong point in a turn.
- Inaccurate sensor offsets: if a camera or LiDAR sits tilted by a few degrees from its URDF transform, every measurement carries a constant offset that averaging cannot remove.
- Sparse wall geometry: airborne dust during digging or close-range mounds can block enough of the pit walls to degrade scan matching until the view clears.

## Further reading

- [Software interfaces: Chunk 2 (Localisation)](../interfaces.md#chunk-2-localisation) and [Competition rules](../rules.md#navigation-and-sensing)
- [REP 103](https://www.ros.org/reps/rep-0103.html) and [REP 105](https://www.ros.org/reps/rep-0105.html)
- [small_gicp](https://github.com/koide3/small_gicp), the matching library
- [AprilTag library](https://github.com/AprilRobotics/apriltag) and [apriltag_ros](https://index.ros.org/p/apriltag_ros/)

Autonomy track: Previous [Perception](perception.md) · Next [Navigation and mission](navigation-and-mission.md)
