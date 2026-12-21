"""Tests for camera-independent video, image, and CameraInfo helpers."""

from innex_video.video_messages import (
    make_camera_info,
    make_compressed_video,
    make_image,
    nal_types,
)
from innex_video.video_relay import (
    capture_timestamp_ns,
    is_stale_frame,
    select_device_id,
)
import pytest


def test_nal_types_in_keyframe():
    keyframe = (
        b'\x00\x00\x00\x01\x67\x42\x00\x1e'
        b'\x00\x00\x01\x68\xce\x06\xe2'
        b'\x00\x00\x00\x01\x65\x88\x84')

    assert nal_types(keyframe) == {5, 7, 8}


def test_nal_types_for_single_raw_nal():
    assert nal_types(b'\x65\x88\x84') == {5}


def test_make_compressed_video():
    timestamp_ns = 12_345_678_901
    data = b'\x00\x00\x01\x65\x88'

    message = make_compressed_video(timestamp_ns, data, 'oak_front_frame')

    assert message.timestamp.sec == 12
    assert message.timestamp.nanosec == 345_678_901
    assert message.frame_id == 'oak_front_frame'
    assert message.format == 'h264'
    assert bytes(message.data) == data


def test_make_image_bgr8():
    timestamp_ns = 42_000_000_123
    pixels = memoryview(bytearray(range(24)))

    message = make_image(
        timestamp_ns, pixels, 4, 2, 'oak_front_rgb_camera_optical_frame')

    assert message.header.stamp.sec == 42
    assert message.header.stamp.nanosec == 123
    assert message.header.frame_id == 'oak_front_rgb_camera_optical_frame'
    assert message.width == 4
    assert message.height == 2
    assert message.encoding == 'bgr8'
    assert message.is_bigendian == 0
    assert message.step == 12
    assert bytes(message.data) == bytes(range(24))


def test_make_image_rejects_wrong_size_or_encoding():
    with pytest.raises(ValueError, match='Expected 24 bytes'):
        make_image(0, b'\x00' * 10, 4, 2, 'frame')

    with pytest.raises(ValueError, match='Unsupported image encoding'):
        make_image(0, b'\x00' * 8, 4, 2, 'frame', encoding='nv12')


def test_make_camera_info_rectified_projection():
    intrinsics = [
        [1000.0, 0.0, 640.0],
        [0.0, 1002.0, 360.0],
        [0.0, 0.0, 1.0],
    ]

    info = make_camera_info(
        42_000_000_123,
        1280,
        720,
        intrinsics,
        'oak_front_rgb_camera_optical_frame',
    )

    assert info.header.stamp.sec == 42
    assert info.header.stamp.nanosec == 123
    assert info.header.frame_id == 'oak_front_rgb_camera_optical_frame'
    assert info.width == 1280
    assert info.height == 720
    assert info.distortion_model == 'plumb_bob'
    assert list(info.d) == [0.0, 0.0, 0.0, 0.0, 0.0]
    assert list(info.k) == [1000.0, 0.0, 640.0, 0.0, 1002.0, 360.0, 0.0, 0.0, 1.0]
    assert list(info.r) == [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0]
    assert list(info.p) == [
        1000.0, 0.0, 640.0, 0.0,
        0.0, 1002.0, 360.0, 0.0,
        0.0, 0.0, 1.0, 0.0,
    ]


def test_capture_timestamp_preserves_honest_age_and_flags_stale_frame():
    now_ns = 10_000_000_000
    assert capture_timestamp_ns(now_ns, 5.050, 5.000) == 9_950_000_000
    assert not is_stale_frame(5.050, 5.000, stale_frame_sec=2.0)

    # A slightly future device stamp clamps to now_ns without going into the future.
    assert capture_timestamp_ns(now_ns, 5.000, 5.010) == now_ns
    assert not is_stale_frame(5.000, 5.010, stale_frame_sec=2.0)

    # A 3-second-old frame keeps its honest capture timestamp and is flagged stale.
    assert capture_timestamp_ns(now_ns, 8.000, 5.000) == 7_000_000_000
    assert is_stale_frame(8.000, 5.000, stale_frame_sec=2.0)


def test_select_device_id_single_bench_camera():
    selected, reason = select_device_id(['1944A'], allow_auto_device=True)
    assert selected == '1944A'
    assert reason is None

    skipped, skip_reason = select_device_id(['1944A'], allow_auto_device=False)
    assert skipped is None
    assert 'skipping' in skip_reason


def test_select_device_id_refuses_to_guess_two_cameras():
    selected, reason = select_device_id(
        ['1944B', '1944A'], allow_auto_device=True)
    assert selected is None
    assert '1944A, 1944B' in reason


def test_select_device_id_configured_camera():
    selected, reason = select_device_id(
        ['1944A', '1944B'], configured_id='1944B')
    assert selected == '1944B'
    assert reason is None

    missing, missing_reason = select_device_id(
        ['1944A'], configured_id='1944B')
    assert missing is None
    assert 'not connected' in missing_reason
