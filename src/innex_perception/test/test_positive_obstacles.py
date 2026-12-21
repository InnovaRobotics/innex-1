"""Unit tests for positive obstacle detection and point cloud processing."""

import math

from geometry_msgs.msg import TransformStamped
from innex_perception.hazard_detector import HazardDetectorNode, numpy_to_pointcloud2
from innex_perception.pointcloud_processing import (
    apply_wall_stage,
    compute_ladder_bounds,
    crop_robot_body,
    filter_positive_obstacles,
    fit_ground_plane_irls,
    get_uv_meshgrid,
    HazardConfig,
    ImuTiltEstimator,
    process_pointcloud_frame,
    project_depth_image,
    quaternion_to_rotation_matrix,
    voxel_downsample,
)
import numpy as np
import rclpy
from sensor_msgs.msg import CameraInfo, Image
from sensor_msgs_py import point_cloud2
from std_msgs.msg import Header


def test_crop_robot_body_corner_ouster_and_ladder() -> None:
    """Self-filter removes chassis, corner-Ouster mount, and stowed/lowered ladder."""
    cfg = HazardConfig()
    chassis_pt = np.array([[0.0, 0.0, 0.5]], dtype=np.float32)
    corner_ouster_pt = np.array([[0.600, 0.285, 0.660]], dtype=np.float32)
    corner_ouster_cap_pt = np.array([[0.600, 0.285, 0.734]], dtype=np.float32)
    stowed_ladder_pt = np.array([[0.68, 0.0, 0.25]], dtype=np.float32)
    lowered_ladder_pt = np.array([[0.85, 0.0, 0.02]], dtype=np.float32)
    rock_pt = np.array([[2.5, 0.5, 0.25]], dtype=np.float32)
    pts = np.vstack([
        chassis_pt,
        corner_ouster_pt,
        corner_ouster_cap_pt,
        stowed_ladder_pt,
        lowered_ladder_pt,
        rock_pt,
    ])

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


def test_irls_ground_plane_flat_and_pitched_stays_in_base_link() -> None:
    """IRLS fits flat and pitched sand planes and keeps obstacle points in base_link."""
    cfg = HazardConfig()
    xs, ys = np.meshgrid(np.linspace(-4.0, 4.0, 14), np.linspace(-3.0, 3.0, 10))
    rad = np.hypot(xs.ravel(), ys.ravel())
    ring = (rad >= 1.2) & (rad <= 5.5)
    gx, gy = xs.ravel()[ring], ys.ravel()[ring]

    # Flat sand with tyre sinkage (-0.04 m) + one boulder + one crater outlier.
    flat_sand = np.column_stack([gx, gy, np.full(gx.size, -0.04)])
    boulder_flat = np.array([[2.5, 0.2, 0.18]], dtype=np.float32)
    crater = np.array([[2.0, -0.4, -0.22]], dtype=np.float32)
    flat_pts = np.vstack([flat_sand, boulder_flat, crater]).astype(np.float32)

    plane_flat, ok_flat = fit_ground_plane_irls(flat_pts, cfg)
    assert ok_flat
    assert abs(plane_flat[0]) < 1e-3
    assert abs(plane_flat[1]) < 1e-3
    assert math.isclose(plane_flat[2], -0.04, abs_tol=1e-3)

    # Pitched sand plane: z = 0.015 * x - 0.010 * y - 0.02 (within band [-0.10, +0.06]).
    a_true, b_true, c_true = 0.015, -0.010, -0.02
    gz_pitch = a_true * gx + b_true * gy + c_true
    pitched_sand = np.column_stack([gx, gy, gz_pitch])
    boulder_z = a_true * 3.0 + b_true * 0.5 + c_true + 0.22
    boulder_pitched = np.array([[3.0, 0.5, boulder_z]], dtype=np.float32)
    pitched_pts = np.vstack([pitched_sand, boulder_pitched]).astype(np.float32)

    result = process_pointcloud_frame(
        pitched_pts,
        ladder_angle_rad=0.0,
        config=cfg,
        max_range_m=cfg.max_lidar_range_m,
        fit_plane=True,
    )
    assert result.plane_updated
    assert math.isclose(result.ground_plane[0], a_true, abs_tol=1e-3)
    assert math.isclose(result.ground_plane[1], b_true, abs_tol=1e-3)
    assert math.isclose(result.ground_plane[2], c_true, abs_tol=1e-3)
    assert result.boulders.shape == (1, 3)
    # Output point remains strictly in base_link (unrotated coordinates).
    assert np.allclose(result.boulders[0], boulder_pitched[0], atol=1e-5)


