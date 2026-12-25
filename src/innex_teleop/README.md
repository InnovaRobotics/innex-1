# innex_teleop

Control the INNEX-1 rover from a game controller plugged into the laptop.

## Launch

Plug in the controller first. Build and source the workspace, then run this command.

```bash
ros2 launch innex_teleop joy.launch.xml
```

The launch file starts two nodes:

- `game_controller_node` from `joy` reads the controller and publishes `/joy`.
- `teleop` turns each `/joy` message into one drive command and one mechanism command.

In a distrobox container, `game_controller_node` does not open a controller that you plug in after it starts. If the launch output has no `Opened game controller` line, stop the launch and start it again.

## Controls

| Control | What it does |
|---|---|
| Left shoulder button (LB or L1) | Enable. Hold it for anything to move. |
| Left stick, up and down | Drive forward and back. |
| Right stick, left and right | Turn left and right. |
| Right trigger, past 20% | Run the digging belt. |
| Left trigger, past 20% | Run the belt backwards to clear a jam. |
| Y and A | Raise and lower the ladder while held. |
| X and B | Open and close the gate while held. |
| Right shoulder button (RB or R1) | Shake the bed while held, with the sticks centred. |
| Start | Re-arm after power-up or an E-stop. Press it with LB up and everything else let go. |

Press LB with the sticks, triggers and buttons let go, then use them. If one is already pushed when you press LB, nothing moves until you let go of all of them. Two opposite controls at once, such as both triggers or Y with A, give zero.

`innex_drive_bridge` sends every control to the Teensy. While you hold a belt trigger, the bridge drives the rover straight and at most 0.05 m/s, until you release it and centre the sticks.

`game_controller_node` uses SDL's controller database, so the controls are the same on every controller that SDL recognises. To check that it found yours, look for `Opened game controller` in the launch output, or run:

```bash
ros2 run joy joy_enumerate_devices
```

## Digging

Dig with the rover standing still. Keep LB held throughout.

1. Stop on the spot, and leave the drive stick alone until you have finished.
2. Hold the right trigger until the belt is moving.
3. Hold A until the buckets touch the sand. Then tap A for about 0.3 s.
4. Wait for three buckets, about 8 s, and tap again. Tap sooner if the buckets come up part empty, and wait longer if the belt slows.
5. When the hole is about 10 cm deep, hold Y with the belt running until the buckets are clear. Release the trigger, then hold Y for 2 s more at the top, so that both actuators reach their end switches.
6. Reverse 0.5 m before you turn. For more sand, dig a second hole there.

If `/drive/status` says the belt has stalled, let go of everything. Tap Y, hold the left trigger for 1 to 2 s, then dig again more gently. After three jams in one place, raise the ladder and move.

Keep the lift's running time below 180 s in a 20 minute run, because the actuators are not made to run continuously.

## Dumping

The rear camera cannot see the gate or the sand under it, so you dump by time and then drive forward to look. Keep LB held throughout.

1. Reverse until the back of the rover is over the berm, then centre both sticks.
2. Hold X for 5 s to open the gate fully. The Teensy stops the actuator by then.
3. Hold RB for 25 s. The motors stop if you move a stick: centre it, let go of RB and press again.
4. Let go of RB, wait 2 s, then hold B for 5 s to close the gate.
5. Drive forward about 1 m and look at the berm through the rear camera. If less sand landed than you expected, dump again with 5 s of shaking.

