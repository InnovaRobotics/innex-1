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
MECHANISM_JOINTS = (
    'ladder_lift_joint', 'dump_bed_joint', 'dump_door_joint',
)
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


def echo_once(env, topic, field):
    def attempt():
        result = subprocess.run(
            ['ros2', 'topic', 'echo', '--once', '--no-lost-messages', '--field', field, topic],
            env=env, capture_output=True, text=True, timeout=CLI_TIMEOUT)
        return result if result.returncode == 0 else None

    return wait_for(attempt, SPAWN_TIMEOUT, f'no message on {topic}').stdout


def place_rover(env, x, y, z=0.05):
    request = f'name: "innex_1", position: {{x: {x}, y: {y}, z: {z}}}, orientation: {{w: 1}}'
    subprocess.run(['gz', 'service', '-s', '/world/moon_yard/set_pose',
                    '--reqtype', 'gz.msgs.Pose', '--reptype', 'gz.msgs.Boolean',
                    '--timeout', '5000', '--req', request],
                   env=env, check=True, capture_output=True, timeout=CLI_TIMEOUT)


def odom_yaw(env):
    text = echo_once(env, '/wheel/odom', 'pose.pose.orientation')
    z, w = (float(re.search(rf'^{axis}: (\S+)', text, re.MULTILINE).group(1)) for axis in 'zw')
    return 2.0 * math.atan2(z, w)


def angle_between(start, end):
    return (end - start + math.pi) % (2.0 * math.pi) - math.pi


def drive(env, linear_x, duration, angular_z=0.0, settle=0.0):
    context = rclpy.Context()
    rclpy.init(context=context, domain_id=int(env['ROS_DOMAIN_ID']))
    node = rclpy.create_node('test_driver', context=context)
    executor = SingleThreadedExecutor(context=context)
    executor.add_node(node)
    sim_now = [None]
    node.create_subscription(
        Clock, '/clock',
        lambda msg: sim_now.__setitem__(0, msg.clock.sec + msg.clock.nanosec * 1e-9), 10)
    publisher = node.create_publisher(TwistStamped, '/cmd_vel', 1)
    command = TwistStamped()
    command.header.frame_id = 'base_link'

    def wait_for_clock():
        deadline = time.monotonic() + SPAWN_TIMEOUT
        while sim_now[0] is None and time.monotonic() < deadline:
            executor.spin_once(timeout_sec=0.05)
        assert sim_now[0] is not None, 'no message on /clock'
        return sim_now[0]

    try:
        wait_for(publisher.get_subscription_count, SPAWN_TIMEOUT, 'nothing subscribed to /cmd_vel')
        start = wait_for_clock()
        command.twist.linear.x = linear_x
        command.twist.angular.z = angular_z
        next_pub = 0.0
        wall_deadline = time.monotonic() + SPAWN_TIMEOUT
        while sim_now[0] - start < duration and time.monotonic() < wall_deadline:
            if time.monotonic() >= next_pub:
                publisher.publish(command)
                next_pub = time.monotonic() + 1.0 / COMMAND_RATE
            executor.spin_once(timeout_sec=0.02)
    finally:
        command.twist.linear.x = 0.0
        command.twist.angular.z = 0.0
        publisher.publish(command)
        if settle > 0.0 and sim_now[0] is not None:
            stop_at = sim_now[0]
            wall_deadline = time.monotonic() + SPAWN_TIMEOUT
            while sim_now[0] - stop_at < settle and time.monotonic() < wall_deadline:
                executor.spin_once(timeout_sec=0.02)
        else:
            time.sleep(1.0 / COMMAND_RATE)
        executor.shutdown()
        node.destroy_node()
        rclpy.shutdown(context=context)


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
        echo_once(env, '/wheel/odom', 'child_frame_id')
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


