# Localisation

Before the rover can steer around a boulder or back up to the berm, its software needs two facts: where the rover sits on the arena floor and which way it faces. Together, that position and heading are the rover's **pose**. Localisation estimates the pose by combining wheel motion, inertial measurements, LiDAR scans and the beacon on the arena frame, along with a measure of how uncertain that estimate is.

[Navigation and mission](navigation-and-mission.md) uses the pose to plan and follow routes across the arena, and [Perception](perception.md) uses it to place detected boulders and craters onto the arena floor. To compute the estimate, localisation reads wheel encoder counts from [Teleop and rover control](teleop-and-control.md) alongside IMU data, camera images and LiDAR point clouds from [Sensors](sensors.md).

**Status:** `src/innex_localisation` (`apriltag_ros` front/rear per-camera TF config and `localisation.launch.xml`) and Gazebo Chunk 2 sensor feeds (`/wheel/odom`, `/ouster/imu`, `/ouster/points`, OAK-D RGB, and MCAP replay fixtures) are built on `main`; `ouster_ros`, `kiss_icp`, `beacon_pose_node`, and dual EKF configs follow [Chunk 2 in Software interfaces](../interfaces.md#chunk-2-localisation).

| Sensor layer | ROS 2 package / node | Topic | Role |
| --- | --- | --- | --- |
| Wheel encoders | `innex_drive_bridge` / Gazebo | `/wheel/odom` | Linear speed (`vx`) |
| 6-axis IMU | `ouster_ros` | `/ouster/imu` | Yaw rate (`vyaw`), roll and pitch |
| 3D LiDAR odometry | `kiss_icp` | `/lidar/odom` | Slip-free relative motion |
| Arena beacon | `apriltag_ros` + `beacon_pose_node` | `/localisation/beacon_pose` | Arena-fixed `map` pose |
| Dual EKF fusion | `robot_localization` (`ekf_local`, `ekf_global`) | `/odometry/local`, `/odometry/global` | Publishes `map -> odom -> base_link` |

## Starting pose

The judges place the rover at a random spot and cardinal heading inside the 2 m by 2 m start zone ([The run](../rules.md#the-run)), and GPS and compasses are banned ([Not allowed](../rules.md#not-allowed)), so the rover starts with no knowledge of its arena coordinates.

Before announcing hands-free autonomy, the operator can drive inside the start zone by remote control to bring the single-face arena beacon into camera view and fix the starting pose.

## Sensor layers

No single sensor on INNEX-1 tracks the pose reliably across a full run on sand. Each source compensates for a limitation in the others, so localisation combines four inputs in layers.

### Wheel odometry

Quadrature encoders on the six wheel motors count shaft rotations; multiplying those counts by wheel circumference gives distance travelled. Summing small motion increments over time like this is called **odometry**.

On loose sand, counting wheel turns overestimates motion because paddle tyres sink and drag sideways during skid-steer turns (see [Skid-steer kinematics](teleop-and-control.md#skid-steer-kinematics)). Encoders cannot detect tyre slip, so every turn adds permanent drift.

### IMU gyroscope

Inside an inertial measurement unit (IMU), a **gyroscope** measures body angular velocity directly, giving turn rate regardless of tyre slip. Over several minutes, tiny zero-offset bias still causes integrated heading to drift, and without a compass the IMU measures relative turns rather than arena north.

INNEX-1 reads the Ouster OS1-128's magnetometer-free 6-axis IMU directly (see [Compass compliance](sensors.md#compass-compliance)).

### LiDAR odometry

To track motion without relying on wheel grip, `kiss_icp` compares consecutive Ouster OS1-128 point clouds captured 100 ms apart and aligns the rigid wooden pit walls between them using **iterative closest point (ICP)**. The translation and rotation required to lock the walls together gives the rover's motion over that interval, independent of tyre slip and without hard-coding arena dimensions. Because `kiss_icp` publishes poses on `kiss/odometry` (remapped to `/lidar/odom`) with an empty zero `twist` field, both EKF nodes differentiate consecutive poses (`odom1_differential: true`) and apply a Mahalanobis outlier gate (`odom1_pose_rejection_threshold`) so dust-induced scan jumps cannot corrupt the estimate.

Two limits remain: small alignment errors accumulate over long drives, and a rectangular pit looks identical when rotated 180 degrees, so wall scans alone cannot tell the start end from the excavation end.

### Arena beacon

To orient the rover to the arena zones and cancel long-term drift, localisation uses one fixed external reference: the beacon mounted on the frame near the start zone, facing the construction zone.

Markers of known physical size, called **fiducials**, sit on that single flat beacon face. Because an AprilTag detector knows the exact width of the printed black-and-white square, the tag's apparent size and perspective tilt in a camera image give the 3D distance and angle from the lens to the beacon. A single flat square tag suffers planar PnP perspective ambiguity at shallow angles or long range, which can flip estimated yaw between frames; arranging multiple `36h11` markers as a rigid bundle (`tag_bundles`) eliminates that flip, while per-camera child frame names (`beacon_tag_front`, `beacon_tag_rear`) keep front and rear detections from colliding on `/tf`. Retroreflective strips on the same face provide high-intensity returns for the Ouster LiDAR as well.

Camera AprilTag detections lose accuracy at the far end of the pit: from the centre of the excavation zone, the beacon sits roughly 6.6 m away at about 71 degrees off its face normal, where flat tags appear narrow. Combining local wheel-plus-IMU motion, global beacon sightings near the start and construction zones, and slip-free LiDAR wall odometry covers the whole arena while keeping a working fallback if wall rules change.

## Coordinate frames

Combining continuous odometry with occasional beacon fixes creates a control problem if everything shares one coordinate frame. Suppose the rover publishes its pose in a single arena frame and drives 3 m across the obstacle zone, picking up 25 cm of sideways drift on loose sand. Halfway around a boulder, a camera detects the beacon, and localisation shifts the estimated position 25 cm sideways in one update.

To the path-following controller steering past that boulder, the rover appeared to jump 25 cm off its path in an instant. The controller reacts to that sudden position error with a sharp steering correction, which can drive the rover into the boulder it was passing. Ignoring the beacon avoids that sudden steering jump, at the cost of leaving the route planner 40 cm off target when lining up with the berm.

Short-range steering needs a smooth, continuous pose, while arena-wide planning needs drift-free global coordinates. [REP 105](https://www.ros.org/reps/rep-0105.html) provides both at once by chaining two fixed frames above `base_link`:

```mermaid
flowchart LR
    map["map<br/>fixed to arena"] -->|"beacon fix (can jump)"| odom["odom<br/>smooth local origin"]
    odom -->|"wheels + IMU + LiDAR (continuous)"| base["base_link<br/>on rover"]
```

The transform from `odom` to `base_link` integrates continuous motion from wheels, IMU and LiDAR odometry. It drifts slowly over minutes and never jumps, giving local motion controllers a smooth trajectory to track. The transform from `map` to `odom` holds discrete corrections from the beacon: when a beacon sighting reveals 25 cm of accumulated drift, localisation shifts `map -> odom` by 25 cm, placing the rover at its true arena coordinates for the planner while `base_link` continues smoothly inside `odom`.

This two-step chain also satisfies a structural requirement in ROS 2's transform library (**TF**): every frame has one parent. If an odometry node and a beacon node both published `map -> base_link` directly, subscribers would receive conflicting transforms. Placing `odom` between them gives each link a single publisher.

## Kalman filter

When two sensors disagree (for example, wheel odometry at `2.00 m` with `0.30 m` typical error versus a beacon fix at `1.60 m` with `0.10 m` error), taking an equal midpoint (`1.80 m`) gives a noisy sensor the same vote as a sharp one. Instead, each sensor reports its **variance** (typical error squared: `0.09 m^2` for wheels, `0.01 m^2` for the beacon) inside a **covariance** matrix.

The **Kalman gain** (`K`) weights the update by the ratio of prediction variance to total variance:

```text
weight = prediction variance / (prediction variance + measurement variance)
```

Plugging in `0.09` and `0.01` gives `K = 0.90` and a fused position of `1.64 m` (nine-tenths of the way towards the sharper beacon fix, with fused variance `0.009 m^2`):

```text
weight           = 0.09 / (0.09 + 0.01) = 0.90
updated position = prediction + weight * (measurement - prediction)
                 = 2.00 + 0.90 * (1.60 - 2.00)
                 = 1.64 m
```

A **Kalman filter** repeats this in a predict-and-update cycle:

```mermaid
flowchart LR
    predict["Predict<br/>project pose forward<br/>(uncertainty grows)"] --> update["Update<br/>incorporate sensor reading<br/>(uncertainty shrinks)"]
    update --> predict
```

Because turning introduces sine and cosine terms (`d * cos(theta)`, `d * sin(theta)`), an **extended Kalman filter (EKF)** linearises around the current pose on each tick. INNEX-1 runs two `robot_localization` `ekf_node` instances: `ekf_local` (`world_frame: odom`) fuses wheel speed, IMU yaw rate, and differential `kiss_icp` pose deltas (`odom1_differential: true`) into `odom -> base_link`, and `ekf_global` (`world_frame: map`) adds `/localisation/beacon_pose` (`pose0`) to publish `map -> odom`. Because an EKF linearised at zero yaw behaves poorly when the rover starts facing up to 180 degrees away, `beacon_pose_node` waits for a multi-frame consensus beacon fix, calls `ekf_global`'s `/set_pose` service once to seed the initial pose, and then streams `/localisation/beacon_pose` behind `pose0_rejection_threshold`.

## Failure modes

A filter is only as accurate as the measurements and metadata fed into it. Five failure modes account for most localisation errors on a rover:

- Uncorrected wheel slip: without LiDAR odometry or beacon sightings, sideways tyre drag during turns causes `odom` to drift steadily from the true position because motor encoders measure shaft rotation instead of ground travel.
- Overconfident covariances: if an AprilTag detector or scan matcher reports a tiny variance on a blurred image or poor alignment, the Kalman gain approaches `1.0` and pulls the pose to an inaccurate position.
- Late timestamps: stamping a camera frame or LiDAR scan when a ROS callback runs instead of when the sensor captured it pairs the measurement with the wrong point in a turn.
- Inaccurate sensor offsets: if a camera or LiDAR sits tilted by a few degrees from its URDF transform, every measurement carries a constant offset that filtering cannot average away.
- Sparse wall geometry: airborne dust during digging or close-range mounds can block enough of the pit walls to degrade scan matching until the view clears.

## Further reading

- [Software interfaces: Chunk 2 (Localisation)](../interfaces.md#chunk-2-localisation) and [Competition rules](../rules.md#navigation-and-sensing)
- [REP 103](https://www.ros.org/reps/rep-0103.html) and [REP 105](https://www.ros.org/reps/rep-0105.html)
- [Nav2 Jazzy: smoothing odometry using robot_localization](https://docs.nav2.org/jazzy/configuration_and_development/first_time_robot_setup_guide/odom/setup_robot_localization/)
- [AprilTag library](https://github.com/AprilRobotics/apriltag) and [apriltag_ros](https://index.ros.org/p/apriltag_ros/)

Autonomy track: Previous [Perception](perception.md) · Next [Navigation and mission](navigation-and-mission.md)
