# innex_navigation

This package holds no nodes. Read [Navigation and mission](../../docs/system/navigation-and-mission.md) for the navigation and cycle concepts that a future stack must meet.

## Launch

```bash
ros2 launch innex_navigation navigation.launch.xml
ros2 launch innex_navigation navigation.launch.xml use_sim_time:=true
```

Add `nav2_bringup`, `rclpy`, `nav_msgs`, `geometry_msgs`, and `std_msgs` to `package.xml` when wiring Nav2 and `mission_executive`.
