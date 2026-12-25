"""Test ROS 2 QoS, arrival watchdog, virtual serial writes, and XML launch shutdown."""

import math
import os
import pty
import selectors
import signal
import subprocess
import time

from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus
from frames import decode
from geometry_msgs.msg import TwistStamped
from innex_drive_bridge.drive_bridge import DriveBridge
from innex_drive_bridge.protocol import COMMAND_SIZE
import rclpy
from rclpy.qos import HistoryPolicy, QoSProfile, ReliabilityPolicy


def spin_until(node, predicate, timeout_s=3.0):
    """Spin node until predicate returns truthy or raise AssertionError."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        rclpy.spin_once(node, timeout_sec=0.01)
        if predicate():
            return
    raise AssertionError('Timed out waiting for condition')


def make_cmd(frame_id='base_link', linear_x=0.0765, angular_z=0.0, sec=None, nanosec=0):
    """Build a TwistStamped command, stamped now unless a time is given."""
    if sec is None:
        sec, nanosec = divmod(time.time_ns(), 1_000_000_000)
    msg = TwistStamped()
    msg.header.frame_id = frame_id
    msg.header.stamp.sec = sec
    msg.header.stamp.nanosec = nanosec
    msg.twist.linear.x = linear_x
    msg.twist.angular.z = angular_z
    return msg


def test_clock_offset_backwards_step_and_late_commands():
    """Accept any constant clock offset. Refuse a backwards step and late commands until zero."""
    rclpy.init()
    node = DriveBridge()
    try:
        qos = node.subscription.qos_profile
        assert qos.depth == 1
        assert qos.reliability == ReliabilityPolicy.BEST_EFFORT
        assert qos.history == HistoryPolicy.KEEP_LAST

        pub_qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE)
        publisher = node.create_publisher(TwistStamped, '/cmd_vel', pub_qos)
        spin_until(node, lambda: node.armed and publisher.get_subscription_count() > 0)
        forward, back = (500, 500), (-500, -500)

        def send(linear_x, clock_offset_s, seconds=0.0, frame_id='base_link'):
            """Publish at 20 Hz for a while. Return every wheel target sent meanwhile."""
            seen, end = set(), time.monotonic() + max(seconds, 0.1)
            while time.monotonic() < end:
                stamp = time.time_ns() + int(clock_offset_s * 1e9)
                publisher.publish(make_cmd(
                    frame_id, linear_x, sec=stamp // 10**9, nanosec=stamp % 10**9))
                pause = time.monotonic() + 0.05
                while time.monotonic() < pause:
                    rclpy.spin_once(node, timeout_sec=0.01)
                    seen.add(decode(node.last_frame)[1:])
            return seen

        # A laptop 60 s ahead works, but only after a zero command.
        assert send(0.0765, 60, 0.3) == {(0, 0)}
        send(0.0, 60)
        assert forward in send(0.0765, 60, 0.3)
        assert decode(node.last_frame)[1:] == forward

        # The clock steps back an hour. The first such message stops the wheels, and motion
        # stays off, however often it is asked for, until a zero command.
        send(-0.0765, 60 - 3600, 0.05)
        assert send(-0.0765, 60 - 3600, 0.7) == {(0, 0)}
        send(0.0, 60 - 3600)
        assert back in send(-0.0765, 60 - 3600, 0.3)

        # Messages that arrive 0.3 s late do not keep the rover moving. The 500 ms runs from
        # the last one that came on time, although new ones never stop arriving.
        late = 60 - 3600 - 0.3
        spin_until(node, lambda: time.monotonic_ns() - node.watchdog.received_ns > 300_000_000)
        assert decode(node.last_frame)[1:] == back
        send(-0.0765, late, 0.4)
        assert node.state == 'command_timeout'
        assert send(-0.0765, late, 0.3) == {(0, 0)}

        # After a stop, a late zero does not allow motion again.
        send(0.0, late)
        assert send(-0.0765, 60 - 3600, 0.2) == {(0, 0)}

        # While moving, a late zero stops the wheels at once.
        send(0.0, 60 - 3600)
        send(0.0765, 60 - 3600, 0.2)
        spin_until(node, lambda: time.monotonic_ns() - node.watchdog.received_ns > 300_000_000)
        assert decode(node.last_frame)[1:] == forward
        send(0.0, late)
        assert decode(node.last_frame)[1:] == (0, 0)

        # Wrong frame_id or NaN velocity clears motion on the next timer tick, as before.
        send(0.0, 60 - 3600)
        assert forward in send(0.0765, 60 - 3600, 0.2)
        send(0.0765, 60 - 3600, frame_id='map')
        assert node.state == 'invalid_frame' and decode(node.last_frame)[1:] == (0, 0)
        assert forward in send(0.0765, 60 - 3600, 0.2)
        send(math.nan, 60 - 3600)
        assert node.state == 'invalid_velocity' and decode(node.last_frame)[1:] == (0, 0)

        # Silence still stops the wheels after 500 ms, as before.
        assert forward in send(0.0765, 60 - 3600, 0.2)
        spin_until(
            node,
            lambda: node.state == 'command_timeout' and decode(node.last_frame)[1:] == (0, 0),
        )
    finally:
        node.close()
        node.destroy_node()
        rclpy.shutdown()


def test_paused_sim_clock_still_sends_zeros():
    """Keep the 50 Hz safety timer running on STEADY_TIME when /clock is paused."""
    rclpy.init(args=['--ros-args', '-p', 'use_sim_time:=true'])
    node = DriveBridge()
    try:
        assert node.get_clock().now().nanoseconds == 0
        spin_until(node, lambda: node.armed)
        assert decode(node.last_frame)[1:] == (0, 0)
    finally:
        node.close()
        node.destroy_node()
        rclpy.shutdown()


def test_virtual_serial_shutdown_zero_and_unplug():
    """Deliver startup zero, motion, and shutdown zero over /dev/pts, and latch unplug."""
    master, slave = pty.openpty()
    port = os.ttyname(slave)
    os.set_blocking(master, False)
    received = bytearray()
    frames = []

    def read_frames():
        while True:
            try:
                chunk = os.read(master, 4096)
                if not chunk:
                    break
                received.extend(chunk)
            except (BlockingIOError, OSError):
                break
        while len(received) >= COMMAND_SIZE:
            frames.append(decode(bytes(received[:COMMAND_SIZE])))
            del received[:COMMAND_SIZE]
        return frames

    rclpy.init(args=['--ros-args', '-p', 'dry_run:=false', '-p', f'serial_port:={port}'])
    node = DriveBridge()
    try:
        spin_until(node, read_frames)
        assert frames[0][1:] == (0, 0)

        pub_qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE)
        publisher = node.create_publisher(TwistStamped, '/cmd_vel', pub_qos)
        spin_until(node, lambda: publisher.get_subscription_count() > 0)
        publisher.publish(make_cmd(linear_x=0.0))
        spin_until(node, lambda: node.watchdog.received_ns is not None)
        publisher.publish(make_cmd(linear_x=0.0765))
        spin_until(node, lambda: read_frames()[-1][1:] == (500, 500))

        # Shut down while moving and verify the final (0, 0) frame reaches /dev/pts.
        node.close()
        read_frames()
        assert frames[-1][1:] == (0, 0)
        assert all(b[0] > a[0] for a, b in zip(frames, frames[1:]))
    finally:
        node.destroy_node()
        rclpy.shutdown()
        os.close(master)
        os.close(slave)

    # Separate check: unplugging the virtual USB peer latches serial_fault.
    master2, slave2 = pty.openpty()
    port2 = os.ttyname(slave2)
    rclpy.init(args=['--ros-args', '-p', 'dry_run:=false', '-p', f'serial_port:={port2}'])
    node2 = DriveBridge()
    try:
        spin_until(node2, lambda: node2.armed)
        os.close(master2)
        master2 = None
        spin_until(node2, lambda: node2.fault is not None)
        assert not node2.armed
        assert node2.watchdog.command == (0, 0)
        assert node2.state == 'serial_fault'
    finally:
        node2.close()
        node2.destroy_node()
        rclpy.shutdown()
        if master2 is not None:
            os.close(master2)
        os.close(slave2)


def test_reconnects_and_needs_a_centred_stick(tmp_path):
    """Start with no Teensy, find it, lose it and find it again, with the stick held."""
    port = tmp_path / 'teensy'
    rclpy.init(args=['--ros-args', '-p', 'dry_run:=false', '-p', f'serial_port:={port}'])
    node = DriveBridge()
    teensy = []

    def plug_in():
        master, slave = pty.openpty()
        os.set_blocking(master, False)
        port.symlink_to(os.ttyname(slave))
        teensy[:] = [master, slave]

    def unplug():
        port.unlink()
        for descriptor in teensy:
            os.close(descriptor)
        teensy.clear()

    def hold(linear_x, seconds):
        """Publish at 20 Hz. Return the wheel targets that reach the Teensy."""
        received = b''
        for _ in range(round(seconds * 20)):
            publisher.publish(make_cmd(linear_x=linear_x))
            end = time.monotonic() + 0.05
            while time.monotonic() < end:
                rclpy.spin_once(node, timeout_sec=0.01)
            if teensy:
                try:
                    received += os.read(teensy[0], 4096)
                except BlockingIOError:
                    pass
        return [decode(received[i:i + COMMAND_SIZE])[1:]
                for i in range(0, len(received) - COMMAND_SIZE + 1, COMMAND_SIZE)]

    try:
        publisher = node.create_publisher(TwistStamped, '/cmd_vel', 1)
        spin_until(node, lambda: node.fault is not None)
        spin_until(node, lambda: publisher.get_subscription_count() > 0)

        for _ in range(2):
            plug_in()
            spin_until(node, lambda: node.armed)
            held = hold(0.0765, 0.7)
            assert held and set(held) == {(0, 0)}
            assert set(hold(0.0, 0.2)) == {(0, 0)}
            assert hold(0.0765, 0.3)[-1] == (500, 500)

            unplug()
            spin_until(node, lambda: node.fault is not None)
            assert node.watchdog.command == (0, 0)
            assert node.watchdog.needs_zero
            hold(0.0, 0.2)  # centring the stick now does not count
            hold(0.0765, 0.2)
    finally:
        node.close()
        node.destroy_node()
        rclpy.shutdown()
        for descriptor in teensy:
            os.close(descriptor)


def test_restart_sequence_stays_ahead():
    """Start a new bridge session with a sequence number higher than the prior run."""
    rclpy.init()
    first = DriveBridge()
    try:
        for _ in range(3):
            first.on_timer()
        last_sent = (first.sequence - 1) & 0xFFFFFFFF
    finally:
        first.close()
        first.destroy_node()

    time.sleep(0.1)
    second = DriveBridge()
    try:
        delta = (second.sequence - last_sent) & 0xFFFFFFFF
        assert 0 < delta < 0x80000000
    finally:
        second.close()
        second.destroy_node()
        rclpy.shutdown()


def test_partial_and_backlogged_write_latch_fault():
    """Latch serial_fault rather than queueing behind old bytes or sending half a frame."""
    class FakePort:
        is_open = True
        out_waiting = 1

        def write(self, frame):
            return len(frame)

        def reset_output_buffer(self):
            self.out_waiting = 0

        def close(self):
            self.is_open = False

    rclpy.init()
    node = DriveBridge()
    try:
        node.port = FakePort()
        node.on_timer()
        assert node.state == 'serial_fault'
        assert node.fault is not None
    finally:
        node.close()
        node.destroy_node()
        rclpy.shutdown()


def test_xml_launch_ctrl_c():
    """Start drive_bridge.launch.xml and confirm clean exit on Ctrl+C."""
    process = subprocess.Popen(
        ['ros2', 'launch', 'innex_drive_bridge', 'drive_bridge.launch.xml'],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        start_new_session=True,
    )
    output = ''
    selector = selectors.DefaultSelector()
    selector.register(process.stdout, selectors.EVENT_READ)
    try:
        deadline = time.monotonic() + 10.0
        while 'state=startup_zero_sent' not in output and time.monotonic() < deadline:
            if selector.select(timeout=0.1):
                # readline() can hold back a second line where select() cannot see it.
                text = os.read(process.stdout.fileno(), 4096).decode()
                if not text:
                    break
                output += text
        assert 'dry_run=True' in output, output
        assert 'state=startup_zero_sent' in output, output

        os.killpg(process.pid, signal.SIGINT)
        tail, _ = process.communicate(timeout=10)
        output += tail
        assert process.returncode == 0, output
        assert 'process has finished cleanly' in output, output
        assert '[drive_bridge-1] Traceback' not in output, output
    finally:
        selector.close()
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()


def test_post_timeout_zero_latch_and_drive_status():
    """Hold zero after a 500 ms timeout until an explicit zero command re-arms motion."""
    rclpy.init()
    node = DriveBridge()
    statuses = []
    try:
        node.create_subscription(DiagnosticArray, '/drive/status', statuses.append, 10)
        pub_qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE)
        publisher = node.create_publisher(TwistStamped, '/cmd_vel', pub_qos)
        spin_until(node, lambda: node.armed and publisher.get_subscription_count() > 0)

        publisher.publish(make_cmd(linear_x=0.0))
        spin_until(node, lambda: node.watchdog.received_ns is not None)
        # Drive, then let the 500 ms watchdog fire and latch timed_out.
        publisher.publish(make_cmd(linear_x=0.0765))
        spin_until(node, lambda: decode(node.last_frame)[1:] == (500, 500))
        spin_until(
            node,
            lambda: node.watchdog.needs_zero and node.state == 'command_timeout'
            and decode(node.last_frame)[1:] == (0, 0),
        )

        # A delayed non-zero command must not clear the timeout latch or resume motion.
        publisher.publish(make_cmd(linear_x=0.0765))
        deadline = time.monotonic() + 0.15
        while time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=0.01)
            assert node.watchdog.needs_zero
            assert decode(node.last_frame)[1:] == (0, 0)

        # An explicit zero command clears the latch, allowing subsequent motion.
        publisher.publish(make_cmd(linear_x=0.0, angular_z=0.0))
        spin_until(node, lambda: not node.watchdog.needs_zero)
        assert decode(node.last_frame)[1:] == (0, 0)

        publisher.publish(make_cmd(linear_x=0.0765))
        spin_until(node, lambda: decode(node.last_frame)[1:] == (500, 500))

        # Verify /drive/status published timed_out and armed transitions with expected keys.
        spin_until(node, lambda: any(
            {kv.key: kv.value for kv in msg.status[0].values}.get('watchdog_state') == 'armed'
            for msg in statuses
        ))
        seen_states = set()
        for msg in statuses:
            assert len(msg.status) == 1
            entry = msg.status[0]
            kv = {item.key: item.value for item in entry.values}
            expected_keys = {
                'dry_run', 'watchdog_state', 'serial_fault',
                'command_age_s', 'last_seq',
            }
            assert expected_keys <= set(kv)
            assert kv['dry_run'] == 'true'
            assert kv['serial_fault'] == 'none'
            seen_states.add((kv['watchdog_state'], entry.level))
        assert ('timed_out', DiagnosticStatus.WARN) in seen_states
        assert ('armed', DiagnosticStatus.OK) in seen_states
    finally:
        node.close()
        node.destroy_node()
        rclpy.shutdown()


def test_status_says_why_the_rover_is_not_moving():
    """Publish one plain sentence for each reason."""
    rclpy.init()
    node = DriveBridge()
    messages = []
    try:
        node.create_subscription(
            DiagnosticArray, '/drive/status',
            lambda array: messages.append((array.status[0].level, array.status[0].message)), 10)
        publisher = node.create_publisher(TwistStamped, '/cmd_vel', 1)
        spin_until(node, lambda: node.armed and publisher.get_subscription_count() > 0)

        def expect(level, sentence, **command):
            """Send one command at 20 Hz, if there is one, until the status matches."""
            messages.clear()
            deadline = time.monotonic() + 2.0
            while (level, f'Dry run, no Teensy: {sentence}') not in messages:
                assert time.monotonic() < deadline, messages
                if command:
                    publisher.publish(make_cmd(**command))
                rclpy.spin_once(node, timeout_sec=0.05)

        ok, warn = DiagnosticStatus.OK, DiagnosticStatus.WARN
        expect(warn, 'No commands: hold LB, or check the link')
        expect(warn, 'Centre the sticks to start', linear_x=0.0765)
        expect(ok, 'Ready', linear_x=0.0)
        expect(ok, 'Sending drive commands', linear_x=0.0765)
        expect(warn, 'Commands must use the base_link frame', linear_x=0.0765, frame_id='map')
        expect(warn, 'Commands contain an invalid speed', linear_x=math.nan)
        expect(ok, 'Ready', linear_x=0.0)
        expect(warn, 'No commands: hold LB, or check the link')

        node.fault = 'unplugged'
        assert node.explain() == (
            DiagnosticStatus.ERROR, 'Cannot reach the Teensy: check its USB cable')
        node.fault = None
        node.watchdog.received_ns = time.monotonic_ns()
        node.watchdog.late_ns = 400_000_000
        assert node.explain() == (warn, 'Commands arrive 400 ms late')
    finally:
        node.close()
        node.destroy_node()
        rclpy.shutdown()
