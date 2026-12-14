"""Turn gamepad buttons into bucket ladder commands and print live state."""

import sys

from innex_ladder.ladder_logic import pick_command
from innex_ladder.qos import COMMAND_QOS
import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from sensor_msgs.msg import Joy
from std_msgs.msg import String


class LadderJoy(Node):
    """Read /joy buttons, publish /ladder/command, and display ladder state."""

    def __init__(self):
        """Declare button parameters and set up subscriptions and publisher."""
        super().__init__('ladder_joy')

        self.rb_button = self.declare_parameter('rb_button', 10).value
        self.a_button = self.declare_parameter('a_button', 0).value
        self.y_button = self.declare_parameter('y_button', 3).value
        self.chain_button = self.declare_parameter('chain_button', 14).value

        self.command_publisher = self.create_publisher(
            String, '/ladder/command', COMMAND_QOS)
        self.joy_subscription = self.create_subscription(
            Joy, '/joy', self.joy_callback, 10)
        self.ladder_subscription = self.create_subscription(
            String, '/ladder/state', self.ladder_callback, 10)
        self.chain_subscription = self.create_subscription(
            String, '/chain/state', self.chain_callback, 10)

        self.ladder_state = 'unknown'
        self.chain_state = 'unknown'

    def joy_callback(self, msg):
        """Publish a ladder command while RB and an action button are held."""
        command = pick_command(
            msg.buttons,
            self.rb_button,
            self.a_button,
            self.y_button,
            self.chain_button,
        )
        if command is not None:
            self.command_publisher.publish(String(data=command))

    def ladder_callback(self, msg):
        """Update the displayed ladder state."""
        self.ladder_state = msg.data
        self.display_state()

    def chain_callback(self, msg):
        """Update the displayed chain state."""
        self.chain_state = msg.data
        self.display_state()

    def display_state(self):
        """Rewrite the single-line terminal status display."""
        sys.stdout.write(
            f'\rladder: {self.ladder_state:<15} '
            f'chain: {self.chain_state:<12}'
        )
        sys.stdout.flush()


def main(args=None):
    """Start the node and keep it running."""
    rclpy.init(args=args)
    node = LadderJoy()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        print()
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
