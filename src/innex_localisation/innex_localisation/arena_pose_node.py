"""Publish the rover's place in the arena, from LiDAR odometry and sightings of an AprilTag."""

from collections import deque
import math

from apriltag_msgs.msg import AprilTagDetectionArray
from geometry_msgs.msg import TransformStamped
from innex_localisation.lidar_odometry import flat_pose, x_y_yaw
from innex_localisation.lidar_odometry_node import (
    matrix, odometry_message, POSE_VARIANCE, seconds, yaw_of)
from nav_msgs.msg import Odometry
import numpy as np
import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.time import Time
from tf2_ros import Buffer, TransformBroadcaster, TransformException, TransformListener

MIN_DECISION_MARGIN = 40.0  # apriltag's own quality score
MIN_TAG_DISTANCE, MAX_TAG_DISTANCE = 0.4, 6.0  # metres from the camera
MIN_SIGHTINGS = 3
MAX_SIGHTINGS = 30  # about 4 seconds
MAX_ODOMETRY_POSES = 300  # 30 seconds


class ArenaPoseNode(Node):

    def __init__(self):
        super().__init__('arena_pose_node', automatically_declare_parameters_from_overrides=True)
        self.tag_id = self.get_parameter('tag_id').value
        self.tag_frame = self.get_parameter('tag_frame').value
        x, y, z = self.get_parameter('tag_position').value
        facing = math.radians(self.get_parameter('tag_facing').value)
        self.publish_tf = self.get_parameter('publish_tf').value

        # The tag's z axis points out of its printed side, and its y axis points up.
        cos, sin = math.cos(facing), math.sin(facing)
        self.map_from_tag = np.array([
            [-sin, 0, cos, x], [cos, 0, sin, y], [0, 1, 0, z], [0, 0, 0, 1]])

        self.odometry = deque(maxlen=MAX_ODOMETRY_POSES)  # time, x, y and yaw
        self.new_sightings = deque(maxlen=MAX_SIGHTINGS)
        self.map_from_odom = deque(maxlen=MAX_SIGHTINGS)  # one estimate from each sighting
        self.last_sequence_number = 0

        self.pub = self.create_publisher(Odometry, '/odometry/global', 10)
        self.tf_broadcaster = TransformBroadcaster(self)
        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(self.tf_buffer, self)
        self.create_subscription(
            AprilTagDetectionArray, '/oak_front/apriltag/detections', self.on_tags, 10)
        self.create_subscription(Odometry, '/lidar/odom', self.on_odometry, 50)

    def on_tags(self, msg):
        if any(tag.id == self.tag_id and tag.hamming == 0
               and tag.decision_margin >= MIN_DECISION_MARGIN for tag in msg.detections):
            self.new_sightings.append(msg.header)

    def on_odometry(self, msg, info):
        # ROS numbers each publisher's messages from 1, so the count only drops after a restart.
        sequence_number = info['publication_sequence_number']
        if sequence_number <= self.last_sequence_number:
            self.get_logger().warning('LiDAR odometry restarted. Waiting to see the tag again.')
            self.odometry.clear()
            self.map_from_odom.clear()
        self.last_sequence_number = sequence_number

        position = msg.pose.pose.position
        yaw = yaw_of(msg.pose.pose.orientation)
        if self.odometry:
            last_yaw = self.odometry[-1][3]
            yaw = last_yaw + math.remainder(yaw - last_yaw, 2 * math.pi)
        self.odometry.append((seconds(msg.header.stamp), position.x, position.y, yaw))
        self.use_sightings()
        if len(self.map_from_odom) < MIN_SIGHTINGS:
            return

        # Compare where each sighting puts the rover now, not where it puts the start of the run.
        # Far from the start, a small heading error there would move the rover a long way.
        odom_from_base = flat_pose(position.x, position.y, yaw)
        pose, variance = median_pose(
            [x_y_yaw(map_from_odom @ odom_from_base) for map_from_odom in self.map_from_odom])
        out = odometry_message(Time.from_msg(msg.header.stamp), *pose, frame='map',
                               variance=variance + POSE_VARIANCE)
        out.twist = msg.twist
        self.pub.publish(out)

        if self.publish_tf:
            x, y, yaw = x_y_yaw(flat_pose(*pose) @ np.linalg.inv(odom_from_base))
            tf = TransformStamped()
            tf.header.stamp = msg.header.stamp
            tf.header.frame_id, tf.child_frame_id = 'map', msg.header.frame_id
            tf.transform.translation.x, tf.transform.translation.y = x, y
            tf.transform.rotation.z, tf.transform.rotation.w = math.sin(yaw / 2), math.cos(yaw / 2)
            self.tf_broadcaster.sendTransform(tf)

    def use_sightings(self):
        """Work out where odometry started from each new sighting that it has caught up with."""
        times, x, y, yaw = np.array(self.odometry).T
        while self.new_sightings and seconds(self.new_sightings[0].stamp) <= times[-1]:
            sighting = self.new_sightings[0]
            time, stamp = seconds(sighting.stamp), Time.from_msg(sighting.stamp)
            if time < times[0]:
                self.new_sightings.popleft()
                continue
            try:
                tag = self.tf_buffer.lookup_transform(
                    sighting.frame_id, self.tag_frame, stamp).transform
                tag_from_base = self.tf_buffer.lookup_transform(
                    self.tag_frame, 'base_link', stamp).transform
            except TransformException as error:
                self.get_logger().warning(
                    f'A tag sighting is waiting for its transform: {error}',
                    throttle_duration_sec=5.0)
                return
            self.new_sightings.popleft()
            distance = np.linalg.norm(matrix(tag)[:3, 3])
            if not MIN_TAG_DISTANCE <= distance <= MAX_TAG_DISTANCE:
                continue
            map_from_base = self.map_from_tag @ matrix(tag_from_base)
            odom_from_base = flat_pose(
                np.interp(time, times, x), np.interp(time, times, y), np.interp(time, times, yaw))
            self.map_from_odom.append(
                flat_pose(*x_y_yaw(map_from_base)) @ np.linalg.inv(odom_from_base))


def median_pose(poses):
    """Return the median x, y and yaw, and the variance of each."""
    poses = np.array(poses)
    # Measure headings from the newest, so 179 and -179 degrees count as close.
    newest = poses[-1, 2]
    poses[:, 2] = newest + (poses[:, 2] - newest + math.pi) % (2 * math.pi) - math.pi
    return np.median(poses, axis=0), np.var(poses, axis=0)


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
