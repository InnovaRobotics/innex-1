"""Check the arena position with made-up sightings of the tag board, sent over real topics."""

import math
from pathlib import Path
import time

from apriltag_msgs.msg import AprilTagDetection, AprilTagDetectionArray
from geometry_msgs.msg import TransformStamped
from innex_localisation.arena_pose_node import ArenaPoseNode, median_pose
from innex_localisation.lidar_odometry_node import odometry_message, quat_to_yaw
from nav_msgs.msg import Odometry
import numpy as np
import pytest
import rclpy
from rclpy.executors import SingleThreadedExecutor
from rclpy.time import Time
from tf2_msgs.msg import TFMessage
from tf2_ros import StaticTransformBroadcaster

CONFIG = Path(__file__).resolve().parents[1] / 'config' / 'arena_pose.yaml'
FRONT_CAMERA = 'oak_front_rgb_camera_optical_frame'
REAR_CAMERA = 'oak_rear_rgb_camera_optical_frame'

# The board looks along +x and the rover faces it, 2 m away. Front camera is 0.5 m ahead of
# base_link; rear camera is 0.5 m behind base_link looking backwards (-x).
TAG = '[1.0, 2.0, 0.5]'
ROVER = pytest.approx((3.0, 2.0, math.pi))
TAG_AHEAD = 1.5
OFFSETS = {
    0: (-0.165, 0.165),
    1: (0.165, 0.165),
    2: (-0.165, -0.165),
    3: (0.165, -0.165),
}


def rot_to_quat(rot):
    """Convert a 3x3 rotation matrix to (x, y, z, w) quaternion."""
    trace = rot[0, 0] + rot[1, 1] + rot[2, 2]
    if trace > 0:
        s = 0.5 / math.sqrt(trace + 1.0)
        return ((rot[2, 1] - rot[1, 2]) * s, (rot[0, 2] - rot[2, 0]) * s,
                (rot[1, 0] - rot[0, 1]) * s, 0.25 / s)
    if rot[0, 0] > rot[1, 1] and rot[0, 0] > rot[2, 2]:
        s = 2.0 * math.sqrt(1.0 + rot[0, 0] - rot[1, 1] - rot[2, 2])
        return (0.25 * s, (rot[0, 1] + rot[1, 0]) / s,
                (rot[0, 2] + rot[2, 0]) / s, (rot[2, 1] - rot[1, 2]) / s)
    if rot[1, 1] > rot[2, 2]:
        s = 2.0 * math.sqrt(1.0 + rot[1, 1] - rot[0, 0] - rot[2, 2])
        return ((rot[0, 1] + rot[1, 0]) / s, 0.25 * s,
                (rot[1, 2] + rot[2, 1]) / s, (rot[0, 2] - rot[2, 0]) / s)
    s = 2.0 * math.sqrt(1.0 + rot[2, 2] - rot[0, 0] - rot[1, 1])
    return ((rot[0, 2] + rot[2, 0]) / s, (rot[1, 2] + rot[2, 1]) / s,
            0.25 * s, (rot[1, 0] - rot[0, 1]) / s)


