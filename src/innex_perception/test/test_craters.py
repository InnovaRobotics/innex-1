"""Unit tests for negative obstacle (crater) detection Rules A and B."""

import math

from innex_perception.pointcloud_processing import (
    compute_ladder_bounds,
    detect_depth_gap_craters,
    filter_by_2d_cell_density,
    HazardConfig,
    ImuTiltEstimator,
    process_pointcloud_frame,
    project_depth_grid,
)
import numpy as np


def _make_flat_sand_ring() -> np.ndarray:
    """Create a 360-degree Ouster sand ring at z = 0 in base_link."""
    xs, ys = np.meshgrid(np.linspace(-4.5, 4.5, 18), np.linspace(-3.5, 3.5, 14))
    rad = np.hypot(xs.ravel(), ys.ravel())
    ring = (rad >= 1.2) & (rad <= 5.5)
    return np.column_stack(
        [xs.ravel()[ring], ys.ravel()[ring], np.zeros(np.count_nonzero(ring))]
    ).astype(np.float32)


def _make_camera_grid(
    rows: int = 80,
    cols: int = 120,
    x_near: float = 0.90,
    x_far: float = 2.50,
    y_half: float = 0.80,
) -> tuple:
    """Construct synthetic base_link 2D depth grids (row 0 = far, row H-1 = near)."""
    x_vals = np.linspace(x_far, x_near, rows, dtype=np.float32)
    y_vals = np.linspace(y_half, -y_half, cols, dtype=np.float32)
    xb = np.repeat(x_vals[:, None], cols, axis=1)
    yb = np.repeat(y_vals[None, :], rows, axis=0)
    zb = np.zeros((rows, cols), dtype=np.float32)
    valid = np.ones((rows, cols), dtype=bool)
    return xb, yb, zb, valid


def test_rule_a_oakd_and_ouster_crater_bowl_z_inverted_zero_boulder_leak() -> None:
    """Rule A detects synthetic OAK-D and Ouster crater bowls at z=+0.20 m with 0 boulder leak."""
    cfg = HazardConfig()
    sand = _make_flat_sand_ring()

    # Cosine bowl at (1.80, 0.00), diameter 0.48 m, depth 0.14 m.
    cx, cy, radius, depth = 1.80, 0.0, 0.24, 0.14
    gx, gy = np.meshgrid(
        np.linspace(cx - radius, cx + radius, 16),
        np.linspace(cy - radius, cy + radius, 16),
    )
    r = np.hypot(gx.ravel() - cx, gy.ravel() - cy)
    inside = r < radius
    gz = -0.5 * depth * (1.0 + np.cos(np.pi * r[inside] / radius))
    bowl_pts = np.column_stack([gx.ravel()[inside], gy.ravel()[inside], gz]).astype(
        np.float32
    )

    # OAK-D path (is_depth=True).
    oak_res = process_pointcloud_frame(
        np.vstack([sand, bowl_pts]),
        ladder_angle_rad=0.0,
        config=cfg,
        max_range_m=cfg.max_depth_range_m,
        ground_plane=(0.0, 0.0, 0.0),
        fit_plane=False,
        is_depth=True,
    )
    assert oak_res.craters.shape[0] > 0
    assert np.allclose(oak_res.craters[:, 2], cfg.crater_invert_z_m, atol=1e-5)
    assert np.all(np.hypot(oak_res.craters[:, 0] - cx, oak_res.craters[:, 1] - cy) <= radius)
    assert oak_res.boulders.shape[0] == 0

    # Ouster path (is_depth=False, fit_plane=True).
    lidar_res = process_pointcloud_frame(
        np.vstack([sand, bowl_pts]),
        ladder_angle_rad=0.0,
        config=cfg,
        max_range_m=cfg.max_lidar_range_m,
        ground_plane=(0.0, 0.0, 0.0),
        fit_plane=True,
        is_depth=False,
    )
    assert lidar_res.plane_updated
    assert lidar_res.craters.shape[0] > 0
    assert np.allclose(lidar_res.craters[:, 2], cfg.crater_invert_z_m, atol=1e-5)
    assert np.all(np.hypot(lidar_res.craters[:, 0] - cx, lidar_res.craters[:, 1] - cy) <= radius)
    assert lidar_res.boulders.shape[0] == 0


def test_sparse_stereo_noise_spikes_produce_zero_false_craters() -> None:
    """Isolated below-ground stereo noise spikes are rejected by 2D cell density gating."""
    cfg = HazardConfig()
    sand = _make_flat_sand_ring()

    # Place 2 isolated negative spikes per 0.5 m spacing (well below min_pts_per_cell=5).
    spikes = np.array(
        [
            [1.20, -0.40, -0.10],
            [1.22, -0.39, -0.12],
            [1.80, 0.35, -0.09],
            [2.30, -0.25, -0.15],
            [2.31, -0.24, -0.11],
        ],
        dtype=np.float32,
    )
    oak_res = process_pointcloud_frame(
        np.vstack([sand, spikes]),
        ladder_angle_rad=0.0,
        config=cfg,
        max_range_m=cfg.max_depth_range_m,
        ground_plane=(0.0, 0.0, 0.0),
        fit_plane=False,
        is_depth=True,
    )
    assert oak_res.craters.shape[0] == 0
    assert oak_res.boulders.shape[0] == 0