def test_joint_states_has_wheel_and_mechanism_joints(sim):
    context = rclpy.Context()
    rclpy.init(context=context, domain_id=int(sim.env['ROS_DOMAIN_ID']))
    node = rclpy.create_node('test_joint_state_listener', context=context)
    executor = SingleThreadedExecutor(context=context)
    executor.add_node(node)
    states = []
    node.create_subscription(JointState, '/joint_states', states.append, 10)
    try:
        deadline = time.monotonic() + SPAWN_TIMEOUT
        while time.monotonic() < deadline and not states:
            executor.spin_once(timeout_sec=0.1)
        assert states, 'no message on /joint_states'
        positions = dict(zip(states[0].name, states[0].position))
        for joint in WHEEL_JOINTS:
            assert joint in positions
        for joint in MECHANISM_JOINTS:
            assert joint in positions
            assert abs(positions[joint]) < 0.05, f'{joint} drifted to {positions[joint]:.3f} rad'
    finally:
        executor.shutdown()
        node.destroy_node()
        rclpy.shutdown(context=context)


def test_wheel_odom_frames(sim):
    context = rclpy.Context()
    rclpy.init(context=context, domain_id=int(sim.env['ROS_DOMAIN_ID']))
    node = rclpy.create_node('test_wheel_odom_listener', context=context)
    executor = SingleThreadedExecutor(context=context)
    executor.add_node(node)
    messages = []
    node.create_subscription(Odometry, '/wheel/odom', messages.append, 10)
    try:
        deadline = time.monotonic() + SPAWN_TIMEOUT
        while time.monotonic() < deadline and not messages:
            executor.spin_once(timeout_sec=0.1)
        assert messages, 'no message on /wheel/odom'
        assert messages[0].header.frame_id == 'odom'
        assert messages[0].child_frame_id == 'base_link'
    finally:
        executor.shutdown()
        node.destroy_node()
        rclpy.shutdown(context=context)


def test_ground_truth_pose_publishes(sim):
    context = rclpy.Context()
    rclpy.init(context=context, domain_id=int(sim.env['ROS_DOMAIN_ID']))
    node = rclpy.create_node('test_ground_truth_listener', context=context)
    executor = SingleThreadedExecutor(context=context)
    executor.add_node(node)
    messages = []
    node.create_subscription(PoseStamped, '/sim/ground_truth_pose', messages.append, 10)
    try:
        deadline = time.monotonic() + SPAWN_TIMEOUT
        while time.monotonic() < deadline and not messages:
            executor.spin_once(timeout_sec=0.1)
        assert messages, 'no message on /sim/ground_truth_pose'
        pose = messages[-1].pose.position
        truth = read_pose(sim.env)
        assert math.hypot(pose.x - truth[0], pose.y - truth[1]) < 0.05
    finally:
        executor.shutdown()
        node.destroy_node()
        rclpy.shutdown(context=context)


def test_front_camera_publishes(sim):
    topic = '/oak_front/rgb/image_raw'
    frame_id = echo_once(sim.env, topic, 'header.frame_id').splitlines()[0].strip()
    assert frame_id == 'oak_front_rgb_camera_optical_frame'


def test_rear_camera_publishes(sim):
    topic = '/oak_rear/rgb/image_raw'
    frame_id = echo_once(sim.env, topic, 'header.frame_id').splitlines()[0].strip()
    assert frame_id == 'oak_rear_rgb_camera_optical_frame'


