"""Bridge /cmd_vel commands to the Teensy 4.1 over USB serial."""

import math
import signal
import termios
import time

from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus, KeyValue
from geometry_msgs.msg import TwistStamped
from innex_drive_bridge.command_watchdog import CommandWatchdog, LATE_NS, STOP, TIMEOUT_NS
from innex_drive_bridge.protocol import encode, MAX_WHEEL_RAD_S, wheel_targets
from rcl_interfaces.msg import ParameterDescriptor
import rclpy
from rclpy.clock import Clock, ClockType
from rclpy.executors import ExternalShutdownException, SingleThreadedExecutor
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, HistoryPolicy, QoSProfile, ReliabilityPolicy
from rclpy.signals import SignalHandlerOptions
import serial

REOPEN_NS = 500_000_000
SHUTDOWN_DRAIN_S = 0.05
STATUS_RATE_HZ = 5.0
WRITE_TIMEOUT_S = 0.01


class DriveBridge(Node):
    """Convert fresh /cmd_vel commands into 18-byte Teensy frames at a steady rate."""

    def __init__(self):
        """Validate parameters. The first timer tick opens the serial port."""
        super().__init__('drive_bridge')

        read_only = ParameterDescriptor(read_only=True)
        self.dry_run = self.declare_parameter('dry_run', True, read_only).value
        self.serial_port = self.declare_parameter('serial_port', '', read_only).value
        rate = self.declare_parameter('send_rate_hz', 50.0, read_only).value
        self.radius = self.declare_parameter('wheel_radius_m', 0.153, read_only).value
        self.track = self.declare_parameter('track_width_m', 0.675, read_only).value
        self.max_wheel_rad_s = self.declare_parameter(
            'max_wheel_rad_s', MAX_WHEEL_RAD_S, read_only).value
        self.command_frame = self.declare_parameter(
            'command_frame', 'base_link', read_only).value

        if not math.isfinite(rate) or not 20.0 <= rate <= 100.0:
            raise ValueError('send_rate_hz must be between 20 and 100 Hz')

        if not self.command_frame:
            raise ValueError('command_frame must not be empty')

        wheel_targets(0.0, 0.0, self.radius, self.track, self.max_wheel_rad_s)

        if not self.dry_run:
            if self.get_parameter('use_sim_time').value:
                raise ValueError('Serial mode cannot use simulation time')

            if not self.serial_port:
                raise ValueError('serial_port is required when dry_run is false')

        self.port = None
        self.next_open_ns = 0
        self.sequence = (time.monotonic_ns() // 1_000_000) & 0xFFFFFFFF
        self.last_seq = None
        self.watchdog = CommandWatchdog()
        self.armed = False
        self.fault = None
        self.last_frame = None
        self.state = 'waiting_for_startup_zero'
        self.last_report = None
        self._last_watchdog_state = None

        qos = QoSProfile(
            history=HistoryPolicy.KEEP_LAST,
            depth=1,
            reliability=ReliabilityPolicy.BEST_EFFORT,
            durability=DurabilityPolicy.VOLATILE,
        )
        steady_clock = Clock(clock_type=ClockType.STEADY_TIME)
        self.subscription = self.create_subscription(
            TwistStamped, '/cmd_vel', self.on_command, qos)
        self.status_publisher = self.create_publisher(
            DiagnosticArray, '/drive/status', 10)
        self.timer = self.create_timer(
            1.0 / rate, self.on_timer, clock=steady_clock)
        self.status_timer = self.create_timer(
            1.0 / STATUS_RATE_HZ, self.publish_status, clock=steady_clock)

        self.publish_status()
        self.get_logger().info(f'Drive bridge started; dry_run={self.dry_run}; watchdog=500 ms')

    @property
    def target(self):
        """Return the (left, right) wheel target in mrad/s."""
        return self.watchdog.command

    @property
    def timed_out(self):
        """Return whether motion is off until a zero command arrives."""
        return self.watchdog.needs_zero

    @property
    def last_command_ns(self):
        """Return when the newest command arrived, or None."""
        return self.watchdog.received_ns

    def watchdog_state(self):
        """Return the compact watchdog health state for /drive/status."""
        if self.fault is not None:
            return 'serial_fault'
        if not self.armed:
            return 'startup_zero'
        if self.timed_out:
            return 'timed_out'
        return 'armed'

    def explain(self):
        """Return a severity and one plain sentence on why the wheels can or cannot move."""
        if self.fault is not None:
            return DiagnosticStatus.ERROR, f'Cannot reach the Teensy over USB: {self.fault}'
        if self.state == 'invalid_frame':
            return DiagnosticStatus.WARN, f'Commands must use the {self.command_frame} frame'
        if self.state == 'invalid_velocity':
            return DiagnosticStatus.WARN, 'Commands contain an invalid speed'
        if not self.timed_out:
            moving = self.target != STOP
            return DiagnosticStatus.OK, 'Sending drive commands' if moving else 'Ready'

        received_ns = self.last_command_ns
        if received_ns is None or time.monotonic_ns() - received_ns > TIMEOUT_NS:
            return DiagnosticStatus.WARN, 'No commands: hold LB, or check the link'
        if self.watchdog.late_ns > LATE_NS:
            late_ms = round(self.watchdog.late_ns / 1_000_000)
            return DiagnosticStatus.WARN, f'Commands arrive {late_ms} ms late'
        return DiagnosticStatus.WARN, 'Centre the sticks to start'

    def publish_status(self):
        """Publish compact bridge health as a DiagnosticArray on /drive/status."""
        state = self.watchdog_state()
        self._last_watchdog_state = state

        status = DiagnosticStatus()
        status.name = 'drive_bridge'
        status.hardware_id = 'teensy_drive'
        status.level, status.message = self.explain()
        if self.dry_run:
            status.message = f'Dry run, no Teensy: {status.message}'

        if self.last_command_ns is None:
            command_age_s = 'none'
        else:
            age_s = max(0.0, (time.monotonic_ns() - self.last_command_ns) / 1_000_000_000)
            command_age_s = f'{age_s:.3f}'

        last_seq = 'none' if self.last_seq is None else str(self.last_seq)
        status.values = [
            KeyValue(key='dry_run', value=str(self.dry_run).lower()),
            KeyValue(key='watchdog_state', value=state),
            KeyValue(key='serial_fault', value=self.fault or 'none'),
            KeyValue(key='command_age_s', value=command_age_s),
            KeyValue(key='last_seq', value=last_seq),
        ]

        array = DiagnosticArray()
        array.header.stamp = self.get_clock().now().to_msg()
        array.status = [status]
        self.status_publisher.publish(array)

    def _publish_status_if_changed(self):
        if self.watchdog_state() != self._last_watchdog_state:
            self.publish_status()

    def on_command(self, message):
        """Convert a command to wheel targets and pass it to the watchdog."""
        if not self.armed or self.fault is not None:
            return

        if message.header.frame_id != self.command_frame:
            self._stop('invalid_frame')
            return

        twist = message.twist
        try:
            target = wheel_targets(
                twist.linear.x, twist.angular.z,
                self.radius, self.track, self.max_wheel_rad_s,
            )
        except ValueError:
            self._stop('invalid_velocity')
            return

        stamp = message.header.stamp
        self.watchdog.receive(
            target, stamp.sec * 1_000_000_000 + stamp.nanosec, time.monotonic_ns())
        if not self.timed_out:
            self.state = 'active'
        self._publish_status_if_changed()

    def on_timer(self):
        """Send the wheel target, which is zero whenever the watchdog has stopped the wheels."""
        now_ns = time.monotonic_ns()
        if not self.dry_run and self.port is None:
            if now_ns < self.next_open_ns or not self._open_port():
                return

        moving = self.target != STOP
        self.watchdog.expire(now_ns)
        if moving and self.target == STOP:
            self.state = 'command_timeout'
            self.get_logger().warning(
                'No /cmd_vel on time for 0.5 s. Stopped until a zero command arrives.')

        try:
            self._write_frame(*self.target)
        except (OSError, termios.error, serial.SerialException, ValueError) as exc:
            self._serial_fault(str(exc))
            return

        if not self.armed:
            self.armed = True
            self.state = 'startup_zero_sent'

        self._publish_status_if_changed()

        report = (self.target, self.state)
        if report != self.last_report:
            self.get_logger().info(f'Targets mrad/s={self.target}; state={self.state}')
            self.last_report = report

    def close(self):
        """Send one final zero frame and let it drain for up to 50 ms before closing."""
        self.timer.cancel()
        self.status_timer.cancel()
        self._stop('shutdown')

        try:
            if self.fault is None:
                self._write_frame(0, 0)
                if self.port is not None and self.port.is_open:
                    deadline = time.monotonic() + SHUTDOWN_DRAIN_S
                    while time.monotonic() < deadline and self.port.out_waiting:
                        time.sleep(0.002)
        except (OSError, termios.error, serial.SerialException, ValueError):
            pass
        finally:
            if self.port is not None and self.port.is_open:
                try:
                    self.port.close()
                except OSError:
                    pass

    def _stop(self, reason):
        self.watchdog.command = STOP
        self.state = reason

    def _open_port(self):
        """Try to open the port. Return whether it is open."""
        try:
            self.port = serial.Serial(
                port=self.serial_port,
                timeout=0,
                write_timeout=WRITE_TIMEOUT_S,
                exclusive=True,
            )
            self.port.reset_output_buffer()
        except (OSError, termios.error, serial.SerialException) as exc:
            self._serial_fault(str(exc))
            return False

        self.fault = None
        self.state = 'waiting_for_startup_zero'
        self.get_logger().info(f'Opened {self.serial_port}')
        return True

    def _serial_fault(self, reason):
        """Stop, close the port and try again in 0.5 s. Motion then needs a zero command."""
        if reason != self.fault:
            self.get_logger().error(f'Cannot reach the Teensy, trying every 0.5 s: {reason}')
        self.fault = reason
        self.armed = False
        self._stop('serial_fault')
        self.watchdog.needs_zero = True
        self._discard_and_close_port()
        self.next_open_ns = time.monotonic_ns() + REOPEN_NS
        self._publish_status_if_changed()

    def _write_frame(self, left_mrad_s, right_mrad_s):
        seq = self.sequence
        frame = encode(seq, left_mrad_s, right_mrad_s)
        self.sequence = (seq + 1) & 0xFFFFFFFF

        if self.port is not None:
            if self.port.out_waiting:
                raise serial.SerialTimeoutException('Previous frame is still queued')
            if self.port.write(frame) != len(frame):
                raise serial.SerialTimeoutException('Partial frame write')

        self.last_seq = seq
        self.last_frame = frame

    def _discard_and_close_port(self):
        if self.port is None:
            return
        try:
            if self.port.is_open:
                self.port.reset_output_buffer()
        except (OSError, termios.error):
            pass
        finally:
            try:
                self.port.close()
            except OSError:
                pass
            self.port = None


def main(args=None):
    """Spin on one thread and finish the active callback cleanly on SIGINT or SIGTERM."""
    stop_requested = False

    def request_stop(signum, frame):
        nonlocal stop_requested
        stop_requested = True

    previous = {
        signum: signal.signal(signum, request_stop)
        for signum in (signal.SIGINT, signal.SIGTERM)
    }
    node = None
    executor = None
    try:
        rclpy.init(args=args, signal_handler_options=SignalHandlerOptions.NO)
        node = DriveBridge()
        executor = SingleThreadedExecutor()
        executor.add_node(node)
        while rclpy.ok() and not stop_requested:
            executor.spin_once(timeout_sec=0.05)
    except ExternalShutdownException:
        pass
    finally:
        if executor is not None and node is not None:
            executor.remove_node(node)
        if node is not None:
            try:
                node.close()
            finally:
                node.destroy_node()
        rclpy.try_shutdown()
        for signum, handler in previous.items():
            signal.signal(signum, handler)


if __name__ == '__main__':
    main()
