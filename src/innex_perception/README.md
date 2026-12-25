# innex_perception

Detects positive obstacles (boulders and live arena walls) and negative obstacles (craters) with `hazard_detector`. For full topic names, frames and thresholds, see [Perception and sensor interfaces](../../docs/interfaces/perception.md). For how the method works, see [Perception](../../docs/system/perception.md).

## What `hazard_detector` does

`hazard_detector` transforms Ouster OS1-128 scans and front/rear OAK-D Pro depth images into `base_link`, removes points on the rover chassis and bucket ladder (tracking `ladder_lift_joint` from `/joint_states`), and fits a 2-step iteratively reweighted least-squares (IRLS) ground plane across the 360-degree Ouster sand ring. If that plane goes stale, it falls back to a slow 6-axis gyroscope and accelerometer tilt estimate. It publishes five `sensor_msgs/msg/PointCloud2` topics:

- `/perception/boulders` (`base_link`): obstacles `0.08 m` to `1.10 m` above the local ground plane, including live walls when `allow_wall_obstacles` is `true`.
- `/perception/craters` (`base_link`, Z-inverted to `+0.20 m`): craters from density-gated below-ground points (Rule A, OAK-D and Ouster) and a column-gap scan with a flat near-rim check that rejects boulder shadows (Rule B, OAK-D).
- `/perception/clearing/ouster`, `/perception/clearing/oak_front` and `/perception/clearing/oak_rear` (native sensor frames): downsampled ground-band returns for clearing temporary dust on a positive-obstacle costmap layer.

## Launch

```bash
ros2 launch innex_perception perception.launch.xml
ros2 launch innex_perception perception.launch.xml use_sim_time:=true
```

## Offline MCAP replay

Download the deterministic Moon Yard fixture into `bags/fixtures/` and replay it without Gazebo (pass `--full` to also fetch the 74-second competition-cycle bag with all three craters uncovered):

```bash
./scripts/fetch_fixtures.sh
ros2 launch innex_perception perception.launch.xml use_sim_time:=true
ros2 bag play -i bags/fixtures/moon_yard_ci_15s.mcap mcap
```
