"""Deterministic MCAP fixture replay test for Chunk 2 localisation inputs."""

import math
import os
from pathlib import Path
import time

from geometry_msgs.msg import PoseStamped
from nav_msgs.msg import Odometry
import pytest
from rclpy.serialization import deserialize_message
import rosbag2_py
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import CameraInfo, Image, Imu, PointCloud2
from tf2_msgs.msg import TFMessage

MAX_WALL_SECONDS = 15.0
FIXTURE_NAME = 'moon_yard_ci_15s.mcap'


def find_fixture():
    env_path = os.environ.get('INNEX_FIXTURE_PATH')
    if env_path:
        path = Path(env_path)
        assert path.is_file(), f'INNEX_FIXTURE_PATH does not exist: {path}'
        return path

    for parent in Path(__file__).resolve().parents:
        candidate = parent / 'bags' / 'fixtures' / FIXTURE_NAME
        if candidate.is_file():
            return candidate

    pytest.fail(
        f'Missing {FIXTURE_NAME}. Run ./scripts/fetch_fixtures.sh from the repository root.'
    )


def stamp_sec(stamp):
    return stamp.sec + stamp.nanosec * 1e-9


def assert_monotonic_and_rate(stamps, min_hz, label):
    assert len(stamps) >= 10, f'too few messages on {label}: {len(stamps)}'
    for earlier, later in zip(stamps, stamps[1:]):
        assert later >= earlier, f'non-monotonic timestamp on {label}: {later} < {earlier}'
    span = stamps[-1] - stamps[0]
    assert span > 10.0, f'{label} covered only {span:.2f} s of sim time'
    rate = (len(stamps) - 1) / span
    assert rate >= min_hz, f'{label} rate {rate:.1f} Hz below {min_hz} Hz'


def test_localisation_mcap_fixture_replay():
    fixture = find_fixture()
    started = time.monotonic()

    reader = rosbag2_py.SequentialReader()
    reader.open(
        rosbag2_py.StorageOptions(uri=str(fixture), storage_id='mcap'),
        rosbag2_py.ConverterOptions('', ''),
    )
    topics = [
        '/clock',
        '/tf_static',
        '/wheel/odom',
        '/ouster/imu',
        '/ouster/points',
        '/oak_front/rgb/image_raw',
        '/oak_front/rgb/camera_info',
        '/sim/ground_truth_pose',
    ]
    reader.set_filter(rosbag2_py.StorageFilter(topics=topics))

    static_edges = {}
    clock_stamps = []
    odom_records = []
    imu_records = []
    lidar_records = []
    rgb_records = []
    rgb_info_records = []
    truth_records = []

    while reader.has_next():
        topic, data, _ = reader.read_next()
        if topic == '/tf_static':
            msg = deserialize_message(data, TFMessage)
            for tf in msg.transforms:
                tr = tf.transform.translation
                static_edges[(tf.header.frame_id, tf.child_frame_id)] = (tr.x, tr.y, tr.z)
        elif topic == '/clock':
            msg = deserialize_message(data, Clock)
            clock_stamps.append(stamp_sec(msg.clock))
        elif topic == '/wheel/odom':
            msg = deserialize_message(data, Odometry)
            odom_records.append(
                (stamp_sec(msg.header.stamp), msg.header.frame_id, msg.child_frame_id)
            )
        elif topic == '/ouster/imu':
            msg = deserialize_message(data, Imu)
            imu_records.append((stamp_sec(msg.header.stamp), msg.header.frame_id))
        elif topic == '/ouster/points':
            msg = deserialize_message(data, PointCloud2)
            lidar_records.append((stamp_sec(msg.header.stamp), msg.header.frame_id))
        elif topic == '/oak_front/rgb/image_raw':
            msg = deserialize_message(data, Image)
            rgb_records.append(
                (stamp_sec(msg.header.stamp), msg.header.frame_id, msg.width, msg.height)
            )
        elif topic == '/oak_front/rgb/camera_info':
            msg = deserialize_message(data, CameraInfo)
            rgb_info_records.append(
                (stamp_sec(msg.header.stamp), msg.header.frame_id, msg.k[0])
            )
        elif topic == '/sim/ground_truth_pose':
            msg = deserialize_message(data, PoseStamped)
            truth_records.append(
                (
                    stamp_sec(msg.header.stamp),
                    msg.pose.position.x,
                    msg.pose.position.y,
                )
            )

    elapsed = time.monotonic() - started
    assert elapsed < MAX_WALL_SECONDS, f'fixture read took {elapsed:.2f} s'

    for edge in (
        ('base_link', 'chassis'),
        ('chassis', 'os_sensor'),
        ('os_sensor', 'os_imu'),
        ('chassis', 'oak_front_mount_frame'),
    ):
        assert edge in static_edges, f'missing static TF {edge[0]} -> {edge[1]}'

    assert static_edges[('chassis', 'os_sensor')] == pytest.approx(
        (0.576, 0.285, 0.215), abs=1e-3
    )

    assert_monotonic_and_rate(clock_stamps, 30.0, '/clock')
    assert_monotonic_and_rate([r[0] for r in odom_records], 25.0, '/wheel/odom')
    assert_monotonic_and_rate([r[0] for r in imu_records], 40.0, '/ouster/imu')
    assert_monotonic_and_rate([r[0] for r in lidar_records], 8.0, '/ouster/points')
    assert_monotonic_and_rate([r[0] for r in rgb_records], 3.0, '/oak_front/rgb/image_raw')
    assert_monotonic_and_rate([r[0] for r in rgb_info_records], 10.0, '/oak_front/rgb/camera_info')
    assert_monotonic_and_rate([r[0] for r in truth_records], 15.0, '/sim/ground_truth_pose')

    assert all(f == 'odom' and c == 'base_link' for _, f, c in odom_records)
    assert all(f == 'os_imu' for _, f in imu_records)
    assert all(f == 'os_sensor' for _, f in lidar_records)
    assert all(
        f == 'oak_front_rgb_camera_optical_frame' and w == 864 and h == 480
        for _, f, w, h in rgb_records
    )
    assert all(
        f == 'oak_front_rgb_camera_optical_frame' and fx > 0.0
        for _, f, fx in rgb_info_records
    )

    _, x0, y0 = truth_records[0]
    _, x1, y1 = truth_records[-1]
    assert math.hypot(x1 - x0, y1 - y0) > 1.5, 'rover did not drive across the fixture'
