"""Stream H.264 video and rectified RGB images from an OAK camera."""

from foxglove_msgs.msg import CompressedVideo
from innex_video.video_messages import (
    make_camera_info,
    make_compressed_video,
    make_image,
)
import rclpy
from rclpy.node import Node
from rclpy.qos import (
    HistoryPolicy,
    qos_profile_sensor_data,
    QoSProfile,
    ReliabilityPolicy,
)
from sensor_msgs.msg import CameraInfo, Image


DEFAULT_STALE_FRAME_SEC = 2.0
LOCAL_IMAGE_QOS = QoSProfile(
    history=HistoryPolicy.KEEP_LAST,
    depth=1,
    reliability=ReliabilityPolicy.RELIABLE,
)


def capture_timestamp_ns(now_ns, dai_now_s, frame_timestamp_s):
    """Shift a ROS clock timestamp back by the DepthAI capture-to-host delay."""
    latency_ns = int(round((dai_now_s - frame_timestamp_s) * 1_000_000_000))
    if latency_ns > 0:
        return int(now_ns) - latency_ns
    return int(now_ns)


def is_stale_frame(dai_now_s, frame_timestamp_s, stale_frame_sec=DEFAULT_STALE_FRAME_SEC):
    """Return True when a DepthAI frame is older than stale_frame_sec."""
    return (dai_now_s - frame_timestamp_s) > stale_frame_sec


def select_device_id(available_ids, configured_id='', allow_auto_device=False):
    """Return (device_id, None) to open, or (None, reason) to skip."""
    available = [str(device_id) for device_id in available_ids]
    configured = str(configured_id).strip()

    if configured:
        if configured in available:
            return configured, None
        found = ', '.join(available) or 'none'
        return None, (
            f'Configured OAK {configured} is not connected '
            f'(found: {found}).')

    if not allow_auto_device:
        return None, 'No device_id configured; skipping this camera relay.'

    if len(available) == 1:
        return available[0], None
    if not available:
        return None, 'No OAK cameras are connected.'

    found = ', '.join(sorted(available))
    return None, (
        f'Multiple OAK cameras connected ({found}); '
        'set front and rear device_id in camera_ids.yaml.')