def test_rule_b_fully_nan_occluded_steep_crater_detected() -> None:
    """Rule B detects a steep crater whose entire interior is NaN-occluded."""
    cfg = HazardConfig()
    xb, yb, zb, valid = _make_camera_grid()

    # Blank a 0.45 m circular crater at (1.70, 0.05) completely to NaN.
    cx, cy, radius = 1.70, 0.05, 0.225
    occluded = np.hypot(xb - cx, yb - cy) <= radius
    valid[occluded] = False
    xb[occluded] = np.nan
    yb[occluded] = np.nan
    zb[occluded] = np.nan

    craters = detect_depth_gap_craters(
        xb=xb,
        yb=yb,
        zb=zb,
        valid=valid,
        ground_plane=(0.0, 0.0, 0.0),
        ladder_angle_rad=0.0,
        config=cfg,
    )
    assert craters.shape[0] > 0
    assert np.allclose(craters[:, 2], cfg.crater_invert_z_m, atol=1e-5)
    centroid_x = float(np.mean(craters[:, 0]))
    centroid_y = float(np.mean(craters[:, 1]))
    assert math.hypot(centroid_x - cx, centroid_y - cy) < 0.06


def test_rule_b_raised_boulder_shadow_produces_zero_false_craters() -> None:
    """A +0.22 m raised boulder casting a 0.50 m NaN shadow produces zero false craters."""
    cfg = HazardConfig()
    xb, yb, zb, valid = _make_camera_grid()

    # Boulder near face at x in [1.45, 1.65], y in [-0.20, +0.20], height +0.22 m.
    boulder_mask = (xb >= 1.45) & (xb <= 1.65) & (np.abs(yb) <= 0.20)
    zb[boulder_mask] = 0.22

    # 0.50 m NaN shadow directly behind the boulder: x in (1.65, 2.15], y in [-0.20, +0.20].
    shadow_mask = (xb > 1.65) & (xb <= 2.15) & (np.abs(yb) <= 0.20)
    valid[shadow_mask] = False
    xb[shadow_mask] = np.nan
    yb[shadow_mask] = np.nan
    zb[shadow_mask] = np.nan

    craters = detect_depth_gap_craters(
        xb=xb,
        yb=yb,
        zb=zb,
        valid=valid,
        ground_plane=(0.0, 0.0, 0.0),
        ladder_angle_rad=0.0,
        config=cfg,
    )
    assert craters.shape[0] == 0


def test_moving_rover_acceleration_on_flat_sand_zero_false_boulders_and_craters() -> None:
    """Forward drive acceleration (0.5, 0, 9.81) on flat sand creates 0 boulders and 0 craters."""
    cfg = HazardConfig()
    sand = _make_flat_sand_ring()

    imu = ImuTiltEstimator(
        accel_alpha=cfg.imu_accel_alpha,
        accel_norm_tolerance=cfg.imu_accel_norm_tolerance,
        max_tilt_rad=cfg.max_tilt_rad,
    )
    accel_drive = np.array([0.5, 0.0, 9.81], dtype=np.float64)
    gyro_zero = np.zeros(3, dtype=np.float64)
    for idx in range(20):
        imu.update(idx * 0.01, gyro_zero, accel_drive)

    fallback_plane = imu.ground_plane(intercept_z=0.0, max_slope=cfg.max_ground_slope)
    res_fallback = process_pointcloud_frame(
        sand,
        ladder_angle_rad=0.0,
        config=cfg,
        max_range_m=cfg.max_depth_range_m,
        ground_plane=fallback_plane,
        fit_plane=False,
        is_depth=True,
    )
    assert res_fallback.boulders.shape[0] == 0
    assert res_fallback.craters.shape[0] == 0

    res_irls = process_pointcloud_frame(
        sand,
        ladder_angle_rad=0.0,
        config=cfg,
        max_range_m=cfg.max_lidar_range_m,
        fit_plane=True,
        is_depth=False,
    )
    assert res_irls.plane_updated
    assert res_irls.boulders.shape[0] == 0
    assert res_irls.craters.shape[0] == 0


