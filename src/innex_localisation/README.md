# innex_localisation

Runs `apriltag_ros` on the rectified camera topics published by `innex_video` (real OAK-D Pro) or `innex_sim` (Gazebo Harmonic).

## Launch

```bash
ros2 launch innex_localisation apriltag.launch.xml
```

Set `size` in `config/apriltag.yaml` (or pass a custom `params_file`) to match the measured black-square width in metres, excluding the white quiet zone. Pass `camera_ns` for the rear camera or `use_sim_time:=true` when running against Gazebo:

```bash
ros2 launch innex_localisation apriltag.launch.xml params_file:=/path/to/apriltag.yaml
ros2 launch innex_localisation apriltag.launch.xml use_sim_time:=true
```
