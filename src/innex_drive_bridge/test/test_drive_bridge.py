"""Test ROS 2 QoS, arrival watchdog, virtual serial writes, and XML launch shutdown."""

import math
import os
import pty
import selectors
import signal
import subprocess
import time

from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus
from frames import decode, fields, status_frame
from geometry_msgs.msg import TwistStamped
from innex_drive_bridge.drive_bridge import DriveBridge
from innex_drive_bridge.protocol import (
    ARMED, CHAIN_ALARM, CHAIN_STALLED, COMMAND_SIZE, ESTOP_LATCHED, LADDER_AT_UP, MOTOR_POWER_OK,
    TIMEOUT_FAULT, VIBRATION_ON)
from innex_interfaces.msg import MechanismCommand, MechanismState
import rclpy
from rclpy.qos import HistoryPolicy, QoSProfile, ReliabilityPolicy
import serial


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


def make_mechanisms(**values):
    """Build a MechanismCommand, stamped now."""
    msg = MechanismCommand(**values)
    sec, nanosec = divmod(time.time_ns(), 1_000_000_000)
    msg.header.stamp.sec = sec
    msg.header.stamp.nanosec = nanosec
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


def test_virtual_serial_shutdown_zero_and_unplug(monkeypatch):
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

        # Shut down while moving and verify the final (0, 0) frame reaches /dev/pts. The frame
        # before it is still leaving the port, as it can be over USB.
        queued = iter([COMMAND_SIZE])
        monkeypatch.setattr(serial.Serial, 'out_waiting', property(lambda _: next(queued, 0)))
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

    def hold(linear_x, seconds, start=False):
        """Publish both at 20 Hz. Return the wheel targets and the Start bits sent."""
        received = b''
        for _ in range(round(seconds * 20)):
            publisher.publish(make_cmd(linear_x=linear_x))
            mechanisms.publish(make_mechanisms(rearm=start))
            end = time.monotonic() + 0.05
            while time.monotonic() < end:
                rclpy.spin_once(node, timeout_sec=0.01)
            if teensy:
                try:
                    received += os.read(teensy[0], 4096)
                except BlockingIOError:
                    pass
        frames = [fields(received[i:i + COMMAND_SIZE])
                  for i in range(0, len(received) - COMMAND_SIZE + 1, COMMAND_SIZE)]
        return [frame[2:4] for frame in frames], {frame[0] & 1 for frame in frames}

    try:
        publisher = node.create_publisher(TwistStamped, '/cmd_vel', 1)
        mechanisms = node.create_publisher(MechanismCommand, '/mechanism_cmd', 1)
        spin_until(node, lambda: node.fault is not None)
        spin_until(node, lambda: publisher.get_subscription_count()
                   and mechanisms.get_subscription_count())

        for _ in range(2):
            plug_in()
            spin_until(node, lambda: node.armed)
            held, starts = hold(0.0765, 0.7, start=True)
            assert held and set(held) == {(0, 0)} and starts == {0}
            targets, starts = hold(0.0, 0.2)
            assert set(targets) == {(0, 0)} and starts == {0}
            targets, starts = hold(0.0765, 0.3, start=True)  # a fresh press
            assert targets[-1] == (500, 500) and 1 in starts

            unplug()
            spin_until(node, lambda: node.fault is not None)
            assert node.watchdog.command == (0, 0)
            assert node.watchdog.needs_zero
            assert node.mechanisms.command == (0, 0, 0, False, False)
            assert node.mechanisms.needs_zero
            hold(0.0, 0.2)  # centring the stick now does not count
            hold(0.0765, 0.2, start=True)
    finally:
        node.close()
        node.destroy_node()
        rclpy.shutdown()
        for descriptor in teensy:
            os.close(descriptor)


