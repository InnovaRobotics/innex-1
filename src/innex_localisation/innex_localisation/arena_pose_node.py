"""Publish arena pose (/odometry/global and map->odom TF) from LiDAR odometry and AprilTags."""

from collections import deque
from functools import partial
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
MIN_TAG_DISTANCE, MAX_TAG_DISTANCE = 0.4, 8.5  # metres from the camera (multi-tag board)
MAX_SINGLE_TAG_DISTANCE = 4.0  # single-tag PnP can mirror-flip beyond 4 m
MAX_TAG_VIEW_ANGLE = math.radians(68.0)  # angle between board normal and ray to camera
MIN_TAG_COS_ANGLE = math.cos(MAX_TAG_VIEW_ANGLE)
MIN_HORIZONTAL_SPAN = 0.10  # metres along board +x needed to detect a horizontal mirror flip
BOARD_PAIR_BASE_TOL = 0.08  # metres base tolerance on predicted vs measured sibling vector
BOARD_PAIR_RANGE_SLOPE = 0.015  # extra tolerance per metre of range for noisy long-range depth
MIN_SIGHTINGS = 3  # distinct camera images required before publishing
MAX_SIGHTINGS = 30  # rolling window of accepted camera images (~6 s at 5 Hz)
MAX_ODOMETRY_POSES = 300  # 30 seconds at 10 Hz


