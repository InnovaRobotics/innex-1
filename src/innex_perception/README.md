# innex_perception

Owned by Pod 3, implementing positive obstacle detection from [Chunk 3: Perception](../../docs/interfaces.md#chunk-3-perception) (`hazard_detector`).

## What `hazard_detector` does

`hazard_detector` transforms incoming Ouster OS1-128 scans and front/rear OAK-D Pro depth images into `base_link`, removes points on the rover chassis and bucket ladder (tracking `ladder_lift_joint` from `/joint_states`), levels the clouds using only the Ouster accelerometer gravity vector, estimates the local sand height `ground_z`, and publishes two `sensor_msgs/msg/PointCloud2` streams for Nav2:

- `/perception/boulders`: positive obstacles above `ground_z + 0.10 m` (with a single `allow_wall_obstacles` toggle for live arena walls).
- `/perception/clearing`: downsampled ground-band returns for `voxel_layer` raytrace clearing.

Negative obstacle (crater) detection on `/perception/craters` is left for a follow-up PR.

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
