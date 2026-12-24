"""ROS 2 node for LiDAR odometry using Ouster point clouds, gyro, and wheel odometry."""

import math
import time

from geometry_msgs.msg import TransformStamped
from innex_localisation.lidar_odometry import LidarOdometry, SCAN_TIME
from nav_msgs.msg import Odometry
import numpy as np
from numpy.lib.recfunctions import structured_to_unstructured
import rclpy
from rclpy.duration import Duration
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from rclpy.time import Time
from sensor_msgs.msg import Imu, PointCloud2
from sensor_msgs_py.point_cloud2 import read_points
from std_msgs.msg import Float64
from tf2_ros import Buffer, TransformBroadcaster, TransformException, TransformListener

WARNING_INTERVAL = 5.0
POSE_VARIANCE = (2.5e-4, 2.5e-4, 1.5e-4)  # x, y and yaw: 1.6 cm, 1.6 cm and 0.7 degrees
SPEED_VARIANCE = (1.7e-4, 1.7e-4, 2.5e-5)  # 1.3 cm/s, 1.3 cm/s and 0.3 degrees/s


class LidarOdometryNode(Node):

    def __init__(self):
        super().__init__('lidar_odometry_node')
        self.odometry = None
        self.last_scan_start = None
        self.missed_scans = 0
        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(self.tf_buffer, self)
        self.tf_broadcaster = TransformBroadcaster(self)

        self.odom_pub = self.create_publisher(Odometry, '/lidar/odom', 10)
        self.runtime_ms_pub = self.create_publisher(Float64, '/lidar/odom_ms', 10)
        self.create_subscription(Imu, '/ouster/imu', self.on_gyro, qos_profile_sensor_data)
        self.create_subscription(Odometry, '/wheel/odom', self.on_wheels, 10)
        self.create_subscription(
            PointCloud2, '/ouster/points', self.on_cloud, qos_profile_sensor_data)

    def warn(self, text):
        self.get_logger().warning(text, throttle_duration_sec=WARNING_INTERVAL)

    def on_gyro(self, msg):
        if self.odometry:
            self.odometry.add_gyro(seconds(msg.header.stamp), msg.angular_velocity.z)

    def on_wheels(self, msg):
        if self.odometry:
            position = msg.pose.pose.position
            self.odometry.add_wheels(seconds(msg.header.stamp), position.x, position.y,
                                     quat_to_yaw(msg.pose.pose.orientation))

    def on_cloud(self, msg):
        t0 = time.perf_counter()
        if self.odometry is None and not self.init_lidar_mount(msg.header.frame_id):
            return
        start = seconds(msg.header.stamp)
        self.count_missed_scans(start)

        # Wait for gyro coverage before accepting the first scan so it is deskewed cleanly.
        if self.odometry.last_scan_time is None and not self.odometry.gyro_turn.covers(start):
            self.warn('Waiting for the gyro before starting the map.')
            return

        points = read_points(msg)
        xyz = structured_to_unstructured(points[['x', 'y', 'z']])
        # Only the Ouster driver populates per-point 't' offsets (nanoseconds from header stamp).
        point_times = points['t'] * 1e-9 if 't' in points.dtype.names else None
        pose = self.odometry.add_scan(start, xyz, point_times)
        if pose is None:
            self.warn('Skipped a scan with too few usable points, or out of order.')
            return

        stamp = Time.from_msg(msg.header.stamp)
        if point_times is not None:
            stamp += Duration(seconds=SCAN_TIME)
        self.tf_broadcaster.sendTransform(transform_message(stamp, 'odom', 'base_link', *pose))
        odom = odometry_message(stamp, *pose)
        speed = odom.twist.twist
        speed.linear.x, speed.linear.y, speed.angular.z = self.odometry.speed()
        odom.twist.covariance = covariance(SPEED_VARIANCE)
        self.odom_pub.publish(odom)
        self.runtime_ms_pub.publish(Float64(data=(time.perf_counter() - t0) * 1e3))

    def init_lidar_mount(self, lidar_frame):
        """Initialise odometry once the static base_link -> LiDAR transform is available."""
        try:
            mount = self.tf_buffer.lookup_transform('base_link', lidar_frame, Time())
        except TransformException as error:
            self.warn(f'Waiting for the LiDAR mount transform: {error}')
            return False
        self.tf_listener.unregister()  # static mount; stop subscribing to /tf
        self.odometry = LidarOdometry(transform_to_matrix(mount.transform))
        return True

    def count_missed_scans(self, start):
        if self.last_scan_start is not None and start - self.last_scan_start > 1.5 * SCAN_TIME:
            self.missed_scans += round((start - self.last_scan_start) / SCAN_TIME) - 1
            self.warn(f'{self.missed_scans} LiDAR scans missed so far. '
                      'Did the driver start after "source scripts/env.sh"?')
        self.last_scan_start = start


def odometry_message(stamp, x, y, yaw, frame='odom', variance=POSE_VARIANCE):
    msg = Odometry()
    msg.header.stamp = stamp.to_msg()
    msg.header.frame_id, msg.child_frame_id = frame, 'base_link'
    msg.pose.pose.position.x, msg.pose.pose.position.y = float(x), float(y)
    msg.pose.pose.orientation.z = math.sin(yaw / 2)
    msg.pose.pose.orientation.w = math.cos(yaw / 2)
    msg.pose.covariance = covariance(variance)
    return msg


def transform_message(stamp, parent, child, x, y, yaw):
    msg = TransformStamped()
    msg.header.stamp = stamp.to_msg()
    msg.header.frame_id, msg.child_frame_id = parent, child
    msg.transform.translation.x, msg.transform.translation.y = float(x), float(y)
    msg.transform.rotation.z, msg.transform.rotation.w = math.sin(yaw / 2), math.cos(yaw / 2)
    return msg


def covariance(variance):
    """Build a 6x6 planar covariance matrix; z, roll, and pitch are set to 1e6 (unmeasured)."""
    x, y, yaw = variance
    return np.diag([x, y, 1e6, 1e6, 1e6, yaw]).ravel()


def seconds(stamp):
    return stamp.sec + stamp.nanosec * 1e-9


def quat_to_yaw(q):
    """Return the yaw angle (radians) of a quaternion."""
    return math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))


def transform_to_matrix(transform):
    """Convert a geometry_msgs Transform to a 4x4 matrix."""
    q, t = transform.rotation, transform.translation
    x, y, z, w = q.x, q.y, q.z, q.w
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w), t.x],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w), t.y],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y), t.z],
        [0, 0, 0, 1]])


def main():
    rclpy.init()
    node = LidarOdometryNode()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
