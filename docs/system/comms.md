# Comms and mission control

Everything the operator sees inside mission control and every gamepad command sent to the rover crosses this wireless link. Comms and mission control cover the GL.iNet GL-A1300 router, network transport between the mission control laptop and the Jetson, and the Foxglove operator display. Nothing in this subsystem makes steering or autonomy decisions; it carries video, telemetry and commands reliably within the competition's 4,000 kbps average data-rate limit.

[`innex_video`](../../src/innex_video/README.md) encodes front and rear OAK-D Pro streams into H.264 on each camera's Myriad X (onboard vision) chip, publishes `/oak_front/video` and `/oak_rear/video` as `foxglove_msgs/msg/CompressedVideo` (packed H.264 frames), and streams them through `foxglove_bridge` on port `8765`. Router addresses (`192.168.8.1` and `192.168.8.10`) are documented in [Jetson](../jetson.md#rover-router).

**Status:** `innex_video` H.264 streaming and `foxglove_bridge` read-only whitelists are built in `src/`; full topic budgets are specified in [Software interfaces](../interfaces.md).

## Bandwidth budget

Four thousand kilobits per second looks generous until you calculate uncompressed sensor rates. A single uncompressed 1280 × 720 colour video at 30 frames per second, stored at 12 bits per pixel, produces roughly 330,000 kbps, more than eighty times the total competition allowance. One 128-beam Ouster LiDAR scan contains tens of thousands of 3D points and repeats 10 times per second.

Raw point clouds and depth maps therefore stay on the Jetson where perception and localisation process them, while operator cameras compress video to **H.264** in hardware. Instead of sending full images on every frame, H.264 transmits one complete reference image (**keyframe**) once per second with stream headers, and in the frames between sends only the pixel blocks that changed. Running that encoder on each camera's Myriad X chip keeps two clear operator feeds comfortably inside the link budget while using zero Jetson CPU time.

Because the rule limits the *average* rate across a run instead of short peaks, brief bitrate increases while turning across textured sand are allowed, though sustained link congestion still delays `/cmd_vel` packets. Three traffic types share the 4,000 kbps allowance:

- Front and rear H.264 video (`/oak_front/video` and `/oak_rear/video`), which accounts for most of the bandwidth.
- Compact status telemetry: rover pose, odometry, watchdog and Teensy armed state, and autonomous step status.
- ROS 2 node discovery announcements.

Always measure average link throughput across a full 20-minute rehearsal instead of scaling up a two-minute bench test, so reconnection bursts or unthrottled diagnostic topics do not push the run average over 4,000 kbps. [`innex_linkmeter`](../../src/innex_linkmeter/README.md) reads the Linux Wi-Fi interface counters directly from `/sys/class/net/<interface>/statistics/{rx_bytes,tx_bytes}` and publishes `/link/kbps` and `/link/average_kbps` without subscribing to any ROS topics over the link. `rover_bringup.launch.xml` starts it.