def test_moving_rover_acceleration_on_flat_sand_produces_zero_fake_boulders() -> None:
    """Forward drive acceleration (0.5, 0, 9.81) on flat sand creates zero false boulders."""
    cfg = HazardConfig()
    xs, ys = np.meshgrid(np.linspace(-4.5, 4.5, 16), np.linspace(-3.5, 3.5, 12))
    rad = np.hypot(xs.ravel(), ys.ravel())
    ring = (rad >= 1.2) & (rad <= 5.5)
    flat_sand = np.column_stack(
        [xs.ravel()[ring], ys.ravel()[ring], np.zeros(np.count_nonzero(ring))]
    ).astype(np.float32)

    # 1. Under Ouster IRLS, IMU acceleration does not affect ground-plane estimation.
    res_irls = process_pointcloud_frame(
        flat_sand,
        ladder_angle_rad=0.0,
        config=cfg,
        max_range_m=cfg.max_lidar_range_m,
        fit_plane=True,
    )
    assert res_irls.plane_updated
    assert res_irls.boulders.shape[0] == 0

    # 2. Even under the 6-axis IMU tilt fallback, a brief 0.5 m/s^2 drive acceleration
    #    stays well below the boulder threshold (zero fake boulders).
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
        flat_sand,
        ladder_angle_rad=0.0,
        config=cfg,
        max_range_m=cfg.max_depth_range_m,
        ground_plane=fallback_plane,
        fit_plane=False,
    )
    assert res_fallback.boulders.shape[0] == 0


def test_apply_wall_stage_toggle() -> None:
    """Modular wall stage passes walls when enabled and strips wall columns cleanly."""
    rock = np.array([[2.0, 0.0, 0.22], [2.05, 0.0, 0.30]], dtype=np.float32)
    wall = np.array(
        [[4.0, 1.0, 0.15], [4.02, 1.02, 0.35], [4.04, 1.04, 0.50]],
        dtype=np.float32,
    )
    combined = np.vstack([rock, wall])
    pts, heights = filter_positive_obstacles(combined, (0.0, 0.0, 0.0), 0.08, 1.10)

    kept = apply_wall_stage(
        pts, heights, allow_wall_obstacles=True, wall_height_threshold_m=0.45
    )
    assert kept.shape == (5, 3)

    stripped = apply_wall_stage(
        pts, heights, allow_wall_obstacles=False, wall_height_threshold_m=0.45
    )
    assert stripped.shape == (2, 3)
    assert np.allclose(stripped, rock)


def test_project_depth_image_32fc1_and_16uc1_with_cached_meshgrid() -> None:
    """Depth projection supports 32FC1 (m) and 16UC1 (mm) and caches (H, W, stride) grids."""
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

    # Meshgrid cache returns the exact same array objects for identical (H, W, stride).
    u1, v1 = get_uv_meshgrid(8, 8, 4)
    u2, v2 = get_uv_meshgrid(8, 8, 4)
    assert u1 is u2 and v1 is v2

    depth_mm = np.zeros((8, 8), dtype=np.uint16)
    depth_mm[4, 4] = 3000
    pts_mm = project_depth_image(
        depth_mm, fx=500.0, fy=500.0, cx=4.0, cy=4.0,
        stride=4, min_range=0.2, max_range=5.0, scale=0.001,
    )
    assert pts_mm.shape == (1, 3)
    assert np.allclose(pts_mm[0], [0.0, 0.0, 3.0])


def test_packed_int64_voxel_downsample_matches_axis0_reference() -> None:
    """1D int64 packed voxel keying matches np.unique(grid, axis=0) including negatives."""
    rng = np.random.default_rng(7)
    pts = rng.uniform(-6.0, 6.0, size=(500, 3)).astype(np.float32)
    # Add exact duplicates and near-duplicates inside the same 0.05 m voxel.
    pts = np.vstack([pts, pts[:50] + np.float32(0.005)])

    voxel_size = 0.05
    fast = voxel_downsample(pts, voxel_size)

    grid = np.floor(pts / np.float32(voxel_size)).astype(np.int32)
    _, ref_idx = np.unique(grid, axis=0, return_index=True)
    ref = pts[np.sort(ref_idx)]

    assert fast.shape == ref.shape
    assert np.allclose(fast, ref)

    header = Header()
    header.frame_id = 'base_link'
    msg = numpy_to_pointcloud2(header, fast[:4])
    decoded = point_cloud2.read_points_numpy(msg, field_names=['x', 'y', 'z'])
    assert decoded.shape == (4, 3)
    assert np.allclose(decoded, fast[:4])

    empty_msg = numpy_to_pointcloud2(header, np.empty((0, 3), dtype=np.float32))
    assert empty_msg.width == 0
    assert len(empty_msg.data) == 0


