"""Deterministic rosbag2_py MCAP replay test for the hazard_detector node."""

import logging
import math
import os
from pathlib import Path
import time
import xml.etree.ElementTree as ET

from geometry_msgs.msg import PoseStamped
from innex_perception.hazard_detector import HazardDetectorNode
from innex_perception.pointcloud_processing import quaternion_to_rotation_matrix
import numpy as np
import pytest
import rclpy
from rclpy.parameter import Parameter
from rclpy.serialization import deserialize_message
import rosbag2_py
from sensor_msgs.msg import CameraInfo, Image, Imu, JointState, PointCloud2
from sensor_msgs_py import point_cloud2
from tf2_msgs.msg import TFMessage
import yaml

FIXTURE_NAME = 'moon_yard_ci_15s.mcap'
LOGGER = logging.getLogger(__name__)
# Ground-truth crater centres (x, y, diameter) from src/innex_sim/scripts/generate_assets.py.
GT_CRATERS = (
    ('crater_1', 3.64, 4.00, 0.50),
    ('crater_2', 3.57, 1.90, 0.45),
    ('crater_3', 7.44, 2.00, 0.50),
)


def find_repo_root() -> Path:
    """Locate the repository root containing src/ and bags/."""
    for parent in Path(__file__).resolve().parents:
        if (parent / 'src' / 'innex_sim' / 'worlds' / 'moon_yard.sdf').is_file():
            return parent
    pytest.fail('Could not locate repository root containing moon_yard.sdf')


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


def load_sdf_rocks(sdf_path: Path) -> list:
    """Parse ground-truth rock (name, x, y) coordinates from moon_yard.sdf."""
    tree = ET.parse(sdf_path)
    root = tree.getroot()
    rocks = []
    for inc in root.findall('.//include'):
        name_el = inc.find('name')
        pose_el = inc.find('pose')
        if name_el is None or pose_el is None:
            continue
        name = (name_el.text or '').strip()
        if not name.startswith('rock_'):
            continue
        parts = [float(v) for v in (pose_el.text or '').split()]
        if len(parts) >= 2:
            rocks.append((name, parts[0], parts[1]))
    assert rocks, f'No rock_* models found in {sdf_path}'
    return rocks


def load_yaml_overrides(yaml_path: Path, extra: dict) -> list:
    """Load hazard_detector.yaml parameters as rclpy Parameter objects."""
    raw = yaml.safe_load(yaml_path.read_text())
    params = dict(raw['hazard_detector']['ros__parameters'])
    params.update(extra)
    return [Parameter(k, value=v) for k, v in params.items()]


def _stamp_ns(stamp) -> int:
    return int(stamp.sec) * 1_000_000_000 + int(stamp.nanosec)


def _lookup_pose(pose_ts: np.ndarray, poses: list, t_ns: int) -> np.ndarray:
    """Return nearest ground-truth base_link->map 4x4 transform."""
    idx = int(np.searchsorted(pose_ts, t_ns))
    if idx <= 0:
        return poses[0]
    if idx >= len(poses):
        return poses[-1]
    if (pose_ts[idx] - t_ns) < (t_ns - pose_ts[idx - 1]):
        return poses[idx]
    return poses[idx - 1]


