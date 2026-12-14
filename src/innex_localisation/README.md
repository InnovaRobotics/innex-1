# innex_localisation

Runs `apriltag_ros` on the rectified camera topics published by `innex_video` (real OAK-D Pro) or `innex_sim` (Gazebo Harmonic).

## Launch

```bash
ros2 launch innex_localisation apriltag.launch.xml
```

Set `size` in `config/apriltag.yaml` (or pass a custom `params_file`) to match the measured black-square width in metres, excluding the white quiet zone. By default, `config/apriltag.yaml` tracks tag ID `0` as `beacon_tag_front` under `/oak_front` and `beacon_tag_rear` under `/oak_rear` so both detectors can run together without conflicting TF parent frames. Pass `camera_ns` for the rear camera or `use_sim_time:=true` when running against Gazebo:

```bash
ros2 launch innex_localisation apriltag.launch.xml camera_ns:=/oak_rear
ros2 launch innex_localisation apriltag.launch.xml params_file:=/path/to/apriltag.yaml
ros2 launch innex_localisation apriltag.launch.xml use_sim_time:=true
```