def test_oak_depth_publishes_without_points(sim):
    context = rclpy.Context()
    rclpy.init(context=context, domain_id=int(sim.env['ROS_DOMAIN_ID']))
    node = rclpy.create_node('test_depth_listener', context=context)
    executor = SingleThreadedExecutor(context=context)
    executor.add_node(node)
    depth_images = {}
    depth_infos = {}
    rgb_infos = {}
    for role in ('front', 'rear'):
        node.create_subscription(
            Image, f'/oak_{role}/depth/image_raw',
            lambda msg, r=role: depth_images.setdefault(r, msg), 1)
        node.create_subscription(
            CameraInfo, f'/oak_{role}/depth/camera_info',
            lambda msg, r=role: depth_infos.setdefault(r, msg), 1)
        node.create_subscription(
            CameraInfo, f'/oak_{role}/rgb/camera_info',
            lambda msg, r=role: rgb_infos.setdefault(r, msg), 1)
    try:
        deadline = time.monotonic() + SPAWN_TIMEOUT
        while time.monotonic() < deadline and (
            len(depth_images) < 2 or len(depth_infos) < 2 or len(rgb_infos) < 2
        ):
            executor.spin_once(timeout_sec=0.1)
        assert set(depth_images) == {'front', 'rear'}, f'missing depth images: {set(depth_images)}'
        assert set(depth_infos) == {'front', 'rear'}, f'missing depth camera_info: {set(depth_infos)}'
        assert set(rgb_infos) == {'front', 'rear'}, f'missing rgb camera_info: {set(rgb_infos)}'
        for role in ('front', 'rear'):
            expected_frame = f'oak_{role}_rgb_camera_optical_frame'
            img = depth_images[role]
            assert img.header.frame_id == expected_frame
            assert img.encoding == '32FC1'
            assert img.width == 864 and img.height == 480
            samples = [
                struct.unpack_from('<f', img.data, i)[0]
                for i in range(0, len(img.data), 4 * 97)
            ]
            finite = [d for d in samples if math.isfinite(d) and d > 0.0]
            assert finite, f'oak_{role} depth image had no finite positive depths'

            for info in (depth_infos[role], rgb_infos[role]):
                assert info.header.frame_id == expected_frame
                assert info.width == 864 and info.height == 480
                assert info.k[0] > 0.0

        topics = {name for name, _ in node.get_topic_names_and_types()}
        assert '/oak_front/points' not in topics
        assert '/oak_rear/points' not in topics
    finally:
        executor.shutdown()
        node.destroy_node()
        rclpy.shutdown(context=context)


def test_ouster_imu_publishes(sim):
    context = rclpy.Context()
    rclpy.init(context=context, domain_id=int(sim.env['ROS_DOMAIN_ID']))
    node = rclpy.create_node('test_imu_listener', context=context)
    executor = SingleThreadedExecutor(context=context)
    executor.add_node(node)
    messages = []
    node.create_subscription(Imu, '/ouster/imu', messages.append, qos_profile_sensor_data)
    try:
        deadline = time.monotonic() + SPAWN_TIMEOUT
        while time.monotonic() < deadline and not messages:
            executor.spin_once(timeout_sec=0.1)
        assert messages, 'no message on /ouster/imu'
        imu = messages[0]
        assert imu.header.frame_id == 'os_imu'
        assert math.isfinite(imu.angular_velocity.z)
        assert 7.0 < imu.linear_acceleration.z < 12.0

        topics_and_types = node.get_topic_names_and_types()
        for name, types in topics_and_types:
            assert 'sensor_msgs/msg/MagneticField' not in types, f'unexpected magnetometer topic {name}'
    finally:
        executor.shutdown()
        node.destroy_node()
        rclpy.shutdown(context=context)


def test_front_and_rear_video_publish_h264_keyframes(sim):
    context = rclpy.Context()
    rclpy.init(context=context, domain_id=int(sim.env['ROS_DOMAIN_ID']))
    node = rclpy.create_node('test_video_listener', context=context)
    executor = SingleThreadedExecutor(context=context)
    executor.add_node(node)
    keyframes = {}
    for role in ('front', 'rear'):
        node.create_subscription(
            CompressedVideo,
            f'/oak_{role}/video',
            lambda msg, r=role: (
                keyframes.setdefault(r, msg)
                if {5, 7, 8} <= nal_types(msg.data) else None
            ),
            qos_profile_sensor_data,
        )
    try:
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline and len(keyframes) < 2:
            executor.spin_once(timeout_sec=0.1)
        assert set(keyframes) == {'front', 'rear'}, (
            f'missing H.264 keyframes: {set(keyframes)}')
        for role, msg in keyframes.items():
            assert msg.format == 'h264'
            assert msg.frame_id == f'oak_{role}_rgb_camera_optical_frame'
    finally:
        executor.shutdown()
        node.destroy_node()
        rclpy.shutdown(context=context)


