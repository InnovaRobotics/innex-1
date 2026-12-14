# innex_perception

Owned by Pod 3, implementing [Chunk 3: Perception](../../docs/interfaces.md#chunk-3-perception) (`hazard_detector`).

## Launch

```bash
ros2 launch innex_perception perception.launch.xml
ros2 launch innex_perception perception.launch.xml use_sim_time:=true
```

Add `rclpy`, `sensor_msgs`, `geometry_msgs`, `tf2_ros_py`, and `python3-numpy` to `package.xml` when adding `hazard_detector`.
