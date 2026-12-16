"""Unit tests for positive obstacle detection and point cloud processing."""

import math

from innex_perception.hazard_detector import numpy_to_pointcloud2
from innex_perception.pointcloud_processing import (
    apply_wall_stage,
    compute_ladder_bounds,
    crop_robot_body,
    estimate_ground_z,
    filter_positive_obstacles,
    gravity_level_matrix,
    HazardConfig,
    process_pointcloud_frame,
    project_depth_image,
    quaternion_to_rotation_matrix,
    transform_points,
    voxel_downsample,
)
import numpy as np
from sensor_msgs_py import point_cloud2
from std_msgs.msg import Header


def _rotation_y(angle_rad: float) -> np.ndarray:
    c, s = math.cos(angle_rad), math.sin(angle_rad)
    return np.array([[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]], dtype=np.float64)


def _rotation_x(angle_rad: float) -> np.ndarray:
    c, s = math.cos(angle_rad), math.sin(angle_rad)
    return np.array([[1.0, 0.0, 0.0], [0.0, c, -s], [0.0, s, c]], dtype=np.float64)


def test_crop_robot_body_and_dynamic_ladder() -> None:
    """Self-filter removes chassis, wheels, and ladder points as the ladder lowers."""
    cfg = HazardConfig()
    chassis_pt = np.array([[0.0, 0.0, 0.5]], dtype=np.float32)
    stowed_ladder_pt = np.array([[0.68, 0.0, 0.25]], dtype=np.float32)
    lowered_ladder_pt = np.array([[0.85, 0.0, 0.02]], dtype=np.float32)
    rock_pt = np.array([[2.5, 0.5, 0.25]], dtype=np.float32)
    pts = np.vstack([chassis_pt, stowed_ladder_pt, lowered_ladder_pt, rock_pt])

    stowed_cropped = crop_robot_body(
        pts, cfg.body_bounds, compute_ladder_bounds(0.0, cfg)
    )
    assert stowed_cropped.shape == (2, 3)
    assert np.allclose(stowed_cropped[0], lowered_ladder_pt[0])
    assert np.allclose(stowed_cropped[1], rock_pt[0])

    lowered_cropped = crop_robot_body(
        pts, cfg.body_bounds, compute_ladder_bounds(0.6, cfg)
    )
    assert lowered_cropped.shape == (1, 3)
    assert np.allclose(lowered_cropped[0], rock_pt[0])


def test_gravity_level_matrix_cancels_pitch_and_roll_without_yaw() -> None:
    """Gravity levelling flattens tilted ground without introducing yaw rotation."""
    tilt = _rotation_y(math.radians(12.0)) @ _rotation_x(math.radians(-8.0))
    gravity_world = np.array([0.0, 0.0, 9.81], dtype=np.float64)
    # Sensor tilted by `tilt` sees world gravity expressed in sensor/base frame via tilt.T.
    accel_base = tilt.T @ gravity_world
    level_rot = gravity_level_matrix(accel_base)

    # Flat sand in world frame expressed in tilted base_link frame:
    xs, ys = np.meshgrid(np.linspace(1.0, 4.0, 8), np.linspace(-1.5, 1.5, 8))
    world_ground = np.column_stack([xs.ravel(), ys.ravel(), np.zeros(xs.size)])
    tilted_ground = (world_ground @ tilt).astype(np.float32)

    # Without levelling, tilted ground exceeds +0.10 m and creates false obstacles.
    assert np.max(tilted_ground[:, 2]) > 0.20

    levelled = transform_points(tilted_ground, np.zeros(3), level_rot)
    assert np.max(np.abs(levelled[:, 2])) < 1e-4

    # Level matrix must only apply roll/pitch (no yaw flip or Z reflection).
    assert level_rot[2, 2] > 0.9


def test_gravity_level_matrix_rejects_spikes() -> None:
    """Impact acceleration spikes fall back to identity rotation."""
    assert np.allclose(gravity_level_matrix(np.array([0.0, 0.0, 25.0])), np.eye(3))
    assert np.allclose(gravity_level_matrix(np.array([0.0, 0.0, 1.0])), np.eye(3))


def test_ground_z_and_positive_obstacles() -> None:
    """Median ground estimator adapts to sinkage and isolates 30-40 cm boulders."""
    cfg = HazardConfig()
    xs, ys = np.meshgrid(np.linspace(1.0, 4.0, 10), np.linspace(-1.0, 1.0, 6))
    sand = np.column_stack([xs.ravel(), ys.ravel(), np.full(xs.size, -0.05)])
    crater = np.array([[2.0, 0.0, -0.25], [2.1, 0.0, -0.20]])
    boulder = np.array([[3.0, 0.2, 0.12], [3.05, 0.2, 0.30]])
    pts = np.vstack([sand, crater, boulder]).astype(np.float32)

    gz = estimate_ground_z(pts, cfg)
    assert math.isclose(gz, -0.05, abs_tol=1e-4)

    obs = filter_positive_obstacles(
        pts, gz, cfg.min_obstacle_height_m, cfg.max_obstacle_height_m
    )
    assert obs.shape == (2, 3)
    assert np.allclose(obs, boulder, atol=1e-5)