class ArenaPoseNode(Node):
    """Fuse LiDAR odometry with front and rear camera sightings of the beacon board."""

    def __init__(self):
        super().__init__('arena_pose_node', automatically_declare_parameters_from_overrides=True)
        tag_ids = list(self.get_parameter('tag_ids').value)
        offsets_right = list(self.get_parameter('tag_offsets_right').value)
        offsets_up = list(self.get_parameter('tag_offsets_up').value)
        self.tag_frame_prefix = self.get_parameter('tag_frame_prefix').value
        camera_topics = list(self.get_parameter('camera_topics').value)
        camera_suffixes = list(self.get_parameter('camera_frame_suffixes').value)
        x, y, z = self.get_parameter('tag_position').value
        facing = math.radians(self.get_parameter('tag_facing').value)

        # AprilTag frame: +x points right on the board face, +y points up, +z points out.
        cos, sin = math.cos(facing), math.sin(facing)
        map_from_board = np.array([
            [-sin, 0, cos, x], [cos, 0, sin, y], [0, 1, 0, z], [0, 0, 0, 1]])
        self.map_from_tag = {}
        self.tag_board_offset = {}
        for tag_id, dx_right, dy_up in zip(tag_ids, offsets_right, offsets_up):
            offset = np.eye(4)
            offset[0, 3], offset[1, 3] = dx_right, dy_up
            self.map_from_tag[int(tag_id)] = map_from_board @ offset
            self.tag_board_offset[int(tag_id)] = np.array([dx_right, dy_up, 0.0])

        self.odom_history = deque(maxlen=MAX_ODOMETRY_POSES)  # (time, x, y, yaw)
        # Separate queue per camera so a missing TF on one camera never blocks the other.
        self.pending_by_camera = {
            suffix: deque(maxlen=MAX_SIGHTINGS) for suffix in camera_suffixes}
        self.map_from_odom_samples = deque(maxlen=MAX_SIGHTINGS)  # one estimate per camera image
        self.last_sequence_number = 0

        self.global_odom_pub = self.create_publisher(Odometry, '/odometry/global', 10)
        self.tf_broadcaster = TransformBroadcaster(self)
        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(self.tf_buffer, self)
        for topic, suffix in zip(camera_topics, camera_suffixes):
            self.create_subscription(
                AprilTagDetectionArray, topic, partial(self.on_tags, suffix), 10)
        self.create_subscription(Odometry, '/lidar/odom', self.on_odometry, 50)

    def on_tags(self, suffix, msg):
        """Buffer all valid beacon tags detected together in one camera image."""
        valid = [
            (tag.id, f'{self.tag_frame_prefix}_{tag.id}{suffix}')
            for tag in msg.detections
            if (tag.id in self.map_from_tag and tag.hamming == 0
                and tag.decision_margin >= MIN_DECISION_MARGIN)
        ]
        if valid:
            self.pending_by_camera[suffix].append((msg.header, valid))

    def on_odometry(self, msg, info):
        """Publish global pose and map->odom TF whenever LiDAR odometry updates."""
        # Fast DDS numbers each publisher's messages from 1; a drop indicates a publisher restart.
        # Transports without sequence numbers report None in Jazzy rclpy.
        sequence_number = info.get('publication_sequence_number')
        if sequence_number is not None:
            if sequence_number <= self.last_sequence_number:
                self.get_logger().warning(
                    'LiDAR odometry restarted. Waiting to see the tag again.')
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
        """Consume buffered camera frames whose timestamps are covered by odom_history."""
        times, x, y, yaw = np.array(self.odom_history).T
        for queue in self.pending_by_camera.values():
            while queue and seconds(queue[0][0].stamp) <= times[-1]:
                sighting, frame_tags = queue[0]
                time, stamp = seconds(sighting.stamp), Time.from_msg(sighting.stamp)
                if time < times[0]:
                    queue.popleft()
                    continue
                resolved = []
                try:
                    for tag_id, tag_frame in frame_tags:
                        cam_from_tag = transform_to_matrix(self.tf_buffer.lookup_transform(
                            sighting.frame_id, tag_frame, stamp).transform)
                        tag_from_base = transform_to_matrix(self.tf_buffer.lookup_transform(
                            tag_frame, 'base_link', stamp).transform)
                        resolved.append((tag_id, cam_from_tag, tag_from_base))
                except TransformException as error:
                    self.get_logger().warning(
                        f'A tag sighting is waiting for its transform: {error}',
                        throttle_duration_sec=5.0)
                    break
                queue.popleft()

                odom_from_base = xy_yaw_to_pose(
                    np.interp(time, times, x), np.interp(time, times, y),
                    np.interp(time, times, yaw))
                frame_poses = []
                for tag_id, cam_from_tag, tag_from_base in resolved:
                    if not self.is_valid_tag(tag_id, cam_from_tag, resolved):
                        continue
                    map_from_base = self.map_from_tag[tag_id] @ tag_from_base
                    frame_poses.append(pose_to_xy_yaw(map_from_base))
                if frame_poses:
                    # Combine all accepted tags from one image into a single independent sample.
                    image_pose, _ = median_pose(frame_poses)
                    self.map_from_odom_samples.append(
                        xy_yaw_to_pose(*image_pose) @ np.linalg.inv(odom_from_base))

    def is_valid_tag(self, tag_id, cam_from_tag, frame_tags):
        """Check distance, line-of-sight viewing angle, and multi-tag board consistency."""
        pos = cam_from_tag[:3, 3]
        distance = float(np.linalg.norm(pos))
        my_off = self.tag_board_offset[tag_id]
        siblings = [(oid, otf) for oid, otf, _ in frame_tags if oid != tag_id]
        has_horizontal_sibling = any(
            abs(self.tag_board_offset[oid][0] - my_off[0]) >= MIN_HORIZONTAL_SPAN
            for oid, _ in siblings)
        # Beyond 4 m, require a horizontally separated sibling to catch horizontal mirror flips.
        max_dist = MAX_TAG_DISTANCE if has_horizontal_sibling else MAX_SINGLE_TAG_DISTANCE
        if not MIN_TAG_DISTANCE <= distance <= max_dist:
            return False
        # Tag +z points out of the board; ray from tag to camera is -pos / distance.
        cos_view = float(np.dot(cam_from_tag[:3, 2], -pos / distance))
        if cos_view < MIN_TAG_COS_ANGLE:
            return False
        if siblings:
            # Every visible sibling must match this tag's predicted 3D board layout.
            # Checking all siblings prevents a vertical neighbour from masking a horizontal flip.
            rot = cam_from_tag[:3, :3]
            tol = BOARD_PAIR_BASE_TOL + BOARD_PAIR_RANGE_SLOPE * distance
            for other_id, other_tf in siblings:
                predicted = rot @ (self.tag_board_offset[other_id] - my_off)
                measured = other_tf[:3, 3] - pos
                if float(np.linalg.norm(predicted - measured)) > tol:
                    return False
        return True


def median_pose(poses):
    """Return the median and variance of (x, y, yaw), wrapping yaw around the newest sample."""
    poses = np.array(poses)
    # Measure headings from the newest, so 179 and -179 degrees count as close.
    newest = poses[-1, 2]
    poses[:, 2] = newest + (poses[:, 2] - newest + math.pi) % (2 * math.pi) - math.pi
    return np.median(poses, axis=0), np.var(poses, axis=0)


def main():
    """Spin the arena pose node until interrupted."""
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
