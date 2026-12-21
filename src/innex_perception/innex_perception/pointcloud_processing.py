"""Pure-NumPy point cloud filtering, positive obstacle, and crater extraction."""

from dataclasses import dataclass, field
import math
from typing import Dict, Optional, Tuple

import numpy as np

# Module-level cache of (u, v) pixel coordinate meshgrids keyed by (H, W, stride).
_UV_GRID_CACHE: Dict[Tuple[int, int, int], Tuple[np.ndarray, np.ndarray]] = {}

# 21 bits per axis (signed range [-1,048,576, +1,048,575]) fits 3 axes in int64.
_VOXEL_OFFSET = np.int64(1 << 20)
_VOXEL_MASK = np.int64((1 << 21) - 1)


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
    max_depth_range_m: float = 3.5
    ground_min_range_m: float = 1.0
    ground_max_range_m: float = 6.0
    ground_band_min_z: float = -0.10
    ground_band_max_z: float = 0.06
    ground_inlier_threshold_m: float = 0.030
    ground_clamp_min_z: float = -0.15
    ground_clamp_max_z: float = 0.15
    max_ground_slope: float = 0.26
    min_ground_points: int = 40
    min_ground_inliers: int = 30
    ground_plane_smoothing_alpha: float = 0.3
    ground_plane_stale_sec: float = 1.0
    min_obstacle_height_m: float = 0.08
    max_obstacle_height_m: float = 1.10
    allow_wall_obstacles: bool = True
    wall_height_threshold_m: float = 0.45
    wall_column_voxel_size_m: float = 0.25
    boulder_voxel_size_m: float = 0.05
    clearing_voxel_size_m: float = 0.15
    clearing_min_z_offset_m: float = -0.05
    clearing_max_z_offset_m: float = 0.08
    depth_stride: int = 4
    depth_min_range_m: float = 0.30
    depth_max_range_m: float = 3.5
    imu_accel_alpha: float = 0.003
    imu_accel_norm_tolerance: float = 0.4
    max_tilt_rad: float = 0.26
    enable_craters: bool = True
    crater_depth_threshold_m: float = -0.055
    crater_lidar_depth_threshold_m: float = -0.060
    crater_max_depth_m: float = -0.35
    crater_max_depth_range_m: float = 2.8
    crater_max_lidar_range_m: float = 3.4
    crater_depth_cell_size_m: float = 0.10
    crater_depth_min_pts_per_cell: int = 5
    crater_lidar_cell_size_m: float = 0.12
    crater_lidar_min_pts_per_cell: int = 4
    crater_gap_min_rows: int = 3
    crater_gap_col_stride: int = 2
    crater_gap_near_rim_tol_m: float = 0.055
    crater_gap_far_max_height_m: float = 0.08
    crater_gap_min_width_m: float = 0.25
    crater_gap_max_width_m: float = 1.00
    crater_gap_max_range_m: float = 2.60
    crater_gap_cell_size_m: float = 0.15
    crater_gap_min_pts_per_cell: int = 3
    crater_invert_z_m: float = 0.20
    crater_voxel_size_m: float = 0.05


@dataclass(frozen=True)
class PointCloudFrameResult:
    """Output of processing one sensor point cloud frame."""

    boulders: np.ndarray
    craters: np.ndarray
    clearing_indices: np.ndarray
    ground_plane: Tuple[float, float, float]
    plane_updated: bool


