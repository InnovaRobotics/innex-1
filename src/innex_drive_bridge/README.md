# innex_drive_bridge

Bridges `/cmd_vel` and `/mechanism_cmd` on the Jetson to the Teensy 4.1 over USB serial, and reports the Teensy's status.

## Launch

On the Jetson, [stop the rover service](../../docs/jetson.md#start-the-rover-at-boot) first, because it already runs the bridge.

Build and source the workspace, then start the bridge:

```bash
ros2 launch innex_drive_bridge drive_bridge.launch.xml
```

By default `dry_run` is `true`, so the node converts commands and runs its 500 ms stop timer without opening a serial device.

To connect a Teensy 4.1 on Ubuntu 24.04:

1. Add your user to the `dialout` group once so Python can open serial ports without root, then log out and back in:
   ```bash
   sudo usermod -aG dialout $USER
   ```
2. Install the udev rule once, from the repository root. It gives the Teensy the name `/dev/innex_teensy`, which stays the same when USB port numbers change. On the Jetson, follow [Start the rover at boot](../../docs/jetson.md#start-the-rover-at-boot).
   ```bash
   sudo cp config/60-innex-teensy.rules /etc/udev/rules.d/
   sudo udevadm control --reload
   sudo udevadm trigger --subsystem-match=tty
   ```
3. Plug in one Teensy, and check that `ls -l /dev/innex_teensy` shows a link to a `ttyACM` port.
4. Set `dry_run: false` in `config/drive_bridge.yaml`, or pass `config:=/path/to/bridge.yaml` to `ros2 launch`.

Follow [Rover safety](../../docs/safety.md) before commanding real motors. With `dry_run: false`, a Teensy running [firmware/teensy_drive](../../firmware/teensy_drive/README.md) turns the wheels and runs the belt, ladder, gate and vibration motors. It needs motor power on its sense pin for one second, a press of Start and a zero command before it moves.

## Parameters

The defaults live in `config/drive_bridge.yaml`. All parameters are read-only once the node starts.

| Parameter | Default | Meaning |
|---|---|---|
| `dry_run` | `true` | Run without opening a serial port |
| `serial_port` | `/dev/innex_teensy` | Path to the Teensy serial device. A dry run does not open it |
| `send_rate_hz` | `50.0` | Rate at which command frames are sent to the Teensy, in Hz (20 to 100) |
| `wheel_radius_m` | `0.153` | Wheel radius in metres (CAD estimate until measured on the rover) |
| `track_width_m` | `0.675` | Distance between left and right wheel centres in metres (CAD estimate) |
| `command_frame` | `base_link` | Required `header.frame_id` on incoming `/cmd_vel` messages |

The wheel speed cap (`LIMIT_MRAD_S = 1650`, or `1.65` rad/s, which is `0.25` m/s straight ahead at a `0.153` m wheel radius) is defined in `innex_drive_bridge/protocol.py` and checked by test against `kPrototypeLimitMrad` in `DriveCore.h`. When both wheels exceed the cap during a turn, `wheel_targets` scales both sides together so the turning radius stays constant.

## Topics and stopping

| ROS topic | Type | Description |
|---|---|---|
| `/cmd_vel` | `geometry_msgs/msg/TwistStamped` | Body velocity command in `base_link`, subscribed with best-effort QoS and depth 1 |
| `/mechanism_cmd` | `innex_interfaces/msg/MechanismCommand` | Ladder, belt, gate, vibration and re-arm, subscribed with best-effort QoS and depth 1 |
| `/mechanism_state` | `innex_interfaces/msg/MechanismState` | At 10 Hz, what the Teensy reports. After 250 ms without a status frame every field is false or zero, except `gate_percent`, which is 255 (not known) |
| `/drive/status` | `diagnostic_msgs/msg/DiagnosticArray` | At 5 Hz, and when the state changes, one sentence that says why the rover can or cannot move, or reports a stalled belt, a belt driver alarm, vibration motors that stay off with RB held, or a side with an [encoder fault](../../firmware/teensy_drive/README.md#wheel-speed) |

Subscribing with best-effort QoS and a depth of 1 discards waiting packets if Wi-Fi stalls, so the bridge acts only on the most recent command.

`command_watchdog.py` defines the timing rules. The bridge uses it once for the wheels and once for the mechanisms:

- A command stops when none arrives on time for 500 ms.
- When the bridge starts, and after a timeout, a backwards timestamp or a serial fault, each stays stopped until a zero command arrives. A stick or button that is still held cannot move the rover when the link comes back.
- A command is late if it took over 250 ms longer to arrive than the quickest one so far. A late command does not keep the rover moving, but the bridge still applies a late stop.
- If the time stamps go backwards, for example because a second laptop takes over, the rover stops and needs a zero command.

Start is part of the mechanism command, so a press that is held through a restart, a dropout or a replug does nothing.

While the belt is commanded, the bridge sends both sides the same speed, at most 0.05 m/s. The limit stays until the belt is off and the sticks are centred, so letting go of the belt trigger never speeds the rover up.

A mechanism command outside -1 to 1 is clamped. One that is not a number stops every mechanism.

The laptop and Jetson clocks do not have to agree, because the bridge only compares each delay with the best one. Every command needs the current time in `header.stamp`. If the link is already slow when the first command arrives, the bridge takes that delay as normal, so check the link before a run.

On startup, the bridge sends a zero frame before accepting motion so `DriveCore` on the Teensy arms cleanly. While the rover is stopped, it sends zero frames at 50 Hz. On `SIGINT` or `SIGTERM`, it finishes the active callback, writes one final zero frame, and closes the port once the frame has gone. It waits at most 50 ms for the frame before it, and 50 ms for the zero frame.

If the Teensy stops taking data or the USB cable disconnects, the bridge stops, closes the port, and tries to open it again every 0.5 s. It does the same if the Teensy is missing when it starts. The Teensy stops on its own side. Sequence numbers start from Jetson monotonic uptime in milliseconds, so restarting `drive_bridge` on a running Jetson stays ahead of a USB-powered Teensy's counter. If the Jetson reboots while the Teensy stays powered, the Teensy accepts the new numbers after one second of silence (see [PROTOCOL.md](../../firmware/teensy_drive/PROTOCOL.md)).

## Test

```bash
colcon build --packages-select innex_drive_bridge
colcon test --packages-select innex_drive_bridge
colcon test-result --verbose
```

The tests need no Teensy or game controller. They compile `DriveCore.cpp` with `g++` to verify wire and speed-limit compatibility, and allocate a virtual `/dev/pts` serial port to check the status frames, and unplugging and replugging the cable with the stick and Start held. They also check startup zero, the 500 ms stop, the belt speed limit and shutdown zero delivery.
