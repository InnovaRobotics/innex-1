# Perception and sensor interfaces

The topics, frames and settings of `innex_perception` and `innex_video`. To learn how the sensors work and why boulders and craters need different rules, read [Sensors](../system/sensors.md) and [Perception](../system/perception.md).

`innex_perception` contains one node, `hazard_detector`, which reads LiDAR scans, IMU readings, joint angles and depth images. `innex_video` runs two copies of `video_relay` (front and rear) and `foxglove_bridge`. For what isn't in this repository, see [Limits and gaps](#limits-and-gaps).

## Topics `hazard_detector` publishes

All five are `sensor_msgs/msg/PointCloud2` with `BEST_EFFORT`, `VOLATILE`, depth 5 (`qos_profile_sensor_data`). [Quality of service](../system/sensors.md#quality-of-service) explains these settings.

| Topic | Frame | What it holds |
| --- | --- | --- |
| `/perception/boulders` | `base_link` | Points `0.08 m` to `1.10 m` above the local ground plane, including live walls when `allow_wall_obstacles` is `true` |
| `/perception/craters` | `base_link` | Negative obstacle points inverted to `z = +0.20 m` so a standard 2D costmap layer can mark them |
| `/perception/clearing/ouster` | `os_sensor` | Downsampled Ouster ground returns for clearing stale positive obstacles |
| `/perception/clearing/oak_front` | `oak_front_rgb_camera_optical_frame` | Downsampled front camera ground returns |
| `/perception/clearing/oak_rear` | `oak_rear_rgb_camera_optical_frame` | Downsampled rear camera ground returns |

Each clearing topic stays in its own sensor frame so a costmap layer can raytrace from that sensor's physical position instead of `base_link` (`z = 0`). Keeping them on separate topics stops one sensor from overwriting another sensor's clearing points.

## Topics `hazard_detector` reads

| Topic | Type | Subscriber QoS | Purpose |
| --- | --- | --- | --- |
| `/ouster/points` | `sensor_msgs/msg/PointCloud2` | `BEST_EFFORT`, depth 5 | Mid-range boulders, live walls and the 360-degree ground-plane fit |
| `/ouster/imu` | `sensor_msgs/msg/Imu` | `BEST_EFFORT`, depth 5 | 6-axis gyroscope and accelerometer tilt fallback when the LiDAR plane is stale |
| `/joint_states` | `sensor_msgs/msg/JointState` | `RELIABLE`, depth 10 | Adjusts the bucket-ladder crop box as `ladder_lift_joint` moves |
| `/oak_front/depth/image_raw` | `sensor_msgs/msg/Image` | `BEST_EFFORT`, depth 5 | Front depth image (`32FC1` in metres or `16UC1` in millimetres) |
| `/oak_front/depth/camera_info` | `sensor_msgs/msg/CameraInfo` | `BEST_EFFORT`, depth 5 | Front camera intrinsics (`fx`, `fy`, `cx`, `cy`) |
| `/oak_rear/depth/image_raw` | `sensor_msgs/msg/Image` | `BEST_EFFORT`, depth 5 | Rear depth image (`32FC1` or `16UC1`) |
| `/oak_rear/depth/camera_info` | `sensor_msgs/msg/CameraInfo` | `BEST_EFFORT`, depth 5 | Rear camera intrinsics (`fx`, `fy`, `cx`, `cy`) |

- `hazard_detector` ignores orientation quaternions and magnetometers on `/ouster/imu`. It uses only `angular_velocity` and `linear_acceleration`.
- To run from the LiDAR only, set `enable_depth: false` in `hazard_detector.yaml`.
- One Ouster scan is about 3 MB. Load `scripts/env.sh` before starting its publisher, or Fast DDS drops scans without an error.

## Key `hazard_detector` settings

All defaults live in [`hazard_detector.yaml`](../../src/innex_perception/config/hazard_detector.yaml).

### Ground plane and crop boxes

| Setting | Default | Meaning |
| --- | --- | --- |
| `base_frame` | `base_link` | Output frame for `/perception/boulders` and `/perception/craters` |
| `body_min_x` .. `body_max_x` | `-0.70` .. `0.72` m | Chassis crop box along X in `base_link` |
| `body_min_y` .. `body_max_y` | `-0.43` .. `0.43` m | Chassis crop box along Y in `base_link` |
| `body_min_z` .. `body_max_z` | `-0.15` .. `1.05` m | Chassis crop box along Z in `base_link` |
| `ladder_stowed_min_x` .. `ladder_stowed_max_x` | `0.50` .. `0.76` m | Bucket-ladder crop box when stowed (`0.0 rad`) |
| `ladder_lowered_max_x` / `ladder_lowered_min_z` | `0.92` / `-0.12` m | Extended ladder crop limits at `ladder_max_joint_rad` (`0.6 rad`) |
| `ground_min_range_m` .. `ground_max_range_m` | `1.0` .. `6.0` m | Ouster ring used for the 2-step IRLS ground-plane fit |
| `ground_inlier_threshold_m` | `0.030` m | Distance from the plane for a point to count as ground |
| `max_ground_slope` | `0.26` | Largest accepted slope (`dz/dx`, `dz/dy`) |
| `ground_plane_stale_sec` | `1.0` s | Age after which the node falls back to the 6-axis IMU tilt |

### Positive obstacles (boulders and walls)

| Setting | Default | Meaning |
| --- | --- | --- |
| `min_obstacle_height_m` | `0.08` m | Minimum height above the local ground plane |
| `max_obstacle_height_m` | `1.10` m | Maximum height above the local ground plane |
| `allow_wall_obstacles` | `true` | Passes tall column-grouped wall returns into `/perception/boulders` |
| `wall_height_threshold_m` | `0.45` m | Height threshold used by the wall stage |
| `wall_column_voxel_size_m` | `0.25` m | Column grid size for grouping wall returns |
| `boulder_voxel_size_m` | `0.05` m | Output downsample grid size |
| `clearing_voxel_size_m` | `0.15` m | Downsample grid size for `/perception/clearing/*` |
| `max_lidar_range_m` / `max_depth_range_m` | `10.0` / `3.5` m | Maximum sensor range processed |

### Negative obstacles (craters)

| Setting | Default | Meaning |
| --- | --- | --- |
| `enable_craters` | `true` | Turns crater detection on or off |
| `crater_depth_threshold_m` | `-0.055` m | Below-ground threshold for OAK-D depth points (Rule A) |
| `crater_lidar_depth_threshold_m` | `-0.060` m | Below-ground threshold for Ouster points (Rule A) |
| `crater_max_depth_m` | `-0.35` m | Deepest valid crater point kept |
| `crater_max_depth_range_m` / `crater_max_lidar_range_m` | `2.8` / `3.4` m | Maximum range for Rule A crater checks |
| `crater_depth_min_pts_per_cell` / `crater_lidar_min_pts_per_cell` | `5` / `4` | Density gate in `0.10 m` (depth) or `0.12 m` (LiDAR) cells |
| `crater_gap_min_width_m` .. `crater_gap_max_width_m` | `0.25` .. `1.00` m | Column-gap width accepted as a crater (Rule B, OAK-D) |
| `crater_gap_near_rim_tol_m` | `0.055` m | Maximum near-rim height above ground; taller rims count as boulder shadows |
| `crater_gap_max_range_m` | `2.60` m | Maximum range for Rule B gap checks |
| `crater_invert_z_m` | `0.20` m | Fixed Z height written to `/perception/craters` |
| `depth_stride` | `4` | Pixel stride applied before projecting depth images |

## Camera topics (`innex_video`)

`video_relay` runs once for each camera in [`video.launch.xml`](../../src/innex_video/launch/video.launch.xml). It uses DepthAI v3 on the camera's onboard processor.

| Topic | Type | QoS | Rate and format |
| --- | --- | --- | --- |
| `/oak_front/video`, `/oak_rear/video` | `foxglove_msgs/msg/CompressedVideo` | `BEST_EFFORT`, depth 5 | 15 fps, `768x576` H.264 Baseline, `1000 kbps` default |
| `/oak_front/rgb/image_raw`, `/oak_rear/rgb/image_raw` | `sensor_msgs/msg/Image` | `RELIABLE`, `KEEP_LAST`, depth 1 | 5 fps, `1280x720` `bgr8`, undistorted (`enableUndistortion=True`) |
| `/oak_front/rgb/camera_info`, `/oak_rear/rgb/camera_info` | `sensor_msgs/msg/CameraInfo` | `RELIABLE`, `KEEP_LAST`, depth 1 | 5 fps, factory intrinsics refined per frame |

- Each message gets its timestamp from DepthAI's hardware capture clock (`frame.getTimestamp()` shifted against `dai.Clock.now()` onto the ROS clock). Frames older than `2.0 s` (`stale_frame_sec`) are dropped.
- Uncompressed `1280x720` `bgr8` images are `2.76 MB` each. Fast DDS splits them into 64 kB UDP fragments, so `LOCAL_IMAGE_QOS` uses `RELIABLE` with depth 1 to avoid losing a whole frame to one dropped fragment without queuing old frames.
- `video_relay` publishes H.264 video and 5 Hz colour images, not stereo depth. Depth topics come from Gazebo's `rgbd_camera` sensor in [`bridge_cameras.yaml`](../../src/innex_sim/config/bridge_cameras.yaml) (15 Hz default in [`oak_d_pro.xacro`](../../src/innex_description/urdf/sensors/oak_d_pro.xacro)). Gazebo's `/points` topic stays unbridged because `gz-sensors` issue `#545` rotates `rgbd_camera` point clouds out of the ROS optical frame, so `hazard_detector` projects `depth_image` using `camera_info` directly.
- Set `device_id` for both cameras in [`camera_ids.yaml`](../../src/innex_video/config/camera_ids.yaml) when two OAK-D Pro units are connected.

## Limits and gaps

- `src/innex_navigation` holds no nodes or Nav2 config. The costmap layers, planner and mission loop described in [Navigation and mission](../system/navigation-and-mission.md) are design ideas and requirements, not running code.
- There is no `ouster_ros` launch file in this repository.
- The `allow_wall_obstacles` default (`true`) matches the provisional competition rule clarification. Check the final 2027 rulebook before a run.
