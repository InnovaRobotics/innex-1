"""Check the arena position with made-up sightings of the tag, sent over real topics."""

import math
from pathlib import Path
import time

from apriltag_msgs.msg import AprilTagDetection, AprilTagDetectionArray
from geometry_msgs.msg import TransformStamped
from innex_localisation.arena_pose_node import ArenaPoseNode, median_pose
from innex_localisation.lidar_odometry_node import odometry_message, yaw_of
from nav_msgs.msg import Odometry
import pytest
import rclpy
from rclpy.executors import SingleThreadedExecutor
from rclpy.time import Time
from tf2_msgs.msg import TFMessage
from tf2_ros import StaticTransformBroadcaster

CONFIG = Path(__file__).resolve().parents[1] / 'config' / 'arena_pose.yaml'
CAMERA = 'oak_front_rgb_camera_optical_frame'

# The tag is at x = 1, y = 2 and looks along x. The rover looks straight back at it, from x = 3 m.
# Its camera is level with the tag and 0.5 m ahead of base_link, so the tag is 1.5 m from it.
TAG = '[1.0, 2.0, 0.5]'
ROVER = pytest.approx((3.0, 2.0, math.pi))
TAG_AHEAD = 1.5


class Arena:
    """Runs the node, and stands in for the camera, the tag detector and LiDAR odometry."""

    def __init__(self, *settings):
        overrides = [word for setting in settings for word in ('-p', setting)]
        rclpy.init(args=['--ros-args', '--params-file', str(CONFIG),
                         '-p', f'tag_position:={TAG}', '-p', 'tag_facing:=0.0', *overrides])
        self.node, self.helper = ArenaPoseNode(), rclpy.create_node('helper')
        self.executor = SingleThreadedExecutor()
        self.executor.add_node(self.node)
        self.executor.add_node(self.helper)
        self.tf_pub = self.helper.create_publisher(TFMessage, '/tf', 10)
        self.tags_pub = self.helper.create_publisher(
            AprilTagDetectionArray, '/oak_front/apriltag/detections', 10)
        self.odom_pub = self.helper.create_publisher(Odometry, '/lidar/odom', 10)
        self.published, self.transforms = [], []
        self.helper.create_subscription(
            Odometry, '/odometry/global', self.published.append, 10)
        self.helper.create_subscription(TFMessage, '/tf', self.on_tf, 10)

        mount = transform('base_link', CAMERA, 0.0, (0.5, 0.0, 0.5))
        turn = mount.transform.rotation  # z forwards and y down, as camera frames are
        turn.x, turn.y, turn.z, turn.w = -0.5, 0.5, -0.5, 0.5
        self.static_broadcaster = StaticTransformBroadcaster(self.helper)
        self.static_broadcaster.sendTransform(mount)
        while not self.connected():
            self.run()

    def restart_odometry(self):
        self.helper.destroy_publisher(self.odom_pub)
        self.odom_pub = self.helper.create_publisher(Odometry, '/lidar/odom', 10)
        while not self.connected():
            self.run()

    def connected(self):
        return (self.tf_pub.get_subscription_count() > 1  # the helper listens to /tf as well
                and self.tags_pub.get_subscription_count()
                and self.odom_pub.get_subscription_count()
                and self.node.pub.get_subscription_count()
                and self.node.tf_buffer.can_transform('base_link', CAMERA, Time()))

    def close(self):
        self.executor.shutdown()
        self.node.destroy_node()
        self.helper.destroy_node()
        rclpy.shutdown()

    def on_tf(self, msg):
        self.transforms += [tf for tf in msg.transforms if tf.header.frame_id == 'map']

    def run(self, seconds=0.05):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.executor.spin_once(timeout_sec=0.01)

    def see_tag(self, t, ahead=TAG_AHEAD, margin=80.0, tag_id=0, hamming=0, node_busy=False):
        """Send one camera image's result, in the order apriltag_ros does: detections, then TF."""
        stamp = Time(seconds=t).to_msg()
        tags = AprilTagDetectionArray()
        tags.header.stamp, tags.header.frame_id = stamp, CAMERA
        tags.detections = [
            AprilTagDetection(id=tag_id, hamming=hamming, decision_margin=margin)]
        self.tags_pub.publish(tags)
        if not node_busy:
            self.run()
        tag = transform(CAMERA, 'beacon_tag_front', t, (0.0, 0.0, ahead))
        tag.transform.rotation.x, tag.transform.rotation.w = 1.0, 0.0  # looking at the camera
        self.tf_pub.publish(TFMessage(transforms=[tag]))
        if node_busy:
            time.sleep(0.05)  # Both messages are now waiting when the node next looks.
        self.run()

    def move(self, t, x=0.0):
        self.odom_pub.publish(odometry_message(Time(seconds=t), x, 0.0, 0.0))
        self.run()


@pytest.fixture
def arena():
    arena = Arena()
    yield arena
    arena.close()


def transform(parent, child, t, position):
    tf = TransformStamped()
    tf.header.stamp = Time(seconds=t).to_msg()
    tf.header.frame_id, tf.child_frame_id = parent, child
    move = tf.transform.translation
    move.x, move.y, move.z = position
    return tf


