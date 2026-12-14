# innex_navigation

Owned by Pod 4, implementing [Chunk 4: Navigation and mission](../../docs/interfaces.md#chunk-4-navigation-and-mission) (Nav2 configuration and `mission_executive`).

## Launch

```bash
ros2 launch innex_navigation navigation.launch.xml
ros2 launch innex_navigation navigation.launch.xml use_sim_time:=true
```

Add `nav2_bringup`, `rclpy`, `nav_msgs`, `geometry_msgs`, and `std_msgs` to `package.xml` when wiring Nav2 and `mission_executive`.