def test_ouster_points_publishes(sim):
    context = rclpy.Context()
    rclpy.init(context=context, domain_id=int(sim.env['ROS_DOMAIN_ID']))
    node = rclpy.create_node('test_ouster_listener', context=context)
    executor = SingleThreadedExecutor(context=context)
    executor.add_node(node)
    clouds = []
    node.create_subscription(PointCloud2, '/ouster/points', clouds.append, qos_profile_sensor_data)
    try:
        deadline = time.monotonic() + SPAWN_TIMEOUT
        while time.monotonic() < deadline and not clouds:
            executor.spin_once(timeout_sec=0.1)
        assert clouds, 'no message on /ouster/points'
        cloud = clouds[0]
        assert cloud.header.frame_id == 'os_sensor'
        ranges = []
        forward_ranges = []
        for offset in range(0, len(cloud.data), cloud.point_step):
            x, y, z = struct.unpack_from('<fff', cloud.data, offset)
            if math.isfinite(x) and math.isfinite(y) and math.isfinite(z):
                r = math.hypot(x, y, z)
                if r > 0.0:
                    ranges.append(r)
                    if x > 0.0:
                        forward_ranges.append(r)
        assert ranges, 'point cloud had no finite returns'
        assert forward_ranges, 'point cloud had no forward-hemisphere returns'
        assert min(forward_ranges) >= 0.49, (
            f'forward lidar view blocked at {min(forward_ranges):.3f} m'
        )
        assert max(forward_ranges) > 3.0, (
            f'forward lidar did not reach arena walls (max {max(forward_ranges):.3f} m)'
        )
    finally:
        executor.shutdown()
        node.destroy_node()
        rclpy.shutdown(context=context)


def test_odom_to_base_link_transform(sim):
    context = rclpy.Context()
    rclpy.init(context=context, domain_id=int(sim.env['ROS_DOMAIN_ID']))
    node = rclpy.create_node('test_tf_listener', context=context)
    executor = SingleThreadedExecutor(context=context)
    executor.add_node(node)
    buffer = Buffer()
    TransformListener(buffer, node, spin_thread=False)
    required_frames = (
        ('odom', 'base_link'),
        ('base_link', 'os_imu'),
        ('base_link', 'bucket_ladder_link'),
        ('base_link', 'dump_bed_link'),
        ('base_link', 'dump_door_link'),
    )
    try:
        deadline = time.monotonic() + SPAWN_TIMEOUT
        while time.monotonic() < deadline and not all(
            buffer.can_transform(parent, child, Time()) for parent, child in required_frames
        ):
            executor.spin_once(timeout_sec=0.1)
        for parent, child in required_frames:
            assert buffer.can_transform(parent, child, Time()), f'missing TF {parent} -> {child}'
    finally:
        executor.shutdown()
        node.destroy_node()
        rclpy.shutdown(context=context)


def test_rover_drives_forward(sim):
    start = read_pose(sim.env)
    drive(sim.env, 0.25, 2.5, settle=1.5)
    end = read_pose(sim.env)
    assert 0.45 <= end[0] - start[0] <= 0.72
    assert abs(end[1] - start[1]) < 0.1