class Arena:
    """Runs the node, and stands in for both cameras, the tag detectors and LiDAR odometry."""

    def __init__(self):
        rclpy.init(args=['--ros-args', '--params-file', str(CONFIG),
                         '-p', f'tag_position:={TAG}', '-p', 'tag_facing:=0.0'])
        self.node, self.helper = ArenaPoseNode(), rclpy.create_node('helper')
        self.executor = SingleThreadedExecutor()
        self.executor.add_node(self.node)
        self.executor.add_node(self.helper)
        self.tf_pub = self.helper.create_publisher(TFMessage, '/tf', 10)
        self.front_tags_pub = self.helper.create_publisher(
            AprilTagDetectionArray, '/oak_front/apriltag/detections', 10)
        self.rear_tags_pub = self.helper.create_publisher(
            AprilTagDetectionArray, '/oak_rear/apriltag/detections', 10)
        self.odom_pub = self.helper.create_publisher(Odometry, '/lidar/odom', 10)
        self.published, self.transforms = [], []
        self.helper.create_subscription(
            Odometry, '/odometry/global', self.published.append, 10)
        self.helper.create_subscription(TFMessage, '/tf', self.on_tf, 10)

        front_mount = transform('base_link', FRONT_CAMERA, 0.0, (0.5, 0.0, 0.5))
        turn = front_mount.transform.rotation  # z forwards (+x) and y down (-z)
        turn.x, turn.y, turn.z, turn.w = -0.5, 0.5, -0.5, 0.5

        rear_mount = transform('base_link', REAR_CAMERA, 0.0, (-0.5, 0.0, 0.5))
        rturn = rear_mount.transform.rotation  # z backwards (-x) and y down (-z)
        rturn.x, rturn.y, rturn.z, rturn.w = 0.5, 0.5, -0.5, -0.5

        self.static_broadcaster = StaticTransformBroadcaster(self.helper)
        self.static_broadcaster.sendTransform([front_mount, rear_mount])
        while not self.connected():
            self.run()

    def restart_odometry(self):
        self.helper.destroy_publisher(self.odom_pub)
        self.odom_pub = self.helper.create_publisher(Odometry, '/lidar/odom', 10)
        while not self.connected():
            self.run()

    def connected(self):
        return (self.tf_pub.get_subscription_count() > 1  # the helper listens to /tf as well
                and self.front_tags_pub.get_subscription_count()
                and self.rear_tags_pub.get_subscription_count()
                and self.odom_pub.get_subscription_count()
                and self.node.global_odom_pub.get_subscription_count()
                and self.node.tf_buffer.can_transform('base_link', FRONT_CAMERA, Time())
                and self.node.tf_buffer.can_transform('base_link', REAR_CAMERA, Time()))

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

    def see_board(self, t, tag_ids=(0,), ahead=TAG_AHEAD, margin=80.0, hamming=0,
                  node_busy=False, camera='front', publish_tf=True):
        """Send one camera image with one or more face-on board tags."""
        cam_frame = FRONT_CAMERA if camera == 'front' else REAR_CAMERA
        pub = self.front_tags_pub if camera == 'front' else self.rear_tags_pub
        suffix = '_front' if camera == 'front' else '_rear'
        stamp = Time(seconds=t).to_msg()
        tags = AprilTagDetectionArray()
        tags.header.stamp, tags.header.frame_id = stamp, cam_frame
        tags.detections = [
            AprilTagDetection(id=tid, hamming=hamming, decision_margin=margin)
            for tid in tag_ids]
        pub.publish(tags)
        if not node_busy:
            self.run()
        if publish_tf:
            tfs = []
            for tid in tag_ids:
                dx_right, dy_up = OFFSETS.get(tid, (0.0, 0.0))
                tf = transform(
                    cam_frame, f'beacon_tag_{tid}{suffix}', t, (dx_right, -dy_up, ahead))
                tf.transform.rotation.x, tf.transform.rotation.w = 1.0, 0.0
                tfs.append(tf)
            self.tf_pub.publish(TFMessage(transforms=tfs))
        if node_busy:
            time.sleep(0.05)
        self.run()

    def see_tag(self, t, ahead=TAG_AHEAD, margin=80.0, tag_id=0, hamming=0,
                node_busy=False, camera='front'):
        """Send one camera image containing a single tag sighting."""
        self.see_board(
            t, tag_ids=(tag_id,), ahead=ahead, margin=margin, hamming=hamming,
            node_busy=node_busy, camera=camera)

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
    return position.x, position.y, quat_to_yaw(msg.pose.pose.orientation) % (2 * math.pi)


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


def test_one_four_tag_image_does_not_publish_global_pose(arena):
    """Four tags in one image count as one sighting, so three distinct images are required."""
    arena.see_board(1.0, tag_ids=(0, 1, 2, 3))
    arena.move(1.0)
    assert arena.published == []
    arena.see_board(1.1, tag_ids=(0, 1, 2, 3))
    arena.move(1.1)
    assert arena.published == []
    arena.see_board(1.2, tag_ids=(0, 1, 2, 3))
    arena.move(1.2)
    assert place(arena.published[-1]) == ROVER


def test_multi_tag_offsets_recover_same_rover_pose(arena):
    """Sightings of all four 2x2 board tags agree on the exact same rover pose."""
    for t, tag_id in ((1.0, 0), (1.1, 1), (1.2, 2), (1.3, 3)):
        arena.see_tag(t, tag_id=tag_id)
        arena.move(t)
    assert place(arena.published[-1]) == ROVER


def test_rear_camera_sightings_localise_rover_facing_away(arena):
    """When facing +x away from the board, the rear camera sees it 1.5 m behind base_link."""
    for t, tag_id in ((1.0, 0), (1.1, 1), (1.2, 2)):
        arena.see_tag(t, ahead=TAG_AHEAD, tag_id=tag_id, camera='rear')
        arena.move(t)
    assert place(arena.published[-1]) == pytest.approx((3.0, 2.0, 0.0))


def test_missing_front_transform_does_not_block_rear_camera(arena):
    """A stalled front detection whose TF never arrives cannot block rear camera updates."""
    arena.see_board(1.0, tag_ids=(0,), camera='front', publish_tf=False)
    for t in (1.1, 1.2, 1.3):
        arena.see_tag(t, ahead=TAG_AHEAD, tag_id=0, camera='rear')
        arena.move(t)
    assert place(arena.published[-1]) == pytest.approx((3.0, 2.0, 0.0))


def test_accepts_long_range_multi_tag_sightings_across_full_arena(arena):
    """Multi-tag sightings with horizontal span work up to 8.5 m; vertical-only capped at 4 m."""
    # Single tag or vertical-only pair (0 and 2) at 7.5 m cannot resolve a horizontal flip.
    for t in (1.0, 1.1, 1.2):
        arena.see_board(t, tag_ids=(0, 2), ahead=7.5)
        arena.move(t)
    assert arena.published == []

    # Three distinct images with horizontal siblings (0 and 1) at 7.5 m succeed.
    for t in (2.0, 2.1, 2.2):
        arena.see_board(t, tag_ids=(0, 1), ahead=7.5)
        arena.move(t)
    assert place(arena.published[-1]) == pytest.approx((9.0, 2.0, math.pi))


