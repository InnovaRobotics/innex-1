# innex_perception

Owned by Pod 3, implementing [Chunk 3: Perception](../../docs/interfaces.md#chunk-3-perception) (`hazard_detector`).

## Launch

```bash
ros2 launch innex_perception perception.launch.xml
ros2 launch innex_perception perception.launch.xml use_sim_time:=true
```

Add `rclpy`, `sensor_msgs`, `geometry_msgs`, `tf2_ros_py`, and `python3-numpy` to `package.xml` when adding `hazard_detector`.

## Offline MCAP replay

Download the deterministic Moon Yard fixture into `bags/fixtures/` and replay it without Gazebo (pass `--full` to also fetch the 74-second competition-cycle bag with all three craters uncovered):

```bash
./scripts/fetch_fixtures.sh
ros2 bag play -i bags/fixtures/moon_yard_ci_15s.mcap mcap
```

Open `bags/fixtures/moon_yard_ci_15s.mcap` (or `moon_yard_cycle.mcap`) directly in Foxglove Desktop to inspect depth images and Ouster point clouds, or launch `foxglove_bridge` alongside `ros2 bag play` to view live perception outputs.
