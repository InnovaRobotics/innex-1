"""Check how the LiDAR odometry node treats messages. No other process is needed."""

import fake_room
from geometry_msgs.msg import TransformStamped
from innex_localisation.lidar_odometry_node import LidarOdometryNode, odometry_message, seconds
import numpy as np
import pytest
import rclpy
from rclpy.time import Time
from sensor_msgs.msg import Imu, PointField
from sensor_msgs_py.point_cloud2 import create_cloud
from std_msgs.msg import Header


@pytest.fixture
def node():
    rclpy.init()
    node = LidarOdometryNode()
    node.published = []
    node.odom_pub.publish = node.published.append
    node.transforms = []
    node.tf_broadcaster.sendTransform = node.transforms.append
    yield node
    node.destroy_node()
    rclpy.shutdown()


def send_mount(node):
    """Mount the LiDAR as in the made-up room: turned half round, like os_lidar."""
    mount = TransformStamped()
    mount.header.frame_id, mount.child_frame_id = 'base_link', 'os_lidar'
    position = mount.transform.translation
    position.x, position.y, position.z = fake_room.MOUNT[:3, 3]
    mount.transform.rotation.z, mount.transform.rotation.w = 1.0, 0.0
    node.tf_buffer.set_transform_static(mount, 'test')


def send_gyro(node, start, end):
    for t in np.arange(start, end, 0.01):
        node.on_gyro(Imu(header=Header(stamp=Time(seconds=t).to_msg())))


def stand_still(t):
    return 0.0, 0.0, 0.0


def send_cloud(node, start, point_times=True, rover_at=stand_still):
    points, times = fake_room.scan(rover_at, start)
    fields = [PointField(name=name, offset=4 * i, datatype=PointField.FLOAT32, count=1)
              for i, name in enumerate('xyz')]
    columns = [('x', 'f4'), ('y', 'f4'), ('z', 'f4')]
    if point_times:
        fields.append(PointField(name='t', offset=12, datatype=PointField.UINT32, count=1))
        columns.append(('t', 'u4'))
    cloud = np.zeros(len(points), columns)
    cloud['x'], cloud['y'], cloud['z'] = points.T
    if point_times:
        cloud['t'] = times * 1e9
    header = Header(stamp=Time(seconds=start).to_msg(), frame_id='os_lidar')
    node.on_cloud(create_cloud(header, fields, cloud))


def stamps(node):
    return [seconds(msg.header.stamp) for msg in node.published]


def test_waits_for_the_gyro_to_cover_the_first_scan(node):
    """A first scan that keeps its smear makes a crooked map, and every later scan follows it."""
    send_mount(node)
    send_cloud(node, 1.0)
    send_gyro(node, 1.15, 1.2)
    send_cloud(node, 1.1)
    assert node.published == []
    send_gyro(node, 1.2, 1.3)
    send_cloud(node, 1.2)
    assert stamps(node) == pytest.approx([1.3])


def test_waits_for_the_mount_transform(node):
    send_cloud(node, 1.0)
    assert node.odometry is None
    send_mount(node)
    send_cloud(node, 1.1)
    assert node.odometry is not None


def test_stamps_the_pose_for_the_end_of_a_timed_scan_or_the_start_of_an_instant_one(node):
    send_mount(node)
    send_cloud(node, 1.0)
    send_gyro(node, 1.0, 1.4)
    send_cloud(node, 1.1, point_times=True)
    send_cloud(node, 1.3, point_times=False)
    assert stamps(node) == pytest.approx([1.2, 1.3])
    pose = node.published[-1]
    assert (pose.header.frame_id, pose.child_frame_id) == ('odom', 'base_link')
    assert pose.pose.pose.position.x == pytest.approx(0.0, abs=0.01)


def test_counts_missed_scans(node):
    send_mount(node)
    for start in (1.0, 1.1, 1.4, 1.6):
        send_cloud(node, start)
    assert node.missed_scans == 3


def test_publishes_the_movement_and_speed_that_nav2_reads(node):
    def rover_at(t):
        return max(0.0, 0.3 * (t - 1.1)), 0.0, 0.0

    send_mount(node)
    send_cloud(node, 0.9)
    send_gyro(node, 1.0, 1.4)
    for t in np.arange(1.0, 1.4, 0.01):
        node.on_wheels(odometry_message(Time(seconds=t), *rover_at(t)))
    for start in (1.0, 1.1, 1.2):
        send_cloud(node, start, rover_at=rover_at)
    odom, transform = node.published[-1], node.transforms[-1]
    assert (transform.header.frame_id, transform.child_frame_id) == ('odom', 'base_link')
    assert transform.header.stamp == odom.header.stamp
    assert transform.transform.translation.x == odom.pose.pose.position.x
    assert odom.pose.pose.position.x == pytest.approx(0.06, abs=0.002)
    assert odom.twist.twist.linear.x == pytest.approx(0.3, abs=0.02)
    assert odom.twist.twist.angular.z == pytest.approx(0.0, abs=0.02)
    assert odom.twist.covariance[0] > 0
