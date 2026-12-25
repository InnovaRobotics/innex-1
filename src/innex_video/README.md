# innex_video

Streams H.264 video and 5 Hz undistorted RGB images from the front and rear OAK-D Pro cameras. H.264 encoding runs on each camera's Myriad X processor so the Jetson spends no CPU time on compression. For exact topic names, rates and QoS settings, see [Perception and sensor interfaces](../../docs/interfaces/perception.md#camera-topics-innex_video).

## Setup on Ubuntu 24.04

1. Allow non-root USB access to Luxonis cameras:
   ```bash
   echo 'SUBSYSTEM=="usb", ATTRS{idVendor}=="03e7", MODE="0666"' | sudo tee /etc/udev/rules.d/80-movidius.rules
   sudo udevadm control --reload-rules && sudo udevadm trigger --subsystem-match=usb --action=add
   ```
2. Install the DepthAI v3 Python library into your user site packages (`numpy` comes from Ubuntu's `python3-numpy` package):
   ```bash
   python3 -m pip install --user --break-system-packages --no-deps depthai==3.12.1
   ```

See the [Luxonis USB deployment guide](https://docs.luxonis.com/hardware/platform/deploy/usb-deployment-guide/) and [DepthAI v3 installation guide](https://docs.luxonis.com/software-v3/depthai/#installation) for other platforms.

## Launch

On the Jetson, [stop the rover service](../../docs/jetson.md#start-the-rover-at-boot) first, because it already holds the cameras.

```bash
ros2 launch innex_video video.launch.xml
```

The launch file also starts `foxglove_bridge`. It keeps at most 8 unsent messages for each viewer (`message_backlog_size`) and drops the oldest when the link is slow, so the operator sees the present instead of a recording. It needs the matching [Jetson network setting](../../docs/jetson.md#keep-the-video-live).

With one camera connected and `config/camera_ids.yaml` left blank, `front_video_relay` claims that camera and publishes `/oak_front/video`. When two cameras are mounted on the rover, put both OAK `deviceId` strings in `config/camera_ids.yaml` so front and rear feeds stay fixed to their physical mounts.

A relay exits if it cannot find or open its camera. The launch file starts it again after 5 seconds, so a camera that is slow to start at boot still appears.