def test_per_sensor_clearing_frames_match_native_sensor_frames() -> None:
    """Clearing clouds stay stamped in each sensor's native frame, not base_link."""
    context = rclpy.Context()
    rclpy.init(context=context)
    node = HazardDetectorNode(context=context)

    published = {
        'boulders': [],
        'ouster': [],
        'front': [],
        'rear': [],
    }
    node._boulders_pub.publish = lambda m: published['boulders'].append(m)
    node._ouster_clearing_pub.publish = lambda m: published['ouster'].append(m)
    node._depth_clearing_pubs['front'].publish = lambda m: published['front'].append(m)
    node._depth_clearing_pubs['rear'].publish = lambda m: published['rear'].append(m)

    def _add_static_tf(child: str, xyz, quat=(0.0, 0.0, 0.0, 1.0)) -> None:
        tf = TransformStamped()
        tf.header.frame_id = 'base_link'
        tf.child_frame_id = child
        tf.transform.translation.x = float(xyz[0])
        tf.transform.translation.y = float(xyz[1])
        tf.transform.translation.z = float(xyz[2])
        tf.transform.rotation.x = float(quat[0])
        tf.transform.rotation.y = float(quat[1])
        tf.transform.rotation.z = float(quat[2])
        tf.transform.rotation.w = float(quat[3])
        node._tf_buffer.set_transform_static(tf, 'unit_test')

    try:
        # Ouster at fixed front-left corner mount (+0.600, +0.285, +0.660).
        _add_static_tf('os_sensor', (0.600, 0.285, 0.660))
        # Optical frames: +Z forward/backward, +Y down -> use simple rotations.
        _add_static_tf(
            'oak_front_rgb_camera_optical_frame',
            (0.56, 0.0, 0.70),
            (-0.5, 0.5, -0.5, 0.5),
        )
        _add_static_tf(
            'oak_rear_rgb_camera_optical_frame',
            (-0.56, 0.0, 0.70),
            (0.5, 0.5, -0.5, -0.5),
        )

        # Synthetic Ouster scan with ground ring + 1 boulder in os_sensor frame.
        xs, ys = np.meshgrid(np.linspace(-3.5, 3.5, 10), np.linspace(-3.0, 3.0, 8))
        rad = np.hypot(xs.ravel(), ys.ravel())
        ring = (rad >= 1.2) & (rad <= 4.5)
        sand_base = np.column_stack(
            [xs.ravel()[ring], ys.ravel()[ring], np.zeros(np.count_nonzero(ring))]
        )
        boulder_base = np.array([[2.5, 0.3, 0.25]])
        pts_os = (
            np.vstack([sand_base, boulder_base]) - np.array([[0.600, 0.285, 0.660]])
        ).astype(np.float32)

        hdr_os = Header()
        hdr_os.frame_id = 'os_sensor'
        hdr_os.stamp.sec = 1
        node._on_lidar(numpy_to_pointcloud2(hdr_os, pts_os))

        # Synthetic front & rear depth frames with sand at z_base = 0 (y_opt = 0.70 m).
        for role, frame_id in (
            ('front', 'oak_front_rgb_camera_optical_frame'),
            ('rear', 'oak_rear_rgb_camera_optical_frame'),
        ):
            info = CameraInfo()
            info.header.frame_id = frame_id
            info.k = [200.0, 0.0, 16.0, 0.0, 200.0, 16.0, 0.0, 0.0, 1.0]
            node._on_camera_info(role, info)

            # At v = 86 (100x40 image), (v - 16)/200 * 2.0 = 0.70 -> z_base = 0.0.
            depth_arr = np.zeros((100, 40), dtype=np.float32)
            depth_arr[84:88, :] = 2.0
            img = Image()
            img.header.frame_id = frame_id
            img.header.stamp.sec = 1
            img.height = 100
            img.width = 40
            img.encoding = '32FC1'
            img.is_bigendian = False
            img.step = 40 * 4
            img.data = depth_arr.tobytes()
            node._on_depth(role, img)

        assert len(published['boulders']) == 3
        assert all(m.header.frame_id == 'base_link' for m in published['boulders'])

        assert len(published['ouster']) == 1
        assert published['ouster'][0].header.frame_id == 'os_sensor'
        assert published['ouster'][0].width > 0
        # Verify clearing coordinates are actually in os_sensor frame (z ~ -0.66), not base_link!
        clr_os = point_cloud2.read_points_numpy(
            published['ouster'][0], field_names=['x', 'y', 'z']
        )
        assert float(np.median(clr_os[:, 2])) < -0.5

        assert len(published['front']) == 1
        assert published['front'][0].header.frame_id == 'oak_front_rgb_camera_optical_frame'
        assert published['front'][0].width > 0

        assert len(published['rear']) == 1
        assert published['rear'][0].header.frame_id == 'oak_rear_rgb_camera_optical_frame'
        assert published['rear'][0].width > 0

        # Sanity-check quaternion helper stays available.
        assert np.allclose(quaternion_to_rotation_matrix(0.0, 0.0, 0.0, 1.0), np.eye(3))
    finally:
        node.destroy_node()
        rclpy.shutdown(context=context)
