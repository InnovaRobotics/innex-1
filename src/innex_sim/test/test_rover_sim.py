import math
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import time
from typing import NamedTuple

from foxglove_msgs.msg import CompressedVideo
from geometry_msgs.msg import PoseStamped, TwistStamped
from innex_video.video_messages import nal_types
from nav_msgs.msg import Odometry
import pytest
import rclpy
from rclpy.duration import Duration
from rclpy.executors import SingleThreadedExecutor
from rclpy.qos import qos_profile_sensor_data
from rclpy.time import Time
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import CameraInfo, Image, Imu, JointState, PointCloud2
import struct
from tf2_ros import Buffer, TransformListener

from helpers import CRATERS, START_ZONE

SPAWN_TIMEOUT = 120
CLI_TIMEOUT = 60
WHEEL_JOINTS = (
    'front_left_wheel_joint', 'front_right_wheel_joint',
    'middle_left_wheel_joint', 'middle_right_wheel_joint',
    'rear_left_wheel_joint', 'rear_right_wheel_joint',
)
# Each joint's furthest drift from rest: radians for the ladder, metres for the 45 mm gate.
MECHANISM_JOINTS = {'ladder_lift_joint': 0.05, 'gate_joint': 0.005}
COMMAND_RATE = 10.0
FRONT_AXLE_X = 0.5385
TRACK = 0.675
ROCK_4 = (4.55, 1.35)
OPEN_GROUND = (5.6, 2.3)
# The rover must start to stop this long after the last command (INX-155).
STOP_TIMEOUT = 0.5
STOP_TEST_SPEED = 0.25
# DiffDrive limits slowing down in reverse to 0.3 m/s² (innex_1.gazebo.xacro).
REVERSE_BRAKING = 0.3


class Sim(NamedTuple):
    env: dict
    settled_pose: tuple


def read_pose(env):
    result = subprocess.run(['gz', 'model', '-m', 'innex_1', '-p'], env=env,
                            capture_output=True, text=True, timeout=CLI_TIMEOUT)
    values = [float(value) for value in re.findall(r'-?\d+\.\d+(?:e[+-]?\d+)?', result.stdout)]
    return tuple(values[:6]) if len(values) >= 6 else None


def wait_for(condition, timeout, message):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = condition()
        if value:
            return value
        time.sleep(1.0)
    pytest.fail(message)


def place_rover(env, x, y, z=0.05):
    request = f'name: "innex_1", position: {{x: {x}, y: {y}, z: {z}}}, orientation: {{w: 1}}'
    subprocess.run(['gz', 'service', '-s', '/world/moon_yard/set_pose',
                    '--reqtype', 'gz.msgs.Pose', '--reptype', 'gz.msgs.Boolean',
                    '--timeout', '5000', '--req', request],
                   env=env, check=True, capture_output=True, timeout=CLI_TIMEOUT)


def yaw_of(orientation):
    return 2.0 * math.atan2(orientation.z, orientation.w)


def angle_between(start, end):
    return (end - start + math.pi) % (2.0 * math.pi) - math.pi


