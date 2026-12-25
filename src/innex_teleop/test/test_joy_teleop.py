import os
from pathlib import Path
import signal
import subprocess
import time

from ament_index_python.packages import get_package_prefix
from diagnostic_msgs.msg import DiagnosticArray
from geometry_msgs.msg import TwistStamped
from innex_interfaces.msg import MechanismCommand
import pytest
import rclpy
from rclpy.executors import SingleThreadedExecutor
from rclpy.qos import QoSProfile, ReliabilityPolicy
from rclpy.time import Time
from sensor_msgs.msg import Joy, JoyFeedback
from std_msgs.msg import String

START_TIMEOUT = 60
REPEAT_RATE = 20.0
# The numbers game_controller_node uses. It always sends 6 axes and 21 buttons.
A, B, X, Y, START, LB, RB = 0, 1, 2, 3, 6, 9, 10
DRIVE, TURN, LT, RT = 1, 2, 4, 5


def pad(*pressed, drive=0.0, turn=0.0, lt=0.0, rt=0.0):
    """Build the gamepad state. Triggers rest at 0 and read -1 fully pulled."""
    message = Joy()
    message.axes = [0.0] * 6
    message.axes[DRIVE], message.axes[TURN] = drive, turn
    message.axes[LT], message.axes[RT] = lt, rt
    message.buttons = [int(number in pressed) for number in range(21)]
    return message


def is_zero(drive, mechanism):
    twist = drive.twist
    return not any((twist.linear.x, twist.linear.y, twist.linear.z,
                    twist.angular.x, twist.angular.y, twist.angular.z,
                    mechanism.ladder_lift, mechanism.ladder_chain, mechanism.gate,
                    mechanism.vibration, mechanism.rearm))


class Controller:
    """Stands in for the gamepad driver on /joy and for the rover on the command topics."""

    def __init__(self, domain_id):
        self.context = rclpy.Context()
        rclpy.init(context=self.context, domain_id=domain_id)
        self.node = rclpy.create_node('test_controller', context=self.context)
        self.executor = SingleThreadedExecutor(context=self.context)
        self.executor.add_node(self.node)
        self.publisher = self.node.create_publisher(Joy, '/joy', 10)
        self.rover = self.node.create_publisher(DiagnosticArray, '/drive/status', 10)
        self.drives, self.mechanisms, self.statuses, self.rumbles = [], [], [], []
        # Best effort like the bridge on the Jetson (INX-140), but deep enough to count.
        qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT)
        self.node.create_subscription(TwistStamped, '/cmd_vel', self.drives.append, qos)
        self.node.create_subscription(
            MechanismCommand, '/mechanism_cmd', self.mechanisms.append, qos)
        self.node.create_subscription(
            String, '/teleop/status',
            lambda message: self.statuses.append((time.monotonic(), message.data)), 10)
        self.node.create_subscription(JoyFeedback, '/joy/set_feedback', self.rumbles.append, 10)

    def spin(self, duration):
        deadline = time.monotonic() + duration
        while time.monotonic() < deadline:
            self.executor.spin_once(timeout_sec=0.01)

    def clear(self):
        self.drives.clear()
        self.mechanisms.clear()
        self.statuses.clear()
        self.rumbles.clear()

    def wait_for_teleop(self):
        deadline = time.monotonic() + START_TIMEOUT
        while time.monotonic() < deadline:
            self.publisher.publish(pad())
            self.spin(0.1)
            if self.drives and self.mechanisms and self.statuses:
                return
        pytest.fail('teleop did not start')

    def send(self, state):
        state.header.stamp = self.node.get_clock().now().to_msg()
        self.publisher.publish(state)
        self.spin(1.0 / REPEAT_RATE)

    def hold(self, state, duration=0.3):
        """Send one gamepad state at the driver's rate. Return the newest commands."""
        self.clear()
        deadline = time.monotonic() + duration
        while time.monotonic() < deadline:
            self.send(state)
        self.spin(0.1)
        return self.drives[-1], self.mechanisms[-1]

    def status(self, state):
        self.hold(state, duration=0.6)
        return self.statuses[-1][1]

    def close(self):
        self.executor.shutdown()
        self.node.destroy_node()
        rclpy.shutdown(context=self.context)


def domain_id():
    # Keep these commands away from a rover or simulation that is running on the default domain.
    return 50 + os.getpid() % 50


