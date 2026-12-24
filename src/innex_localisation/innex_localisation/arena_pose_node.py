"""
Publish /odometry/global, the rover's place in the arena, from LiDAR odometry and an AprilTag.

LiDAR odometry knows how the rover has moved since it started, but not where it started. Each good
sighting of the tag gives one estimate of that start. The node uses the middle of the last 30, so
one bad sighting has no effect. Between sightings, LiDAR odometry carries the position.
"""

from collections import deque
import math

from apriltag_msgs.msg import AprilTagDetectionArray
from geometry_msgs.msg import TransformStamped
from innex_localisation.lidar_odometry import flat_pose, x_y_yaw
from innex_localisation.lidar_odometry_node import matrix, seconds, yaw_of
from nav_msgs.msg import Odometry
import numpy as np
import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.time import Time
from tf2_msgs.msg import TFMessage
from tf2_ros import Buffer, TransformBroadcaster, TransformException, TransformListener

# Which sightings to believe.
MIN_MARGIN = 40.0  # apriltag's decision margin. A lower one is a blurred or badly lit tag.
NEAREST, FARTHEST = 0.4, 6.0  # m from the camera. Outside this the tag is cut off or too small.
MIN_SIGHTINGS = 3  # Before this many agree, there is no position to publish.
KEEP_SIGHTINGS = 30  # About 4 s of them. More resists bad ones better but corrects drift later.
KEEP_ODOMETRY = 300  # poses, 30 s at 10 Hz. Far longer than a camera image takes to arrive.


class ArenaPoseNode(Node):

    def __init__(self):
        # The settings have no defaults, so the node stops if config/arena_pose.yaml is missing.
        super().__init__('arena_pose_node', automatically_declare_parameters_from_overrides=True)
        self.tag_id = self.get_parameter('tag_id').value
        self.tag_frame = self.get_parameter('tag_frame').value
        x, y, z = self.get_parameter('tag_position').value
        facing = math.radians(self.get_parameter('tag_facing').value)
        self.publish_tf = self.get_parameter('publish_tf').value

        # apriltag_ros points the tag's z axis out of the printed side and its y axis up.
        cos, sin = math.cos(facing), math.sin(facing)
        self.map_from_tag = np.array([
            [-sin, 0, cos, x], [cos, 0, sin, y], [0, 1, 0, z], [0, 0, 0, 1]])

        self.tag_ok = False
        self.odometry = deque(maxlen=KEEP_ODOMETRY)  # time, x, y, yaw without jumps at 180 degrees
        self.waiting = deque(maxlen=KEEP_SIGHTINGS)  # sightings newer than the latest odometry
        self.map_from_odom = deque(maxlen=KEEP_SIGHTINGS)  # one estimate from each sighting

        self.pub = self.create_publisher(Odometry, '/odometry/global', 10)
        self.tf_broadcaster = TransformBroadcaster(self)
        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(self.tf_buffer, self)
        self.create_subscription(TFMessage, '/tf', self.on_tf, 50)
        self.create_subscription(
            AprilTagDetectionArray, '/oak_front/apriltag/detections', self.on_tags, 10)
        self.create_subscription(Odometry, '/lidar/odom', self.on_odometry, 50)

    def on_tags(self, msg):
        self.tag_ok = any(
            tag.id == self.tag_id and tag.hamming == 0 and tag.decision_margin >= MIN_MARGIN
            for tag in msg.detections)

    def on_tf(self, msg):
        for tag in msg.transforms:
            if tag.child_frame_id != self.tag_frame or not self.tag_ok:
                continue
            camera_from_tag = matrix(tag.transform)
            if not NEAREST <= np.linalg.norm(camera_from_tag[:3, 3]) <= FARTHEST:
                continue
            try:
                camera_from_base = matrix(self.tf_buffer.lookup_transform(
                    tag.header.frame_id, 'base_link', Time()).transform)
            except TransformException as error:
                self.get_logger().warning(
                    f'Waiting for the camera mount transform: {error}', throttle_duration_sec=5.0)
                continue
            map_from_base = self.map_from_tag @ np.linalg.inv(camera_from_tag) @ camera_from_base
            self.waiting.append((seconds(tag.header.stamp), x_y_yaw(map_from_base)))
        self.use_sightings()

    def on_odometry(self, msg):
        position = msg.pose.pose.position
        yaw = yaw_of(msg.pose.pose.orientation)
        if self.odometry:
            last = self.odometry[-1][3]
            yaw = last + math.remainder(yaw - last, 2 * math.pi)
        self.odometry.append((seconds(msg.header.stamp), position.x, position.y, yaw))
        self.use_sightings()
        if len(self.map_from_odom) < MIN_SIGHTINGS:
            return

        # Take the middle of where each sighting puts the rover now, and not the middle of where
        # each puts the start: far from the start, a small heading error moves the rover a lot.
        odom_from_base = flat_pose(position.x, position.y, yaw)
        x, y, yaw = middle([x_y_yaw(start @ odom_from_base) for start in self.map_from_odom])

        out = Odometry()
        out.header.stamp = msg.header.stamp
        out.header.frame_id, out.child_frame_id = 'map', 'base_link'
        out.pose.pose.position.x, out.pose.pose.position.y = x, y
        out.pose.pose.orientation.z = math.sin(yaw / 2)
        out.pose.pose.orientation.w = math.cos(yaw / 2)
        out.twist = msg.twist
        self.pub.publish(out)

        if self.publish_tf:
            x, y, yaw = x_y_yaw(flat_pose(x, y, yaw) @ np.linalg.inv(odom_from_base))
            tf = TransformStamped()
            tf.header.stamp = msg.header.stamp
            tf.header.frame_id, tf.child_frame_id = 'map', msg.header.frame_id
            tf.transform.translation.x, tf.transform.translation.y = x, y
            tf.transform.rotation.z, tf.transform.rotation.w = math.sin(yaw / 2), math.cos(yaw / 2)
            self.tf_broadcaster.sendTransform(tf)

    def use_sightings(self):
        """Compare each sighting with where LiDAR odometry had the rover at that moment."""
        while self.waiting and self.odometry and self.waiting[0][0] <= self.odometry[-1][0]:
            time, map_from_base = self.waiting.popleft()
            times, x, y, yaw = np.array(self.odometry).T
            if time < times[0]:
                continue
            odom_from_base = flat_pose(
                np.interp(time, times, x), np.interp(time, times, y), np.interp(time, times, yaw))
            self.map_from_odom.append(flat_pose(*map_from_base) @ np.linalg.inv(odom_from_base))


def middle(poses):
    """Return the median x, y and yaw."""
    x, y, yaw = np.array(poses).T
    # Measure headings from the newest, so that 179 and -179 degrees count as close.
    turn = (yaw - yaw[-1] + math.pi) % (2 * math.pi) - math.pi
    return float(np.median(x)), float(np.median(y)), float(yaw[-1] + np.median(turn))


def main():
    rclpy.init()
    node = ArenaPoseNode()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
