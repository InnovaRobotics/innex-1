# innex_ladder

Bucket ladder controller and fake actuator for bench testing.

## Launch

```bash
ros2 launch innex_ladder fake_ladder.launch.xml
```

## Commands

`ladder_controller` reads `lower`, `raise` or `chain` from `/ladder/command`. It runs the chain only when the ladder is `in_position`. Send a command faster than once every 0.25 s, or both the ladder and the chain stop.

```bash
ros2 topic pub --rate 10 --times 50 /ladder/command std_msgs/msg/String "{data: lower}"
```

The gamepad does not drive this package. [`innex_teleop`](../innex_teleop/README.md) publishes `/mechanism_cmd`, which `ladder_controller` does not read.
