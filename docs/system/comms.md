# Comms and mission control

Everything you view in mission control and every gamepad command you send to the rover crosses one Wi-Fi link. This page explains how the rover's Wi-Fi, video and operator display fit inside the competition's 4,000 kbps average data-rate limit. For setup steps, see [Rover router](../router.md) and [Jetson](../jetson.md).

[`innex_video`](../../src/innex_video/README.md) runs on the Jetson and streams the front and rear OAK-D Pro cameras. Each camera has its own video chip that compresses the picture before it reaches the Jetson, so the Jetson spends no CPU time on compression. `foxglove_bridge` sends both streams and a short list of status topics to the laptop on port `8765`.

## Bandwidth budget

Say you tried to send raw camera video over Wi-Fi. One uncompressed 1280 × 720 colour stream at 30 frames per second uses roughly 330,000 kbps (at 12 bits per pixel), more than eighty times the 4,000 kbps allowance. One 128-beam Ouster LiDAR scan contains tens of thousands of 3D points and repeats 10 times a second, so it would swamp the link on its own.

Because of this, raw LiDAR scans and full-resolution camera images stay on the Jetson, where perception and localisation read them. For the operator display, each OAK-D Pro camera compresses 768 × 576 video at 15 frames per second using **H.264**. Instead of sending a full image every frame, H.264 sends one complete reference picture (a **keyframe**) once a second, and between keyframes sends only the pixel blocks that changed.

The rule limits the *average* data rate across a run rather than short peaks. Brief bursts while driving past textured sand are allowed, though sustained congestion still delays drive commands.

![A bar 4,000 kbps long. Front video takes 1,000 kbps, rear video takes 1,000 kbps, commands and status take about 400 kbps, and about 1,600 kbps is spare.](../images/link-budget.svg)
*The bar shows the 4,000 kbps average limit. Front and rear video are each configured at 1,000 kbps in `video_relay.py`. Commands and status take about 400 kbps, which leaves about 1,600 kbps spare.*

Keeping both cameras at 1,000 kbps uses half the allowance and leaves plenty of room for gamepad commands, status telemetry and ROS 2 discovery messages. The spare capacity also absorbs short spikes when a camera image changes quickly.

Measure average throughput across a full 20-minute rehearsal instead of scaling up a short bench test, because reconnection bursts or extra topics can push the average over 4,000 kbps. [`innex_linkmeter`](../../src/innex_linkmeter/README.md) reads the Jetson's Linux Wi-Fi byte counters directly and publishes `/link/kbps` and `/link/average_kbps`. It logs a warning when the run average exceeds 3,600 kbps, leaving 10% headroom under the limit.

## Keeping video live

When the Wi-Fi drops below the video rate, unsent pictures pile up on the Jetson and you end up steering from an old view. Two queues store those unsent pictures: one in `foxglove_bridge` and one in Linux.

