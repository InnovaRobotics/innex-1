# innex_perception

Owned by Pod 3, implementing positive obstacle (boulder and wall) and negative obstacle (crater) detection from [Chunk 3: Perception](../../docs/interfaces.md#chunk-3-perception-to-costmap) (`hazard_detector`).

## What `hazard_detector` does

`hazard_detector` transforms incoming Ouster OS1-128 scans and front/rear OAK-D Pro depth images into `base_link`, removes points on the rover chassis and bucket ladder (tracking `ladder_lift_joint` from `/joint_states`), fits a 2-step iteratively reweighted least-squares (IRLS) ground plane across the 360-degree Ouster sand ring (falling back to a slow 6-axis gyroscope and accelerometer complementary filter if the Ouster plane goes stale), and publishes five `sensor_msgs/msg/PointCloud2` streams for Nav2:

- `/perception/boulders` (`base_link`): positive obstacles standing `0.08` to `1.10 m` above the local ground plane, with a single `allow_wall_obstacles` toggle for live arena walls.
- `/perception/craters` (`base_link`, Z-inverted to `+0.20 m`): negative obstacles detected by density-gated below-ground points (Rule A, OAK-D and Ouster) and a vectorised JPL/CMU bottom-to-top column-gap scan with a flat near-rim check that rejects boulder shadows (Rule B, OAK-D).
- `/perception/clearing/ouster`, `/perception/clearing/oak_front`, and `/perception/clearing/oak_rear` (native sensor frames): downsampled ground-band returns for `voxel_layer` raytrace clearing. `crater_layer` remains mark-only.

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
