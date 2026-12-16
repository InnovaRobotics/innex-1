"""Pure-NumPy point cloud filtering and positive obstacle extraction."""

from dataclasses import dataclass, field
import math
from typing import Tuple

import numpy as np


@dataclass(frozen=True)
class BoxBounds:
    """Axis-aligned 3D bounding box in base_link frame."""

    min_x: float
    max_x: float
    min_y: float
    max_y: float
    min_z: float
    max_z: float


@dataclass(frozen=True)
class HazardConfig:
    """Configuration for positive obstacle detection and clearing rays."""

    body_bounds: BoxBounds = field(
        default_factory=lambda: BoxBounds(-0.70, 0.72, -0.43, 0.43, -0.15, 1.05)
    )
    ladder_stowed_bounds: BoxBounds = field(
        default_factory=lambda: BoxBounds(0.50, 0.76, -0.14, 0.14, 0.12, 0.68)
    )
    ladder_lowered_max_x: float = 0.92
    ladder_lowered_min_z: float = -0.12
    ladder_max_joint_rad: float = 0.6
    min_range_m: float = 0.45
    max_lidar_range_m: float = 10.0
    max_depth_range_m: float = 5.0
    ground_min_range_m: float = 0.8
    ground_max_range_m: float = 5.0
    ground_band_min_z: float = -0.12
    ground_band_max_z: float = 0.08
    ground_clamp_min_z: float = -0.08
    ground_clamp_max_z: float = 0.08
    min_ground_points: int = 20
    min_obstacle_height_m: float = 0.10
    max_obstacle_height_m: float = 1.20
    allow_wall_obstacles: bool = True
    wall_height_threshold_m: float = 0.45
    wall_column_voxel_size_m: float = 0.25
    boulder_voxel_size_m: float = 0.05
    clearing_voxel_size_m: float = 0.15
    clearing_min_z_offset_m: float = -0.15
    clearing_max_z_offset_m: float = 0.10
    depth_stride: int = 4
    depth_min_range_m: float = 0.25
    depth_max_range_m: float = 5.0
    max_tilt_rad: float = 0.6


def quaternion_to_rotation_matrix(x: float, y: float, z: float, w: float) -> np.ndarray:
    """Convert a unit quaternion (x, y, z, w) into a 3x3 rotation matrix."""
    norm = math.sqrt(x * x + y * y + z * z + w * w)
    if norm <= 1e-12:
        return np.eye(3, dtype=np.float64)
    x /= norm
    y /= norm
    z /= norm
    w /= norm
    return np.array(
        [
            [1.0 - 2.0 * (y * y + z * z), 2.0 * (x * y - z * w), 2.0 * (x * z + y * w)],
            [2.0 * (x * y + z * w), 1.0 - 2.0 * (x * x + z * z), 2.0 * (y * z - x * w)],
            [2.0 * (x * z - y * w), 2.0 * (y * z + x * w), 1.0 - 2.0 * (x * x + y * y)],
        ],
        dtype=np.float64,
    )


def transform_points(
    points: np.ndarray,
    translation: np.ndarray,
    rotation: np.ndarray,
) -> np.ndarray:
    """Apply rigid transform (R * p + t) to an (N, 3) float32 point array."""
    if points.size == 0:
        return np.empty((0, 3), dtype=np.float32)
    pts = np.asarray(points, dtype=np.float64)
    rot = np.asarray(rotation, dtype=np.float64)
    trans = np.asarray(translation, dtype=np.float64).reshape(1, 3)
    return (pts @ rot.T + trans).astype(np.float32)


def project_depth_image(
    depth_image: np.ndarray,
    fx: float,
    fy: float,
    cx: float,
    cy: float,
    stride: int,
    min_range: float,
    max_range: float,
    scale: float = 1.0,
) -> np.ndarray:
    """Subsample a depth image and project valid pixels into the optical 3D frame."""
    if depth_image.size == 0 or fx <= 0.0 or fy <= 0.0:
        return np.empty((0, 3), dtype=np.float32)

    step = max(1, int(stride))
    sub = depth_image[::step, ::step].astype(np.float32) * np.float32(scale)
    rows, cols = sub.shape
    v_idx, u_idx = np.indices((rows, cols), dtype=np.float32)
    u_coords = u_idx * np.float32(step)
    v_coords = v_idx * np.float32(step)

    valid = np.isfinite(sub) & (sub >= min_range) & (sub <= max_range)
    if not np.any(valid):
        return np.empty((0, 3), dtype=np.float32)

    z = sub[valid]
    x = (u_coords[valid] - np.float32(cx)) * z / np.float32(fx)
    y = (v_coords[valid] - np.float32(cy)) * z / np.float32(fy)
    return np.column_stack((x, y, z)).astype(np.float32)


