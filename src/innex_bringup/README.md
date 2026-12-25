# innex_bringup

Shared top-level bringup wiring the rover and operator launch files defined in [docs/interfaces.md](../../docs/interfaces.md). Each subsystem sits behind an independent boolean launch argument so any pod can be enabled or disabled during integration or debugging.

`rover_bringup.launch.xml` defaults to the teleop-ready stack (`description`, `drive`, `control`, `video`, and `link_meter` enabled; `localisation`, `perception`, and `navigation` disabled). `operator.launch.xml` starts the mission-control gamepad teleop stack.

## Launch

One-command wrappers source `scripts/env.sh` with the right discovery role, wait for the network (except in `local` mode), then launch:

On the Jetson, a service runs `start_rover.sh` at boot. Stop it before you start the rover by hand ([Start the rover at boot](../../docs/jetson.md#start-the-rover-at-boot)).

```bash
# On the Jetson (role: jetson)
./scripts/start_rover.sh

# On the mission-control laptop (role: laptop, or pass 'local' first for single-machine tests)
./scripts/start_operator.sh
./scripts/start_operator.sh local
```

Or launch directly after sourcing `scripts/env.sh`:

```bash
ros2 launch innex_bringup sim_autonomy.launch.xml
ros2 launch innex_bringup rover_bringup.launch.xml
ros2 launch innex_bringup operator.launch.xml
```
