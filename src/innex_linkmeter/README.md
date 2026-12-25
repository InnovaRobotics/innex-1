# innex_linkmeter

Measure live Wi-Fi throughput directly from Linux network interface byte counters (`/sys/class/net/<interface>/statistics/{rx_bytes,tx_bytes}`). The rules allow an average of 4,000 kbps over a run, with no peak limit. See [Communications](../../docs/rules.md#communications).

## Run

`rover_bringup.launch.xml` starts the node with the rest of the rover. Pass `link_meter:=false` to leave it out. To run it alone, [stop the rover service](../../docs/jetson.md#start-the-rover-at-boot), then build and source the workspace on the Jetson:

```bash
ros2 run innex_linkmeter link_meter
```

To measure a different interface or warning threshold:

```bash
ros2 run innex_linkmeter link_meter --ros-args -p interface:=wlan0 -p limit_kbps:=3600.0
```

Once a second, the node reads `rx_bytes` and `tx_bytes`, computes the combined instantaneous and run-average rates (`8 * (dRX + dTX) / (1000 * dt)`), publishes them on `/link/kbps` and `/link/average_kbps`, and logs a warning whenever the run average exceeds `limit_kbps`.

## Parameters

| Parameter | Default | What it does |
|---|---|---|
| `interface` | `wlP1p1s0` | Linux network interface name under `/sys/class/net`. This is the usual name on a Jetson Orin Nano. Check yours with `iw dev`. |
| `limit_kbps` | `3600.0` | Average rate above which the node logs a warning. 3,600 leaves 10% headroom under the 4,000 kbps limit. |

## Topics it publishes

| Topic | Type | What it holds |
|---|---|---|
| `/link/kbps` | `std_msgs/msg/Float32` | Combined RX + TX rate over the last second |
| `/link/average_kbps` | `std_msgs/msg/Float32` | Combined RX + TX average since the node started. Restart the rover programs before a run to start a new average ([Before each run](../../docs/jetson.md#before-each-run)). |

Plot both in Foxglove's [Plot panel](https://docs.foxglove.dev/docs/visualization/panels/plot).

## What it measures

Because the node reads kernel NIC counters instead of subscribing to ROS topics, it captures full on-wire traffic (including H.264 video, Foxglove WebSocket framing, and Fast DDS discovery) and never risks pulling raw camera or LiDAR topics across Wi-Fi. 1 kbps is 1,000 bits per second.
