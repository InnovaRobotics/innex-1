"""MCAP replay smoke test for Chunk 3 perception input topics."""

import os
from pathlib import Path
import subprocess
import time

import pytest
import rclpy
from rclpy.executors import SingleThreadedExecutor
from rclpy.qos import (
    DurabilityPolicy,
    qos_profile_sensor_data,
    QoSProfile,
    ReliabilityPolicy,
)
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import CameraInfo, Image, JointState, PointCloud2
from tf2_msgs.msg import TFMessage

REPLAY_RATE = 2.5
PLAYBACK_DURATION = 12.0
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
    assert span > 5.0, f'{label} covered only {span:.2f} s of sim time'
    rate = (len(stamps) - 1) / span
    assert rate >= min_hz, f'{label} rate {rate:.1f} Hz below {min_hz} Hz'


def test_perception_mcap_fixture_replay():
    fixture = find_fixture()
    domain_id = 120 + os.getpid() % 70
    env = dict(os.environ, ROS_DOMAIN_ID=str(domain_id))

    context = rclpy.Context()
    rclpy.init(context=context, domain_id=domain_id)
    node = rclpy.create_node('test_perception_mcap_replay', context=context)
    executor = SingleThreadedExecutor(context=context)
    executor.add_node(node)

    static_children = set()
    clock_stamps = []
    joint_records = []
    lidar_records = []
    front_depth = []
    front_info = []
    rear_depth = []
    rear_info = []

    tf_static_qos = QoSProfile(
        depth=10,
        reliability=ReliabilityPolicy.RELIABLE,
        durability=DurabilityPolicy.TRANSIENT_LOCAL,
    )
    sensor_qos = qos_profile_sensor_data

    def on_tf_static(msg):
        for tf in msg.transforms:
            static_children.add(tf.child_frame_id)

    node.create_subscription(TFMessage, '/tf_static', on_tf_static, tf_static_qos)
    node.create_subscription(
        Clock, '/clock', lambda m: clock_stamps.append(stamp_sec(m.clock)), sensor_qos
    )
    node.create_subscription(
        JointState,
        '/joint_states',
        lambda m: joint_records.append((stamp_sec(m.header.stamp), 'ladder_lift_joint' in m.name)),
        50,
    )
    node.create_subscription(
        PointCloud2,
        '/ouster/points',
        lambda m: lidar_records.append((stamp_sec(m.header.stamp), m.header.frame_id)),
        sensor_qos,
    )
    node.create_subscription(
        Image,
        '/oak_front/depth/image_raw',
        lambda m: front_depth.append(
            (stamp_sec(m.header.stamp), m.header.frame_id, m.encoding, m.width, m.height)
        ),
        20,
    )
    node.create_subscription(
        CameraInfo,
        '/oak_front/depth/camera_info',
        lambda m: front_info.append((stamp_sec(m.header.stamp), m.header.frame_id, m.k[0])),
        20,
    )
    node.create_subscription(
        Image,
        '/oak_rear/depth/image_raw',
        lambda m: rear_depth.append(
            (stamp_sec(m.header.stamp), m.header.frame_id, m.encoding, m.width, m.height)
        ),
        20,
    )
    node.create_subscription(
        CameraInfo,
        '/oak_rear/depth/camera_info',
        lambda m: rear_info.append((stamp_sec(m.header.stamp), m.header.frame_id, m.k[0])),
        20,
    )

    started = time.monotonic()
    player = subprocess.Popen(
        [
            'ros2', 'bag', 'play',
            '-i', str(fixture), 'mcap',
            '--rate', str(REPLAY_RATE),
            '--delay', '0.5',
            '--playback-duration', str(PLAYBACK_DURATION),
            '--disable-keyboard-controls',
            '--topics',
            '/clock',
            '/tf_static',
            '/joint_states',
            '/ouster/points',
            '/oak_front/depth/image_raw',
            '/oak_front/depth/camera_info',
            '/oak_rear/depth/image_raw',
            '/oak_rear/depth/camera_info',
        ],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        while player.poll() is None:
            executor.spin_once(timeout_sec=0.005)
            if time.monotonic() - started > MAX_WALL_SECONDS:
                player.terminate()
                pytest.fail(f'ros2 bag play exceeded {MAX_WALL_SECONDS} s')
        drain_until = time.monotonic() + 0.3
        while time.monotonic() < drain_until:
            executor.spin_once(timeout_sec=0.005)
        output = player.stdout.read()
        assert player.returncode == 0, f'ros2 bag play failed ({player.returncode}):\n{output}'
    finally:
        if player.poll() is None:
            player.kill()
            player.wait(timeout=5)
        executor.shutdown()
        node.destroy_node()
        rclpy.shutdown(context=context)

    elapsed = time.monotonic() - started
    assert elapsed < MAX_WALL_SECONDS, f'replay took {elapsed:.2f} s'

    for frame in (
        'os_sensor',
        'oak_front_rgb_camera_optical_frame',
        'oak_rear_rgb_camera_optical_frame',
    ):
        assert frame in static_children, f'missing static TF child frame {frame}'

    assert_monotonic_and_rate(clock_stamps, 30.0, '/clock')
    assert_monotonic_and_rate([r[0] for r in joint_records], 20.0, '/joint_states')
    assert_monotonic_and_rate([r[0] for r in lidar_records], 1.5, '/ouster/points')
    assert_monotonic_and_rate([r[0] for r in front_depth], 2.0, '/oak_front/depth/image_raw')
    assert_monotonic_and_rate([r[0] for r in front_info], 5.0, '/oak_front/depth/camera_info')
    assert_monotonic_and_rate([r[0] for r in rear_depth], 2.0, '/oak_rear/depth/image_raw')
    assert_monotonic_and_rate([r[0] for r in rear_info], 5.0, '/oak_rear/depth/camera_info')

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