def gravity_level_matrix(
    accel_base: np.ndarray,
    max_tilt_rad: float = 0.6,
) -> np.ndarray:
    """Compute a roll-and-pitch rotation matrix that aligns gravity with +Z."""
    vec = np.asarray(accel_base, dtype=np.float64).reshape(3)
    norm = float(np.linalg.norm(vec))
    if not math.isfinite(norm) or norm < 6.8 or norm > 12.8:
        return np.eye(3, dtype=np.float64)

    unit = vec / norm
    if unit[2] <= 0.1:
        return np.eye(3, dtype=np.float64)

    roll = max(-max_tilt_rad, min(max_tilt_rad, math.atan2(unit[1], unit[2])))
    pitch = max(
        -max_tilt_rad,
        min(max_tilt_rad, math.atan2(-unit[0], math.hypot(unit[1], unit[2]))),
    )

    cr, sr = math.cos(roll), math.sin(roll)
    cp, sp = math.cos(pitch), math.sin(pitch)
    rx = np.array([[1.0, 0.0, 0.0], [0.0, cr, -sr], [0.0, sr, cr]], dtype=np.float64)
    ry = np.array([[cp, 0.0, sp], [0.0, 1.0, 0.0], [-sp, 0.0, cp]], dtype=np.float64)
    return ry @ rx


def compute_ladder_bounds(ladder_angle_rad: float, config: HazardConfig) -> BoxBounds:
    """Interpolate the bucket-ladder crop box from ladder_lift_joint angle."""
    stowed = config.ladder_stowed_bounds
    max_rad = max(config.ladder_max_joint_rad, 1e-6)
    alpha = max(0.0, min(1.0, float(ladder_angle_rad) / max_rad))
    return BoxBounds(
        min_x=stowed.min_x,
        max_x=stowed.max_x + alpha * (config.ladder_lowered_max_x - stowed.max_x),
        min_y=stowed.min_y,
        max_y=stowed.max_y,
        min_z=stowed.min_z + alpha * (config.ladder_lowered_min_z - stowed.min_z),
        max_z=stowed.max_z,
    )


def _inside_box(points: np.ndarray, box: BoxBounds) -> np.ndarray:
    return (
        (points[:, 0] >= box.min_x)
        & (points[:, 0] <= box.max_x)
        & (points[:, 1] >= box.min_y)
        & (points[:, 1] <= box.max_y)
        & (points[:, 2] >= box.min_z)
        & (points[:, 2] <= box.max_z)
    )


def crop_robot_body(
    points: np.ndarray,
    body_bounds: BoxBounds,
    ladder_bounds: BoxBounds,
) -> np.ndarray:
    """Remove points belonging to the rover chassis, wheels, and bucket ladder."""
    if points.size == 0:
        return np.empty((0, 3), dtype=np.float32)
    mask = _inside_box(points, body_bounds) | _inside_box(points, ladder_bounds)
    return points[~mask]


def estimate_ground_z(
    points: np.ndarray,
    config: HazardConfig,
    fallback_z: float = 0.0,
) -> float:
    """Estimate local ground elevation as the median height of nearby sand."""
    if points.size == 0:
        return fallback_z

    radial = np.hypot(points[:, 0], points[:, 1])
    mask = (
        (radial >= config.ground_min_range_m)
        & (radial <= config.ground_max_range_m)
        & (points[:, 2] >= config.ground_band_min_z)
        & (points[:, 2] <= config.ground_band_max_z)
    )
    if int(np.count_nonzero(mask)) < config.min_ground_points:
        return fallback_z

    median_z = float(np.median(points[mask, 2]))
    return max(config.ground_clamp_min_z, min(config.ground_clamp_max_z, median_z))