def test_rejects_oblique_four_tag_pnp_mirror_flip(arena):
    """An oblique 50 deg mirror flip passes view-angle and vertical checks, yet is rejected."""
    # True board at 5.5 m tilted 50 deg around camera y: tag +z tilts 50 deg from -cam_z.
    angle = math.radians(50.0)
    ca, sa = math.cos(angle), math.sin(angle)
    # True rotation: Rx(180) @ Ry(50) -> tag +z = (-sin 50, 0, -cos 50) (view angle 50 deg <= 68).
    r_true = np.array([[ca, 0.0, -sa], [0.0, -1.0, 0.0], [-sa, 0.0, -ca]])
    # Mirror-flipped rotation: Rx(180) @ Ry(-50) -> same 50 deg view angle & same vertical axis!
    r_flip = np.array([[ca, 0.0, sa], [0.0, -1.0, 0.0], [sa, 0.0, -ca]])
    q_flip = rot_to_quat(r_flip)
    board_centre = np.array([0.0, 0.0, 5.5])

    for t in (1.0, 1.1, 1.2):
        stamp = Time(seconds=t).to_msg()
        tags = AprilTagDetectionArray()
        tags.header.stamp, tags.header.frame_id = stamp, FRONT_CAMERA
        tags.detections = [
            AprilTagDetection(id=tid, hamming=0, decision_margin=80.0) for tid in (0, 1, 2, 3)]
        arena.front_tags_pub.publish(tags)
        arena.run()
        tfs = []
        for tid in (0, 1, 2, 3):
            dx, dy = OFFSETS[tid]
            # Tag centres are at their true 3D positions; each tag's PnP rotation is flipped.
            pos = board_centre + r_true @ np.array([dx, dy, 0.0])
            tf = transform(FRONT_CAMERA, f'beacon_tag_{tid}_front', t, tuple(pos))
            tf.transform.rotation.x, tf.transform.rotation.y = q_flip[0], q_flip[1]
            tf.transform.rotation.z, tf.transform.rotation.w = q_flip[2], q_flip[3]
            tfs.append(tf)
        arena.tf_pub.publish(TFMessage(transforms=tfs))
        arena.run()
        arena.move(t)
    assert arena.published == []


def test_two_bad_sightings_in_five_have_no_effect(arena):
    for t, ahead in ((1.0, 1.5), (1.1, 3.0), (1.2, 1.5), (1.3, 3.5), (1.4, 1.5)):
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
    {'margin': 39.0}, {'hamming': 1}, {'tag_id': 99}, {'ahead': 0.3}, {'ahead': 4.1}])
def test_ignores_a_poor_sighting(arena, poor):
    for t in (1.0, 1.1, 1.2, 1.3):
        arena.see_tag(t, **poor)
        arena.move(t)
    assert arena.published == []


def test_ignores_grazing_angle_sighting(arena):
    """Sightings past 68 degrees off the board normal are rejected to protect PnP yaw."""
    for t in (1.0, 1.1, 1.2, 1.3):
        stamp = Time(seconds=t).to_msg()
        tags = AprilTagDetectionArray()
        tags.header.stamp, tags.header.frame_id = stamp, FRONT_CAMERA
        tags.detections = [AprilTagDetection(id=0, hamming=0, decision_margin=80.0)]
        arena.front_tags_pub.publish(tags)
        arena.run()
        half = math.radians(75.0) / 2.0
        tag = transform(FRONT_CAMERA, 'beacon_tag_0_front', t, (0.0, 0.0, TAG_AHEAD))
        tag.transform.rotation.x = math.cos(half)
        tag.transform.rotation.z = math.sin(half)
        tag.transform.rotation.w = 0.0
        arena.tf_pub.publish(TFMessage(transforms=[tag]))
        arena.run()
        arena.move(t)
    assert arena.published == []


def test_handles_unsupported_none_sequence_number(arena):
    """Transports that report publication_sequence_number=None must not crash on_odometry."""
    msg = odometry_message(Time(seconds=1.0), 0.0, 0.0, 0.0)
    arena.node.on_odometry(msg, {'publication_sequence_number': None})
    assert len(arena.node.odom_history) == 1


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


def test_publishes_map_to_odom(arena):
    for t in (1.0, 1.1, 1.2):
        arena.see_tag(t, ahead=TAG_AHEAD - 0.4)
        arena.move(t, x=0.4)
    tf = arena.transforms[-1]
    assert (tf.header.frame_id, tf.child_frame_id) == ('map', 'odom')
    # Odometry started at x = 3 facing back along x, and has driven 0.4 m since.
    assert (tf.transform.translation.x, tf.transform.translation.y) == pytest.approx((3, 2))
    assert abs(quat_to_yaw(tf.transform.rotation)) == pytest.approx(math.pi)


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
