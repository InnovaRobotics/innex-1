"""Bridge /cmd_vel and /mechanism_cmd to the Teensy 4.1 over USB serial."""

import math
import os
import signal
import termios
import time

from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus, KeyValue
from geometry_msgs.msg import TwistStamped
from innex_drive_bridge.command_watchdog import CommandWatchdog, LATE_NS, STOP
from innex_drive_bridge.protocol import (
    ARMED, CHAIN_ALARM, CHAIN_STALLED, encode, ESTOP_LATCHED, LADDER_AT_UP, LEFT_ENCODER_FAULT,
    MECHANISM_LIMIT, MOTOR_POWER_OK, RIGHT_ENCODER_FAULT, take_state, VIBRATION_ON, wheel_targets)
from innex_interfaces.msg import MechanismCommand, MechanismState
from rcl_interfaces.msg import ParameterDescriptor
import rclpy
from rclpy.clock import Clock, ClockType
from rclpy.executors import ExternalShutdownException, SingleThreadedExecutor
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, HistoryPolicy, QoSProfile, ReliabilityPolicy
from rclpy.signals import SignalHandlerOptions
import serial

BELT_SPEED_M_S = 0.05  # the fastest the rover moves while the belt is digging or clearing
NEUTRAL = (0, 0, 0, False, False)  # lift, belt, gate, vibration, rearm
QUIET_NS = 250_000_000  # the Teensy reports every 20 ms; after this long it is not answering
REOPEN_NS = 500_000_000
SHUTDOWN_DRAIN_S = 0.05
STATE_RATE_HZ = 10.0
STATUS_RATE_HZ = 5.0