class ImuTiltEstimator:
    """Slow 6-axis gyro + accelerometer tilt fallback (no compass or quaternion)."""

    def __init__(
        self,
        accel_alpha: float = 0.003,
        accel_norm_tolerance: float = 0.4,
        max_tilt_rad: float = 0.26,
    ) -> None:
        """Initialize complementary filter state."""
        self._accel_alpha = max(0.0001, min(0.1, float(accel_alpha)))
        self._accel_norm_tol = max(0.05, float(accel_norm_tolerance))
        self._max_tilt = max(0.01, float(max_tilt_rad))
        self.roll: float = 0.0
        self.pitch: float = 0.0
        self._last_stamp_sec: Optional[float] = None

    def update(
        self,
        stamp_sec: float,
        gyro_base: np.ndarray,
        accel_base: np.ndarray,
    ) -> None:
        """Update roll and pitch from 6-axis gyro and accelerometer in base_link."""
        gyro = np.asarray(gyro_base, dtype=np.float64).reshape(3)
        accel = np.asarray(accel_base, dtype=np.float64).reshape(3)
        if not (np.all(np.isfinite(gyro)) and np.all(np.isfinite(accel))):
            return

        if self._last_stamp_sec is not None:
            dt = float(stamp_sec) - self._last_stamp_sec
            if 0.0 < dt < 0.1:
                self.roll += float(gyro[0]) * dt
                self.pitch += float(gyro[1]) * dt
        self._last_stamp_sec = float(stamp_sec)

        norm = float(np.linalg.norm(accel))
        if abs(norm - 9.81) < self._accel_norm_tol and accel[2] > 0.1:
            acc_roll = math.atan2(float(accel[1]), float(accel[2]))
            acc_pitch = math.atan2(-float(accel[0]), math.hypot(float(accel[1]), float(accel[2])))
            a = self._accel_alpha
            self.roll = (1.0 - a) * self.roll + a * acc_roll
            self.pitch = (1.0 - a) * self.pitch + a * acc_pitch

        self.roll = max(-self._max_tilt, min(self._max_tilt, self.roll))
        self.pitch = max(-self._max_tilt, min(self._max_tilt, self.pitch))

    def ground_plane(
        self,
        intercept_z: float = 0.0,
        max_slope: float = 0.26,
    ) -> Tuple[float, float, float]:
        """Return base_link ground plane (a, b, c) where z = a*x + b*y + c."""
        cp = math.cos(self.pitch)
        cr = math.cos(self.roll)
        denom = cp * cr
        if abs(denom) < 1e-6:
            return (0.0, 0.0, float(intercept_z))
        # Gravity in base_link is [-sin(pitch), sin(roll)*cos(pitch), cos(roll)*cos(pitch)].
        a = math.sin(self.pitch) / denom
        b = -(math.sin(self.roll) * cp) / denom
        a = max(-max_slope, min(max_slope, a))
        b = max(-max_slope, min(max_slope, b))
        return (float(a), float(b), float(intercept_z))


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


def get_uv_meshgrid(height: int, width: int, stride: int) -> Tuple[np.ndarray, np.ndarray]:
    """Return cached (u, v) float32 pixel coordinate grids for (H, W, stride)."""
    step = max(1, int(stride))
    key = (int(height), int(width), step)
    cached = _UV_GRID_CACHE.get(key)
    if cached is None:
        u = np.arange(0, width, step, dtype=np.float32)
        v = np.arange(0, height, step, dtype=np.float32)
        cached = np.meshgrid(u, v)
        _UV_GRID_CACHE[key] = cached
    return cached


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
    height, width = depth_image.shape
    sub = depth_image[::step, ::step].astype(np.float32)
    if scale != 1.0:
        sub = sub * np.float32(scale)

    u_coords, v_coords = get_uv_meshgrid(height, width, step)
    valid = np.isfinite(sub) & (sub >= min_range) & (sub <= max_range)
    if not np.any(valid):
        return np.empty((0, 3), dtype=np.float32)

    z = sub[valid]
    x = (u_coords[valid] - np.float32(cx)) * z / np.float32(fx)
    y = (v_coords[valid] - np.float32(cy)) * z / np.float32(fy)
    return np.column_stack((x, y, z)).astype(np.float32)