def place(msg):
    position = msg.pose.pose.position
    return position.x, position.y, yaw_of(msg.pose.pose.orientation) % (2 * math.pi)


def test_publishes_the_arena_position_after_three_sightings(arena):
    for t in (1.0, 1.1):
        arena.see_tag(t)
        arena.move(t)
    assert arena.published == []
    arena.see_tag(1.2)
    arena.move(1.2)
    assert place(arena.published[-1]) == ROVER
    assert arena.published[-1].header.frame_id == 'map'
    assert arena.published[-1].child_frame_id == 'base_link'
    assert arena.transforms == []  # publish_tf is off


def test_two_bad_sightings_in_five_have_no_effect(arena):
    for t, ahead in ((1.0, 1.5), (1.1, 3.0), (1.2, 1.5), (1.3, 4.0), (1.4, 1.5)):
        arena.see_tag(t, ahead)
        arena.move(t)
    assert place(arena.published[-1]) == ROVER


def test_places_a_late_sighting_where_the_rover_was_when_it_was_taken(arena):
    """The rover drives at 1 m/s. Each image comes from halfway between two odometry poses."""
    for t in (1.0, 1.1, 1.2, 1.3):
        arena.move(t, x=t - 1)
    for t in (1.05, 1.15, 1.25):
        arena.see_tag(t, ahead=TAG_AHEAD - (t - 1))
    arena.move(1.4, x=0.4)
    assert place(arena.published[-1]) == pytest.approx((2.6, 2.0, math.pi))


@pytest.mark.parametrize('poor', [
    {'margin': 39.0}, {'hamming': 1}, {'tag_id': 1}, {'ahead': 0.3}, {'ahead': 6.1}])
def test_ignores_a_poor_sighting(arena, poor):
    for t in (1.0, 1.1, 1.2, 1.3):
        arena.see_tag(t, **poor)
        arena.move(t)
    assert arena.published == []


def test_judges_each_sighting_by_its_own_detection(arena):
    """When the node is busy, a detection and its transform wait together and can swap places."""
    for t, margin in ((1.0, 80.0), (1.1, 80.0), (1.2, 10.0)):
        arena.see_tag(t, margin=margin, node_busy=True)
        arena.move(t)
    assert arena.published == []  # The third sighting was poor.
    arena.see_tag(1.3, node_busy=True)
    arena.move(1.3)
    assert place(arena.published[-1]) == ROVER


def test_starts_again_when_lidar_odometry_restarts(arena):
    """The rover drives 1 m, then LiDAR odometry restarts and calls that new place zero."""
    for t in (1.0, 1.1, 1.2, 1.3):
        arena.see_tag(t)
        arena.move(t)
    arena.move(2.3, x=1.0)
    assert place(arena.published[-1]) == pytest.approx((2.0, 2.0, math.pi))
    arena.published.clear()

    arena.restart_odometry()
    arena.move(5.0)
    assert arena.published == []  # The old sightings would put the rover back at x = 3.
    for t in (5.1, 5.2, 5.3):
        assert arena.published == []
        arena.see_tag(t, ahead=TAG_AHEAD - 1)
        arena.move(t)
    assert place(arena.published[-1]) == pytest.approx((2.0, 2.0, math.pi))


def test_can_publish_map_to_odom():
    arena = Arena('publish_tf:=true')
    try:
        for t in (1.0, 1.1, 1.2):
            arena.see_tag(t, ahead=TAG_AHEAD - 0.4)
            arena.move(t, x=0.4)
        tf = arena.transforms[-1]
        assert (tf.header.frame_id, tf.child_frame_id) == ('map', 'odom')
        # Odometry started at x = 3 facing back along x, and has driven 0.4 m since.
        assert (tf.transform.translation.x, tf.transform.translation.y) == pytest.approx((3, 2))
        assert abs(yaw_of(tf.transform.rotation)) == pytest.approx(math.pi)
    finally:
        arena.close()


def test_median_of_headings_either_side_of_180_degrees():
    (_, _, yaw), (_, _, spread) = median_pose(
        [(0, 0, math.radians(a)) for a in (178, -178, 179, -179, 180)])
    assert abs(math.degrees(yaw)) % 360 == pytest.approx(180)
    assert math.degrees(math.sqrt(spread)) < 2


def test_covariance_is_never_zero_and_grows_when_sightings_disagree(arena):
    for t in (1.0, 1.1, 1.2):
        arena.see_tag(t)
        arena.move(t)
    agree = arena.published[-1].pose.covariance
    # x, y, z, roll, pitch and yaw. Zero would pass any readiness check.
    assert all(agree[i * 7] > 0 for i in range(6))
    assert min(agree[14], agree[21], agree[28]) >= 1e6  # not measured

    arena.see_tag(1.3, ahead=TAG_AHEAD + 0.5)
    arena.move(1.3)
    disagree = arena.published[-1].pose.covariance
    assert place(arena.published[-1]) == ROVER
    # Four values of x, one of them 0.5 m out, have a variance of 0.5 squared times 3/16.
    assert disagree[0] - agree[0] == pytest.approx(0.25 * 3 / 16)