def test_belt_limits_speed_and_silent_mechanisms_stop():
    """Send straight and at most 0.05 m/s with the belt on, until it is off and sticks centred."""
    rclpy.init()
    node = DriveBridge()
    try:
        drive = node.create_publisher(TwistStamped, '/cmd_vel', 1)
        mechanisms = node.create_publisher(MechanismCommand, '/mechanism_cmd', 1)
        spin_until(node, lambda: node.armed and drive.get_subscription_count()
                   and mechanisms.get_subscription_count())

        def hold(linear_x, angular_z=0.0, seconds=0.2, silent=False, **values):
            """Publish both at 20 Hz, unless mechanisms are silent. Return the last frame."""
            for _ in range(round(seconds * 20)):
                drive.publish(make_cmd(linear_x=linear_x, angular_z=angular_z))
                if not silent:
                    mechanisms.publish(make_mechanisms(**values))
                end = time.monotonic() + 0.05
                while time.monotonic() < end:
                    rclpy.spin_once(node, timeout_sec=0.01)
            flags, _, left, right, lift, chain, gate = fields(node.last_frame)
            return (left, right), (lift, chain, gate, flags)

        hold(0.0)
        wheels, sent = hold(
            0.0, ladder_lift=1.0, ladder_chain=-0.5, gate=-2.0, vibration=True)
        assert sent == (1000, -500, -1000, 2)

        slow = 326  # 0.05 m/s at a 0.153 m wheel radius
        for chain in (1.0, -1.0):
            for speed, limited in ((0.15, slow), (-0.15, -slow)):
                hold(0.0)
                wheels, sent = hold(speed, 0.45, ladder_chain=chain)
                assert wheels == (limited, limited) and sent[1] == chain * 1000
                # Belt off with the stick still held: nothing speeds up.
                wheels, sent = hold(speed, 0.45)
                assert wheels == (limited, limited) and sent[1] == 0
                hold(0.0)
                wheels, _ = hold(speed, 0.45)
                assert wheels[0] != wheels[1] and max(map(abs, wheels)) > 900

        # The mechanism topic goes quiet with the belt on. Its outputs stop, and the wheels
        # stay slow.
        hold(0.0)
        hold(0.15, ladder_lift=1.0, ladder_chain=1.0)
        wheels, sent = hold(0.15, seconds=0.7, silent=True)
        assert wheels == (slow, slow) and sent == (0, 0, 0, 0)

        # A command the bridge refuses stops the wheels. That is not the sticks being centred.
        hold(0.0)
        hold(0.15, ladder_chain=1.0)
        hold(0.15)  # belt off, stick still held
        drive.publish(make_cmd(frame_id='map', linear_x=0.15))
        spin_until(node, lambda: node.state == 'invalid_frame'
                   and decode(node.last_frame)[1:] == (0, 0))
        wheels, _ = hold(0.15)
        assert wheels == (slow, slow)

        # A number that is not finite stops every mechanism at once.
        hold(0.0)
        hold(0.0, ladder_chain=1.0, gate=1.0)
        _, sent = hold(0.0, ladder_chain=math.nan, gate=1.0)
        assert sent == (0, 0, 0, 0)
    finally:
        node.close()
        node.destroy_node()
        rclpy.shutdown()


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


def test_pause_during_a_write_is_not_a_fault(monkeypatch):
    """Keep the port open when a busy computer pauses the bridge after the frame has gone."""
    master, slave = pty.openpty()
    rclpy.init(args=['--ros-args', '-p', 'dry_run:=false',
                     '-p', f'serial_port:={os.ttyname(slave)}'])
    node = DriveBridge()
    real_write = os.write

    def write_then_pause(fd, data):
        count = real_write(fd, data)
        time.sleep(0.05)
        return count

    try:
        spin_until(node, lambda: node.armed)
        monkeypatch.setattr(os, 'write', write_then_pause)
        node.on_timer()
        assert node.fault is None
    finally:
        node.close()
        node.destroy_node()
        rclpy.shutdown()
        os.close(master)
        os.close(slave)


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
        expect(warn, 'No commands: check teleop and the Wi-Fi')
        expect(warn, 'Centre the sticks to start', linear_x=0.0765)
        expect(ok, 'Ready', linear_x=0.0)
        expect(ok, 'Sending drive commands', linear_x=0.0765)
        expect(warn, 'Commands must use the base_link frame', linear_x=0.0765, frame_id='map')
        expect(warn, 'Commands contain an invalid speed', linear_x=math.nan)
        expect(ok, 'Ready', linear_x=0.0)
        expect(warn, 'No commands: check teleop and the Wi-Fi')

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