The times are estimates until the [gate and vibration check](../../firmware/teensy_drive/README.md#gate-and-vibration-check) measures them. Start the dump early: when the run ends, only [a dump already underway can finish](../../docs/rules.md#the-run).

## Status

`teleop` publishes one sentence on `/teleop/status` five times a second.

| Sentence | Meaning |
|---|---|
| Gamepad missing | No `/joy` message has arrived for 0.5 seconds. |
| Hold LB to move | LB is up, so nothing moves. |
| Let go of the sticks and buttons | LB is held, but something else was pushed when you pressed it. |
| Live | Your sticks, triggers and buttons reach the rover. |

It describes the laptop only. `/drive/status` says why the rover is not moving.

## When the gamepad rumbles

The rover has gone quiet, so the Foxglove screen can be out of date. A green panel stays green when the Wi-Fi drops. Let go of LB and check the Wi-Fi.

`teleop` listens to `/drive/status`, which the drive bridge sends five times a second. If you hold LB and nothing has arrived for 1 s, the gamepad rumbles and the terminal says `No word from the rover`. It stops about 1 s after the rover comes back or you let go of LB. It is a warning only, and changes no command.

There is no warning before the first `/drive/status` message, so a simulation without the drive bridge does not rumble.

The rumble has not been checked on the real Xbox gamepad. To check it, look for `rumble: Yes` in the `Opened game controller` line. Then hold LB with the sticks centred while a teammate stops the rover's programs.

## Speed limits

Full stick is 0.25 m/s and 0.70 rad/s, until the wheel test on blocks (INX-142) says otherwise. Each one alone turns the wheels at about 1.6 rad/s, inside the 1.65 rad/s that the Teensy accepts, so the whole stick travel does something. If you push both sticks fully, the bridge slows both sides together and keeps the shape of the turn, so the rover does 0.13 m/s and 0.36 rad/s.

The limits are `MAX_SPEED` and `MAX_TURN` in `scripts/teleop.py`. A stick less than 10% from its centre counts as zero (`DEADZONE` in the same file). Keep the driver's `deadzone` in `config/joy.yaml` at 0: with a driver deadzone, `/joy` stops while a resting stick trembles inside it ([joystick_drivers#312](https://github.com/ros-drivers/joystick_drivers/issues/312)). Rebuild the workspace after you change these values.

## Topics

| ROS topic | Type | Description |
|---|---|---|
| `/joy` | `sensor_msgs/msg/Joy` | The controller state. The driver sends it on changes, and at about 20 Hz while nothing changes. |
| `/cmd_vel` | `geometry_msgs/msg/TwistStamped` | The velocity command in `base_link`. One for every `/joy` message, zero while LB is up. |
| `/mechanism_cmd` | `innex_interfaces/msg/MechanismCommand` | Ladder, belt, gate, vibration and re-arm. One for every `/joy` message. |
| `/teleop/status` | `std_msgs/msg/String` | The status sentence. |
| `/drive/status` | `diagnostic_msgs/msg/DiagnosticArray` | Input from the rover. Only its arrival time matters here. |
| `/joy/set_feedback` | `sensor_msgs/msg/JoyFeedback` | The rumble. `game_controller_node` runs each message for 1 s. |

`/cmd_vel` and `/mechanism_cmd` use best-effort QoS and a depth of 1, so a lost command is never sent again and an old one never arrives late.

## When commands stop

`teleop` sends zero in these cases:

- You let go of LB. It keeps sending zeros with every `/joy` message.
- You unplug the controller. The driver reports every button as released before it goes quiet.
- You stop the launch. `teleop` sends one last zero.

In other cases no zero command reaches the rover: the node crashes, the laptop loses its link to the rover, or the network drops the messages. The rover side must then stop on its own. The Jetson bridge sends zero when no `/cmd_vel` arrives on time for 500 ms (INX-140). To drive again, centre the sticks first.

The simulation does the same. Its `cmd_vel_watchdog` node sends zero when no `/cmd_vel` arrives for 500 ms. See [When commands stop](../innex_sim/README.md#when-commands-stop) in the `innex_sim` README.

Use a wired controller. If a wireless controller loses its connection, the driver keeps repeating the last stick position until the laptop notices that the controller has gone.

## Test

```bash
colcon build --packages-select innex_teleop
colcon test --packages-select innex_teleop
colcon test-result --verbose
```

The test needs no controller. It starts the launch file, publishes `/joy` messages itself and checks the commands and the status.
