"""Publish arena pose (/odometry/global and map->odom TF) from LiDAR odometry and AprilTags."""

from collections import deque
import math

from apriltag_msgs.msg import AprilTagDetectionArray
from innex_localisation.lidar_odometry import pose_to_xy_yaw, xy_yaw_to_pose
from innex_localisation.lidar_odometry_node import (
    odometry_message, POSE_VARIANCE, quat_to_yaw, seconds, transform_message,
    transform_to_matrix)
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

        # AprilTag frame: +z points out of the tag face, +y points up.
        cos, sin = math.cos(facing), math.sin(facing)
        self.map_from_tag = np.array([
            [-sin, 0, cos, x], [cos, 0, sin, y], [0, 1, 0, z], [0, 0, 0, 1]])

        self.odom_history = deque(maxlen=MAX_ODOMETRY_POSES)  # (time, x, y, yaw)
        self.new_sightings = deque(maxlen=MAX_SIGHTINGS)
        self.map_from_odom_samples = deque(maxlen=MAX_SIGHTINGS)  # one estimate per sighting
        self.last_sequence_number = 0

        self.global_odom_pub = self.create_publisher(Odometry, '/odometry/global', 10)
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
        # Fast DDS numbers each publisher's messages from 1; a drop indicates a publisher restart.
        sequence_number = info['publication_sequence_number']
        if sequence_number <= self.last_sequence_number:
            self.get_logger().warning('LiDAR odometry restarted. Waiting to see the tag again.')
            self.odom_history.clear()
            self.map_from_odom_samples.clear()
        self.last_sequence_number = sequence_number

        position = msg.pose.pose.position
        yaw = quat_to_yaw(msg.pose.pose.orientation)
        if self.odom_history:
            last_yaw = self.odom_history[-1][3]
            yaw = last_yaw + math.remainder(yaw - last_yaw, 2 * math.pi)
        self.odom_history.append((seconds(msg.header.stamp), position.x, position.y, yaw))
        self.process_sightings()
        if len(self.map_from_odom_samples) < MIN_SIGHTINGS:
            return

        # Compare estimates at the current pose so small heading errors do not grow with distance.
        odom_from_base = xy_yaw_to_pose(position.x, position.y, yaw)
        pose, variance = median_pose([
            pose_to_xy_yaw(estimate @ odom_from_base) for estimate in self.map_from_odom_samples])
        stamp = Time.from_msg(msg.header.stamp)
        out = odometry_message(stamp, *pose, frame='map', variance=variance + POSE_VARIANCE)
        out.twist = msg.twist
        self.global_odom_pub.publish(out)

        map_from_odom = xy_yaw_to_pose(*pose) @ np.linalg.inv(odom_from_base)
        self.tf_broadcaster.sendTransform(
            transform_message(stamp, 'map', 'odom', *pose_to_xy_yaw(map_from_odom)))

    def process_sightings(self):
        """Consume buffered tag sightings whose timestamps are covered by odom_history."""
        times, x, y, yaw = np.array(self.odom_history).T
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
            distance = np.linalg.norm(transform_to_matrix(tag)[:3, 3])
            if not MIN_TAG_DISTANCE <= distance <= MAX_TAG_DISTANCE:
                continue
            map_from_base = self.map_from_tag @ transform_to_matrix(tag_from_base)
            odom_from_base = xy_yaw_to_pose(
                np.interp(time, times, x), np.interp(time, times, y), np.interp(time, times, yaw))
            self.map_from_odom_samples.append(
                xy_yaw_to_pose(*pose_to_xy_yaw(map_from_base)) @ np.linalg.inv(odom_from_base))


def median_pose(poses):
    """Return the median and variance of (x, y, yaw), wrapping yaw around the newest sample."""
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