def test_reports_what_the_teensy_says_and_nothing_old():
    """Publish the Teensy's state and why the rover is still. Forget both when it goes quiet."""
    master, slave = pty.openpty()
    os.set_blocking(master, False)
    rclpy.init(args=['--ros-args', '-p', 'dry_run:=false',
                     '-p', f'serial_port:={os.ttyname(slave)}'])
    node = DriveBridge()
    states = []
    try:
        node.create_subscription(MechanismState, '/mechanism_state', states.append, 10)
        drive = node.create_publisher(TwistStamped, '/cmd_vel', 1)
        mechanisms = node.create_publisher(MechanismCommand, '/mechanism_cmd', 1)
        spin_until(node, lambda: node.armed and drive.get_subscription_count()
                   and mechanisms.get_subscription_count())

        def run(reply, seconds=0.5, linear_x=0.0, ladder_chain=0.0, vibration=False):
            """Command at 20 Hz, with a reply split in two. Return the state and the sentence."""
            for _ in range(round(seconds * 20)):
                drive.publish(make_cmd(linear_x=linear_x))
                mechanisms.publish(make_mechanisms(
                    ladder_chain=ladder_chain, vibration=vibration))
                for part in (reply[:7], reply[7:]):
                    if part:
                        os.write(master, part)
                    end = time.monotonic() + 0.025
                    while time.monotonic() < end:
                        rclpy.spin_once(node, timeout_sec=0.01)
                try:
                    os.read(master, 4096)
                except BlockingIOError:
                    pass
            return states[-1], node.explain()

        ok, warn = DiagnosticStatus.OK, DiagnosticStatus.WARN
        quiet = (DiagnosticStatus.ERROR,
                 'No reply from the Teensy: check its firmware and USB cable')
        assert run(b'')[1] == quiet

        live = MOTOR_POWER_OK | ARMED
        for flags, level, sentence in (
                (ESTOP_LATCHED, warn, 'No motor power: check the E-stop, fuses and battery'),
                (MOTOR_POWER_OK | ESTOP_LATCHED, warn,
                 'Press Start with LB up and everything let go'),
                (MOTOR_POWER_OK, warn, 'Let go of the sticks and buttons to start'),
                (live, ok, 'Ready')):
            assert run(status_frame(flags))[1] == (level, sentence)
        assert run(status_frame(live), linear_x=0.0765)[1] == (ok, 'Sending drive commands')
        assert run(status_frame(live), ladder_chain=1.0)[1] == (
            ok, 'Belt limit: slow and straight until you centre the sticks')

        # A stalled belt comes first, because letting go also clears the driver's alarm.
        stalled = (warn, 'Belt stalled: let go of the trigger, then try again')
        alarm = (warn, 'Belt driver alarm: let go of the trigger. If it stays, check the belt')
        for flags, expected in ((CHAIN_STALLED, stalled), (CHAIN_STALLED | CHAIN_ALARM, stalled),
                                (CHAIN_ALARM, alarm)):
            assert run(status_frame(live | flags), ladder_chain=1.0)[1] == expected
        assert run(status_frame(MOTOR_POWER_OK | ESTOP_LATCHED | CHAIN_STALLED))[1] == (
            warn, 'Press Start with LB up and everything let go')

        # RB held: nothing to say on a new press or while the motors run, only if they do not.
        assert run(status_frame(live))[1] == (ok, 'Ready')
        assert run(status_frame(live), seconds=0.1, vibration=True)[1] == (ok, 'Ready')
        assert run(status_frame(live | VIBRATION_ON), vibration=True)[1] == (ok, 'Ready')
        assert run(status_frame(live), vibration=True)[1] == (
            warn, 'No vibration: let go of RB, then press it with the sticks centred')
        assert run(status_frame(live))[1] == (ok, 'Ready')

        # The link drops with the sticks centred and the belt trigger held.
        spin_until(node, lambda: node.mechanisms.needs_zero)
        assert run(status_frame(live), ladder_chain=1.0)[1] == (
            warn, 'Let go of the sticks and buttons to start')
        assert run(status_frame(live))[1] == (ok, 'Ready')

        # An encoder fault shows while the rover can move, and hides no reason why it cannot.
        for fault, sides in ((1, 'left'), (2, 'right'), (3, 'left and right')):
            assert run(status_frame(live, fault_code=fault), linear_x=0.0765)[1] == (
                warn, f'The {sides} wheels got stuck, or an encoder failed')
        assert run(status_frame(MOTOR_POWER_OK, fault_code=1))[1] == (
            warn, 'Let go of the sticks and buttons to start')
        assert run(status_frame(live, fault_code=1), ladder_chain=1.0)[1] == (
            warn, 'The left wheels got stuck, or an encoder failed')

        names = ('armed', 'motor_power_ok', 'estop_latched', 'chain_stalled', 'chain_alarm',
                 'vibration_on', 'ladder_at_up')
        bits = (ARMED, MOTOR_POWER_OK, ESTOP_LATCHED, CHAIN_STALLED, CHAIN_ALARM, VIBRATION_ON,
                LADDER_AT_UP)
        for name, bit in zip(names, bits):
            state, _ = run(status_frame(bit), seconds=0.25)
            assert [n for n in names if getattr(state, n)] == [name]

        state, _ = run(status_frame(
            live | TIMEOUT_FAULT, belt_pulses=36, gate_percent=40, battery_mv=25600))
        assert (state.belt_pulses, state.gate_percent, state.battery_mv) == (36, 40, 25600)
        assert state.armed

        state, sentence = run(b'')
        assert sentence == quiet
        assert not (state.armed or state.motor_power_ok or state.belt_pulses or state.battery_mv)
        assert state.gate_percent == MechanismState.GATE_UNKNOWN
    finally:
        node.close()
        node.destroy_node()
        rclpy.shutdown()
        os.close(master)
        os.close(slave)
