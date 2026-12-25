# innex_drive_bridge

Bridges `/cmd_vel` velocity commands on the Jetson to left and right wheel targets on the Teensy 4.1 over USB serial.

## Launch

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
2. Plug in the Teensy and copy its stable path under `/dev/serial/by-id/` so USB port numbers cannot swap across reboots:
   ```bash
   ls -l /dev/serial/by-id/
   ```
3. Set `dry_run: false` and `serial_port` in `config/drive_bridge.yaml` (or pass `config:=/path/to/bridge.yaml` to `ros2 launch`).

Follow [Rover safety](../../docs/safety.md) before commanding real motors. With `dry_run: false`, a Teensy running [firmware/teensy_drive](../../firmware/teensy_drive/README.md) turns the wheels. It needs motor power on its sense pin for one second and then a zero command before it moves.

## Parameters

The defaults live in `config/drive_bridge.yaml`. All parameters are read-only once the node starts.

| Parameter | Default | Meaning |
|---|---|---|
| `dry_run` | `true` | Run without opening a serial port |
| `serial_port` | `""` | Path to the Teensy serial device, such as `/dev/serial/by-id/...` |
| `send_rate_hz` | `50.0` | Rate at which 18-byte frames are sent to the Teensy, in Hz (20 to 100) |
| `wheel_radius_m` | `0.153` | Wheel radius in metres (CAD estimate until measured on the rover) |
| `track_width_m` | `0.675` | Distance between left and right wheel centres in metres (CAD estimate) |
| `command_frame` | `base_link` | Required `header.frame_id` on incoming `/cmd_vel` messages |

The wheel speed cap (`LIMIT_MRAD_S = 1000`, or `1.0` rad/s, which is `0.153` m/s straight ahead at a `0.153` m wheel radius) is defined in `innex_drive_bridge/protocol.py` and checked by test against `kPrototypeLimitMrad` in `DriveCore.h`. When both wheels exceed the cap during a turn, `wheel_targets` scales both sides together so the turning radius stays constant.

## Topics and stopping

| ROS topic | Type | Description |
|---|---|---|
| `/cmd_vel` | `geometry_msgs/msg/TwistStamped` | Body velocity command in `base_link`, subscribed with best-effort QoS and depth 1 |
| `/drive/status` | `diagnostic_msgs/msg/DiagnosticArray` | At 5 Hz, and when the state changes, one sentence that says why the rover can or cannot move |

Subscribing with best-effort QoS and a depth of 1 discards waiting packets if Wi-Fi stalls, so the bridge acts only on the most recent command.

`command_watchdog.py` holds the timing rules:

- The wheels stop when no command arrives on time for 500 ms.
- When the bridge starts, and after a timeout, a backwards timestamp or a serial fault, the wheels stay still until a zero command arrives. A stick that is still held cannot move the rover when the link comes back.
- A command is late if it took over 250 ms longer to arrive than the quickest one so far. A late command does not keep the rover moving, but the bridge still obeys a late stop.
- If the time stamps go backwards, for example because a second laptop takes over, the wheels stop and need a zero command.

The laptop and Jetson clocks do not have to agree, because the bridge only compares each delay with the best one. Every command needs the current time in `header.stamp`. If the link is already slow when the first command arrives, the bridge takes that delay as normal, so check the link before a run.

On startup, the bridge sends `(0, 0)` before accepting motion so `DriveCore` on the Teensy arms cleanly. While the wheels are stopped, it sends `(0, 0)` at 50 Hz. On `SIGINT` or `SIGTERM`, it finishes the active callback, writes one final `(0, 0)` frame, and waits up to 50 ms for the output buffer to drain before closing the port.

If a serial write times out or the USB cable disconnects, the bridge stops, closes the port, and tries to open it again every 0.5 s. It does the same if the Teensy is missing when it starts. The Teensy stops the wheels on its own side. Sequence numbers start from Jetson monotonic uptime in milliseconds, so restarting `drive_bridge` on a running Jetson stays ahead of a USB-powered Teensy's counter. If the Jetson reboots while the Teensy stays powered, the Teensy accepts the new numbers after one second of silence (see [PROTOCOL.md](../../firmware/teensy_drive/PROTOCOL.md)).

## Test

```bash
colcon build --packages-select innex_drive_bridge
colcon test --packages-select innex_drive_bridge
colcon test-result --verbose
```

The tests need no Teensy or game controller. They compile `DriveCore.cpp` with `g++` to verify wire and speed-limit compatibility, and allocate a virtual `/dev/pts` serial port to check startup zero, the 500 ms stop, shutdown zero delivery, and unplugging and replugging the cable with the stick held.
