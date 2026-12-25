#!/usr/bin/env python3
"""Turn the gamepad into drive and mechanism commands. Holding LB is the only enable."""

import signal
import time

from diagnostic_msgs.msg import DiagnosticArray
from geometry_msgs.msg import TwistStamped
from innex_interfaces.msg import MechanismCommand
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from rclpy.signals import SignalHandlerOptions
from sensor_msgs.msg import Joy, JoyFeedback
from std_msgs.msg import String

# The numbers game_controller_node uses.
A, B, X, Y, START, LB, RB = 0, 1, 2, 3, 6, 9, 10
DRIVE, TURN, LT, RT = 1, 2, 4, 5
TRIGGER = -0.2     # a trigger rests at 0 and reads -1 fully pulled
DEADZONE = 0.1     # of stick travel; the driver's own deadzone is 0, see config/joy.yaml
MAX_SPEED = 0.25   # m/s at full stick
MAX_TURN = 0.70    # rad/s at full stick
JOY_TIMEOUT = 0.5  # s
ROVER_TIMEOUT = 1.0  # s; the drive bridge sends /drive/status 5 times a second


class Teleop(Node):

    def __init__(self):
        super().__init__('teleop')
        self.ready = self.start_fresh = self.lb_held = self.rover_quiet = False
        self.state = ''
        self.last_joy = float('-inf')
        self.last_rover = float('inf')  # never quiet before its first message
        # Only the newest command matters. An old one must never arrive late.
        qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT)
        self.drive_publisher = self.create_publisher(TwistStamped, '/cmd_vel', qos)
        self.mechanism_publisher = self.create_publisher(MechanismCommand, '/mechanism_cmd', qos)
        self.status_publisher = self.create_publisher(String, '/teleop/status', 10)
        self.rumble_publisher = self.create_publisher(JoyFeedback, '/joy/set_feedback', 10)
        self.create_subscription(Joy, '/joy', self.on_joy, 10)
        self.create_subscription(DiagnosticArray, '/drive/status', self.on_rover, qos)
        self.create_timer(0.2, self.report)

    def gamepad_missing(self):
        return time.monotonic() - self.last_joy > JOY_TIMEOUT

    def on_joy(self, joy):
        if self.gamepad_missing():
            self.ready = self.start_fresh = False  # after a dropout, start from rest again
        self.last_joy = time.monotonic()
        self.lb_held = bool(joy.buttons[LB])

        axis, button = joy.axes, joy.buttons
        speed, turn = (v if abs(v) >= DEADZONE else 0.0 for v in (axis[DRIVE], axis[TURN]))
        dig, back = axis[RT] < TRIGGER, axis[LT] < TRIGGER
        at_rest = not any((speed, turn, dig, back, button[A], button[B],
                           button[X], button[Y], button[RB]))
        self.ready = self.lb_held and (self.ready or at_rest)
        # Start counts only if the whole press has LB up and everything at rest.
        if not button[START]:
            self.start_fresh = True
        elif button[LB] or not at_rest:
            self.start_fresh = False
        self.state = ('Live' if self.ready else
                      'Let go of the sticks and buttons' if button[LB] else 'Hold LB to move')

        drive, mechanism = TwistStamped(), MechanismCommand()
        if self.ready:
            drive.twist.linear.x = speed * MAX_SPEED
            drive.twist.angular.z = turn * MAX_TURN
            mechanism.ladder_lift = float(button[Y] - button[A])  # both pressed gives 0
            mechanism.ladder_chain = float(dig - back)            # both pulled gives 0
            mechanism.gate = float(button[X] - button[B])
            mechanism.vibration = bool(button[RB])
        mechanism.rearm = bool(button[START]) and self.start_fresh
        self.send(drive, mechanism)

    def send(self, drive, mechanism):
        drive.header.frame_id = 'base_link'
        drive.header.stamp = mechanism.header.stamp = self.get_clock().now().to_msg()
        self.drive_publisher.publish(drive)
        self.mechanism_publisher.publish(mechanism)

    def on_rover(self, _):
        self.last_rover = time.monotonic()

    def report(self):
        text = 'Gamepad missing' if self.gamepad_missing() else self.state
        self.status_publisher.publish(String(data=text))

        quiet = self.lb_held and time.monotonic() - self.last_rover > ROVER_TIMEOUT
        if quiet:
            # The driver stops each rumble by itself after 1 s, so repeating it keeps it going.
            self.rumble_publisher.publish(JoyFeedback(type=JoyFeedback.TYPE_RUMBLE, intensity=1.0))
            if not self.rover_quiet:
                self.get_logger().warning('No word from the rover. Let go of LB, check the Wi-Fi.')
        self.rover_quiet = quiet


def main():
    stop_requested = False

    def request_stop(signum, frame):
        nonlocal stop_requested
        stop_requested = True

    # rclpy's own signal handlers shut ROS down before the last zero can go out.
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    node = Teleop()
    try:
        while not stop_requested:
            rclpy.spin_once(node, timeout_sec=0.05)
    finally:
        node.send(TwistStamped(), MechanismCommand())  # stop now, not after a timeout
        rclpy.shutdown()


if __name__ == '__main__':
    main()