def _reference_loop_gap_craters(
    xb: np.ndarray,
    yb: np.ndarray,
    zb: np.ndarray,
    valid: np.ndarray,
    ground_plane: tuple,
    ladder_angle_rad: float,
    config: HazardConfig,
) -> np.ndarray:
    """Run a simple column-by-column Python reference loop for Rule B equivalence."""
    a, b, c = ground_plane
    hb = zb - (np.float32(a) * xb + np.float32(b) * yb + np.float32(c))
    ladder = compute_ladder_bounds(ladder_angle_rad, config)

    def _in_box(px: float, py: float, pz: float, box) -> bool:
        return (
            box.min_x <= px <= box.max_x
            and box.min_y <= py <= box.max_y
            and box.min_z <= pz <= box.max_z
        )

    gap_pts = []
    for col in range(0, valid.shape[1], config.crater_gap_col_stride):
        rows_valid = np.flatnonzero(valid[:, col])[::-1]
        if rows_valid.size < 2:
            continue
        for idx in range(rows_valid.size - 1):
            r_near = int(rows_valid[idx])
            r_far = int(rows_valid[idx + 1])
            if (r_near - r_far) < config.crater_gap_min_rows:
                continue
            h_near = float(hb[r_near, col])
            h_far = float(hb[r_far, col])
            if abs(h_near) > config.crater_gap_near_rim_tol_m:
                continue
            if h_far > config.crater_gap_far_max_height_m:
                continue
            xn, yn, zn = float(xb[r_near, col]), float(yb[r_near, col]), float(zb[r_near, col])
            xf, yf, zf = float(xb[r_far, col]), float(yb[r_far, col]), float(zb[r_far, col])
            gap_w = math.hypot(xf - xn, yf - yn)
            r_dist = math.hypot(xn, yn)
            if not (config.crater_gap_min_width_m <= gap_w <= config.crater_gap_max_width_m):
                continue
            if r_dist > config.crater_gap_max_range_m:
                continue
            mx, my, mz = 0.5 * (xn + xf), 0.5 * (yn + yf), config.crater_invert_z_m
            if (
                _in_box(xn, yn, zn, config.body_bounds)
                or _in_box(xn, yn, zn, ladder)
                or _in_box(xf, yf, zf, config.body_bounds)
                or _in_box(xf, yf, zf, ladder)
                or _in_box(mx, my, mz, config.body_bounds)
                or _in_box(mx, my, mz, ladder)
            ):
                continue
            gap_pts.append([mx, my, mz])

    if not gap_pts:
        return np.empty((0, 3), dtype=np.float32)
    return filter_by_2d_cell_density(
        np.array(gap_pts, dtype=np.float32),
        config.crater_gap_cell_size_m,
        config.crater_gap_min_pts_per_cell,
    )


def test_vectorised_rule_b_matches_reference_loop_scan() -> None:
    """Vectorised Rule B produces the exact same point set as the reference loop scan."""
    cfg = HazardConfig()
    xb, yb, zb, valid = _make_camera_grid(rows=90, cols=100, x_near=0.80, x_far=2.80)

    # Add two occluded craters, one boulder with shadow, and random tiny 1-row NaNs.
    c1 = np.hypot(xb - 1.50, yb - 0.25) <= 0.22
    c2 = np.hypot(xb - 2.05, yb + 0.30) <= 0.24
    boulder = (xb >= 1.30) & (xb <= 1.48) & (yb >= -0.05) & (yb <= 0.15)
    zb[boulder] = 0.20
    shadow = (xb > 1.48) & (xb <= 1.95) & (yb >= -0.05) & (yb <= 0.15)

    rng = np.random.default_rng(123)
    random_nan = rng.random(valid.shape) < 0.02
    hole = c1 | c2 | shadow | random_nan
    valid[hole] = False
    xb[hole] = np.nan
    yb[hole] = np.nan
    zb[hole] = np.nan

    plane = (0.01, -0.005, -0.01)
    fast = detect_depth_gap_craters(xb, yb, zb, valid, plane, 0.2, cfg)
    ref = _reference_loop_gap_craters(xb, yb, zb, valid, plane, 0.2, cfg)

    assert fast.shape == ref.shape
    assert fast.shape[0] > 0
    # Sort lexicographically since vectorised scans row-major while loop scans column-major.
    fast_sorted = fast[np.lexsort((fast[:, 2], fast[:, 1], fast[:, 0]))]
    ref_sorted = ref[np.lexsort((ref[:, 2], ref[:, 1], ref[:, 0]))]
    assert np.allclose(fast_sorted, ref_sorted, atol=1e-5)

    # Also verify project_depth_grid matches optical + transformed base_link consistency.
    depth = np.full((16, 16), 2.0, dtype=np.float32)
    depth[0:4, 0:4] = np.nan
    trans = np.array([0.56, 0.0, 0.70], dtype=np.float64)
    rot = np.array([[0.0, 0.0, 1.0], [-1.0, 0.0, 0.0], [0.0, -1.0, 0.0]], dtype=np.float64)
    pts_opt, gxb, gyb, gzb, gval = project_depth_grid(
        depth, fx=200.0, fy=200.0, cx=8.0, cy=8.0,
        stride=4, min_range=0.3, max_range=3.5, translation=trans, rotation=rot,
    )
    assert pts_opt.shape[0] == int(np.count_nonzero(gval))
    pts_base_grid = np.column_stack((gxb[gval], gyb[gval], gzb[gval]))
    pts_base_direct = (pts_opt.astype(np.float64) @ rot.T + trans).astype(np.float32)
    assert np.allclose(pts_base_grid, pts_base_direct, atol=1e-5)
