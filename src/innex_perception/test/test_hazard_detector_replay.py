"""MCAP replay integration test for the hazard_detector node."""

import os
from pathlib import Path
import subprocess
import time

from innex_perception.pointcloud_processing import HazardConfig
import numpy as np
import pytest
import rclpy
from rclpy.executors import SingleThreadedExecutor
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import PointCloud2
from sensor_msgs_py import point_cloud2

REPLAY_RATE = 2.5
PLAYBACK_DURATION = 12.0
MAX_WALL_SECONDS = 15.0
FIXTURE_NAME = 'moon_yard_ci_15s.mcap'


def find_fixture() -> Path:
    """Locate the Moon Yard MCAP fixture in the repository or via environment."""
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


def _stamp_sec(stamp) -> float:
    return stamp.sec + stamp.nanosec * 1e-9


def _inside_box(pts: np.ndarray, box) -> np.ndarray:
    return (
        (pts[:, 0] >= box.min_x)
        & (pts[:, 0] <= box.max_x)
        & (pts[:, 1] >= box.min_y)
        & (pts[:, 1] <= box.max_y)
        & (pts[:, 2] >= box.min_z)
        & (pts[:, 2] <= box.max_z)
    )


def test_hazard_detector_mcap_replay() -> None:
    """Replay Moon Yard MCAP and verify positive obstacle and clearing outputs."""
    fixture = find_fixture()
    params_file = Path(__file__).resolve().parents[1] / 'config' / 'hazard_detector.yaml'
    assert params_file.is_file()

    domain_id = 120 + (os.getpid() + 17) % 70
    env = dict(os.environ, ROS_DOMAIN_ID=str(domain_id))

    context = rclpy.Context()
    rclpy.init(context=context, domain_id=domain_id)
    node = rclpy.create_node('test_hazard_detector_replay_listener', context=context)
    executor = SingleThreadedExecutor(context=context)
    executor.add_node(node)

    boulder_msgs = []
    clearing_msgs = []
    cfg = HazardConfig()

    def on_cloud(bucket: list, msg: PointCloud2) -> None:
        pts = (
            point_cloud2.read_points_numpy(msg, field_names=['x', 'y', 'z'])
            if msg.width > 0
            else np.empty((0, 3), dtype=np.float32)
        )
        bucket.append((_stamp_sec(msg.header.stamp), msg.header.frame_id, pts))

    node.create_subscription(
        PointCloud2,
        '/perception/boulders',
        lambda m: on_cloud(boulder_msgs, m),
        qos_profile_sensor_data,
    )
    node.create_subscription(
        PointCloud2,
        '/perception/clearing',
        lambda m: on_cloud(clearing_msgs, m),
        qos_profile_sensor_data,
    )

    detector = subprocess.Popen(
        [
            'ros2', 'run', 'innex_perception', 'hazard_detector',
            '--ros-args',
            '--params-file', str(params_file),
            '-p', 'use_sim_time:=true',
        ],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )

    ready_deadline = time.monotonic() + 8.0
    while (
        node.count_publishers('/perception/boulders') < 1
        or node.count_publishers('/perception/clearing') < 1
    ):
        assert detector.poll() is None, (
            f'hazard_detector exited on startup:\n{detector.stdout.read()}'
        )
        if time.monotonic() > ready_deadline:
            detector.terminate()
            pytest.fail('Timed out waiting for hazard_detector publishers')
        executor.spin_once(timeout_sec=0.05)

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
            '/ouster/imu',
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
        drain_until = time.monotonic() + 0.4
        while time.monotonic() < drain_until:
            executor.spin_once(timeout_sec=0.005)
        output = player.stdout.read()
        assert player.returncode == 0, f'ros2 bag play failed ({player.returncode}):\n{output}'
        assert detector.poll() is None, (
            f'hazard_detector exited prematurely:\n{detector.stdout.read()}'
        )
    finally:
        if player.poll() is None:
            player.kill()
            player.wait(timeout=5)
        if detector.poll() is None:
            detector.terminate()
            try:
                detector.wait(timeout=5)
            except subprocess.TimeoutExpired:
                detector.kill()
                detector.wait(timeout=5)
        executor.shutdown()
        node.destroy_node()
        rclpy.shutdown(context=context)

    assert len(boulder_msgs) >= 20, f'too few /perception/boulders msgs: {len(boulder_msgs)}'
    assert len(clearing_msgs) >= 20, f'too few /perception/clearing msgs: {len(clearing_msgs)}'

    for label, records in (
        ('/perception/boulders', boulder_msgs),
        ('/perception/clearing', clearing_msgs),
    ):
        stamps = [r[0] for r in records]
        assert stamps[-1] - stamps[0] > 5.0, (
            f'{label} covered only {stamps[-1] - stamps[0]:.2f} s of sim time'
        )
        max_seen = stamps[0]
        for stamp in stamps[1:]:
            # Fused LiDAR and depth streams can interleave within sensor latency (~68 ms).
            assert stamp >= max_seen - 0.25, (
                f'timestamp regression on {label}: {stamp} << {max_seen}'
            )
            if stamp > max_seen:
                max_seen = stamp
        assert all(frame == 'base_link' for _, frame, _ in records)

    total_boulder_pts = sum(len(pts) for _, _, pts in boulder_msgs)
    total_clearing_pts = sum(len(pts) for _, _, pts in clearing_msgs)
    assert total_boulder_pts > 100, 'expected non-empty positive obstacle detections'
    assert total_clearing_pts > 100, 'expected non-empty clearing rays'

    for _, _, pts in boulder_msgs + clearing_msgs:
        if pts.size == 0:
            continue
        assert not np.any(_inside_box(pts, cfg.body_bounds))
        assert not np.any(_inside_box(pts, cfg.ladder_stowed_bounds))