When the link slows below the video rate, unsent pictures pile up on the Jetson and the operator steers by an old view. Two queues hold them: one in `foxglove_bridge` and one in Linux. We limit both. The bridge keeps 8 messages, and [a Jetson setting](../jetson.md#keep-the-video-live) limits the Linux queue to 64 KB. With two simulated cameras on a link cut to 1,000 kbps for 8 seconds, these limits cut the worst lag from between 5 and 7 seconds to between 1.3 and 2 seconds. In exchange, the picture breaks up until the next keyframe, up to a second later.

## Which band we use

We run on 2.4 GHz channel 1. 5 GHz is the backup, and the band for the pits.

- The rules make every pit use 5 GHz, and allow 2.4 GHz tests there only with permission, on channel 11. So the pits' traffic stays away from channel 1.
- Our video and commands need about 2,400 kbps, and the rules cap the average at 4,000 kbps. A 20 MHz channel on 2.4 GHz carries that, so the higher speed of 5 GHz gains us nothing.
- The rules rule out a rematch for interference on 5 GHz. They do not promise one on 2.4 GHz.
- The judges check us on channel 1, so we run on the link they saw working.

The risk is other 2.4 GHz equipment in the hall, such as phones and Bluetooth. The draft rules do not yet cover Wi-Fi in the arena, so check the final version. If the 2.4 GHz link fails, turn 2.4 GHz off on the router page, and the Jetson moves to 5 GHz. See [Set the band for a run](../jetson.md#set-the-band-for-a-run).

## Wireless discovery

The laptop can show live video even when the Jetson can't see the gamepad node. The two use the same Wi-Fi link but connect in different ways.

Foxglove connects directly to `foxglove_bridge` at `ws://192.168.8.10:8765`. The `video.launch.xml` configuration lets the operator read H.264 video, AprilTag detections, transforms, `/drive/status`, `/teleop/status`, `/mechanism_state`, `/link/kbps` and `/link/average_kbps`. It blocks client publications, service calls and parameter changes. Keep raw images and point clouds on the Jetson.

For gamepad commands, the laptop and Jetson first need to find each other's ROS 2 nodes. By default, Fast DDS sends a discovery packet to a group of devices on the subnet. If the router drops this **multicast** traffic, the nodes can miss each other.

We use [Jazzy's default Fast DDS](https://docs.ros.org/en/jazzy/Concepts/Intermediate/About-Different-Middleware-Vendors.html) (`rmw_fastrtps_cpp`) with [Improved Dynamic Discovery](https://docs.ros.org/en/jazzy/Tutorials/Advanced/Improved-Dynamic-Discovery.html). [The role script](../jetson.md#select-the-ros-2-role) sets `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST` on both computers. It puts the other computer's address in `ROS_STATIC_PEERS`. This gives each computer a direct **unicast** route for discovery without relying on Wi-Fi multicast. It doesn't restrict which topics a ROS node can subscribe to.

The same script loads a Fast DDS profile, `config/fastdds_large_clouds.xml`, for the 3 MB LiDAR clouds that stay on the Jetson. The profile sets the size of the shared memory block and nothing else. Jazzy [adds the peers and its own network transport](https://github.com/ros2/rmw_fastrtps/blob/8.4.4/rmw_fastrtps_shared_cpp/src/participant.cpp) after it reads the profile, so neither setting replaces the other.

We ruled out `rmw_zenoh_cpp` for this link. Its [default TCP transport](https://github.com/ros2/rmw_zenoh/blob/jazzy/docs/design.md) can retransmit old data even for `BEST_EFFORT` traffic. The router process adds a single point of failure for discovery, and the [session lease](https://github.com/ros2/rmw_zenoh/blob/jazzy/rmw_zenoh_cpp/config/DEFAULT_RMW_ZENOH_SESSION_CONFIG.json5) lasts 60 seconds. [Jazzy also warns](https://github.com/ros2/rmw_zenoh/tree/jazzy#zenoh-shared-memory) that under high CPU load, shared memory can drop service calls or stored `TRANSIENT_LOCAL` samples.

## Comm check and operator display

Set the router's 2.4 GHz radio to channel 1 at 20 MHz. Keep all radios off until your slot starts. You have 15 minutes to pass the [comm check](../rules.md#comm-check), including switching off 2.4 GHz on demand. The Jetson joins 2.4 GHz for the check, and you move it to 5 GHz before you turn 2.4 GHz off. Follow the [comm check steps](../jetson.md#comm-check).

During a run, arena teammates cannot relay obstacle positions to mission control, and running without arena cameras earns up to 120 points (example weighting in [Scoring](../rules.md#scoring)). The [Foxglove layout](../../config/foxglove_operator.json) therefore has to show enough on its own. The front picture shows the way ahead, and the rear picture shows the way behind, including the berm once it is about a metre away. Neither camera sees the ladder, the bed or the gate, so the operator digs by the belt's speed and dumps by time.

A strip along the top shows the drive bridge's sentence on why the rover can or cannot move, the age of each picture, and the gamepad's state. The gamepad panel is blue when it is live. On the **Rover** panel, green means that the rover is ready or driving. The column on the right lists the controls and shows the gate and whether the average data rate is inside the 4,000 kbps limit. The row along the bottom shows the drive bridge's sentence in full and the belt's speed. The red line on the belt plot is where the Teensy calls it a stall. [Before each run](../jetson.md#before-each-run) says how to load and check it.

An old picture looks the same as a live one, so two short scripts inside the layout work out how far each picture is behind. They take the laptop's time minus the time the camera took the picture, and compare it with the quickest picture so far. The drive bridge judges late commands the same way, so the two clocks do not need to agree. A link that is slow from the start looks normal to both, which is why you check it [before each run](../jetson.md#before-each-run). The scripts also run on every `/drive/status` message, so the number keeps growing when a camera dies. If the whole link dies, the rover stops by itself and nothing on the screen changes, because Foxglove gets every panel from the rover. The sign is that both pictures freeze. In simulation, ignore the ages: Foxglove runs on the simulator's clock, and the pictures carry the computer's.

## Further reading

- [Software interfaces](../interfaces.md) and [Competition rules: Communications](../rules.md#communications)
- [`innex_video` README](../../src/innex_video/README.md) and [Jetson router setup](../jetson.md#rover-router)
- [foxglove_bridge](https://index.ros.org/p/foxglove_bridge/) and [Foxglove Image panel](https://docs.foxglove.dev/docs/visualization/panels/image)
- [Improved dynamic discovery](https://docs.ros.org/en/jazzy/Tutorials/Advanced/Improved-Dynamic-Discovery.html) and [`rmw_zenoh`](https://github.com/ros2/rmw_zenoh)