We limit both queues. `foxglove_bridge` keeps at most 8 messages waiting to be sent, and a [Jetson network setting](../jetson.md#keep-the-video-live) limits the Linux send queue to 64 KB. In a simulation with two cameras on a link cut to 1,000 kbps for 8 seconds, those limits cut the worst lag from between 5 and 7 seconds to between 1.3 and 2 seconds. In exchange, the picture breaks up until the next keyframe arrives, up to a second later.

## Which band we use

We run on 2.4 GHz channel 1. 5 GHz is the backup and the band for the pits.

- Every pit must use 5 GHz, and 2.4 GHz tests there are allowed only with permission on channel 11. That keeps pit traffic away from channel 1.
- Our video and commands need about 2,400 kbps, and the rule caps the average at 4,000 kbps. A 20 MHz channel on 2.4 GHz carries that, so 5 GHz's higher speed adds nothing.
- The rules rule out a rematch for interference on 5 GHz, and don't promise one on 2.4 GHz.
- The judges test the rover on channel 1, so we run on the link they checked.

Other 2.4 GHz equipment in the hall, such as phones and Bluetooth, can still interfere. The 2027 draft rulebook doesn't cover Wi-Fi inside the arena, so check the final version. If 2.4 GHz fails during a run, turn it off on the router page and the Jetson switches to 5 GHz. See [Set the band for a run](../router.md#set-the-band-for-a-run).

## Wireless discovery

The laptop can show live video even when the Jetson doesn't detect the gamepad node. Video and gamepad commands share the Wi-Fi link, but they connect in different ways.

Foxglove connects straight to the Jetson's `foxglove_bridge` at `ws://192.168.8.10:8765`, so it needs no ROS 2 discovery. The bridge is read-only: it forwards the configured camera and status topics in [`video.launch.xml`](../../src/innex_video/launch/video.launch.xml) and blocks client publications, service calls and parameter changes.

For gamepad commands, the laptop and Jetson first have to find each other's ROS 2 nodes. By default, Fast DDS (the middleware Jazzy uses to move ROS 2 messages) sends discovery packets to a group of devices on the network. Wi-Fi routers can drop those group broadcasts, so the two computers never find each other.

To avoid that, the [role script](../jetson.md#select-the-ros-2-role) gives each computer the other's IP address directly (`ROS_STATIC_PEERS`) and turns off network-wide broadcasts (`ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST`). Each computer sends discovery packets straight to the one peer it needs.

The same script loads `config/fastdds_large_clouds.xml` for the 3 MB LiDAR scans that stay on the Jetson. By default, Fast DDS gives processes on the same computer a small block of shared RAM, which silently drops large scans. Our file raises that block to 32 MB.

We use Jazzy's default Fast DDS rather than `rmw_zenoh_cpp`, whose TCP transport can retransmit old data and whose router process adds a single point of failure.

## Comm check and operator display

Before a run, you have 15 minutes to pass the [comm check](../rules.md#comm-check) on 2.4 GHz channel 1 at 20 MHz. You drive on 2.4 GHz, move the Jetson to 5 GHz, and turn 2.4 GHz off on the router. Follow the [comm check steps](../router.md#comm-check).

During a run, teammates in the arena can't tell mission control where obstacles are. Running without arena cameras earns up to 120 points (example weighting in [Scoring](../rules.md#scoring)). The [Foxglove layout](../../config/foxglove_operator.json) has to give the driver everything they need.

The front picture shows the way ahead, and the rear picture shows the way behind, including the berm once it's about a metre away. Neither camera covers the ladder, the bed or the gate, so you dig by the belt's speed and dump by time.

The top strip shows why the rover can or can't move, the age of each picture, and whether the gamepad is live (blue). On the **Rover** panel, green means ready or driving. The right column lists the controls, the gate state and whether the average data rate is inside 4,000 kbps. The bottom row shows the full drive bridge sentence and the belt's speed, with a red line where the Teensy flags a stall.

A frozen picture looks the same as a live still image, so two short scripts in the layout measure how far each picture is behind. They subtract the camera's capture time from the laptop's clock, and compare that gap with the quickest picture so far. Because the scripts compare against the fastest gap, the two clocks don't need to match.

A link that's slow from the start looks normal to that check, which is why you run the ping check in [Before each run](../router.md#before-each-run). The scripts also run on every `/drive/status` message, so the age keeps growing if a camera stops publishing.

If the whole link drops, the rover stops by itself and the screen freezes, because every Foxglove panel comes from the rover. In simulation, ignore the picture ages: Foxglove runs on the simulation clock, while the pictures use the computer's real clock.

## Further reading

- [Software interfaces](../interfaces.md) and [Competition rules: Communications](../rules.md#communications)
- [`innex_video` README](../../src/innex_video/README.md) and [Rover router](../router.md)
- [foxglove_bridge](https://index.ros.org/p/foxglove_bridge/) and [Foxglove Image panel](https://docs.foxglove.dev/docs/visualization/panels/image)
- [Improved dynamic discovery](https://docs.ros.org/en/jazzy/Tutorials/Advanced/Improved-Dynamic-Discovery.html)