class Ros:
    """A node that listens to the simulation and drives the rover."""

    def __init__(self, domain_id):
        self.context = rclpy.Context()
        rclpy.init(context=self.context, domain_id=domain_id)
        self.node = rclpy.create_node('test_rover_sim', context=self.context)
        self.executor = SingleThreadedExecutor(context=self.context)
        self.executor.add_node(self.node)

    def spin_until(self, condition, message):
        deadline = time.monotonic() + SPAWN_TIMEOUT
        while not condition():
            if time.monotonic() > deadline:
                pytest.fail(message)
            self.executor.spin_once(timeout_sec=0.02)

    def receive(self, msg_type, topic, accept=lambda message: True, qos=10):
        """Return the first message on a topic that the test accepts."""
        accepted = []
        subscription = self.node.create_subscription(
            msg_type, topic,
            lambda message: accepted.append(message) if accept(message) else None, qos)
        try:
            self.spin_until(lambda: accepted, f'no message on {topic}')
            return accepted[0]
        finally:
            self.node.destroy_subscription(subscription)

    def odometry(self):
        return self.receive(Odometry, '/wheel/odom').pose.pose

    def drive(self, linear_x, angular_z, duration, settle):
        """Hold a command, then send zero and wait. Both times are in simulation time."""
        now = [None]
        clock = self.node.create_subscription(
            Clock, '/clock', lambda msg: now.__setitem__(0, Time.from_msg(msg.clock)), 10)
        publisher = self.node.create_publisher(TwistStamped, '/cmd_vel', 1)
        command = TwistStamped()
        command.header.frame_id = 'base_link'
        timer = self.node.create_timer(1.0 / COMMAND_RATE, lambda: publisher.publish(command))

        def spin_for(seconds):
            end = now[0] + Duration(seconds=seconds)
            self.spin_until(lambda: now[0] >= end, 'the simulation clock stopped')

        try:
            self.spin_until(publisher.get_subscription_count, 'nothing subscribed to /cmd_vel')
            self.spin_until(lambda: now[0], 'no message on /clock')
            command.twist.linear.x = linear_x
            command.twist.angular.z = angular_z
            spin_for(duration)
            command.twist.linear.x = command.twist.angular.z = 0.0
            spin_for(settle)
        finally:
            self.node.destroy_timer(timer)
            self.node.destroy_publisher(publisher)
            self.node.destroy_subscription(clock)

    def close(self):
        self.executor.shutdown()
        self.node.destroy_node()
        rclpy.shutdown(context=self.context)