def _run_bag_replay(fixture: Path, enable_depth: bool) -> dict:
    """Replay fixture directly through HazardDetectorNode via rosbag2_py."""
    params_file = Path(__file__).resolve().parents[1] / 'config' / 'hazard_detector.yaml'
    assert params_file.is_file()

    context = rclpy.Context()
    rclpy.init(context=context)
    overrides = load_yaml_overrides(params_file, {'enable_depth': enable_depth})
    node = HazardDetectorNode(context=context, parameter_overrides=overrides)

    boulder_records = []
    crater_records = []
    clearing_records = {'ouster': [], 'front': [], 'rear': []}

    def _capture(bucket: list, msg: PointCloud2) -> None:
        pts = (
            point_cloud2.read_points_numpy(msg, field_names=['x', 'y', 'z'])
            if msg.width > 0
            else np.empty((0, 3), dtype=np.float32)
        )
        bucket.append((_stamp_ns(msg.header.stamp), msg.header.frame_id, pts))

    node._boulders_pub.publish = lambda m: _capture(boulder_records, m)
    node._craters_pub.publish = lambda m: _capture(crater_records, m)
    node._ouster_clearing_pub.publish = lambda m: _capture(clearing_records['ouster'], m)
    node._depth_clearing_pubs['front'].publish = lambda m: _capture(clearing_records['front'], m)
    node._depth_clearing_pubs['rear'].publish = lambda m: _capture(clearing_records['rear'], m)

    topics = [
        '/tf_static',
        '/sim/ground_truth_pose',
        '/joint_states',
        '/ouster/imu',
        '/ouster/points',
    ]
    if enable_depth:
        topics.extend([
            '/oak_front/depth/image_raw',
            '/oak_front/depth/camera_info',
            '/oak_rear/depth/image_raw',
            '/oak_rear/depth/camera_info',
        ])

    reader = rosbag2_py.SequentialReader()
    reader.open(
        rosbag2_py.StorageOptions(uri=str(fixture), storage_id='mcap'),
        rosbag2_py.ConverterOptions('', ''),
    )
    reader.set_filter(rosbag2_py.StorageFilter(topics=topics))

    gt_stamps = []
    gt_poses = []
    ouster_ms = []
    depth_ms = []

    try:
        while reader.has_next():
            topic, data, t_ns = reader.read_next()
            if topic == '/tf_static':
                msg = deserialize_message(data, TFMessage)
                for tf in msg.transforms:
                    node._tf_buffer.set_transform_static(tf, 'mcap_fixture')
            elif topic == '/sim/ground_truth_pose':
                msg = deserialize_message(data, PoseStamped)
                tf_mat = np.eye(4, dtype=np.float64)
                q = msg.pose.orientation
                tf_mat[:3, :3] = quaternion_to_rotation_matrix(q.x, q.y, q.z, q.w)
                tf_mat[:3, 3] = [
                    msg.pose.position.x,
                    msg.pose.position.y,
                    msg.pose.position.z,
                ]
                st = _stamp_ns(msg.header.stamp)
                gt_stamps.append(st if st > 0 else t_ns)
                gt_poses.append(tf_mat)
            elif topic == '/joint_states':
                node._on_joint_states(deserialize_message(data, JointState))
            elif topic == '/ouster/imu':
                node._on_imu(deserialize_message(data, Imu))
            elif topic == '/oak_front/depth/camera_info':
                node._on_camera_info('front', deserialize_message(data, CameraInfo))
            elif topic == '/oak_rear/depth/camera_info':
                node._on_camera_info('rear', deserialize_message(data, CameraInfo))
            elif topic == '/ouster/points':
                msg = deserialize_message(data, PointCloud2)
                t0 = time.perf_counter()
                node._on_lidar(msg)
                ouster_ms.append((time.perf_counter() - t0) * 1000.0)
            elif topic == '/oak_front/depth/image_raw':
                msg = deserialize_message(data, Image)
                t0 = time.perf_counter()
                node._on_depth('front', msg)
                depth_ms.append((time.perf_counter() - t0) * 1000.0)
            elif topic == '/oak_rear/depth/image_raw':
                msg = deserialize_message(data, Image)
                t0 = time.perf_counter()
                node._on_depth('rear', msg)
                depth_ms.append((time.perf_counter() - t0) * 1000.0)
    finally:
        node.destroy_node()
        rclpy.shutdown(context=context)

    return {
        'boulders': boulder_records,
        'craters': crater_records,
        'clearing': clearing_records,
        'gt_stamps': np.array(gt_stamps, dtype=np.int64),
        'gt_poses': gt_poses,
        'ouster_ms': ouster_ms,
        'depth_ms': depth_ms,
    }


