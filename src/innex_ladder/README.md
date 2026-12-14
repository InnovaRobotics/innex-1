# innex_ladder

Bucket ladder controller, gamepad input, and fake actuator for bench testing.

## Launch

```bash
ros2 launch innex_ladder fake_ladder.launch.xml
```

Set `joy:=false` when `innex_teleop` is already running `game_controller_node`:

```bash
ros2 launch innex_ladder fake_ladder.launch.xml joy:=false
```

## Controls

Hold RB together with an action button (configured in `config/ladder_joy.yaml`):

- RB + A: lower the ladder
- RB + Y: raise the ladder
- RB + D-pad right: turn the bucket chain (allowed only when the ladder is `in_position`)

Releasing the buttons lets the 0.25 s command timeout stop both the ladder and the chain.