def filter_positive_obstacles(
    points: np.ndarray,
    ground_z: float,
    min_height: float,
    max_height: float,
) -> np.ndarray:
    """Select points standing above the estimated ground surface."""
    if points.size == 0:
        return np.empty((0, 3), dtype=np.float32)
    z = points[:, 2]
    mask = (z >= ground_z + min_height) & (z <= ground_z + max_height)
    return points[mask]


def apply_wall_stage(
    points: np.ndarray,
    ground_z: float,
    allow_wall_obstacles: bool,
    wall_height_threshold_m: float,
    column_voxel_size_m: float = 0.25,
) -> np.ndarray:
    """Pass or suppress live arena wall columns without hard-coding pit size."""
    if allow_wall_obstacles or points.size == 0:
        return points

    wall_cutoff_z = ground_z + wall_height_threshold_m
    tall_mask = points[:, 2] > wall_cutoff_z
    if not np.any(tall_mask):
        return points

    cell = max(0.05, float(column_voxel_size_m))
    cols = np.floor(points[:, :2] / cell).astype(np.int64)
    tall_cols = np.unique(cols[tall_mask], axis=0)

    # Encode 2D integer grid coordinates as structured view for fast vectorized membership test.
    cols_view = cols.view(dtype=np.dtype((np.void, cols.dtype.itemsize * 2))).ravel()
    tall_view = tall_cols.view(dtype=np.dtype((np.void, tall_cols.dtype.itemsize * 2))).ravel()
    is_wall_col = np.isin(cols_view, tall_view)
    return points[~is_wall_col]


def voxel_downsample(points: np.ndarray, voxel_size: float) -> np.ndarray:
    """Downsample an (N, 3) point cloud to at most one point per 3D voxel."""
    if points.size == 0 or voxel_size <= 0.0:
        return points
    grid = np.floor(points / np.float32(voxel_size)).astype(np.int32)
    _, unique_indices = np.unique(grid, axis=0, return_index=True)
    return points[np.sort(unique_indices)]


def process_pointcloud_frame(
    points_in_base: np.ndarray,
    level_rot: np.ndarray,
    ladder_angle_rad: float,
    config: HazardConfig,
    max_range_m: float,
    fallback_ground_z: float = 0.0,
) -> Tuple[np.ndarray, np.ndarray, float]:
    """Run crop, gravity levelling, ground estimation, obstacle, and clearing filters."""
    if points_in_base.size == 0:
        empty = np.empty((0, 3), dtype=np.float32)
        return empty, empty, fallback_ground_z

    finite = points_in_base[np.all(np.isfinite(points_in_base), axis=1)]
    if finite.size == 0:
        empty = np.empty((0, 3), dtype=np.float32)
        return empty, empty, fallback_ground_z

    radial = np.hypot(finite[:, 0], finite[:, 1])
    in_range = finite[(radial >= config.min_range_m) & (radial <= max_range_m)]

    ladder_bounds = compute_ladder_bounds(ladder_angle_rad, config)
    cropped = crop_robot_body(in_range, config.body_bounds, ladder_bounds)
    if cropped.size == 0:
        empty = np.empty((0, 3), dtype=np.float32)
        return empty, empty, fallback_ground_z

    levelled = transform_points(cropped, np.zeros(3, dtype=np.float64), level_rot)
    ground_z = estimate_ground_z(levelled, config, fallback_z=fallback_ground_z)

    obstacles = filter_positive_obstacles(
        levelled,
        ground_z,
        config.min_obstacle_height_m,
        config.max_obstacle_height_m,
    )
    boulders = apply_wall_stage(
        obstacles,
        ground_z,
        config.allow_wall_obstacles,
        config.wall_height_threshold_m,
        config.wall_column_voxel_size_m,
    )
    boulders = voxel_downsample(boulders, config.boulder_voxel_size_m)

    clearing_mask = (
        (levelled[:, 2] >= ground_z + config.clearing_min_z_offset_m)
        & (levelled[:, 2] <= ground_z + config.clearing_max_z_offset_m)
    )
    clearing = voxel_downsample(levelled[clearing_mask], config.clearing_voxel_size_m)
    return boulders, clearing, ground_z