def test_rover_stops_when_commands_stop(sim):
    """Kill the command publisher mid-drive, as if teleop crashed, and check that the rover stops."""
    context = rclpy.Context()
    rclpy.init(context=context, domain_id=int(sim.env['ROS_DOMAIN_ID']))
    node = rclpy.create_node('test_stop_watcher', context=context)
    executor = SingleThreadedExecutor(context=context)
    executor.add_node(node)
    odometry = []
    node.create_subscription(
        Odometry, '/wheel/odom',
        lambda message: odometry.append((time.monotonic(), message.twist.twist.linear.x,
                                         message.pose.pose.position)), 10)

    def spin(duration):
        deadline = time.monotonic() + duration
        while time.monotonic() < deadline:
            executor.spin_once(timeout_sec=0.005)

    # Reverse, so the rover stays in the start zone, clear of the rock to the east.
    publisher = subprocess.Popen(
        ['ros2', 'topic', 'pub', '--rate', str(COMMAND_RATE), '/cmd_vel',
         'geometry_msgs/msg/TwistStamped',
         f'{{header: {{frame_id: base_link}}, twist: {{linear: {{x: {-STOP_TEST_SPEED}}}}}}}'],
        env=sim.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True)
    try:
        deadline = time.monotonic() + SPAWN_TIMEOUT
        while not odometry or odometry[-1][1] > -0.95 * STOP_TEST_SPEED:
            if time.monotonic() > deadline:
                pytest.fail('the rover did not reach the test speed')
            spin(0.1)
        # Keep the drive short, so the rover stays clear of the west wall when this test runs alone.
        spin(0.2)
        # SIGKILL, so the publisher cannot send a last zero command.
        killed = time.monotonic()
        os.killpg(publisher.pid, signal.SIGKILL)
        publisher.wait(timeout=CLI_TIMEOUT)
        spin(STOP_TIMEOUT + STOP_TEST_SPEED / REVERSE_BRAKING + 2.0)
    finally:
        if publisher.poll() is None:
            os.killpg(publisher.pid, signal.SIGKILL)
        executor.shutdown()
        node.destroy_node()
        rclpy.shutdown(context=context)

    stopped = [t for t, speed, _ in odometry if t > killed and abs(speed) < 0.01]
    assert stopped, 'the rover kept driving after the commands stopped'
    assert stopped[0] - killed <= STOP_TIMEOUT + STOP_TEST_SPEED / REVERSE_BRAKING + 0.5

    last_second = [position for t, _, position in odometry if t > odometry[-1][0] - 1.0]
    assert math.dist((last_second[0].x, last_second[0].y),
                     (last_second[-1].x, last_second[-1].y)) < 0.005


def test_rover_turns_as_far_as_its_odometry_says(sim):
    place_rover(sim.env, *OPEN_GROUND)
    time.sleep(2.0)
    truth_start, odom_start = read_pose(sim.env)[5], odom_yaw(sim.env)
    drive(sim.env, 0.0, 4.0, angular_z=0.4, settle=2.0)
    truth = angle_between(truth_start, read_pose(sim.env)[5])
    odom = angle_between(odom_start, odom_yaw(sim.env))
    assert odom > 0.5
    assert truth == pytest.approx(odom, rel=0.1)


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


def test_excavation_zone_visual_does_not_occlude_crater_3(sim):
    crater = CRATERS[2]
    place_rover(sim.env, crater.x - 2.2, crater.y)
    time.sleep(2.0)
    rover = read_pose(sim.env)

    context = rclpy.Context()
    rclpy.init(context=context, domain_id=int(sim.env['ROS_DOMAIN_ID']))
    node = rclpy.create_node('test_crater_3_depth_listener', context=context)
    executor = SingleThreadedExecutor(context=context)
    executor.add_node(node)
    depth_msgs = []
    info_msgs = []
    node.create_subscription(Image, '/oak_front/depth/image_raw', depth_msgs.append, 1)
    node.create_subscription(CameraInfo, '/oak_front/depth/camera_info', info_msgs.append, 1)
    try:
        deadline = time.monotonic() + SPAWN_TIMEOUT
        while time.monotonic() < deadline and (len(depth_msgs) < 2 or not info_msgs):
            executor.spin_once(timeout_sec=0.1)
        assert depth_msgs and info_msgs, 'missing front depth image or camera_info'
        img = depth_msgs[-1]
        info = info_msgs[-1]
    finally:
        executor.shutdown()
        node.destroy_node()
        rclpy.shutdown(context=context)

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