class DriveBridge(Node):
    """Convert fresh drive and mechanism commands into Teensy frames at a steady rate."""

    def __init__(self):
        """Validate parameters. The first timer tick opens the serial port."""
        super().__init__('drive_bridge')

        read_only = ParameterDescriptor(read_only=True)
        self.dry_run = self.declare_parameter('dry_run', True, read_only).value
        self.serial_port = self.declare_parameter('serial_port', '', read_only).value
        rate = self.declare_parameter('send_rate_hz', 50.0, read_only).value
        self.radius = self.declare_parameter('wheel_radius_m', 0.153, read_only).value
        self.track = self.declare_parameter('track_width_m', 0.675, read_only).value
        self.command_frame = self.declare_parameter(
            'command_frame', 'base_link', read_only).value

        if not math.isfinite(rate) or not 20.0 <= rate <= 100.0:
            raise ValueError('send_rate_hz must be between 20 and 100 Hz')

        if not self.command_frame:
            raise ValueError('command_frame must not be empty')

        wheel_targets(0.0, 0.0, self.radius, self.track)

        if not self.dry_run:
            if self.get_parameter('use_sim_time').value:
                raise ValueError('Serial mode cannot use simulation time')

            if not self.serial_port:
                raise ValueError('serial_port is required when dry_run is false')

        self.port = None
        self.next_open_ns = 0
        self.received = bytearray()
        self.teensy = None  # the newest status frame from the Teensy
        self.teensy_ns = 0
        self.sequence = (time.monotonic_ns() // 1_000_000) & 0xFFFFFFFF
        self.last_seq = None
        self.watchdog = CommandWatchdog()  # wheels
        self.mechanisms = CommandWatchdog(NEUTRAL)
        self.belt_limit = False
        self.vibration_ok_ns = 0  # the last time vibration was on, or nobody asked for it
        self.belt_mrad_s = int(BELT_SPEED_M_S / self.radius * 1000)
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
        self.mechanism_subscription = self.create_subscription(
            MechanismCommand, '/mechanism_cmd', self.on_mechanism, qos)
        self.status_publisher = self.create_publisher(
            DiagnosticArray, '/drive/status', 10)
        self.mechanism_state_publisher = self.create_publisher(
            MechanismState, '/mechanism_state', 10)
        self.timer = self.create_timer(
            1.0 / rate, self.on_timer, clock=steady_clock)
        self.status_timer = self.create_timer(
            1.0 / STATUS_RATE_HZ, self.publish_status, clock=steady_clock)
        self.mechanism_state_timer = self.create_timer(
            1.0 / STATE_RATE_HZ, self.publish_mechanism_state, clock=steady_clock)

        self.publish_status()
        self.get_logger().info(f'Drive bridge started; dry_run={self.dry_run}; watchdog=500 ms')

    def watchdog_state(self):
        """Return the compact watchdog health state for /drive/status."""
        if self.fault is not None:
            return 'serial_fault'
        if not self.armed:
            return 'startup_zero'
        if self.watchdog.needs_zero:
            return 'timed_out'
        return 'armed'

    def teensy_status(self):
        """Return the newest status from the Teensy, or None if it has gone quiet."""
        if time.monotonic_ns() - self.teensy_ns > QUIET_NS:
            return None
        return self.teensy

    def explain(self):
        """Return a severity and one plain sentence on why the rover can or cannot move."""
        if self.fault is not None:
            return DiagnosticStatus.ERROR, 'Cannot reach the Teensy: check its USB cable'
        teensy = self.teensy_status()
        if not self.dry_run:
            if teensy is None:
                return (DiagnosticStatus.ERROR,
                        'No reply from the Teensy: check its firmware and USB cable')
            if not teensy.flags & MOTOR_POWER_OK:
                return (DiagnosticStatus.WARN,
                        'No motor power: check the E-stop, fuses and battery')
        if self.state == 'invalid_frame':
            return DiagnosticStatus.WARN, f'Commands must use the {self.command_frame} frame'
        if self.state == 'invalid_velocity':
            return DiagnosticStatus.WARN, 'Commands contain an invalid speed'
        now_ns = time.monotonic_ns()
        if self.watchdog.needs_zero:
            if self.watchdog.silent(now_ns):
                return DiagnosticStatus.WARN, 'No commands: check teleop and the Wi-Fi'
            if self.watchdog.late_ns > LATE_NS:
                late_ms = round(self.watchdog.late_ns / 1_000_000)
                return DiagnosticStatus.WARN, f'Commands arrive {late_ms} ms late'
        if teensy is not None and teensy.flags & ESTOP_LATCHED:
            return DiagnosticStatus.WARN, 'Press Start with LB up and everything let go'
        if self.watchdog.needs_zero:
            return DiagnosticStatus.WARN, 'Centre the sticks to start'
        # A button held through a dropout. bench_drive.py sends no mechanism commands at all.
        button_held = self.mechanisms.needs_zero and not self.mechanisms.silent(now_ns)
        if button_held or teensy is not None and not teensy.flags & ARMED:
            return DiagnosticStatus.WARN, 'Let go of the sticks and buttons to start'
        flags = 0 if teensy is None else teensy.flags
        if flags & CHAIN_STALLED:
            return DiagnosticStatus.WARN, 'Belt stalled: let go of the trigger, then try again'
        if flags & CHAIN_ALARM:
            return (DiagnosticStatus.WARN,
                    'Belt driver alarm: let go of the trigger. If it stays, check the belt')
        # The wait covers the Teensy's answer to a new press.
        if teensy is not None and now_ns - self.vibration_ok_ns > QUIET_NS:
            return (DiagnosticStatus.WARN,
                    'No vibration: let go of RB, then press it with the sticks centred')
        fault_code = 0 if teensy is None else teensy.fault_code
        encoders = ((LEFT_ENCODER_FAULT, 'left'), (RIGHT_ENCODER_FAULT, 'right'))
        sides = ' and '.join(side for bit, side in encoders if fault_code & bit)
        if sides:
            return DiagnosticStatus.WARN, f'The {sides} wheels got stuck, or an encoder failed'
        if self.belt_limit:
            return DiagnosticStatus.OK, 'Belt limit: slow and straight until you centre the sticks'
        moving = self.watchdog.command != STOP
        return DiagnosticStatus.OK, 'Sending drive commands' if moving else 'Ready'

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

        if self.watchdog.received_ns is None:
            command_age_s = 'none'
        else:
            age_s = max(0.0, (time.monotonic_ns() - self.watchdog.received_ns) / 1_000_000_000)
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

    def publish_mechanism_state(self):
        """Publish what the Teensy reports. While it is quiet, nothing is on and nothing is known."""
        state = MechanismState(gate_percent=MechanismState.GATE_UNKNOWN)
        state.header.stamp = self.get_clock().now().to_msg()
        teensy = self.teensy_status()
        if teensy is not None:
            state.armed = bool(teensy.flags & ARMED)
            state.motor_power_ok = bool(teensy.flags & MOTOR_POWER_OK)
            state.estop_latched = bool(teensy.flags & ESTOP_LATCHED)
            state.chain_stalled = bool(teensy.flags & CHAIN_STALLED)
            state.chain_alarm = bool(teensy.flags & CHAIN_ALARM)
            state.vibration_on = bool(teensy.flags & VIBRATION_ON)
            state.ladder_at_up = bool(teensy.flags & LADDER_AT_UP)
            state.gate_percent = teensy.gate_percent
            state.belt_pulses = teensy.belt_pulses
            state.battery_mv = teensy.battery_mv
        self.mechanism_state_publisher.publish(state)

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
            target = wheel_targets(twist.linear.x, twist.angular.z, self.radius, self.track)
        except ValueError:
            self._stop('invalid_velocity')
            return

        stamp = message.header.stamp
        self.watchdog.receive(
            target, stamp.sec * 1_000_000_000 + stamp.nanosec, time.monotonic_ns())
        if target == STOP and not self.mechanisms.command[1]:
            self.belt_limit = False  # the belt is off and the sticks are centred
        if not self.watchdog.needs_zero:
            self.state = 'active'
        self._publish_status_if_changed()

    def on_mechanism(self, message):
        """Convert a mechanism command to Teensy values and pass it to its watchdog."""
        if not self.armed or self.fault is not None:
            return

        levers = (message.ladder_lift, message.ladder_chain, message.gate)
        if not all(math.isfinite(value) for value in levers):
            self.mechanisms.command = NEUTRAL
            return

        lift, belt, gate = (round(max(-1.0, min(1.0, value)) * MECHANISM_LIMIT)
                            for value in levers)
        stamp = message.header.stamp
        self.mechanisms.receive(
            (lift, belt, gate, message.vibration, message.rearm),
            stamp.sec * 1_000_000_000 + stamp.nanosec, time.monotonic_ns())

    def on_timer(self):
        """Send both commands, each neutral whenever its watchdog has stopped it."""
        now_ns = time.monotonic_ns()
        if not self.dry_run and self.port is None:
            if now_ns < self.next_open_ns or not self._open_port():
                return

        moving = self.watchdog.command != STOP
        self.watchdog.expire(now_ns)
        self.mechanisms.expire(now_ns)
        if moving and self.watchdog.command == STOP:
            self.state = 'command_timeout'
            self.get_logger().warning(
                'No /cmd_vel on time for 0.5 s. Stopped until a zero command arrives.')

        # While the belt is commanded, drive straight and slowly. Only centred sticks end the
        # limit, in on_command, so that letting go of the belt trigger never speeds the rover up.
        left, right = self.watchdog.command
        if self.mechanisms.command[1]:
            self.belt_limit = True
        if self.belt_limit:
            straight = int((left + right) / 2)
            left = right = max(-self.belt_mrad_s, min(self.belt_mrad_s, straight))

        try:
            self._write_frame(left, right, *self.mechanisms.command)
            self._read_status()
        except (OSError, termios.error, serial.SerialException, ValueError) as exc:
            self._serial_fault(str(exc))
            return

        shaking = self.teensy is not None and self.teensy.flags & VIBRATION_ON
        if shaking or not self.mechanisms.command[3]:
            self.vibration_ok_ns = now_ns

        if not self.armed:
            self.armed = True
            self.state = 'startup_zero_sent'

        self._publish_status_if_changed()

        report = ((left, right), self.state)
        if report != self.last_report:
            self.get_logger().info(f'Targets mrad/s={(left, right)}; state={self.state}')
            self.last_report = report

    def close(self):
        """Send one final zero frame, and close the port once it has gone."""
        self.timer.cancel()
        self.status_timer.cancel()
        self.mechanism_state_timer.cancel()
        self._stop('shutdown')

        try:
            if self.fault is None:
                self._drain()  # the last frame can still be on its way out
                self._write_frame(0, 0)
                self._drain()
        except (OSError, termios.error, serial.SerialException, ValueError):
            pass
        finally:
            if self.port is not None and self.port.is_open:
                try:
                    self.port.close()
                except OSError:
                    pass

    def _drain(self):
        """Wait up to 50 ms for the port to send what it holds."""
        deadline = time.monotonic() + SHUTDOWN_DRAIN_S
        while self.port is not None and self.port.out_waiting and time.monotonic() < deadline:
            time.sleep(0.002)

    def _stop(self, reason):
        self.watchdog.command = STOP
        self.state = reason

    def _open_port(self):
        try:
            self.port = serial.Serial(
                port=self.serial_port,
                timeout=0,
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
        if reason != self.fault:
            self.get_logger().error(f'Cannot reach the Teensy, trying every 0.5 s: {reason}')
        self.fault = reason
        self.armed = False
        self._stop('serial_fault')
        self.watchdog.needs_zero = True
        self.mechanisms.command = NEUTRAL
        self.mechanisms.needs_zero = True
        self._discard_and_close_port()
        self.next_open_ns = time.monotonic_ns() + REOPEN_NS
        self._publish_status_if_changed()

    def _write_frame(self, left_mrad_s, right_mrad_s, *mechanisms):
        seq = self.sequence
        frame = encode(seq, left_mrad_s, right_mrad_s, *mechanisms)
        self.sequence = (seq + 1) & 0xFFFFFFFF

        if self.port is not None:
            if self.port.out_waiting:
                raise serial.SerialTimeoutException('Previous frame is still queued')
            # port.write() can report a timeout for a frame that has gone, if Linux pauses this
            # program at the wrong moment. os.write() never waits, as the port is non-blocking.
            if os.write(self.port.fileno(), frame) != len(frame):
                raise serial.SerialTimeoutException('Partial frame write')

        self.last_seq = seq
        self.last_frame = frame

    def _read_status(self):
        if self.port is None:
            return
        # The port has no timeout, so this takes only what has arrived and never waits.
        self.received += self.port.read(4096)
        status = take_state(self.received)
        if status is not None:
            self.teensy = status
            self.teensy_ns = time.monotonic_ns()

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
