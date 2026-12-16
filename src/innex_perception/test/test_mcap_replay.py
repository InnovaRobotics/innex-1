"""Deterministic MCAP fixture replay test for Chunk 3 perception inputs."""

import os
from pathlib import Path
import time

import pytest
from rclpy.serialization import deserialize_message
import rosbag2_py
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import CameraInfo, Image, JointState, PointCloud2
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


def test_perception_mcap_fixture_replay():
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
        '/joint_states',
        '/ouster/points',
        '/oak_front/depth/image_raw',
        '/oak_front/depth/camera_info',
        '/oak_rear/depth/image_raw',
        '/oak_rear/depth/camera_info',
    ]
    reader.set_filter(rosbag2_py.StorageFilter(topics=topics))

    static_children = set()
    clock_stamps = []
    joint_records = []
    lidar_records = []
    front_depth = []
    front_info = []
    rear_depth = []
    rear_info = []

    while reader.has_next():
        topic, data, _ = reader.read_next()
        if topic == '/tf_static':
            msg = deserialize_message(data, TFMessage)
            for tf in msg.transforms:
                static_children.add(tf.child_frame_id)
        elif topic == '/clock':
            msg = deserialize_message(data, Clock)
            clock_stamps.append(stamp_sec(msg.clock))
        elif topic == '/joint_states':
            msg = deserialize_message(data, JointState)
            joint_records.append(
                (stamp_sec(msg.header.stamp), 'ladder_lift_joint' in msg.name)
            )
        elif topic == '/ouster/points':
            msg = deserialize_message(data, PointCloud2)
            lidar_records.append((stamp_sec(msg.header.stamp), msg.header.frame_id))
        elif topic == '/oak_front/depth/image_raw':
            msg = deserialize_message(data, Image)
            front_depth.append(
                (
                    stamp_sec(msg.header.stamp),
                    msg.header.frame_id,
                    msg.encoding,
                    msg.width,
                    msg.height,
                )
            )
        elif topic == '/oak_front/depth/camera_info':
            msg = deserialize_message(data, CameraInfo)
            front_info.append(
                (stamp_sec(msg.header.stamp), msg.header.frame_id, msg.k[0])
            )
        elif topic == '/oak_rear/depth/image_raw':
            msg = deserialize_message(data, Image)
            rear_depth.append(
                (
                    stamp_sec(msg.header.stamp),
                    msg.header.frame_id,
                    msg.encoding,
                    msg.width,
                    msg.height,
                )
            )
        elif topic == '/oak_rear/depth/camera_info':
            msg = deserialize_message(data, CameraInfo)
            rear_info.append(
                (stamp_sec(msg.header.stamp), msg.header.frame_id, msg.k[0])
            )

    elapsed = time.monotonic() - started
    assert elapsed < MAX_WALL_SECONDS, f'fixture read took {elapsed:.2f} s'

    for frame in (
        'os_sensor',
        'oak_front_rgb_camera_optical_frame',
        'oak_rear_rgb_camera_optical_frame',
    ):
        assert frame in static_children, f'missing static TF child frame {frame}'

    assert_monotonic_and_rate(clock_stamps, 30.0, '/clock')
    assert_monotonic_and_rate([r[0] for r in joint_records], 25.0, '/joint_states')
    assert_monotonic_and_rate([r[0] for r in lidar_records], 8.0, '/ouster/points')
    assert_monotonic_and_rate([r[0] for r in front_depth], 3.0, '/oak_front/depth/image_raw')
    assert_monotonic_and_rate([r[0] for r in front_info], 10.0, '/oak_front/depth/camera_info')
    assert_monotonic_and_rate([r[0] for r in rear_depth], 3.0, '/oak_rear/depth/image_raw')
    assert_monotonic_and_rate([r[0] for r in rear_info], 10.0, '/oak_rear/depth/camera_info')

    assert all(has_ladder for _, has_ladder in joint_records)
    assert all(f == 'os_sensor' for _, f in lidar_records)
    for role, depths, infos in (
        ('front', front_depth, front_info),
        ('rear', rear_depth, rear_info),
    ):
        expected = f'oak_{role}_rgb_camera_optical_frame'
        assert all(
            f == expected and enc == '32FC1' and w == 864 and h == 480
            for _, f, enc, w, h in depths
        )
        assert all(f == expected and fx > 0.0 for _, f, fx in infos)