@pytest.mark.parametrize('enable_depth', [True, False], ids=['fused', 'lidar_only'])
def test_hazard_detector_mcap_replay(enable_depth: bool) -> None:
    """Replay Moon Yard MCAP directly via rosbag2_py and verify accuracy, frames, and latency."""
    repo_root = find_repo_root()
    fixture = find_fixture()
    rocks = load_sdf_rocks(repo_root / 'src' / 'innex_sim' / 'worlds' / 'moon_yard.sdf')

    res = _run_bag_replay(fixture, enable_depth=enable_depth)
    boulders = res['boulders']
    craters = res['craters']
    clearing = res['clearing']
    gt_stamps = res['gt_stamps']
    gt_poses = res['gt_poses']

    assert len(boulders) >= 100, f'too few /perception/boulders msgs: {len(boulders)}'
    assert len(craters) >= 100, f'too few /perception/craters msgs: {len(craters)}'
    assert len(clearing['ouster']) >= 100
    assert all(frame == 'base_link' for _, frame, _ in boulders)
    assert all(frame == 'base_link' for _, frame, _ in craters)
    assert all(frame == 'os_sensor' for _, frame, _ in clearing['ouster'])

    if enable_depth:
        assert len(clearing['front']) >= 40
        assert len(clearing['rear']) >= 40
        assert all(
            frame == 'oak_front_rgb_camera_optical_frame'
            for _, frame, _ in clearing['front']
        )
        assert all(
            frame == 'oak_rear_rgb_camera_optical_frame'
            for _, frame, _ in clearing['rear']
        )
    else:
        assert len(clearing['front']) == 0
        assert len(clearing['rear']) == 0

    # Verify clearing frames are strictly never base_link.
    for sensor_key, records in clearing.items():
        assert all(frame != 'base_link' for _, frame, _ in records), (
            f'clearing topic for {sensor_key} must use native sensor frame, not base_link'
        )

    # Project detected boulders into map frame via /sim/ground_truth_pose.
    assert len(gt_poses) > 0, 'fixture missing /sim/ground_truth_pose'
    world_chunks = []
    for st_ns, _, pts in boulders:
        if pts.shape[0] == 0:
            continue
        tf_wb = _lookup_pose(gt_stamps, gt_poses, st_ns)
        pts_w = (pts.astype(np.float64) @ tf_wb[:3, :3].T) + tf_wb[:3, 3]
        world_chunks.append(pts_w[:, :2])

    assert world_chunks, 'expected non-empty /perception/boulders points'
    all_boulders_xy = np.vstack(world_chunks)

    # Check detections land near SDF rocks approached along the rover's trajectory.
    traj_xy = np.array([[p[0, 3], p[1, 3]] for p in gt_poses], dtype=np.float64)
    approached = []
    detected = []
    for name, rx, ry in rocks:
        min_rover_dist = float(np.min(np.hypot(traj_xy[:, 0] - rx, traj_xy[:, 1] - ry)))
        if min_rover_dist <= 4.5:
            approached.append(name)
            near_hits = int(
                np.count_nonzero(
                    np.hypot(all_boulders_xy[:, 0] - rx, all_boulders_xy[:, 1] - ry) <= 0.35
                )
            )
            if near_hits >= 10:
                detected.append(name)

    assert len(approached) >= 2, f'expected >=2 rocks within 4.5 m of trajectory, got {approached}'
    assert len(detected) >= len(approached) - 1, (
        f'detected only {detected} out of approached SDF rocks {approached}'
    )

    # Check flat sand stays quiet: sample known open sand patches far from all SDF rocks and walls.
    flat_sand_patches = [
        (1.5, 3.0),
        (1.5, 1.5),
    ]
    for sx, sy in flat_sand_patches:
        if min(math.hypot(sx - rx, sy - ry) for _, rx, ry in rocks) < 0.70:
            continue
        false_hits = int(
            np.count_nonzero(
                np.hypot(all_boulders_xy[:, 0] - sx, all_boulders_xy[:, 1] - sy) <= 0.25
            )
        )
        assert false_hits == 0, (
            f'unexpected boulder hits ({false_hits}) on flat sand patch ({sx}, {sy})'
        )

    # Verify /perception/craters: Z-inverted (+0.20 m), recalls crater_1 & crater_2, 0 FPs.
    crater_world_chunks = []
    for st_ns, _, pts in craters:
        if pts.shape[0] == 0:
            continue
        assert np.allclose(pts[:, 2], 0.20, atol=1e-3), (
            f'crater points must be Z-inverted to +0.20 m, got z in '
            f'[{float(pts[:, 2].min()):.3f}, {float(pts[:, 2].max()):.3f}]'
        )
        tf_wb = _lookup_pose(gt_stamps, gt_poses, st_ns)
        pts_w = (pts.astype(np.float64) @ tf_wb[:3, :3].T) + tf_wb[:3, 3]
        crater_world_chunks.append(pts_w[:, :2])

    if crater_world_chunks:
        all_craters_xy = np.vstack(crater_world_chunks)
        # Every crater point must fall within 0.35 m of a ground-truth crater (zero FPs).
        min_gt_dist = np.min(
            np.column_stack([
                np.hypot(all_craters_xy[:, 0] - cx, all_craters_xy[:, 1] - cy)
                for _, cx, cy, _ in GT_CRATERS
            ]),
            axis=1,
        )
        fp_points = int(np.count_nonzero(min_gt_dist > 0.35))
        assert fp_points == 0, (
            f'unexpected false-positive crater points ({fp_points}) outside GT craters'
        )
    else:
        all_craters_xy = np.empty((0, 2), dtype=np.float64)

    if enable_depth:
        for cname, cx, cy, _ in GT_CRATERS[:2]:
            hits = int(
                np.count_nonzero(
                    np.hypot(all_craters_xy[:, 0] - cx, all_craters_xy[:, 1] - cy) <= 0.35
                )
            )
            assert hits >= 10, f'failed to recall {cname} on /perception/craters (hits={hits})'

    # Log mean and p95 latency in ms for Ouster and OAK-D frames.
    ouster_mean = float(np.mean(res['ouster_ms']))
    ouster_p95 = float(np.percentile(res['ouster_ms'], 95))
    LOGGER.info(
        '[%s] Ouster latency: mean=%.2f ms, p95=%.2f ms (n=%d)',
        'fused' if enable_depth else 'lidar_only',
        ouster_mean,
        ouster_p95,
        len(res['ouster_ms']),
    )
    print(
        f'[{"fused" if enable_depth else "lidar_only"}] '
        f'Ouster mean={ouster_mean:.2f} ms, p95={ouster_p95:.2f} ms (n={len(res["ouster_ms"])})'
    )
    assert ouster_p95 < 100.0, f'Ouster p95 latency {ouster_p95:.2f} ms exceeds 100 ms budget'

    if enable_depth and res['depth_ms']:
        depth_mean = float(np.mean(res['depth_ms']))
        depth_p95 = float(np.percentile(res['depth_ms'], 95))
        LOGGER.info(
            '[fused] OAK-D depth latency: mean=%.2f ms, p95=%.2f ms (n=%d)',
            depth_mean,
            depth_p95,
            len(res['depth_ms']),
        )
        print(
            f'[fused] OAK-D depth mean={depth_mean:.2f} ms, '
            f'p95={depth_p95:.2f} ms (n={len(res["depth_ms"])})'
        )
        assert depth_p95 < 100.0, f'OAK-D p95 latency {depth_p95:.2f} ms exceeds 100 ms budget'
