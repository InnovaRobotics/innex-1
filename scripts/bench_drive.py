#!/usr/bin/env python3
"""
Drive at one speed for five seconds, then stop. Follow docs/safety.md first.

Usage: python3 scripts/bench_drive.py FORWARD_M_S TURN_LEFT_RAD_S
"""

import argparse
import time

from geometry_msgs.msg import TwistStamped
import rclpy
from rclpy.signals import SignalHandlerOptions


def main():
    """Send one second of zeros, five seconds of motion and one second of zeros."""
    parser = argparse.ArgumentParser(description='Drive at one speed for five seconds.')
    parser.add_argument('forward', type=float, help='m/s')
    parser.add_argument('turn_left', type=float, help='rad/s')
    args = parser.parse_args()

    # Without ROS handling Ctrl+C, the zeros at the end are still sent.
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    node = rclpy.create_node('bench_drive')
    publisher = node.create_publisher(TwistStamped, '/cmd_vel', 1)

    def send(forward, turn_left, seconds):
        for _ in range(round(seconds * 20)):
            message = TwistStamped()
            message.header.stamp = node.get_clock().now().to_msg()
            message.header.frame_id = 'base_link'
            message.twist.linear.x = forward
            message.twist.angular.z = turn_left
            publisher.publish(message)
            time.sleep(0.05)

    try:
        while not publisher.get_subscription_count():
            print('Waiting for the drive bridge')
            time.sleep(1.0)
        send(0.0, 0.0, 1.0)
        send(args.forward, args.turn_left, 5.0)
    except KeyboardInterrupt:
        pass
    finally:
        send(0.0, 0.0, 1.0)
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
