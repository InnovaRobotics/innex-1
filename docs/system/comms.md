# Comms and mission control

Everything the operator sees inside mission control and every gamepad command sent to the rover crosses this wireless link. Comms and mission control cover the GL.iNet GL-A1300 router, network transport between the mission control laptop and the Jetson, and the Foxglove operator display. Nothing in this subsystem makes steering or autonomy decisions; it carries video, telemetry and commands reliably within the competition's 4,000 kbps average data-rate limit.

[`innex_video`](../../src/innex_video/README.md) encodes front and rear OAK-D Pro streams into H.264 on each camera's Myriad X (onboard vision) chip, publishes `/oak_front/video` and `/oak_rear/video` as `foxglove_msgs/msg/CompressedVideo` (packed H.264 frames), and streams them through `foxglove_bridge` on port `8765`. Router addresses (`192.168.8.1` and `192.168.8.10`) are documented in [Jetson](../jetson.md#rover-router).

**Status:** `innex_video` H.264 streaming and `foxglove_bridge` read-only whitelists are built in `src/`; full topic budgets are specified in [Software interfaces](../interfaces.md).

## Bandwidth budget

Four thousand kilobits per second looks generous until you calculate uncompressed sensor rates. A single raw 1280 × 720 colour camera stream at 30 frames per second produces roughly 330,000 kbps, more than eighty times the total competition allowance. One 128-beam Ouster LiDAR scan contains tens of thousands of 3D points and repeats 10 times per second.

Raw point clouds and depth maps therefore stay on the Jetson where perception and localisation process them, while operator cameras compress video to **H.264** in hardware. Instead of sending full images on every frame, H.264 transmits one complete reference image (**keyframe**) once per second with stream headers, and in the frames between sends only the pixel blocks that changed. Running that encoder on each camera's Myriad X chip keeps two clear operator feeds comfortably inside the link budget while using zero Jetson CPU time.

Because the rule limits the *average* rate across a run instead of short peaks, brief bitrate increases while turning across textured sand are allowed, though sustained link congestion still delays `/cmd_vel` packets. Three traffic types share the 4,000 kbps allowance:

- Front and rear H.264 video (`/oak_front/video` and `/oak_rear/video`), which accounts for most of the bandwidth.
- Compact status telemetry: rover pose, odometry, watchdog and Teensy armed state, and autonomous step status.
- ROS 2 node discovery announcements.

Always measure average link throughput across a full 20-minute rehearsal instead of scaling up a two-minute bench test, so reconnection bursts or unthrottled diagnostic topics do not push the run average over 4,000 kbps.

## Wireless discovery

By default, ROS 2's **DDS** (Data Distribution Service) middleware discovers nodes across computers by sending UDP multicast packets to every device on the local network. Multicast works reliably over Ethernet on a bench and fails unpredictably over Wi-Fi, because wireless routers routinely throttle or drop multicast traffic. When discovery packets drop, topics disappear mid-run or fail to connect at startup.

INNEX-1 separates operator display traffic from gamepad command transport to avoid multicast failures:

- For video and telemetry flowing to Foxglove, `foxglove_bridge` opens one TCP WebSocket (`ws://192.168.8.10:8765`). In `video.launch.xml`, `topic_whitelist` exposes only `/oak_(front|rear)/video` plus telemetry so Foxglove never pulls raw point clouds over Wi-Fi, while setting `client_topic_whitelist`, `service_whitelist`, and `param_whitelist` to `(?!)` keeps the UI strictly read-only during hands-free runs.
- For `/cmd_vel` gamepad commands sent from the laptop to the Jetson, ROS 2 Jazzy provides two multicast-free options: unicast static discovery peers configured with the fixed `192.168.8.x` addresses ([Improved dynamic discovery](https://docs.ros.org/en/jazzy/Tutorials/Advanced/Improved-Dynamic-Discovery.html)), or [`rmw_zenoh`](https://github.com/ros2/rmw_zenoh) routing over TCP.

## Comm check and operator display

Competition wireless inspection has a strict 15-minute limit on Wi-Fi channel 1 (20 MHz), including a live 2.4 GHz shut-off test; follow the full checklist in [Comm check](../rules.md#comm-check) and [Rover router](../jetson.md#rover-router).

During a run, arena teammates cannot relay obstacle positions to mission control, and running without arena cameras earns up to 120 points (example weighting in [Scoring](../rules.md#scoring)). The Foxglove layout therefore carries full situational awareness on its own: front video framing the bucket ladder, rear video framing the dump chute and berm, plus link health, Teensy armed state, and active control mode.

## Further reading

- [Software interfaces](../interfaces.md) and [Competition rules: Communications](../rules.md#communications)
- [`innex_video` README](../../src/innex_video/README.md) and [Jetson router setup](../jetson.md#rover-router)
- [foxglove_bridge](https://index.ros.org/p/foxglove_bridge/) and [Foxglove Image panel](https://docs.foxglove.dev/docs/visualization/panels/image)
- [Improved dynamic discovery](https://docs.ros.org/en/jazzy/Tutorials/Advanced/Improved-Dynamic-Discovery.html) and [`rmw_zenoh`](https://github.com/ros2/rmw_zenoh)