class VideoRelay(Node):
    """Open one OAK camera and publish H.264 video plus rectified RGB frames."""

    def __init__(self):
        super().__init__('video_relay')

        self.declare_parameter('output_topic', '/oak_front/video')
        self.declare_parameter('rgb_topic', '/oak_front/rgb/image_raw')
        self.declare_parameter('camera_info_topic', '/oak_front/rgb/camera_info')
        self.declare_parameter(
            'frame_id', 'oak_front_rgb_camera_optical_frame')
        self.declare_parameter('fps', 15)
        self.declare_parameter('bitrate', 1000)
        # 4:3 like the sensor. DepthAI crops any other shape, and a wide one hides the near ground.
        self.declare_parameter('video_size', [768, 576])
        self.declare_parameter('rgb_fps', 5)
        self.declare_parameter('rgb_size', [1280, 720])
        self.declare_parameter('device_id', '')
        self.declare_parameter('allow_auto_device', True)
        self.declare_parameter('stale_frame_sec', DEFAULT_STALE_FRAME_SEC)
        self.stale_frame_sec = float(self.get_parameter('stale_frame_sec').value)

        self.device = None
        self.pipeline = None
        self.rgb_queue = None
        self.rgb_publisher = None
        self.camera_info_publisher = None
        self.rgb_intrinsics = None
        self._dai_clock = None
        self.active = False

        self._open_camera()

    def _open_camera(self):
        import depthai as dai

        available_ids = [
            str(device.deviceId)
            for device in dai.Device.getAllAvailableDevices()
        ]
        selected_id, reason = select_device_id(
            available_ids,
            configured_id=self.get_parameter('device_id').value,
            allow_auto_device=bool(
                self.get_parameter('allow_auto_device').value),
        )
        if selected_id is None:
            self.get_logger().info(reason)
            return

        fps = int(self.get_parameter('fps').value)
        bitrate = int(self.get_parameter('bitrate').value)
        width, height = (
            int(value) for value in self.get_parameter('video_size').value)
        rgb_fps = int(self.get_parameter('rgb_fps').value)
        rgb_width, rgb_height = (
            int(value) for value in self.get_parameter('rgb_size').value)
        self.frame_id = self.get_parameter('frame_id').value
        output_topic = self.get_parameter('output_topic').value
        rgb_topic = self.get_parameter('rgb_topic').value
        camera_info_topic = self.get_parameter('camera_info_topic').value

        self._dai_clock = dai.Clock
        self.device = dai.Device(dai.DeviceInfo(selected_id))
        self.pipeline = dai.Pipeline(self.device)

        camera = self.pipeline.create(dai.node.Camera).build(
            dai.CameraBoardSocket.CAM_A)
        video = camera.requestOutput(
            size=(width, height),
            type=dai.ImgFrame.Type.NV12,
            fps=fps)
        encoder = self.pipeline.create(dai.node.VideoEncoder).build(
            video,
            frameRate=fps,
            profile=dai.VideoEncoderProperties.Profile.H264_BASELINE,
            keyframeFrequency=fps)
        encoder.setBitrateKbps(bitrate)
        self.output_queue = encoder.out.createOutputQueue(
            maxSize=15, blocking=False)

        self.publisher_ = self.create_publisher(
            CompressedVideo, output_topic, qos_profile_sensor_data)

        if rgb_fps > 0:
            calibration = self.device.readCalibration()
            self.rgb_intrinsics = calibration.getCameraIntrinsics(
                dai.CameraBoardSocket.CAM_A, rgb_width, rgb_height)
            rgb = camera.requestOutput(
                size=(rgb_width, rgb_height),
                type=dai.ImgFrame.Type.BGR888i,
                fps=rgb_fps,
                enableUndistortion=True)
            self.rgb_queue = rgb.createOutputQueue(maxSize=2, blocking=False)
            self.rgb_publisher = self.create_publisher(
                Image, rgb_topic, LOCAL_IMAGE_QOS)
            self.camera_info_publisher = self.create_publisher(
                CameraInfo, camera_info_topic, LOCAL_IMAGE_QOS)

        self.pipeline.start()
        self.timer = self.create_timer(0.01, self._poll_frames)
        self.active = True
        self.get_logger().info(
            f'Streaming OAK {selected_id} on {output_topic} '
            f'({width}x{height} at {fps} fps, {bitrate} kbps).')
        if rgb_fps > 0:
            self.get_logger().info(
                f'Publishing rectified RGB on {rgb_topic} and '
                f'{camera_info_topic} ({rgb_width}x{rgb_height} at '
                f'{rgb_fps} fps).')

    def _frame_timestamp_ns(self, frame, stream_name='video'):
        now_ns = self.get_clock().now().nanoseconds
        dai_now_s = self._dai_clock.now().total_seconds()
        frame_timestamp_s = frame.getTimestamp().total_seconds()
        if is_stale_frame(dai_now_s, frame_timestamp_s, self.stale_frame_sec):
            age_s = dai_now_s - frame_timestamp_s
            self.get_logger().warning(
                f'Dropping stale {stream_name} frame '
                f'(age {age_s:.2f} s > {self.stale_frame_sec:.2f} s).')
            return None
        return capture_timestamp_ns(now_ns, dai_now_s, frame_timestamp_s)

    def _poll_frames(self):
        while (packet := self.output_queue.tryGet()) is not None:
            stamp_ns = self._frame_timestamp_ns(packet, 'video')
            if stamp_ns is None:
                continue
            self.publisher_.publish(make_compressed_video(
                stamp_ns,
                bytes(packet.getData()),
                self.frame_id,
            ))

        if self.rgb_queue is None:
            return

        while (frame := self.rgb_queue.tryGet()) is not None:
            stamp_ns = self._frame_timestamp_ns(frame, 'rgb')
            if stamp_ns is None:
                continue
            width = frame.getWidth()
            height = frame.getHeight()
            transform = frame.getTransformation()
            intrinsics = (
                transform.getIntrinsicMatrix()
                if transform.isValid()
                else self.rgb_intrinsics
            )
            self.rgb_publisher.publish(make_image(
                stamp_ns,
                frame.getData(),
                width,
                height,
                self.frame_id,
                encoding='bgr8',
            ))
            self.camera_info_publisher.publish(make_camera_info(
                stamp_ns,
                width,
                height,
                intrinsics,
                self.frame_id,
            ))

    def destroy_node(self):
        """Stop the DepthAI pipeline and release the OAK camera."""
        if self.pipeline is not None:
            self.pipeline.stop()
            self.pipeline.wait()
            self.pipeline = None
        if self.device is not None:
            self.device.close()
            self.device = None
        super().destroy_node()


def main():
    """Run the OAK video and RGB camera node."""
    rclpy.init()
    node = None
    try:
        node = VideoRelay()
        if node.active:
            rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        if node is not None:
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
