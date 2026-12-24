# innex_localisation

Owned by Pod 2, implementing [Chunk 2: Localisation](../../docs/interfaces.md#chunk-2-localisation).

Works out where the rover is. [Localisation](../../docs/system/localisation.md) explains how, and [Software interfaces](../../docs/interfaces.md#chunk-2-localisation) lists the topics and what is still missing.

| File | Job |
| --- | --- |
| `innex_localisation/lidar_odometry.py` | The maths: matches LiDAR scans to a map. No ROS. Start here. |
| `innex_localisation/lidar_odometry_node.py` | Feeds it from ROS. Publishes `/lidar/odom` and `odom -> base_link`. |
| `innex_localisation/arena_pose_node.py` | Uses the tag to place the rover in the arena. Publishes `/odometry/global` and `map -> odom`. |
| `config/arena_pose.yaml` | Which tag, and where it is in the arena. The position is not confirmed. |
| `config/apriltag.yaml` | Settings for `apriltag_ros`, which finds the tag in the camera images. |

## Install

`small_gicp` has no `rosdep` key. For the Jetson, which has no internet, follow [Install the LiDAR matcher](../../docs/jetson.md#install-the-lidar-matcher). Everywhere else, run this from the repository root:

```bash
python3 -m pip install --user --break-system-packages -r src/innex_localisation/requirements.txt
```

## Launch

Run `source scripts/env.sh` first, in this terminal and in the one that starts the Ouster driver, the simulator or `ros2 bag play`. Without it, Fast DDS loses LiDAR scans.

```bash
ros2 launch innex_localisation localisation.launch.xml
```

Turn parts off with `lidar_odometry:=false`, `arena_pose:=false` or `apriltag:=false`. The rover needs its transforms from `robot_state_publisher`, which the simulator and `rover_bringup.launch.xml` both start. With `moon_yard.launch.xml`, also pass that launch file `publish_sim_odom_tf:=false`. Nothing appears on `/lidar/odom` until the gyro has covered one whole scan, or on `/odometry/global` until the front camera has seen the tag three times.

To run the tag detector alone:

```bash
ros2 launch innex_localisation apriltag.launch.xml
```

Set `size` in `config/apriltag.yaml` (or pass a custom `params_file`) to match the measured black-square width in metres, excluding the white quiet zone. By default, `config/apriltag.yaml` tracks tag ID `0` as `beacon_tag_front` under `/oak_front` and `beacon_tag_rear` under `/oak_rear` so both detectors can run together without conflicting TF parent frames. Pass `camera_ns` for the rear camera or `use_sim_time:=true` when running against Gazebo:

```bash
ros2 launch innex_localisation apriltag.launch.xml camera_ns:=/oak_rear
ros2 launch innex_localisation apriltag.launch.xml params_file:=/path/to/apriltag.yaml
ros2 launch innex_localisation apriltag.launch.xml use_sim_time:=true
```

## Change the matching safely

The numbers at the top of `lidar_odometry.py` were tuned on 12 simulated laps and checked once on 12 that were kept back, each with 11 sets of sensor faults. The tests here show that each protection works, but they do not measure accuracy on a full lap. Change a number only after comparing it on recorded laps.

## Offline MCAP replay

Download the deterministic Moon Yard fixture into `bags/fixtures/` and replay it without Gazebo (pass `--full` to also fetch the 74-second competition-cycle bag):

```bash
./scripts/fetch_fixtures.sh
ros2 bag play -i bags/fixtures/moon_yard_ci_15s.mcap mcap
```

Open `bags/fixtures/moon_yard_ci_15s.mcap` (or `moon_yard_cycle.mcap`) directly in Foxglove Desktop to inspect the recorded sensor streams, or launch `foxglove_bridge` alongside `ros2 bag play` to view live localisation outputs.