def test_ground_z_fallback_when_insufficient_points() -> None:
    """Ground estimator falls back to previous height if sand points are missing."""
    cfg = HazardConfig()
    only_wall = np.array([[1.2, 0.0, 0.45], [1.2, 0.1, 0.50]], dtype=np.float32)
    assert math.isclose(estimate_ground_z(only_wall, cfg, fallback_z=-0.03), -0.03)


def test_apply_wall_stage_toggle() -> None:
    """Modular wall stage passes walls when enabled and strips wall columns when off."""
    rock = np.array([[2.0, 0.0, 0.25], [2.05, 0.0, 0.35]], dtype=np.float32)
    wall = np.array([[4.0, 1.0, 0.15], [4.02, 1.02, 0.55]], dtype=np.float32)
    combined = np.vstack([rock, wall])

    kept = apply_wall_stage(
        combined, ground_z=0.0, allow_wall_obstacles=True, wall_height_threshold_m=0.45
    )
    assert kept.shape == (4, 3)

    stripped = apply_wall_stage(
        combined, ground_z=0.0, allow_wall_obstacles=False, wall_height_threshold_m=0.45
    )
    assert stripped.shape == (2, 3)
    assert np.allclose(stripped, rock)


def test_project_depth_image_32fc1_and_16uc1() -> None:
    """Depth projection supports both 32FC1 (m) and 16UC1 (mm) with pixel stride."""
    depth_m = np.zeros((8, 8), dtype=np.float32)
    depth_m[0, 0] = 2.0
    depth_m[4, 4] = 3.0
    depth_m[1, 1] = 2.5  # skipped by stride=4
    depth_m[0, 4] = float('nan')

    pts_m = project_depth_image(
        depth_m, fx=500.0, fy=500.0, cx=4.0, cy=4.0,
        stride=4, min_range=0.2, max_range=5.0, scale=1.0,
    )
    assert pts_m.shape == (2, 3)
    assert np.allclose(pts_m[0], [-4.0 * 2.0 / 500.0, -4.0 * 2.0 / 500.0, 2.0])
    assert np.allclose(pts_m[1], [0.0, 0.0, 3.0])

    depth_mm = np.zeros((8, 8), dtype=np.uint16)
    depth_mm[4, 4] = 3000
    pts_mm = project_depth_image(
        depth_mm, fx=500.0, fy=500.0, cx=4.0, cy=4.0,
        stride=4, min_range=0.2, max_range=5.0, scale=0.001,
    )
    assert pts_mm.shape == (1, 3)
    assert np.allclose(pts_mm[0], [0.0, 0.0, 3.0])


def test_voxel_downsample_and_pointcloud2_roundtrip() -> None:
    """Voxel downsampler reduces dense clusters and PointCloud2 round-trips cleanly."""
    dense = np.array(
        [[1.01, 2.01, 0.21], [1.02, 2.02, 0.22], [3.01, 2.01, 0.21]],
        dtype=np.float32,
    )
    down = voxel_downsample(dense, 0.05)
    assert down.shape == (2, 3)

    header = Header()
    header.frame_id = 'base_link'
    msg = numpy_to_pointcloud2(header, down)
    decoded = point_cloud2.read_points_numpy(msg, field_names=['x', 'y', 'z'])
    assert decoded.shape == (2, 3)
    assert np.allclose(decoded, down)

    empty_msg = numpy_to_pointcloud2(header, np.empty((0, 3), dtype=np.float32))
    assert empty_msg.width == 0
    assert len(empty_msg.data) == 0


def test_full_pipeline_handles_inf_and_extracts_boulders() -> None:
    """Full frame pipeline strips non-finite values, body hits, and extracts boulders."""
    cfg = HazardConfig()
    xs, ys = np.meshgrid(np.linspace(1.0, 4.0, 8), np.linspace(-1.0, 1.0, 6))
    sand = np.column_stack([xs.ravel(), ys.ravel(), np.zeros(xs.size)])
    pts = np.vstack([
        sand,
        [[0.0, 0.0, 0.5]],
        [[np.inf, 0.0, 0.0]],
        [[2.5, 0.3, 0.28]],
    ]).astype(np.float32)

    rot = quaternion_to_rotation_matrix(0.0, 0.0, 0.0, 1.0)
    boulders, clearing, gz = process_pointcloud_frame(
        pts, rot, ladder_angle_rad=0.0, config=cfg, max_range_m=cfg.max_lidar_range_m
    )
    assert math.isclose(gz, 0.0, abs_tol=1e-4)
    assert boulders.shape == (1, 3)
    assert np.allclose(boulders[0], [2.5, 0.3, 0.28])
    assert clearing.shape[0] > 0
