# innex_navigation

Owned by Pod 4, implementing the Nav2 configuration from [Chunk 4: Navigation and mission](../../docs/interfaces.md#chunk-4-navigation-and-mission).

## What is configured

- **Planner:** `nav2_smac_planner::SmacPlannerHybrid` (`REEDS_SHEPP`) so the rover can plan forward towards the excavation zone and reverse towards the berm without high-slip 180-degree spot turns.
- **Controller and smoother:** `nav2_regulated_pure_pursuit_controller::RegulatedPurePursuitController` (`allow_reversing: true`, `use_rotate_to_heading: true`, `use_cancel_deceleration: true`) feeding `nav2_velocity_smoother` (`enable_stamped_cmd_vel: true` on `controller_server`, `behavior_server`, and `velocity_smoother`), publishing `geometry_msgs/msg/TwistStamped` on `/cmd_vel/nav` (remappable via `cmd_vel_out`).
- **Mapless costmaps:** Both `local_costmap` (`6 m × 6 m` in `odom`) and `global_costmap` (`20 m × 20 m` rolling window in `map`, 1 Hz publish rate) use `voxel_layer` (`/perception/boulders` + `/perception/clearing`), `crater_layer` (`/perception/craters`, `marking: true`, `clearing: false`), and `inflation_layer` around the 6-wheel + bucket-ladder footprint.
- **Bounded recoveries:** [navigate_to_pose_innex.xml](config/navigate_to_pose_innex.xml) limits outer retries to 3, clears craters around the goal/robot with `ClearCostmapAroundPose` and `ClearCostmapAroundRobot`, and uses `Wait` and short `BackUp` recoveries without `Spin`.

`mission_executive` is deferred to a follow-up PR once Chunk 1 (`command_mux`, `mechanism_actions`) and Chunk 2 (`ekf_local`, `ekf_global`) land.

## Launch

```bash
ros2 launch innex_navigation navigation.launch.xml
```

For standalone testing in `moon_yard` before `ekf_global` and `command_mux` are running, enable the simulation `map -> odom` transform, pass `/wheel/odom` (or `/odom`), and remap output directly to `/cmd_vel`:

```bash
ros2 launch innex_navigation navigation.launch.xml \
  use_sim_time:=true \
  publish_sim_map_tf:=true \
  odom_topic:=/wheel/odom \
  cmd_vel_out:=/cmd_vel
```
