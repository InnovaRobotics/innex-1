# Localisation interfaces

The topics, transforms and settings of `innex_localisation`. To learn how it works and why there are two frames, read [Localisation](../system/localisation.md).

![Wheel distance, the Ouster gyroscope and Ouster scans go into lidar_odometry_node, which publishes /lidar/odom. arena_pose_node combines that with front camera tag sightings and publishes /odometry/global.](../images/localisation-nodes.svg)
*The two nodes, with the topic each one publishes underneath its name.*

## Topics it publishes

All three go out at 10 Hz and are `RELIABLE`, `VOLATILE`, depth 10. [Quality of service](../system/sensors.md#quality-of-service) explains these settings.

| Topic | Type | Publisher | Contents |
| --- | --- | --- | --- |
| `/lidar/odom` | `nav_msgs/msg/Odometry` | `lidar_odometry_node` | Position since the node started, `odom` to `base_link` |
| `/lidar/odom_ms` | `std_msgs/msg/Float64` | `lidar_odometry_node` | Milliseconds spent on each scan, which must stay well under 100 |
| `/odometry/global` | `nav_msgs/msg/Odometry` | `arena_pose_node` | Position in the arena, `map` to `base_link` |

### `/lidar/odom`

- It starts at zero wherever the rover is when the node starts.
- `twist` is the mean speed over the last scan. Set Nav2's `odom_topic` to this topic, because its controller limits turns using that speed.
- The stamp is the end of the scan when the points include timestamps, as they do from the Ouster driver. Gazebo's points don't, so in the simulator it's the start of the scan.
- It's silent until the LiDAR's transform is available and the gyroscope covers the start of a scan. It also skips a scan that has fewer than 100 usable points or arrives out of order.

### `/odometry/global`

- One message goes out for each `/lidar/odom`, with the same stamp and `twist`.
- It's silent until the front or rear camera has given 3 good sightings of the beacon board, and again after `lidar_odometry_node` restarts.
- Its covariance grows when recent sightings disagree. It doesn't grow while the beacon is out of view, and it can't show a wrong `tag_position`. If you need a recent sighting, check `/oak_front/apriltag/detections` or `/oak_rear/apriltag/detections` too.

Both odometry topics are flat: `z`, roll and pitch are zero, with a covariance of `1e6` to mark them as not measured.

## Topics it reads

| Topic | Type | Subscriber QoS |
| --- | --- | --- |
| `/wheel/odom` | `nav_msgs/msg/Odometry` | `RELIABLE`, depth 10 |
| `/ouster/imu` | `sensor_msgs/msg/Imu` | `BEST_EFFORT`, depth 5 |
| `/ouster/points` | `sensor_msgs/msg/PointCloud2` | `BEST_EFFORT`, depth 5 |
| `/oak_front/apriltag/detections` | `apriltag_msgs/msg/AprilTagDetectionArray` | `RELIABLE`, depth 10 |
| `/oak_rear/apriltag/detections` | `apriltag_msgs/msg/AprilTagDetectionArray` | `RELIABLE`, depth 10 |

- `/wheel/odom` comes from Gazebo, at 50 Hz. `innex_drive_bridge` doesn't publish it, so on the rover LiDAR odometry runs without the wheels and can't correct the gyroscope's offset.
- One LiDAR scan is about 3 MB. Run `source scripts/env.sh jetson` before you start its publisher on the rover (`local` on your own machine), or Fast DDS drops scans without an error. Never send this topic to Foxglove.
- A tag sighting counts when its ID is in `tag_ids` (`0` to `3` on the 2×2 beacon board), no bits were corrected, its decision margin is at least 40, the line-of-sight viewing angle is within 68° of the board normal, and all visible siblings agree with the rigid board layout. Single tags and vertical-only pairs are accepted from 0.4 m to 4.0 m; frames with horizontally separated siblings are accepted out to 8.5 m to guard against horizontal PnP mirror flips. All accepted tags in one camera image are combined into a single pose sample so 3 distinct images are required before publishing.

`apriltag_ros` runs once for each camera. It reads `rgb/image_raw` and `rgb/camera_info` under `/oak_front` or `/oak_rear`, both `RELIABLE` with depth 1. The images are 2.76 MB each, and a `BEST_EFFORT` topic can lose them.

## Transforms

Each transform has one publisher. A second publisher makes the rover's position flicker between two values.

| Transform | Publisher | Behaviour |
| --- | --- | --- |
| `odom` to `base_link` | `lidar_odometry_node` | Smooth. Drifts, never jumps to a tag correction |
| `map` to `odom` | `arena_pose_node` | Moves when tag sightings correct the drift |
| Front camera to `beacon_tag_{0..3}_front` | `apriltag_ros` in `/oak_front` | Sent when any board tag is in view |
| Rear camera to `beacon_tag_{0..3}_rear` | `apriltag_ros` in `/oak_rear` | Sent when any board tag is in view |

The two cameras need different names for the same tag, because a frame can have only one parent.

Gazebo also publishes `odom` to `base_link`, from the wheels. Pass `publish_sim_odom_tf:=false` to `moon_yard.launch.xml` when you run localisation with it.

## Settings to match the arena

| Setting | File | Meaning |
| --- | --- | --- |
| `size` | [`apriltag.yaml`](../../src/innex_localisation/config/apriltag.yaml) | Width of each black square in metres (`0.25`), without the white border |
| `tag.ids` | [`apriltag.yaml`](../../src/innex_localisation/config/apriltag.yaml) | IDs on the 2×2 beacon board (`[0, 1, 2, 3]`), for each camera |
| `tag_ids` | [`arena_pose.yaml`](../../src/innex_localisation/config/arena_pose.yaml) | The same board IDs, paired with `tag_offsets_right` and `tag_offsets_up` |
| `tag_position` | [`arena_pose.yaml`](../../src/innex_localisation/config/arena_pose.yaml) | Centre of the 2×2 beacon board in the arena, in metres |
| `tag_facing` | [`arena_pose.yaml`](../../src/innex_localisation/config/arena_pose.yaml) | Direction the board face points, in degrees |

Warning: the values in both files match the simulator. Measure the real tag and change them before you trust `/odometry/global` on the rover.

If a camera publishes `BEST_EFFORT` images, set `qos_profile: sensor_data` in `apriltag.yaml`. The default never connects to such a camera.

## Limits

- A camera or LiDAR that's tilted a few degrees from its place in the URDF puts the same error on every measurement. Averaging can't remove it.
- Dust, or a mound close to the LiDAR, can hide enough of the walls to make matching worse until the view clears.
- The matching parameters are at the top of [`lidar_odometry.py`](../../src/innex_localisation/innex_localisation/lidar_odometry.py). Follow [Change the matching safely](../../src/innex_localisation/README.md#change-the-matching-safely) before you edit one.
