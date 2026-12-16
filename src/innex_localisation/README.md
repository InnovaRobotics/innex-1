# innex_localisation

Owned by Pod 2, implementing [Chunk 2: Localisation](../../docs/interfaces.md#chunk-2-localisation).

Runs `apriltag_ros` on the rectified camera topics published by `innex_video` (real OAK-D Pro) or `innex_sim` (Gazebo Harmonic). Add `robot_localization` and `ouster_ros` to `package.xml` when wiring EKF and Ouster configs; keep `kiss_icp` out of `package.xml` because it is not in Ubuntu 24.04 `rosdep`.

## Launch

```bash
ros2 launch innex_localisation localisation.launch.xml
ros2 launch innex_localisation apriltag.launch.xml
```

Set `size` in `config/apriltag.yaml` (or pass a custom `params_file`) to match the measured black-square width in metres, excluding the white quiet zone. By default, `config/apriltag.yaml` tracks tag ID `0` as `beacon_tag_front` under `/oak_front` and `beacon_tag_rear` under `/oak_rear` so both detectors can run together without conflicting TF parent frames. Pass `camera_ns` for the rear camera or `use_sim_time:=true` when running against Gazebo:

```bash
ros2 launch innex_localisation apriltag.launch.xml camera_ns:=/oak_rear
ros2 launch innex_localisation apriltag.launch.xml params_file:=/path/to/apriltag.yaml
ros2 launch innex_localisation apriltag.launch.xml use_sim_time:=true
```

## Offline MCAP replay

Download the deterministic Moon Yard fixture into `bags/fixtures/` and replay it without Gazebo (pass `--full` to also fetch the 74-second competition-cycle bag):

```bash
./scripts/fetch_fixtures.sh
ros2 bag play -i bags/fixtures/moon_yard_ci_15s.mcap mcap
```

Open `bags/fixtures/moon_yard_ci_15s.mcap` (or `moon_yard_cycle.mcap`) directly in Foxglove Desktop to inspect the recorded sensor streams, or launch `foxglove_bridge` alongside `ros2 bag play` to view live localisation outputs.
