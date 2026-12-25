# Robot model and simulation

Testing autonomy or control code directly on a 58.5 kg rover with six geared motors needs floor space, charged LiPo batteries and a second person standing beside the E-stop. The simulation runs a virtual model of INNEX-1 inside a Gazebo Harmonic Moon Yard arena, so you can test launch files, coordinate frames, video streams, perception and localisation on a laptop when hardware isn't available.

Two packages hold the model and the virtual arena:

- [`innex_description`](../../src/innex_description/README.md) defines the six-wheel rover model, its sensor mounts and the Gazebo drive plugins.
- [`innex_sim`](../../src/innex_sim/README.md) defines the 7.9 m × 4.4 m Moon Yard world and launches it with simulated sensors, the `/cmd_vel` watchdog and bridges between Gazebo and ROS 2.

For the full list of simulated topics and launch options, see [`innex_sim` README](../../src/innex_sim/README.md). To replay recorded sensor data without running Gazebo, fetch the fixtures with `scripts/fetch_fixtures.sh`.

## Sim-to-real boundary

Simulation saves testing time only when teleop and autonomy nodes use the same ROS 2 topics and coordinate frames in Gazebo as on the Jetson. Above the drive bridge, both share the same drive, odometry, transform and sensor topics. Gazebo's own `odom -> base_link` transform (`publish_sim_odom_tf`) is off in `sim_autonomy.launch.xml`, because `lidar_odometry_node` publishes that transform instead. When you change a topic name or move a sensor mount, update both in the same pull request so simulation and hardware don't drift apart.

Gazebo leaves out two physical effects that always need hardware checks:

- Sand and digging forces: Gazebo models the arena floor, craters and boulders as rigid shapes instead of loose sand. Running a dig or dump sequence checks the joint commands, not how much sand the ladder collects or how deeply the wheels sink.
- Wheel slip and serial hardware: Gazebo wheels use dry friction (1.0 along the wheel's roll and 0.5 sideways) instead of deformable sand, and `ros_gz_bridge` replaces the USB serial link to the Teensy (Layer 3). Estimates tuned in simulation still need calibration on real sand, and Teensy watchdogs still need bench tests on blocks.

## Robot model

ROS 2 describes 3D robot geometry in an XML format called **URDF** (Unified Robot Description Format). A URDF splits the rover into rigid parts called **links** (chassis, six paddle wheels, cameras, LiDAR) joined by **joints** (`continuous` wheel axles and `fixed` sensor mounts). Each link lists how it looks, simplified collision shapes (two boxes and six smooth cylinders to keep physics fast) and mass estimates.

Writing six identical wheels by hand would repeat the same XML over and over. `innex_description` writes the model in **xacro**, a macro language that expands into URDF at launch.

Gazebo and the physical rover load the same xacro file. On both, `robot_state_publisher` reads the generated URDF and broadcasts `tf2` transforms from `base_link` (on the ground beneath the middle axle) to every wheel and sensor frame. Dimensions and masses in `innex_1.urdf.xacro` are estimates from CAD until measurements of the assembled rover replace them.

## The Gazebo drive plugin

Gazebo Harmonic's `DiffDrive` plugin drives all six wheels from left and right velocity targets. It enforces speed limits (0.4 m/s linear, 0.8 rad/s angular) and acceleration limits. Because a six-wheel skid steer drags its outer wheels sideways during a turn, the plugin uses a calibrated `0.717 m` effective wheel separation so simulated turns match the real heading (see [Skid-steer kinematics](teleop-and-control.md#skid-steer-kinematics)).

On its own, `DiffDrive` has no command timeout and keeps turning at the last velocity it received if a publisher exits. To match Layer 2 on the physical rover ([Teleop and rover control](teleop-and-control.md#stop-at-three-layers)), `moon_yard.launch.xml` places `cmd_vel_watchdog` ahead of Gazebo.

If no command arrives on `/cmd_vel` for 500 ms, `cmd_vel_watchdog` sends zero to `/cmd_vel_watchdog/cmd_vel`, and repeats that every 500 ms until commands return. It checks the 500 ms using the computer's real-world clock instead of Gazebo's simulation clock, because commands come from the real laptop. It uses best-effort QoS with depth 1, so it acts only on the newest command. Always publish velocity commands to `/cmd_vel`, never directly to `/cmd_vel_watchdog/cmd_vel`. See [When commands stop](../../src/innex_sim/README.md#when-commands-stop).

## Real-time factor

The **real-time factor (RTF)** is the ratio of simulated time to real time. An RTF of `1.0` means one simulated second takes one real second. An RTF of `0.5` means Gazebo takes two real seconds to compute one second of rover physics.

A low RTF causes trouble whenever simulated and real-world clocks meet. Nodes started with `use_sim_time:=true` follow Gazebo's `/clock` topic and slow down with the physics engine. Anything on the real-world clock (gamepad inputs, `cmd_vel_watchdog`, or network timeouts) keeps running at normal speed.

Calculating every LiDAR beam hit and drawing the colour and depth camera images causes most of the simulation load. On laptops or virtual machines without a GPU, `moon_yard.launch.xml` sets `video:=false` by default and offers `lidar:=false` to turn off the simulated LiDAR beams while keeping the `os_sensor` frame in TF.

## Further reading

- [Software interfaces](../interfaces.md) and [`innex_sim` README](../../src/innex_sim/README.md)
- [`innex_description` README](../../src/innex_description/README.md)
- [Gazebo Harmonic sensors](https://gazebosim.org/docs/harmonic/sensors/) and [ros_gz_bridge](https://github.com/gazebosim/ros_gz/blob/jazzy/ros_gz_bridge/README.md)
- [Jazzy URDF tutorials](https://docs.ros.org/en/jazzy/Tutorials/Intermediate/URDF/URDF-Main.html) and [REP 105](https://www.ros.org/reps/rep-0105.html)
