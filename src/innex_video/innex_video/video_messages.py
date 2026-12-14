"""Helpers for Foxglove H.264 video and ROS camera messages."""

import array

from foxglove_msgs.msg import CompressedVideo
from sensor_msgs.msg import CameraInfo, Image


BYTES_PER_PIXEL = {
    'mono8': 1,
    'bgr8': 3,
    'rgb8': 3,
}


def _set_stamp(stamp, timestamp_ns):
    stamp.sec = int(timestamp_ns) // 1_000_000_000
    stamp.nanosec = int(timestamp_ns) % 1_000_000_000


def nal_types(data):
    """Return the H.264 NAL unit types present in Annex B encoded data."""
    data = bytes(data)
    headers = []
    offset = 0

    while offset < len(data) - 2:
        if data[offset:offset + 4] == b'\x00\x00\x00\x01':
            headers.append(offset + 4)
            offset += 4
        elif data[offset:offset + 3] == b'\x00\x00\x01':
            headers.append(offset + 3)
            offset += 3
        else:
            offset += 1

    if not headers and data:
        # Accept an individual raw NAL unit as well as Annex B byte streams.
        headers.append(0)

    return {data[index] & 0x1f for index in headers if index < len(data)}


def make_compressed_video(timestamp_ns, data, frame_id):
    """Build a Foxglove CompressedVideo message from frame data and metadata."""
    message = CompressedVideo()
    _set_stamp(message.timestamp, timestamp_ns)
    message.frame_id = frame_id
    message.format = 'h264'
    message.data = bytes(data)
    return message


def make_image(timestamp_ns, data, width, height, frame_id, encoding='bgr8'):
    """Build a ROS Image message from tightly packed pixel bytes."""
    if encoding not in BYTES_PER_PIXEL:
        raise ValueError(f'Unsupported image encoding: {encoding}')

    width = int(width)
    height = int(height)
    step = width * BYTES_PER_PIXEL[encoding]
    pixels = array.array('B')
    pixels.frombytes(data)
    expected = height * step
    if len(pixels) != expected:
        raise ValueError(
            f'Expected {expected} bytes for {width}x{height} {encoding}, '
            f'got {len(pixels)}.')

    message = Image()
    _set_stamp(message.header.stamp, timestamp_ns)
    message.header.frame_id = frame_id
    message.height = height
    message.width = width
    message.encoding = encoding
    message.is_bigendian = 0
    message.step = step
    message.data = pixels
    return message


def make_camera_info(
        timestamp_ns,
        width,
        height,
        intrinsics,
        frame_id,
        distortion=None,
        distortion_model='plumb_bob'):
    """Build a ROS CameraInfo message from a 3x3 intrinsic matrix."""
    k = [float(value) for row in intrinsics for value in row]
    if len(k) != 9:
        raise ValueError(f'Expected 3x3 intrinsics (9 values), got {len(k)}.')

    message = CameraInfo()
    _set_stamp(message.header.stamp, timestamp_ns)
    message.header.frame_id = frame_id
    message.height = int(height)
    message.width = int(width)
    message.distortion_model = distortion_model
    message.d = (
        [0.0, 0.0, 0.0, 0.0, 0.0]
        if distortion is None
        else [float(value) for value in distortion]
    )
    message.k = k
    message.r = [
        1.0, 0.0, 0.0,
        0.0, 1.0, 0.0,
        0.0, 0.0, 1.0,
    ]
    message.p = [
        k[0], k[1], k[2], 0.0,
        k[3], k[4], k[5], 0.0,
        k[6], k[7], k[8], 0.0,
    ]
    return message
