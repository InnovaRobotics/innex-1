"""
Publish /lidar/odom from the Ouster's clouds, its gyro and the wheels.

The maths is in lidar_odometry.py. This file turns ROS messages into numbers and back.
"""

import math
import time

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
from tf2_ros import Buffer, TransformException, TransformListener

WARN_EVERY = 5.0  # s between repeats of the same warning
VARIANCE = (2.5e-4, 2.5e-4, 1.5e-4)  # of x, y and yaw: 1.6 cm, 1.6 cm and 0.7 degrees, squared


class LidarOdometryNode(Node):

    def __init__(self):
        super().__init__('lidar_odometry_node')
        self.odometry = None  # made when the first cloud says which frame it is in
        self.last_start = None
        self.missed = 0
        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(self.tf_buffer, self)

        self.odom_pub = self.create_publisher(Odometry, '/lidar/odom', 10)
        self.ms_pub = self.create_publisher(Float64, '/lidar/odom_ms', 10)  # time spent on a scan
        # The Ouster driver sends best effort, so a reliable subscriber would receive nothing.
        self.create_subscription(Imu, '/ouster/imu', self.on_gyro, qos_profile_sensor_data)
        self.create_subscription(Odometry, '/wheel/odom', self.on_wheels, 10)
        self.create_subscription(
            PointCloud2, '/ouster/points', self.on_cloud, qos_profile_sensor_data)

    def warn(self, text):
        self.get_logger().warning(text, throttle_duration_sec=WARN_EVERY)

    def on_gyro(self, msg):
        if self.odometry:  # The Ouster is mounted level, so its z axis is the rover's.
            self.odometry.add_gyro(seconds(msg.header.stamp), msg.angular_velocity.z)

    def on_wheels(self, msg):
        if self.odometry:
            position = msg.pose.pose.position
            self.odometry.add_wheels(seconds(msg.header.stamp), position.x, position.y,
                                     yaw_of(msg.pose.pose.orientation))

    def on_cloud(self, msg):
        began = time.perf_counter()
        if self.odometry is None:
            # Use the frame the cloud names. The driver uses os_lidar and the simulator os_sensor.
            try:
                mount = self.tf_buffer.lookup_transform(
                    'base_link', msg.header.frame_id, Time())
            except TransformException as error:
                self.warn(f'Waiting for the LiDAR mount transform: {error}')
                return
            self.tf_listener.unregister()  # The mount never moves, so stop reading /tf.
            self.odometry = LidarOdometry(matrix(mount.transform))

        start = seconds(msg.header.stamp)
        if self.last_start is not None and start - self.last_start > 1.5 * SCAN_TIME:
            self.missed += round((start - self.last_start) / SCAN_TIME) - 1
            self.warn(f'{self.missed} LiDAR scans missed so far. '
                      'Did the driver start after "source scripts/env.sh"?')
        self.last_start = start

        # The first scan starts the map, and every later scan is matched to it. So its smear must
        # be undone, and that needs the gyro for the whole scan.
        if self.odometry.last_time is None and not self.odometry.turned.covers(start):
            self.warn('Waiting for the gyro before starting the map.')
            return

        points = read_points(msg)
        xyz = structured_to_unstructured(points[['x', 'y', 'z']])
        # The driver times each point, in nanoseconds after the stamp. The simulator does not.
        point_times = points['t'] * 1e-9 if 't' in points.dtype.names else None
        pose = self.odometry.add_scan(start, xyz, point_times)
        if pose is None:
            self.warn('Skipped a scan with too few usable points, or out of order.')
            return

        stamp = Time.from_msg(msg.header.stamp)
        if point_times is not None:
            stamp += Duration(seconds=SCAN_TIME)  # The pose is for the end of the scan.
        self.odom_pub.publish(odometry_message(stamp, *pose))
        self.ms_pub.publish(Float64(data=(time.perf_counter() - began) * 1e3))


def odometry_message(stamp, x, y, yaw, frame='odom', variance=VARIANCE):
    msg = Odometry()
    msg.header.stamp = stamp.to_msg()
    msg.header.frame_id, msg.child_frame_id = frame, 'base_link'
    msg.pose.pose.position.x, msg.pose.pose.position.y = float(x), float(y)
    msg.pose.pose.orientation.z = math.sin(yaw / 2)
    msg.pose.pose.orientation.w = math.cos(yaw / 2)
    # In the order x, y, z, roll, pitch, yaw. Height, roll and pitch are not measured.
    msg.pose.covariance = np.diag([*variance[:2], 1e6, 1e6, 1e6, variance[2]]).ravel()
    return msg


def seconds(stamp):
    return stamp.sec + stamp.nanosec * 1e-9


def yaw_of(q):
    """Return the heading of a quaternion, in radians."""
    return math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))


def matrix(transform):
    """Turn a geometry_msgs Transform into a 4 x 4 matrix."""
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
