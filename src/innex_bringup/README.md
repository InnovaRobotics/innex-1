# innex_bringup

Shared top-level bringup wiring the four pod packages defined in [docs/interfaces.md](../../docs/interfaces.md). Each subsystem sits behind an independent boolean launch argument so any pod can be disabled during integration or debugging.

## Launch

```bash
ros2 launch innex_bringup sim_autonomy.launch.xml
ros2 launch innex_bringup rover_bringup.launch.xml
```
