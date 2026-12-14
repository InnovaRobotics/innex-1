# innex_control

Owned by Pod 1, implementing [Chunk 1: Platform, control and mechanisms](../../docs/interfaces.md#chunk-1-platform-control-and-mechanisms) (`command_mux`, `mechanism_actions`, and `sim_mechanism_bridge`).

## Launch

```bash
ros2 launch innex_control control.launch.xml
ros2 launch innex_control control.launch.xml use_sim_time:=true
```

Add `rclpy`, `geometry_msgs`, `sensor_msgs`, `std_msgs`, and `std_srvs` to `package.xml` when adding Python nodes.