def project_depth_grid(
    depth_image: np.ndarray,
    fx: float,
    fy: float,
    cx: float,
    cy: float,
    stride: int,
    min_range: float,
    max_range: float,
    translation: np.ndarray,
    rotation: np.ndarray,
    scale: float = 1.0,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Project a strided depth image once into optical points and base_link 2D grids."""
    if depth_image.size == 0 or fx <= 0.0 or fy <= 0.0:
        empty_pts = np.empty((0, 3), dtype=np.float32)
        empty_grid = np.empty((0, 0), dtype=np.float32)
        empty_valid = np.empty((0, 0), dtype=bool)
        return empty_pts, empty_grid, empty_grid, empty_grid, empty_valid

    step = max(1, int(stride))
    height, width = depth_image.shape
    sub = depth_image[::step, ::step].astype(np.float32)
    if scale != 1.0:
        sub = sub * np.float32(scale)

    u_coords, v_coords = get_uv_meshgrid(height, width, step)
    valid = np.isfinite(sub) & (sub >= min_range) & (sub <= max_range)
    if not np.any(valid):
        nan_grid = np.full(sub.shape, np.nan, dtype=np.float32)
        return (
            np.empty((0, 3), dtype=np.float32),
            nan_grid,
            nan_grid.copy(),
            nan_grid.copy(),
            valid,
        )

    d_safe = np.where(valid, sub, np.float32(0.0))
    x_opt = (u_coords - np.float32(cx)) * d_safe / np.float32(fx)
    y_opt = (v_coords - np.float32(cy)) * d_safe / np.float32(fy)
    z_opt = d_safe

    points_opt = np.column_stack(
        (x_opt[valid], y_opt[valid], z_opt[valid])
    ).astype(np.float32)

    rot = np.asarray(rotation, dtype=np.float32)
    trans = np.asarray(translation, dtype=np.float32).reshape(3)
    xb = np.where(
        valid,
        rot[0, 0] * x_opt + rot[0, 1] * y_opt + rot[0, 2] * z_opt + trans[0],
        np.float32(np.nan),
    )
    yb = np.where(
        valid,
        rot[1, 0] * x_opt + rot[1, 1] * y_opt + rot[1, 2] * z_opt + trans[1],
        np.float32(np.nan),
    )
    zb = np.where(
        valid,
        rot[2, 0] * x_opt + rot[2, 1] * y_opt + rot[2, 2] * z_opt + trans[2],
        np.float32(np.nan),
    )
    return points_opt, xb, yb, zb, valid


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


def fit_ground_plane_irls(
    points_in_base: np.ndarray,
    config: HazardConfig,
    default_plane: Tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> Tuple[Tuple[float, float, float], bool]:
    """Fit 2-step IRLS ground plane z = a*x + b*y + c on 360-degree sand points."""
    if points_in_base.size == 0:
        return default_plane, False

    radial = np.hypot(points_in_base[:, 0], points_in_base[:, 1])
    cand_mask = (
        (radial >= config.ground_min_range_m)
        & (radial <= config.ground_max_range_m)
        & (points_in_base[:, 2] >= config.ground_band_min_z)
        & (points_in_base[:, 2] <= config.ground_band_max_z)
    )
    cand = points_in_base[cand_mask]
    if cand.shape[0] < config.min_ground_points:
        return default_plane, False

    cx = cand[:, 0].astype(np.float64)
    cy = cand[:, 1].astype(np.float64)
    cz = cand[:, 2].astype(np.float64)
    ones = np.ones(cand.shape[0], dtype=np.float64)

    # Step 1: initial ordinary least-squares fit.
    a_mat = np.column_stack((cx, cy, ones))
    coef, _, _, _ = np.linalg.lstsq(a_mat, cz, rcond=None)

    # Step 2: refit on tight inliers so craters and boulder bases do not bias the plane.
    res = np.abs(cz - (coef[0] * cx + coef[1] * cy + coef[2]))
    inliers = res < config.ground_inlier_threshold_m
    if int(np.count_nonzero(inliers)) < config.min_ground_inliers:
        return default_plane, False

    a_inl = a_mat[inliers]
    coef2, _, _, _ = np.linalg.lstsq(a_inl, cz[inliers], rcond=None)
    if not np.all(np.isfinite(coef2)):
        return default_plane, False

    a_val, b_val, c_val = float(coef2[0]), float(coef2[1]), float(coef2[2])
    if (
        abs(a_val) > config.max_ground_slope
        or abs(b_val) > config.max_ground_slope
        or c_val < config.ground_clamp_min_z
        or c_val > config.ground_clamp_max_z
    ):
        return default_plane, False

    return (a_val, b_val, c_val), True


def smooth_ground_plane(
    previous: Tuple[float, float, float],
    measured: Tuple[float, float, float],
    alpha: float,
) -> Tuple[float, float, float]:
    """Exponentially smooth (a, b, c) ground plane coefficients."""
    w = max(0.0, min(1.0, float(alpha)))
    return (
        (1.0 - w) * previous[0] + w * measured[0],
        (1.0 - w) * previous[1] + w * measured[1],
        (1.0 - w) * previous[2] + w * measured[2],
    )


def plane_relative_height(
    points: np.ndarray,
    plane: Tuple[float, float, float],
) -> np.ndarray:
    """Compute height above the base_link ground plane z = a*x + b*y + c."""
    a, b, c = plane
    return (
        points[:, 2]
        - (np.float32(a) * points[:, 0] + np.float32(b) * points[:, 1] + np.float32(c))
    )


def filter_positive_obstacles(
    points: np.ndarray,
    plane: Tuple[float, float, float],
    min_height: float,
    max_height: float,
) -> Tuple[np.ndarray, np.ndarray]:
    """Select points standing above the estimated ground plane and return their heights."""
    if points.size == 0:
        return np.empty((0, 3), dtype=np.float32), np.empty((0,), dtype=np.float32)
    heights = plane_relative_height(points, plane)
    mask = (heights >= min_height) & (heights <= max_height)
    return points[mask], heights[mask]


def apply_wall_stage(
    points: np.ndarray,
    heights: np.ndarray,
    allow_wall_obstacles: bool,
    wall_height_threshold_m: float,
    column_voxel_size_m: float = 0.25,
) -> np.ndarray:
    """Pass or suppress live arena wall columns without hard-coding pit size."""
    if allow_wall_obstacles or points.size == 0:
        return points

    tall_mask = heights > wall_height_threshold_m
    if not np.any(tall_mask):
        return points

    cell = max(0.05, float(column_voxel_size_m))
    cols = np.floor(points[:, :2] / np.float32(cell)).astype(np.int64)
    col_keys = (
        ((cols[:, 0] + _VOXEL_OFFSET) & _VOXEL_MASK) << np.int64(21)
    ) | ((cols[:, 1] + _VOXEL_OFFSET) & _VOXEL_MASK)

    tall_keys = np.unique(col_keys[tall_mask])
    is_wall_col = np.isin(col_keys, tall_keys)
    return points[~is_wall_col]


def voxel_downsample_indices(points: np.ndarray, voxel_size: float) -> np.ndarray:
    """Return sorted indices of one representative point per 3D voxel via int64 keys."""
    if points.size == 0:
        return np.empty((0,), dtype=np.intp)
    if voxel_size <= 0.0:
        return np.arange(points.shape[0], dtype=np.intp)

    grid = np.floor(points / np.float32(voxel_size)).astype(np.int64)
    keys = (
        (((grid[:, 0] + _VOXEL_OFFSET) & _VOXEL_MASK) << np.int64(42))
        | (((grid[:, 1] + _VOXEL_OFFSET) & _VOXEL_MASK) << np.int64(21))
        | ((grid[:, 2] + _VOXEL_OFFSET) & _VOXEL_MASK)
    )
    _, unique_indices = np.unique(keys, return_index=True)
    return np.sort(unique_indices)


def voxel_downsample(points: np.ndarray, voxel_size: float) -> np.ndarray:
    """Downsample an (N, 3) point cloud to at most one point per 3D voxel."""
    if points.size == 0 or voxel_size <= 0.0:
        return points
    return points[voxel_downsample_indices(points, voxel_size)]


def filter_by_2d_cell_density(
    points: np.ndarray,
    cell_size_m: float,
    min_points: int,
) -> np.ndarray:
    """Keep points whose 2D XY cell contains at least min_points using int64 keys."""
    if points.size == 0 or points.shape[0] < min_points:
        return np.empty((0, 3), dtype=np.float32)
    if min_points <= 1 or cell_size_m <= 0.0:
        return np.asarray(points, dtype=np.float32)

    cells = np.floor(points[:, :2] / np.float32(cell_size_m)).astype(np.int64)
    keys = (
        (((cells[:, 0] + _VOXEL_OFFSET) & _VOXEL_MASK) << np.int64(21))
        | ((cells[:, 1] + _VOXEL_OFFSET) & _VOXEL_MASK)
    )
    _, inv, counts = np.unique(keys, return_inverse=True, return_counts=True)
    keep = counts[inv] >= int(min_points)
    if not np.any(keep):
        return np.empty((0, 3), dtype=np.float32)
    return points[keep].astype(np.float32, copy=False)


def detect_below_ground_craters(
    points: np.ndarray,
    heights: np.ndarray,
    depth_threshold_m: float,
    max_depth_m: float,
    max_range_m: float,
    cell_size_m: float,
    min_pts_per_cell: int,
    invert_z_m: float,
) -> np.ndarray:
    """Rule A: density-gated below-ground crater points Z-inverted to +invert_z_m."""
    if points.size == 0:
        return np.empty((0, 3), dtype=np.float32)
    radial = np.hypot(points[:, 0], points[:, 1])
    mask = (
        (heights <= depth_threshold_m)
        & (heights >= max_depth_m)
        & (radial <= max_range_m)
    )
    if not np.any(mask):
        return np.empty((0, 3), dtype=np.float32)

    dense = filter_by_2d_cell_density(points[mask], cell_size_m, min_pts_per_cell)
    if dense.size == 0:
        return np.empty((0, 3), dtype=np.float32)

    inverted = dense.copy()
    inverted[:, 2] = np.float32(invert_z_m)
    return inverted


def detect_depth_gap_craters(
    xb: np.ndarray,
    yb: np.ndarray,
    zb: np.ndarray,
    valid: np.ndarray,
    ground_plane: Tuple[float, float, float],
    ladder_angle_rad: float,
    config: HazardConfig,
) -> np.ndarray:
    """Rule B: vectorised JPL/CMU bottom-to-top column-gap + flat near-rim check."""
    if not config.enable_craters or valid.size == 0 or valid.shape[0] < 2:
        return np.empty((0, 3), dtype=np.float32)

    col_stride = max(1, int(config.crater_gap_col_stride))
    min_rows = max(2, int(config.crater_gap_min_rows))

    # Flip vertically so row 0 is image bottom (near) and row H-1 is top (far).
    v_sub = valid[::-1, ::col_stride]
    h_rows = v_sub.shape[0]
    row_idx = np.arange(h_rows, dtype=np.int32)[:, None]
    seen = np.where(v_sub, row_idx, -1)
    last_valid = np.maximum.accumulate(seen, axis=0)

    prev_i = last_valid[:-1, :]
    curr_i = row_idx[1:, :]
    gap_mask = v_sub[1:, :] & (prev_i >= 0) & ((curr_i - prev_i) >= min_rows)
    if not np.any(gap_mask):
        return np.empty((0, 3), dtype=np.float32)

    gi, gc = np.nonzero(gap_mask)
    r_near = h_rows - 1 - prev_i[gi, gc]
    r_far = h_rows - 1 - (gi + 1)
    col = gc * col_stride

    x_near = xb[r_near, col]
    y_near = yb[r_near, col]
    z_near = zb[r_near, col]
    x_far = xb[r_far, col]
    y_far = yb[r_far, col]
    z_far = zb[r_far, col]

    a, b, c = ground_plane
    h_near = z_near - (np.float32(a) * x_near + np.float32(b) * y_near + np.float32(c))
    h_far = z_far - (np.float32(a) * x_far + np.float32(b) * y_far + np.float32(c))

    gap_width = np.hypot(x_far - x_near, y_far - y_near)
    near_range = np.hypot(x_near, y_near)

    # Flat near lip rejects boulder shadows (h_near > +near_rim_tol).
    ok = (
        (np.abs(h_near) <= config.crater_gap_near_rim_tol_m)
        & (h_far <= config.crater_gap_far_max_height_m)
        & (gap_width >= config.crater_gap_min_width_m)
        & (gap_width <= config.crater_gap_max_width_m)
        & (near_range <= config.crater_gap_max_range_m)
    )
    if not np.any(ok):
        return np.empty((0, 3), dtype=np.float32)

    near_pts = np.column_stack((x_near[ok], y_near[ok], z_near[ok])).astype(np.float32)
    far_pts = np.column_stack((x_far[ok], y_far[ok], z_far[ok])).astype(np.float32)
    mid_pts = np.column_stack((
        np.float32(0.5) * (near_pts[:, 0] + far_pts[:, 0]),
        np.float32(0.5) * (near_pts[:, 1] + far_pts[:, 1]),
        np.full(near_pts.shape[0], np.float32(config.crater_invert_z_m), dtype=np.float32),
    ))

    ladder_bounds = compute_ladder_bounds(ladder_angle_rad, config)
    in_body = (
        _inside_box(near_pts, config.body_bounds)
        | _inside_box(near_pts, ladder_bounds)
        | _inside_box(far_pts, config.body_bounds)
        | _inside_box(far_pts, ladder_bounds)
        | _inside_box(mid_pts, config.body_bounds)
        | _inside_box(mid_pts, ladder_bounds)
    )
    mid_pts = mid_pts[~in_body]
    if mid_pts.size == 0:
        return np.empty((0, 3), dtype=np.float32)

    return filter_by_2d_cell_density(
        mid_pts,
        config.crater_gap_cell_size_m,
        config.crater_gap_min_pts_per_cell,
    )


def process_pointcloud_frame(
    points_in_base: np.ndarray,
    ladder_angle_rad: float,
    config: HazardConfig,
    max_range_m: float,
    ground_plane: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    fit_plane: bool = False,
    smooth_plane: bool = False,
    is_depth: bool = False,
) -> PointCloudFrameResult:
    """Run crop, IRLS ground-plane fit, obstacle/crater extraction, and clearing."""
    empty_pts = np.empty((0, 3), dtype=np.float32)
    empty_idx = np.empty((0,), dtype=np.intp)
    if points_in_base.size == 0:
        return PointCloudFrameResult(
            boulders=empty_pts,
            craters=empty_pts,
            clearing_indices=empty_idx,
            ground_plane=ground_plane,
            plane_updated=False,
        )

    finite_mask = np.all(np.isfinite(points_in_base), axis=1)
    if not np.any(finite_mask):
        return PointCloudFrameResult(
            boulders=empty_pts,
            craters=empty_pts,
            clearing_indices=empty_idx,
            ground_plane=ground_plane,
            plane_updated=False,
        )

    finite_idx = np.flatnonzero(finite_mask)
    finite_pts = points_in_base[finite_idx]

    radial = np.hypot(finite_pts[:, 0], finite_pts[:, 1])
    range_mask = (radial >= config.min_range_m) & (radial <= max_range_m)
    in_range_idx = finite_idx[range_mask]
    in_range_pts = finite_pts[range_mask]

    if in_range_pts.size == 0:
        return PointCloudFrameResult(
            boulders=empty_pts,
            craters=empty_pts,
            clearing_indices=empty_idx,
            ground_plane=ground_plane,
            plane_updated=False,
        )

    ladder_bounds = compute_ladder_bounds(ladder_angle_rad, config)
    body_mask = _inside_box(in_range_pts, config.body_bounds) | _inside_box(
        in_range_pts, ladder_bounds
    )
    keep_mask = ~body_mask
    valid_idx = in_range_idx[keep_mask]
    cropped = in_range_pts[keep_mask]
    if cropped.size == 0:
        return PointCloudFrameResult(
            boulders=empty_pts,
            craters=empty_pts,
            clearing_indices=empty_idx,
            ground_plane=ground_plane,
            plane_updated=False,
        )

    active_plane = ground_plane
    plane_updated = False
    if fit_plane:
        measured_plane, plane_updated = fit_ground_plane_irls(
            cropped, config, default_plane=ground_plane
        )
        if plane_updated:
            if smooth_plane:
                active_plane = smooth_ground_plane(
                    ground_plane, measured_plane, config.ground_plane_smoothing_alpha
                )
            else:
                active_plane = measured_plane

    heights = plane_relative_height(cropped, active_plane)

    obs_mask = (
        (heights >= config.min_obstacle_height_m)
        & (heights <= config.max_obstacle_height_m)
    )
    boulders = apply_wall_stage(
        cropped[obs_mask],
        heights[obs_mask],
        config.allow_wall_obstacles,
        config.wall_height_threshold_m,
        config.wall_column_voxel_size_m,
    )
    boulders = voxel_downsample(boulders, config.boulder_voxel_size_m)

    if config.enable_craters:
        if is_depth:
            craters = detect_below_ground_craters(
                points=cropped,
                heights=heights,
                depth_threshold_m=config.crater_depth_threshold_m,
                max_depth_m=config.crater_max_depth_m,
                max_range_m=config.crater_max_depth_range_m,
                cell_size_m=config.crater_depth_cell_size_m,
                min_pts_per_cell=config.crater_depth_min_pts_per_cell,
                invert_z_m=config.crater_invert_z_m,
            )
        else:
            craters = detect_below_ground_craters(
                points=cropped,
                heights=heights,
                depth_threshold_m=config.crater_lidar_depth_threshold_m,
                max_depth_m=config.crater_max_depth_m,
                max_range_m=config.crater_max_lidar_range_m,
                cell_size_m=config.crater_lidar_cell_size_m,
                min_pts_per_cell=config.crater_lidar_min_pts_per_cell,
                invert_z_m=config.crater_invert_z_m,
            )
        craters = voxel_downsample(craters, config.crater_voxel_size_m)
    else:
        craters = empty_pts

    clearing_mask = (
        (heights >= config.clearing_min_z_offset_m)
        & (heights <= config.clearing_max_z_offset_m)
    )
    clearing_sub_idx = valid_idx[clearing_mask]
    if clearing_sub_idx.size > 0:
        down_idx = voxel_downsample_indices(
            points_in_base[clearing_sub_idx], config.clearing_voxel_size_m
        )
        clearing_indices = clearing_sub_idx[down_idx]
    else:
        clearing_indices = empty_idx

    return PointCloudFrameResult(
        boulders=boulders,
        craters=craters,
        clearing_indices=clearing_indices,
        ground_plane=active_plane,
        plane_updated=plane_updated,
    )