@pytest.fixture(scope='module')
def controller(tmp_path_factory):
    env = dict(os.environ)
    env['ROS_DOMAIN_ID'] = str(domain_id())
    # Hide any real controller from the driver, so only this test publishes /joy.
    env['SDL_GAMECONTROLLER_IGNORE_DEVICES_EXCEPT'] = '0xffff/0xffff'
    log = (tmp_path_factory.mktemp('launch') / 'launch.log').open('w')
    process = subprocess.Popen(
        ['ros2', 'launch', 'innex_teleop', 'joy.launch.xml'],
        env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    controller = Controller(domain_id())
    try:
        controller.wait_for_teleop()
        yield controller
    finally:
        controller.close()
        os.killpg(process.pid, signal.SIGTERM)
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
        log.close()


def test_one_best_effort_publisher_on_each_command_topic(controller):
    for topic in ('/cmd_vel', '/mechanism_cmd'):
        publishers = controller.node.get_publishers_info_by_topic(topic)
        assert [p.qos_profile.reliability for p in publishers] == [ReliabilityPolicy.BEST_EFFORT]


def test_every_joy_message_gives_one_command_of_each(controller):
    controller.hold(pad())
    controller.clear()
    for _ in range(3):
        controller.send(pad(LB))
    controller.spin(0.3)
    assert len(controller.drives) == 3
    assert len(controller.mechanisms) == 3


def test_no_motion_without_enable_button(controller):
    everything = [number for number in range(21) if number != LB]
    controller.hold(pad(*everything, drive=1.0, turn=1.0, rt=-1.0))
    commands = zip(controller.drives, controller.mechanisms, strict=True)
    assert all(is_zero(*pair) for pair in commands)


def test_drives_at_full_speed_while_enable_held(controller):
    controller.hold(pad())
    controller.hold(pad(LB))
    drive, _ = controller.hold(pad(LB, drive=1.0, turn=1.0))
    assert drive.header.frame_id == 'base_link'
    # The bridge ignores a command with an old stamp.
    age = controller.node.get_clock().now() - Time.from_msg(drive.header.stamp)
    assert 0 <= age.nanoseconds < 1_000_000_000
    assert drive.twist.linear.x == pytest.approx(0.25)
    assert drive.twist.angular.z == pytest.approx(0.70)
    assert not any((drive.twist.linear.y, drive.twist.linear.z,
                    drive.twist.angular.x, drive.twist.angular.y))

    drive, _ = controller.hold(pad(LB, drive=-1.0, turn=-1.0))
    assert drive.twist.linear.x == pytest.approx(-0.25)
    assert drive.twist.angular.z == pytest.approx(-0.70)


def test_releasing_enable_button_sends_zero(controller):
    controller.hold(pad())
    controller.hold(pad(LB))
    controller.hold(pad(LB, drive=1.0, turn=1.0))
    assert is_zero(*controller.hold(pad(drive=1.0, turn=1.0)))
    # Pressing it again with the sticks still pushed does not count.
    assert is_zero(*controller.hold(pad(LB, drive=1.0, turn=1.0)))


@pytest.mark.parametrize('buttons, axes', [
    ((), {'drive': 0.11}), ((), {'turn': -0.11}), ((), {'rt': -1.0}), ((), {'lt': -1.0}),
    ((Y,), {}), ((A,), {}), ((X,), {}), ((B,), {}), ((RB,), {}),
])
def test_enable_counts_only_from_rest(controller, buttons, axes):
    controller.hold(pad())
    assert is_zero(*controller.hold(pad(LB, *buttons, **axes)))
    controller.hold(pad(LB))
    assert not is_zero(*controller.hold(pad(LB, *buttons, **axes)))


def test_sticks_resting_off_centre_count_as_rest_and_give_zero(controller):
    controller.hold(pad())
    assert is_zero(*controller.hold(pad(LB, drive=0.09, turn=-0.09)))
    # LB counted, so a push moves the rover.
    assert not is_zero(*controller.hold(pad(LB, drive=1.0)))


@pytest.mark.parametrize('axes, chain', [
    ({'rt': -0.19}, 0.0), ({'rt': -0.21}, 1.0), ({'lt': -0.19}, 0.0), ({'lt': -0.21}, -1.0),
    ({'rt': -1.0, 'lt': -1.0}, 0.0),
])
def test_triggers_run_the_belt(controller, axes, chain):
    controller.hold(pad())
    controller.hold(pad(LB))
    assert controller.hold(pad(LB, **axes))[1].ladder_chain == chain


@pytest.mark.parametrize('buttons, lift, gate, vibration', [
    ((Y,), 1.0, 0.0, False), ((A,), -1.0, 0.0, False), ((Y, A), 0.0, 0.0, False),
    ((X,), 0.0, 1.0, False), ((B,), 0.0, -1.0, False), ((X, B), 0.0, 0.0, False),
    ((RB,), 0.0, 0.0, True),
])
def test_buttons_move_the_mechanisms(controller, buttons, lift, gate, vibration):
    controller.hold(pad())
    controller.hold(pad(LB))
    _, mechanism = controller.hold(pad(LB, *buttons))
    assert (mechanism.ladder_lift, mechanism.gate, mechanism.vibration) == (lift, gate, vibration)


def test_start_rearms_only_on_a_fresh_press_at_rest(controller):
    def rearm(state):
        return controller.hold(state)[1].rearm

    controller.hold(pad())
    assert rearm(pad(START))
    # LB while Start is held spoils that press, even after LB is let go.
    assert not rearm(pad(START, LB))
    assert not rearm(pad(START))
    controller.hold(pad())
    assert not rearm(pad(LB, START))
    controller.hold(pad())
    # So does anything not at rest.
    assert not rearm(pad(START, drive=0.5))
    assert not rearm(pad(START))
    controller.hold(pad())
    assert rearm(pad(START))


def test_status_says_why_the_rover_is_not_moving(controller):
    assert controller.status(pad()) == 'Hold LB to move'
    assert controller.status(pad(LB, drive=1.0)) == 'Let go of the sticks and buttons'
    assert controller.status(pad(LB)) == 'Live'


def test_silent_gamepad(controller):
    controller.hold(pad())
    controller.hold(pad(LB))
    controller.clear()
    silent_since = time.monotonic()
    controller.send(pad(LB, drive=1.0))
    controller.spin(0.2)
    controller.drives.clear()
    controller.mechanisms.clear()
    controller.spin(1.0)

    # Nothing repeats the last command, so the rover's timeout can stop it.
    assert not controller.drives and not controller.mechanisms
    missing = [at for at, text in controller.statuses if text == 'Gamepad missing']
    assert missing and 0.5 <= missing[0] - silent_since < 1.0

    # A gamepad that comes back starts from rest again, for LB and for Start.
    assert is_zero(*controller.hold(pad(LB, drive=1.0)))
    controller.spin(0.8)
    assert not controller.hold(pad(START))[1].rearm


def test_rumbles_while_lb_is_held_and_the_rover_is_quiet(controller):
    controller.hold(pad())
    controller.hold(pad(LB), duration=1.5)
    assert not controller.rumbles  # the rover has not started

    controller.rover.publish(DiagnosticArray())
    controller.hold(pad(LB, drive=1.0), duration=0.7)
    assert not controller.rumbles
    drive, _ = controller.hold(pad(LB, drive=1.0), duration=1.2)
    # The driver accepts only this type and id, and an intensity from 0 to 1.
    rumble = controller.rumbles[-1]
    assert (rumble.type, rumble.id, rumble.intensity) == (JoyFeedback.TYPE_RUMBLE, 0, 1.0)
    assert drive.twist.linear.x == pytest.approx(0.25)  # the warning changes no command

    controller.hold(pad())
    controller.hold(pad(), duration=0.5)
    assert not controller.rumbles
    controller.rover.publish(DiagnosticArray())
    controller.hold(pad(LB), duration=0.5)
    assert not controller.rumbles


@pytest.mark.parametrize('signal_number', [signal.SIGINT, signal.SIGTERM])
def test_sends_one_zero_on_shutdown(signal_number):
    """ros2 launch stops a node with SIGINT, then SIGTERM if it stays up."""
    domain = domain_id() + 1
    teleop = Path(get_package_prefix('innex_teleop')) / 'lib' / 'innex_teleop' / 'teleop'
    process = subprocess.Popen(
        [str(teleop)], env=dict(os.environ, ROS_DOMAIN_ID=str(domain)))
    controller = Controller(domain)
    try:
        controller.wait_for_teleop()
        controller.hold(pad(LB))
        drive, _ = controller.hold(pad(LB, drive=1.0))
        assert drive.twist.linear.x > 0
        controller.clear()
        process.send_signal(signal_number)
        assert process.wait(timeout=10) == 0
        controller.spin(0.5)
        assert len(controller.drives) == 1 and len(controller.mechanisms) == 1
        assert is_zero(controller.drives[0], controller.mechanisms[0])
    finally:
        controller.close()
        process.kill()
        process.wait()