@pytest.fixture(scope='module')
def sim(tmp_path_factory):
    env = dict(os.environ)
    env['ROS_DOMAIN_ID'] = str(100 + os.getpid() % 100)
    env['GZ_PARTITION'] = f'innex_sim_test_{os.getpid()}'
    artifact_env = os.environ.get('INNEX_SIM_ARTIFACT_DIR')
    if artifact_env:
        artifact_dir = Path(artifact_env)
        artifact_dir.mkdir(parents=True, exist_ok=True)
    else:
        artifact_dir = tmp_path_factory.mktemp('launch')
    log = (artifact_dir / 'launch.log').open('w')
    bag_process = None
    process = subprocess.Popen(
        ['ros2', 'launch', 'innex_sim', 'moon_yard.launch.xml', 'gui:=false',
         'video:=true'],
        env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    try:
        wait_for(lambda: read_pose(env), SPAWN_TIMEOUT, 'the rover did not spawn')
        if artifact_env and shutil.which('ros2'):
            bag_out = artifact_dir / 'sim_smoke'
            if bag_out.exists():
                shutil.rmtree(bag_out)
            bag_process = subprocess.Popen(
                ['ros2', 'bag', 'record', '-s', 'mcap', '-o', str(bag_out),
                 '/clock', '/cmd_vel_safe', '/wheel/odom', '/tf', '/tf_static',
                 '/sim/ground_truth_pose'],
                env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                start_new_session=True)

        def settled():
            first = read_pose(env)
            time.sleep(1.0)
            second = read_pose(env)
            return second if first and second and abs(first[2] - second[2]) < 1e-3 else None

        yield Sim(env, wait_for(settled, SPAWN_TIMEOUT, 'the rover did not settle'))
    finally:
        if bag_process is not None:
            try:
                os.killpg(bag_process.pid, signal.SIGINT)
                bag_process.wait(timeout=10)
            except (ProcessLookupError, subprocess.TimeoutExpired):
                try:
                    os.killpg(bag_process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
        subprocess.run(['ros2', 'daemon', 'stop'], env=env, capture_output=True, timeout=CLI_TIMEOUT)
        os.killpg(process.pid, signal.SIGTERM)
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            pass
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        log.close()


def test_rover_settles_in_start_zone(sim):
    x, y, _, roll, pitch, _ = sim.settled_pose
    assert START_ZONE.x_min <= x <= START_ZONE.x_max
    assert START_ZONE.y_min <= y <= START_ZONE.y_max
    assert abs(roll) < 0.05
    assert abs(pitch) < 0.05


@pytest.fixture(scope='module')
def ros(sim):
    ros = Ros(int(sim.env['ROS_DOMAIN_ID']))
    yield ros
    ros.close()


def test_joint_states_has_wheel_and_mechanism_joints(ros):
    message = ros.receive(JointState, '/joint_states')
    positions = dict(zip(message.name, message.position))
    assert set(WHEEL_JOINTS) <= set(positions)
    for joint, limit in MECHANISM_JOINTS.items():
        assert abs(positions[joint]) < limit, f'{joint} drifted to {positions[joint]:.3f}'


def test_wheel_odom_frames(ros):
    message = ros.receive(Odometry, '/wheel/odom')
    assert message.header.frame_id == 'odom'
    assert message.child_frame_id == 'base_link'


def test_ground_truth_pose_publishes(sim, ros):
    pose = ros.receive(PoseStamped, '/sim/ground_truth_pose').pose.position
    truth = read_pose(sim.env)
    assert math.hypot(pose.x - truth[0], pose.y - truth[1]) < 0.05


@pytest.mark.parametrize('role', ['front', 'rear'])
def test_oak_images(ros, role):
    frame = f'oak_{role}_rgb_camera_optical_frame'
    assert ros.receive(Image, f'/oak_{role}/rgb/image_raw').header.frame_id == frame

    depth = ros.receive(Image, f'/oak_{role}/depth/image_raw')
    assert depth.header.frame_id == frame
    assert (depth.encoding, depth.width, depth.height) == ('32FC1', 864, 480)
    samples = [struct.unpack_from('<f', depth.data, i)[0]
               for i in range(0, len(depth.data), 4 * 97)]
    assert any(math.isfinite(d) and d > 0.0 for d in samples), 'no finite depths'

    for stream in ('rgb', 'depth'):
        info = ros.receive(CameraInfo, f'/oak_{role}/{stream}/camera_info')
        assert info.header.frame_id == frame
        assert (info.width, info.height) == (864, 480)
        assert info.k[0] > 0.0


@pytest.mark.parametrize('role', ['front', 'rear'])
def test_video_publishes_h264_keyframes(ros, role):
    message = ros.receive(CompressedVideo, f'/oak_{role}/video',
                          lambda msg: {5, 7, 8} <= nal_types(msg.data), qos_profile_sensor_data)
    assert message.format == 'h264'
    assert message.frame_id == f'oak_{role}_rgb_camera_optical_frame'


def test_ouster_imu_publishes(ros):
    imu = ros.receive(Imu, '/ouster/imu', qos=qos_profile_sensor_data)
    assert imu.header.frame_id == 'os_imu'
    assert math.isfinite(imu.angular_velocity.z)
    assert 7.0 < imu.linear_acceleration.z < 12.0


def test_no_banned_or_unwanted_topics(ros):
    """Compass data breaks the competition rules. OAK point clouds overload the simulator."""
    ros.receive(Clock, '/clock')
    topics = dict(ros.node.get_topic_names_and_types())
    assert '/ouster/points' in topics
    assert not [name for name, types in topics.items() if 'sensor_msgs/msg/MagneticField' in types]
    assert not {'/oak_front/points', '/oak_rear/points'} & set(topics)


def test_ouster_points_publishes(ros):
    cloud = ros.receive(PointCloud2, '/ouster/points', qos=qos_profile_sensor_data)
    assert cloud.header.frame_id == 'os_sensor'
    forward_ranges = []
    for offset in range(0, len(cloud.data), cloud.point_step):
        x, y, z = struct.unpack_from('<fff', cloud.data, offset)
        distance = math.hypot(x, y, z)
        if math.isfinite(distance) and distance > 0.0 and x > 0.0:
            forward_ranges.append(distance)
    assert forward_ranges, 'point cloud had no forward-hemisphere returns'
    assert min(forward_ranges) >= 0.49, (
        f'forward lidar view blocked at {min(forward_ranges):.3f} m')
    assert max(forward_ranges) > 3.0, (
        f'forward lidar did not reach arena walls (max {max(forward_ranges):.3f} m)')


def test_transforms(ros):
    buffer = Buffer()
    listener = TransformListener(buffer, ros.node, spin_thread=False)
    try:
        for parent, child in (
            ('odom', 'base_link'),
            ('base_link', 'os_imu'),
            ('base_link', 'bucket_ladder_link'),
            ('base_link', 'dump_bed_link'),
            ('base_link', 'gate_link'),
        ):
            ros.spin_until(lambda: buffer.can_transform(parent, child, Time()),
                           f'missing TF {parent} -> {child}')
    finally:
        listener.unregister()


def test_rover_drives_as_far_as_its_odometry_says(sim, ros):
    truth_start, odom_start = read_pose(sim.env), ros.odometry().position
    ros.drive(linear_x=0.25, angular_z=0.0, duration=2.5, settle=1.5)
    truth_end, odom_end = read_pose(sim.env), ros.odometry().position
    odom = odom_end.x - odom_start.x
    assert odom > 0.2
    assert truth_end[0] - truth_start[0] == pytest.approx(odom, rel=0.1)
    assert abs(truth_end[1] - truth_start[1]) < 0.1


def test_rover_stops_when_commands_stop(sim, ros):
    """Kill the command publisher mid-drive, as if teleop crashed, and check that the rover stops."""
    odometry = []
    subscription = ros.node.create_subscription(
        Odometry, '/wheel/odom',
        lambda message: odometry.append((time.monotonic(), message.twist.twist.linear.x,
                                         message.pose.pose.position,
                                         Time.from_msg(message.header.stamp))), 10)

    def spin(duration):
        end = time.monotonic() + duration
        ros.spin_until(lambda: time.monotonic() > end, '')

    # Reverse, so the rover stays in the start zone, clear of the rock to the east.
    publisher = subprocess.Popen(
        ['ros2', 'topic', 'pub', '--rate', str(COMMAND_RATE), '/cmd_vel',
         'geometry_msgs/msg/TwistStamped',
         f'{{header: {{frame_id: base_link}}, twist: {{linear: {{x: {-STOP_TEST_SPEED}}}}}}}'],
        env=sim.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True)
    try:
        ros.spin_until(lambda: odometry and odometry[-1][1] < -0.95 * STOP_TEST_SPEED,
                       'the rover did not reach the test speed')
        # Keep the drive short, so the rover stays clear of the west wall when this test runs alone.
        spin(0.2)
        # SIGKILL, so the publisher cannot send a last zero command.
        killed = time.monotonic()
        os.killpg(publisher.pid, signal.SIGKILL)
        publisher.wait(timeout=CLI_TIMEOUT)
        # The watchdog runs on wall-clock time. The rover brakes in simulation time, which passes
        # more slowly on a busy computer.
        spin(STOP_TIMEOUT + 0.5)
        end = odometry[-1][3] + Duration(seconds=STOP_TEST_SPEED / REVERSE_BRAKING + 1.5)
        ros.spin_until(lambda: odometry[-1][3] >= end, 'the simulation clock stopped')
    finally:
        if publisher.poll() is None:
            os.killpg(publisher.pid, signal.SIGKILL)
        ros.node.destroy_subscription(subscription)

    after = [(t, abs(speed), stamp) for t, speed, _, stamp in odometry if t > killed]
    slowing = [(t, stamp) for t, speed, stamp in after if speed < 0.9 * STOP_TEST_SPEED]
    stopped = [stamp for _, speed, stamp in after if speed < 0.01]
    assert stopped, 'the rover kept driving after the commands stopped'
    assert slowing[0][0] - killed <= STOP_TIMEOUT + 0.5
    braking = (stopped[0] - slowing[0][1]).nanoseconds / 1e9
    assert braking <= STOP_TEST_SPEED / REVERSE_BRAKING + 0.1

    last_second = [position for _, _, position, stamp in odometry
                   if stamp > odometry[-1][3] - Duration(seconds=1.0)]
    assert math.dist((last_second[0].x, last_second[0].y),
                     (last_second[-1].x, last_second[-1].y)) < 0.005


def test_rover_turns_as_far_as_its_odometry_says(sim, ros):
    place_rover(sim.env, *OPEN_GROUND)
    time.sleep(2.0)
    truth, odom = [], []
    subscriptions = [
        ros.node.create_subscription(PoseStamped, '/sim/ground_truth_pose', truth.append, 10),
        ros.node.create_subscription(Odometry, '/wheel/odom', odom.append, 10),
    ]
    ros.drive(linear_x=0.0, angular_z=0.4, duration=4.0, settle=2.0)
    for subscription in subscriptions:
        ros.node.destroy_subscription(subscription)

    def turned(start, end):
        return angle_between(yaw_of(start.orientation), yaw_of(end.orientation))

    # From rest, the wheels can slip for a second before they grip. Compare from then on.
    grip = next(message for message in truth if turned(truth[0].pose, message.pose) > 0.1)
    grip_time = Time.from_msg(grip.header.stamp)
    odom_grip = next(message for message in odom
                     if Time.from_msg(message.header.stamp) >= grip_time)
    truth_turn = turned(grip.pose, truth[-1].pose)
    assert truth_turn > 0.5
    assert truth_turn == pytest.approx(turned(odom_grip.pose.pose, odom[-1].pose.pose), rel=0.1)


def test_rover_holds_with_a_wheel_on_a_slope(sim):
    crater = CRATERS[1]
    cx = crater.x - FRONT_AXLE_X
    cy = crater.y + crater.diameter / 4 - TRACK / 2
    place_rover(sim.env, cx, cy)
    time.sleep(3.0)
    bridged = read_pose(sim.env)
    assert math.hypot(bridged[0] - cx, bridged[1] - cy) < 0.02

    rx = ROCK_4[0]
    ry = ROCK_4[1] + 0.10 + TRACK / 2
    place_rover(sim.env, rx, ry, z=0.18)
    time.sleep(2.0)
    settled = read_pose(sim.env)
    assert math.hypot(settled[3], settled[4]) > 0.05, 'no wheel is on the slope'
    time.sleep(6.0)
    end = read_pose(sim.env)
    assert math.hypot(end[0] - settled[0], end[1] - settled[1]) < 0.01


def test_excavation_zone_visual_does_not_occlude_crater_3(sim, ros):
    crater = CRATERS[2]
    place_rover(sim.env, crater.x - 2.2, crater.y)
    time.sleep(2.0)
    rover = read_pose(sim.env)

    img = ros.receive(Image, '/oak_front/depth/image_raw')
    info = ros.receive(CameraInfo, '/oak_front/depth/camera_info')

    fx, cx, fy, cy = info.k[0], info.k[2], info.k[4], info.k[5]
    cp, sp = math.cos(0.2618), math.sin(0.2618)
    crater_z = []
    for v in range(0, img.height, 2):
        row_offset = v * img.step
        for u in range(img.width // 4, 3 * img.width // 4, 2):
            d = struct.unpack_from('<f', img.data, row_offset + u * 4)[0]
            if not (math.isfinite(d) and 0.3 < d < 5.0):
                continue
            x_opt = (u - cx) * d / fx
            y_opt = (v - cy) * d / fy
            wx = rover[0] + 0.5755 + cp * d - sp * y_opt
            wy = rover[1] - x_opt
            wz = rover[2] + 0.695 - sp * d - cp * y_opt
            if math.hypot(wx - crater.x, wy - crater.y) < crater.diameter * 0.45:
                crater_z.append(wz)

    assert crater_z, 'no front depth returns landed inside crater_3'
    assert min(crater_z) < -0.05, f'crater_3 appears occluded (min z = {min(crater_z):.4f} m)'
