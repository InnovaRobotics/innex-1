"""ROS 2 Jazzy node for boulder and crater detection from Ouster and OAK-D depth."""

from typing import Dict, Optional, Tuple

from innex_perception.pointcloud_processing import (
    BoxBounds,
    detect_depth_gap_craters,
    HazardConfig,
    ImuTiltEstimator,
    process_pointcloud_frame,
    project_depth_grid,
    quaternion_to_rotation_matrix,
    transform_points,
    voxel_downsample,
)
import numpy as np
import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from rclpy.time import Time
from sensor_msgs.msg import CameraInfo, Image, Imu, JointState, PointCloud2, PointField
from sensor_msgs_py import point_cloud2
from std_msgs.msg import Header
import tf2_ros

_XYZ_FIELDS = [
    PointField(name='x', offset=0, datatype=PointField.FLOAT32, count=1),
    PointField(name='y', offset=4, datatype=PointField.FLOAT32, count=1),
    PointField(name='z', offset=8, datatype=PointField.FLOAT32, count=1),
]


def _stamp_to_sec(stamp) -> float:
    return float(stamp.sec) + float(stamp.nanosec) * 1e-9


def numpy_to_pointcloud2(header: Header, points: np.ndarray) -> PointCloud2:
    """Serialize an (N, 3) float32 NumPy array into a PointCloud2 message."""
    pts = np.ascontiguousarray(points, dtype=np.float32).reshape(-1, 3)
    msg = PointCloud2()
    msg.header = header
    msg.height = 1
    msg.width = int(pts.shape[0])
    msg.fields = _XYZ_FIELDS
    msg.is_bigendian = False
    msg.point_step = 12
    msg.row_step = 12 * msg.width
    msg.is_dense = True
    msg.data = pts.tobytes() if msg.width > 0 else b''
    return msg


def _decode_depth_image(msg: Image) -> Optional[Tuple[np.ndarray, float]]:
    """Decode a 32FC1 (m) or 16UC1 (mm) sensor_msgs/Image into an array and scale."""
    if msg.height == 0 or msg.width == 0:
        return None

    endian = '>' if msg.is_bigendian else '<'
    if msg.encoding == '32FC1':
        dtype = np.dtype(f'{endian}f4')
        scale = 1.0
    elif msg.encoding in ('16UC1', 'mono16'):
        dtype = np.dtype(f'{endian}u2')
        scale = 0.001
    else:
        return None

    itemsize = dtype.itemsize
    row_step = msg.step if msg.step > 0 else msg.width * itemsize
    if len(msg.data) < msg.height * row_step:
        return None

    arr = np.ndarray(
        shape=(msg.height, msg.width),
        dtype=dtype,
        buffer=msg.data,
        strides=(row_step, itemsize),
    )
    return arr, scale


