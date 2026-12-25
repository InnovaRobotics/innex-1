"""Publish Linux NIC instant and run-average link rates once per second."""

import time

from innex_linkmeter.meter import (
    DEFAULT_INTERFACE,
    DEFAULT_LIMIT_KBPS,
    DEFAULT_STATS_DIR,
    NicLinkMeter,
)
import rclpy
from rclpy.clock import Clock, ClockType
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from std_msgs.msg import Float32


class LinkMeterNode(Node):
    """Sample /sys/class/net/<interface>/statistics/{rx_bytes,tx_bytes} at 1 Hz."""

    def __init__(self):
        super().__init__('link_meter')
        interface = self.declare_parameter('interface', DEFAULT_INTERFACE).value
        stats_dir = self.declare_parameter('stats_dir', DEFAULT_STATS_DIR).value
        limit_kbps = float(self.declare_parameter('limit_kbps', DEFAULT_LIMIT_KBPS).value)

        self._meter = NicLinkMeter(
            interface=interface,
            limit_kbps=limit_kbps,
            stats_dir=stats_dir,
        )
        self._missing_logged = False
        self._kbps_pub = self.create_publisher(Float32, '/link/kbps', 10)
        self._average_pub = self.create_publisher(Float32, '/link/average_kbps', 10)
        self.create_timer(
            1.0,
            self._tick,
            clock=Clock(clock_type=ClockType.STEADY_TIME),
        )

    def _tick(self):
        try:
            reading = self._meter.sample(time.monotonic())
        except (OSError, ValueError) as exc:
            if not self._missing_logged:
                self.get_logger().warning(
                    f'Cannot read NIC counters for {self._meter.interface}: {exc}')
                self._missing_logged = True
            return

        self._missing_logged = False
        self._kbps_pub.publish(Float32(data=float(reading.total_kbps)))
        self._average_pub.publish(Float32(data=float(reading.average_kbps)))
        if reading.over_limit:
            self.get_logger().warning(
                f'Link average {reading.average_kbps:,.1f} kbps exceeds '
                f'{reading.limit_kbps:,.1f} kbps on {reading.interface}.')


def main(args=None):
    """Run the NIC link meter node."""
    rclpy.init(args=args)
    node = None
    try:
        node = LinkMeterNode()
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        if node is not None:
            node.destroy_node()
        rclpy.try_shutdown()