class HazardDetectorNode(Node):
    """Detects boulders and craters and emits per-sensor clearing rays for Nav2."""

    def __init__(self, **kwargs) -> None:
        """Initialize parameters, TF listener, subscriptions, and publishers."""
        super().__init__('hazard_detector', **kwargs)

        self._declare_parameters()
        self._config = self._load_config()

        self._base_frame = str(self.get_parameter('base_frame').value)
        self._ladder_joint_name = str(self.get_parameter('ladder_joint_name').value)
        self._enable_depth = bool(self.get_parameter('enable_depth').value)

        self._tf_buffer = tf2_ros.Buffer()
        self._tf_listener = tf2_ros.TransformListener(self._tf_buffer, self)
        self._static_tf_cache: Dict[str, Tuple[np.ndarray, np.ndarray]] = {}

        self._imu_tilt = ImuTiltEstimator(
            accel_alpha=self._config.imu_accel_alpha,
            accel_norm_tolerance=self._config.imu_accel_norm_tolerance,
            max_tilt_rad=self._config.max_tilt_rad,
        )
        self._ground_plane: Tuple[float, float, float] = (0.0, 0.0, 0.0)
        self._last_ouster_plane_stamp: Optional[float] = None
        self._ladder_angle_rad = 0.0

        self._camera_info: Dict[str, Tuple[float, float, float, float]] = {}

        lidar_topic = str(self.get_parameter('lidar_topic').value)
        imu_topic = str(self.get_parameter('imu_topic').value)
        joint_states_topic = str(self.get_parameter('joint_states_topic').value)
        front_depth_topic = str(self.get_parameter('front_depth_topic').value)
        front_info_topic = str(self.get_parameter('front_camera_info_topic').value)
        rear_depth_topic = str(self.get_parameter('rear_depth_topic').value)
        rear_info_topic = str(self.get_parameter('rear_camera_info_topic').value)
        boulders_topic = str(self.get_parameter('boulders_topic').value)
        craters_topic = str(self.get_parameter('craters_topic').value)
        ouster_clearing_topic = str(self.get_parameter('ouster_clearing_topic').value)
        front_clearing_topic = str(self.get_parameter('front_clearing_topic').value)
        rear_clearing_topic = str(self.get_parameter('rear_clearing_topic').value)

        self._boulders_pub = self.create_publisher(
            PointCloud2, boulders_topic, qos_profile_sensor_data
        )
        self._craters_pub = self.create_publisher(
            PointCloud2, craters_topic, qos_profile_sensor_data
        )
        self._ouster_clearing_pub = self.create_publisher(
            PointCloud2, ouster_clearing_topic, qos_profile_sensor_data
        )
        self._depth_clearing_pubs = {
            'front': self.create_publisher(
                PointCloud2, front_clearing_topic, qos_profile_sensor_data
            ),
            'rear': self.create_publisher(
                PointCloud2, rear_clearing_topic, qos_profile_sensor_data
            ),
        }

        self.create_subscription(
            Imu, imu_topic, self._on_imu, qos_profile_sensor_data
        )
        self.create_subscription(
            JointState, joint_states_topic, self._on_joint_states, 10
        )
        self.create_subscription(
            PointCloud2, lidar_topic, self._on_lidar, qos_profile_sensor_data
        )

        if self._enable_depth:
            self.create_subscription(
                CameraInfo,
                front_info_topic,
                lambda msg: self._on_camera_info('front', msg),
                qos_profile_sensor_data,
            )
            self.create_subscription(
                Image,
                front_depth_topic,
                lambda msg: self._on_depth('front', msg),
                qos_profile_sensor_data,
            )
            self.create_subscription(
                CameraInfo,
                rear_info_topic,
                lambda msg: self._on_camera_info('rear', msg),
                qos_profile_sensor_data,
            )
            self.create_subscription(
                Image,
                rear_depth_topic,
                lambda msg: self._on_depth('rear', msg),
                qos_profile_sensor_data,
            )

    def _declare_parameters(self) -> None:
        self.declare_parameter('base_frame', 'base_link')
        self.declare_parameter('ladder_joint_name', 'ladder_lift_joint')
        self.declare_parameter('lidar_topic', '/ouster/points')
        self.declare_parameter('imu_topic', '/ouster/imu')
        self.declare_parameter('joint_states_topic', '/joint_states')
        self.declare_parameter('front_depth_topic', '/oak_front/depth/image_raw')
        self.declare_parameter('front_camera_info_topic', '/oak_front/depth/camera_info')
        self.declare_parameter('rear_depth_topic', '/oak_rear/depth/image_raw')
        self.declare_parameter('rear_camera_info_topic', '/oak_rear/depth/camera_info')
        self.declare_parameter('boulders_topic', '/perception/boulders')
        self.declare_parameter('craters_topic', '/perception/craters')
        self.declare_parameter('ouster_clearing_topic', '/perception/clearing/ouster')
        self.declare_parameter('front_clearing_topic', '/perception/clearing/oak_front')
        self.declare_parameter('rear_clearing_topic', '/perception/clearing/oak_rear')
        self.declare_parameter('enable_depth', True)

        self.declare_parameter('body_min_x', -0.70)
        self.declare_parameter('body_max_x', 0.72)
        self.declare_parameter('body_min_y', -0.43)
        self.declare_parameter('body_max_y', 0.43)
        self.declare_parameter('body_min_z', -0.15)
        self.declare_parameter('body_max_z', 1.05)

        self.declare_parameter('ladder_stowed_min_x', 0.50)
        self.declare_parameter('ladder_stowed_max_x', 0.76)
        self.declare_parameter('ladder_min_y', -0.14)
        self.declare_parameter('ladder_max_y', 0.14)
        self.declare_parameter('ladder_stowed_min_z', 0.12)
        self.declare_parameter('ladder_max_z', 0.68)
        self.declare_parameter('ladder_lowered_max_x', 0.92)
        self.declare_parameter('ladder_lowered_min_z', -0.12)
        self.declare_parameter('ladder_max_joint_rad', 0.6)

        self.declare_parameter('min_range_m', 0.45)
        self.declare_parameter('max_lidar_range_m', 10.0)
        self.declare_parameter('max_depth_range_m', 3.5)
        self.declare_parameter('ground_min_range_m', 1.0)
        self.declare_parameter('ground_max_range_m', 6.0)
        self.declare_parameter('ground_band_min_z', -0.10)
        self.declare_parameter('ground_band_max_z', 0.06)
        self.declare_parameter('ground_inlier_threshold_m', 0.030)
        self.declare_parameter('ground_clamp_min_z', -0.15)
        self.declare_parameter('ground_clamp_max_z', 0.15)
        self.declare_parameter('max_ground_slope', 0.26)
        self.declare_parameter('min_ground_points', 40)
        self.declare_parameter('min_ground_inliers', 30)
        self.declare_parameter('ground_plane_smoothing_alpha', 0.3)
        self.declare_parameter('ground_plane_stale_sec', 1.0)
        self.declare_parameter('min_obstacle_height_m', 0.08)
        self.declare_parameter('max_obstacle_height_m', 1.10)
        self.declare_parameter('allow_wall_obstacles', True)
        self.declare_parameter('wall_height_threshold_m', 0.45)
        self.declare_parameter('wall_column_voxel_size_m', 0.25)
        self.declare_parameter('boulder_voxel_size_m', 0.05)
        self.declare_parameter('clearing_voxel_size_m', 0.15)
        self.declare_parameter('clearing_min_z_offset_m', -0.05)
        self.declare_parameter('clearing_max_z_offset_m', 0.08)
        self.declare_parameter('depth_stride', 4)
        self.declare_parameter('depth_min_range_m', 0.30)
        self.declare_parameter('depth_max_range_m', 3.5)
        self.declare_parameter('imu_accel_alpha', 0.003)
        self.declare_parameter('imu_accel_norm_tolerance', 0.4)
        self.declare_parameter('max_tilt_rad', 0.26)

        self.declare_parameter('enable_craters', True)
        self.declare_parameter('crater_depth_threshold_m', -0.055)
        self.declare_parameter('crater_lidar_depth_threshold_m', -0.060)
        self.declare_parameter('crater_max_depth_m', -0.35)
        self.declare_parameter('crater_max_depth_range_m', 2.8)
        self.declare_parameter('crater_max_lidar_range_m', 3.4)
        self.declare_parameter('crater_depth_cell_size_m', 0.10)
        self.declare_parameter('crater_depth_min_pts_per_cell', 5)
        self.declare_parameter('crater_lidar_cell_size_m', 0.12)
        self.declare_parameter('crater_lidar_min_pts_per_cell', 4)
        self.declare_parameter('crater_gap_min_rows', 3)
        self.declare_parameter('crater_gap_col_stride', 2)
        self.declare_parameter('crater_gap_near_rim_tol_m', 0.055)
        self.declare_parameter('crater_gap_far_max_height_m', 0.08)
        self.declare_parameter('crater_gap_min_width_m', 0.25)
        self.declare_parameter('crater_gap_max_width_m', 1.00)
        self.declare_parameter('crater_gap_max_range_m', 2.60)
        self.declare_parameter('crater_gap_cell_size_m', 0.15)
        self.declare_parameter('crater_gap_min_pts_per_cell', 3)
        self.declare_parameter('crater_invert_z_m', 0.20)
        self.declare_parameter('crater_voxel_size_m', 0.05)

    def _load_config(self) -> HazardConfig:
        p = lambda name: self.get_parameter(name).value  # noqa: E731
        body_bounds = BoxBounds(
            float(p('body_min_x')),
            float(p('body_max_x')),
            float(p('body_min_y')),
            float(p('body_max_y')),
            float(p('body_min_z')),
            float(p('body_max_z')),
        )
        ladder_bounds = BoxBounds(
            float(p('ladder_stowed_min_x')),
            float(p('ladder_stowed_max_x')),
            float(p('ladder_min_y')),
            float(p('ladder_max_y')),
            float(p('ladder_stowed_min_z')),
            float(p('ladder_max_z')),
        )
        return HazardConfig(
            body_bounds=body_bounds,
            ladder_stowed_bounds=ladder_bounds,
            ladder_lowered_max_x=float(p('ladder_lowered_max_x')),
            ladder_lowered_min_z=float(p('ladder_lowered_min_z')),
            ladder_max_joint_rad=float(p('ladder_max_joint_rad')),
            min_range_m=float(p('min_range_m')),
            max_lidar_range_m=float(p('max_lidar_range_m')),
            max_depth_range_m=float(p('max_depth_range_m')),
            ground_min_range_m=float(p('ground_min_range_m')),
            ground_max_range_m=float(p('ground_max_range_m')),
            ground_band_min_z=float(p('ground_band_min_z')),
            ground_band_max_z=float(p('ground_band_max_z')),
            ground_inlier_threshold_m=float(p('ground_inlier_threshold_m')),
            ground_clamp_min_z=float(p('ground_clamp_min_z')),
            ground_clamp_max_z=float(p('ground_clamp_max_z')),
            max_ground_slope=float(p('max_ground_slope')),
            min_ground_points=int(p('min_ground_points')),
            min_ground_inliers=int(p('min_ground_inliers')),
            ground_plane_smoothing_alpha=float(p('ground_plane_smoothing_alpha')),
            ground_plane_stale_sec=float(p('ground_plane_stale_sec')),
            min_obstacle_height_m=float(p('min_obstacle_height_m')),
            max_obstacle_height_m=float(p('max_obstacle_height_m')),
            allow_wall_obstacles=bool(p('allow_wall_obstacles')),
            wall_height_threshold_m=float(p('wall_height_threshold_m')),
            wall_column_voxel_size_m=float(p('wall_column_voxel_size_m')),
            boulder_voxel_size_m=float(p('boulder_voxel_size_m')),
            clearing_voxel_size_m=float(p('clearing_voxel_size_m')),
            clearing_min_z_offset_m=float(p('clearing_min_z_offset_m')),
            clearing_max_z_offset_m=float(p('clearing_max_z_offset_m')),
            depth_stride=int(p('depth_stride')),
            depth_min_range_m=float(p('depth_min_range_m')),
            depth_max_range_m=float(p('depth_max_range_m')),
            imu_accel_alpha=float(p('imu_accel_alpha')),
            imu_accel_norm_tolerance=float(p('imu_accel_norm_tolerance')),
            max_tilt_rad=float(p('max_tilt_rad')),
            enable_craters=bool(p('enable_craters')),
            crater_depth_threshold_m=float(p('crater_depth_threshold_m')),
            crater_lidar_depth_threshold_m=float(p('crater_lidar_depth_threshold_m')),
            crater_max_depth_m=float(p('crater_max_depth_m')),
            crater_max_depth_range_m=float(p('crater_max_depth_range_m')),
            crater_max_lidar_range_m=float(p('crater_max_lidar_range_m')),
            crater_depth_cell_size_m=float(p('crater_depth_cell_size_m')),
            crater_depth_min_pts_per_cell=int(p('crater_depth_min_pts_per_cell')),
            crater_lidar_cell_size_m=float(p('crater_lidar_cell_size_m')),
            crater_lidar_min_pts_per_cell=int(p('crater_lidar_min_pts_per_cell')),
            crater_gap_min_rows=int(p('crater_gap_min_rows')),
            crater_gap_col_stride=int(p('crater_gap_col_stride')),
            crater_gap_near_rim_tol_m=float(p('crater_gap_near_rim_tol_m')),
            crater_gap_far_max_height_m=float(p('crater_gap_far_max_height_m')),
            crater_gap_min_width_m=float(p('crater_gap_min_width_m')),
            crater_gap_max_width_m=float(p('crater_gap_max_width_m')),
            crater_gap_max_range_m=float(p('crater_gap_max_range_m')),
            crater_gap_cell_size_m=float(p('crater_gap_cell_size_m')),
            crater_gap_min_pts_per_cell=int(p('crater_gap_min_pts_per_cell')),
            crater_invert_z_m=float(p('crater_invert_z_m')),
            crater_voxel_size_m=float(p('crater_voxel_size_m')),
        )

    def _lookup_sensor_to_base(
        self, source_frame: str
    ) -> Optional[Tuple[np.ndarray, np.ndarray]]:
        if not source_frame:
            return None
        if source_frame == self._base_frame:
            return np.zeros(3, dtype=np.float64), np.eye(3, dtype=np.float64)
        if source_frame in self._static_tf_cache:
            return self._static_tf_cache[source_frame]

        try:
            tf = self._tf_buffer.lookup_transform(
                self._base_frame, source_frame, Time()
            )
        except tf2_ros.TransformException as exc:
            self.get_logger().warning(
                f'Waiting for transform {self._base_frame} <- {source_frame}: {exc}',
                throttle_duration_sec=5.0,
            )
            return None

        t = tf.transform.translation
        r = tf.transform.rotation
        trans = np.array([t.x, t.y, t.z], dtype=np.float64)
        rot = quaternion_to_rotation_matrix(r.x, r.y, r.z, r.w)
        self._static_tf_cache[source_frame] = (trans, rot)
        return trans, rot

    def _active_ground_plane(self, stamp_sec: float) -> Tuple[float, float, float]:
        """Use smoothed Ouster IRLS plane when fresh; fall back to 6-axis IMU tilt if stale."""
        if (
            self._last_ouster_plane_stamp is not None
            and (stamp_sec - self._last_ouster_plane_stamp)
            <= self._config.ground_plane_stale_sec
        ):
            return self._ground_plane
        return self._imu_tilt.ground_plane(
            intercept_z=self._ground_plane[2],
            max_slope=self._config.max_ground_slope,
        )

    def _on_imu(self, msg: Imu) -> None:
        # Use only 6-axis gyro and accelerometer; never read orientation quaternion or compass.
        gyro = np.array(
            [
                msg.angular_velocity.x,
                msg.angular_velocity.y,
                msg.angular_velocity.z,
            ],
            dtype=np.float64,
        )
        accel = np.array(
            [
                msg.linear_acceleration.x,
                msg.linear_acceleration.y,
                msg.linear_acceleration.z,
            ],
            dtype=np.float64,
        )
        if not (np.all(np.isfinite(gyro)) and np.all(np.isfinite(accel))):
            return

        tf_pair = self._lookup_sensor_to_base(msg.header.frame_id)
        if tf_pair is None:
            return
        _, rot = tf_pair
        self._imu_tilt.update(
            _stamp_to_sec(msg.header.stamp),
            rot @ gyro,
            rot @ accel,
        )

    def _on_joint_states(self, msg: JointState) -> None:
        for idx, name in enumerate(msg.name):
            if name == self._ladder_joint_name and idx < len(msg.position):
                self._ladder_angle_rad = float(msg.position[idx])
                return

    def _publish_sensor_clouds(
        self,
        stamp,
        sensor_frame: str,
        points_sensor: np.ndarray,
        points_base: np.ndarray,
        max_range_m: float,
        clearing_pub,
        fit_plane: bool,
        is_depth: bool = False,
        extra_craters: Optional[np.ndarray] = None,
    ) -> None:
        stamp_sec = _stamp_to_sec(stamp)
        seed_plane = self._active_ground_plane(stamp_sec)
        result = process_pointcloud_frame(
            points_in_base=points_base,
            ladder_angle_rad=self._ladder_angle_rad,
            config=self._config,
            max_range_m=max_range_m,
            ground_plane=seed_plane,
            fit_plane=fit_plane,
            smooth_plane=(self._last_ouster_plane_stamp is not None),
            is_depth=is_depth,
        )
        if fit_plane and result.plane_updated:
            self._ground_plane = result.ground_plane
            self._last_ouster_plane_stamp = stamp_sec

        base_header = Header()
        base_header.stamp = stamp
        base_header.frame_id = self._base_frame
        self._boulders_pub.publish(
            numpy_to_pointcloud2(base_header, result.boulders)
        )

        craters = result.craters
        if extra_craters is not None and extra_craters.size > 0:
            if craters.size > 0:
                craters = np.vstack((craters, extra_craters))
            else:
                craters = extra_craters
            craters = voxel_downsample(craters, self._config.crater_voxel_size_m)
        self._craters_pub.publish(
            numpy_to_pointcloud2(base_header, craters)
        )

        clearing_header = Header()
        clearing_header.stamp = stamp
        clearing_header.frame_id = sensor_frame
        clearing_pts = (
            points_sensor[result.clearing_indices]
            if result.clearing_indices.size > 0
            else np.empty((0, 3), dtype=np.float32)
        )
        clearing_pub.publish(numpy_to_pointcloud2(clearing_header, clearing_pts))

    def _on_lidar(self, msg: PointCloud2) -> None:
        if msg.width == 0 or len(msg.data) == 0:
            return
        tf_pair = self._lookup_sensor_to_base(msg.header.frame_id)
        if tf_pair is None:
            return

        points = point_cloud2.read_points_numpy(
            msg, field_names=['x', 'y', 'z'], skip_nans=True
        )
        if points.size == 0:
            return
        points = points[np.all(np.isfinite(points), axis=1)]
        if points.size == 0:
            return

        trans, rot = tf_pair
        points_base = transform_points(points, trans, rot)
        self._publish_sensor_clouds(
            stamp=msg.header.stamp,
            sensor_frame=msg.header.frame_id,
            points_sensor=points,
            points_base=points_base,
            max_range_m=self._config.max_lidar_range_m,
            clearing_pub=self._ouster_clearing_pub,
            fit_plane=True,
        )

    def _on_camera_info(self, role: str, msg: CameraInfo) -> None:
        fx, fy = float(msg.k[0]), float(msg.k[4])
        cx, cy = float(msg.k[2]), float(msg.k[5])
        if fx > 0.0 and fy > 0.0:
            self._camera_info[role] = (fx, fy, cx, cy)

    def _on_depth(self, role: str, msg: Image) -> None:
        intrinsics = self._camera_info.get(role)
        if intrinsics is None:
            return
        decoded = _decode_depth_image(msg)
        if decoded is None:
            return
        tf_pair = self._lookup_sensor_to_base(msg.header.frame_id)
        if tf_pair is None:
            return

        depth_arr, scale = decoded
        fx, fy, cx, cy = intrinsics
        trans, rot = tf_pair
        points_opt, xb, yb, zb, valid = project_depth_grid(
            depth_arr,
            fx=fx,
            fy=fy,
            cx=cx,
            cy=cy,
            stride=self._config.depth_stride,
            min_range=self._config.depth_min_range_m,
            max_range=self._config.depth_max_range_m,
            translation=trans,
            rotation=rot,
            scale=scale,
        )
        if points_opt.size == 0:
            return

        points_base = np.column_stack((xb[valid], yb[valid], zb[valid]))
        stamp_sec = _stamp_to_sec(msg.header.stamp)
        gap_craters = detect_depth_gap_craters(
            xb=xb,
            yb=yb,
            zb=zb,
            valid=valid,
            ground_plane=self._active_ground_plane(stamp_sec),
            ladder_angle_rad=self._ladder_angle_rad,
            config=self._config,
        )
        self._publish_sensor_clouds(
            stamp=msg.header.stamp,
            sensor_frame=msg.header.frame_id,
            points_sensor=points_opt,
            points_base=points_base,
            max_range_m=self._config.max_depth_range_m,
            clearing_pub=self._depth_clearing_pubs[role],
            fit_plane=False,
            is_depth=True,
            extra_craters=gap_craters,
        )


def main(args=None) -> None:
    """Run the hazard_detector ROS 2 node."""
    rclpy.init(args=args)
    node = HazardDetectorNode()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
