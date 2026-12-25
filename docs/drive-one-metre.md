# Drive one metre

In this walkthrough you write a short Python script that drives the simulated rover forward one metre and stops. On the way you meet the ideas that most of our code uses: nodes, topics, publishers, subscribers and timeouts. You need basic Python, and nothing here moves the real rover.

First, [set up the project](../ONBOARDING.md) so that the simulation runs. The script is yours to experiment with, so keep it outside the repo and don't commit it.

## 1. Drive with the keyboard

1. Start the simulation in one terminal. `lidar:=false` turns off the simulated LiDAR, which you don't need here, so the simulation runs faster.
   ```bash
   ros2 launch innex_sim moon_yard.launch.xml lidar:=false
   ```
2. In a second terminal, start the keyboard control.
   ```bash
   ros2 run teleop_twist_keyboard teleop_twist_keyboard --ros-args -p stamped:=true -p frame_id:=base_link -p speed:=0.25 -p turn:=0.4
   ```
3. In a third terminal, print the rover's position.
   ```bash
   ros2 topic echo /wheel/odom --field pose.pose.position
   ```
4. Click on the second terminal and hold `i` to drive forward. In the third terminal, `x` increases. Release the key and the rover stops.

The two programs aren't connected directly. The keyboard program sends drive commands to a named channel called `/cmd_vel`, and the simulation receives them. The simulation sends the rover's position to another channel, `/wheel/odom`, and your third terminal prints it. In ROS 2, each program is a **node**, and each named channel is a **topic**. A node that sends to a topic is a **publisher**, and a node that receives from it is a **subscriber**.

Press Ctrl+C in the second and third terminals. Leave the simulation running.

## 2. Send a command

Your script replaces the keyboard. Save this as `drive_one_metre.py` in your home folder:

```python
import rclpy
from geometry_msgs.msg import TwistStamped
from rclpy.node import Node

SPEED = 0.25  # m/s


class DriveOneMetre(Node):

    def __init__(self):
        super().__init__('drive_one_metre')
        self.publisher = self.create_publisher(TwistStamped, '/cmd_vel', 1)
        self.create_timer(0.1, self.drive)

    def drive(self):
        command = TwistStamped()
        command.header.stamp = self.get_clock().now().to_msg()
        command.header.frame_id = 'base_link'
        command.twist.linear.x = SPEED
        self.publisher.publish(command)


rclpy.init()
rclpy.spin(DriveOneMetre())
```

Run it:

```bash
python3 ~/drive_one_metre.py
```

The rover drives forward. It can take a few seconds to start, because the script first has to find the simulation. Press Ctrl+C when the rover has moved about half a metre. Python prints an error that ends in `KeyboardInterrupt`, which is normal.

`create_publisher` says that this node sends `TwistStamped` messages to `/cmd_vel`. A `TwistStamped` holds a speed and the time it was sent. The `1` keeps only the newest command, because an old one is no use to a moving rover. `create_timer` calls `drive` every 0.1 s, so the script sends the same speed ten times a second. `rclpy.spin` keeps the node running until you press Ctrl+C.

## 3. Stop at one metre

The script needs to know how far the rover has gone. The simulation already publishes the position on `/wheel/odom`, so the script can subscribe to it. Replace the contents of the file with this:

```python
import math

import rclpy
from geometry_msgs.msg import TwistStamped
from nav_msgs.msg import Odometry
from rclpy.node import Node

SPEED = 0.25    # m/s
DISTANCE = 1.0  # m


class DriveOneMetre(Node):

    def __init__(self):
        super().__init__('drive_one_metre')
        self.start = None
        self.travelled = 0.0
        self.publisher = self.create_publisher(TwistStamped, '/cmd_vel', 1)
        self.create_subscription(Odometry, '/wheel/odom', self.on_odom, 1)
        self.create_timer(0.1, self.drive)

    def on_odom(self, odom):
        position = (odom.pose.pose.position.x, odom.pose.pose.position.y)
        if self.start is None:
            self.start = position
        self.travelled = math.dist(self.start, position)

    def drive(self):
        command = TwistStamped()
        command.header.stamp = self.get_clock().now().to_msg()
        command.header.frame_id = 'base_link'
        if self.start is not None and self.travelled < DISTANCE:
            command.twist.linear.x = SPEED
        self.publisher.publish(command)
        print(f'{self.travelled:.2f} m')


rclpy.init()
rclpy.spin(DriveOneMetre())
```

Before you run it, press Ctrl+C in the simulation terminal and start the simulation again. This puts the rover back in the start zone, clear of the rocks. Then run the script.

ROS calls `on_odom` each time a position arrives. The first position is the starting point, and each later one gives the distance from it. Once the distance reaches one metre, `drive` leaves the speed at zero, which is the value a new `TwistStamped` has.

Look at the last number the script prints. The rover stops at about 1.08 m, not 1.00 m. You fix that in step 5.

## 4. Stop the script while the rover is moving

What happens if your script crashes halfway? Try it:

1. Restart the simulation.
2. In a spare terminal, print the rover's speed.
   ```bash
   ros2 topic echo /wheel/odom --field twist.twist.linear.x
   ```
3. Run the script, and press Ctrl+C while the rover is moving.

The speed falls to zero, although your script never sent a zero. A small node in the simulation, `cmd_vel_watchdog`, checks how long it has been since the last command. After 0.5 s without one, it tells the rover to stop. The simulation terminal shows its message: `No /cmd_vel for 0.5 s. Stopping the rover.`

A timer like this is called a **watchdog**. The real rover has the same 0.5 s timeout on the Jetson, and more on the Teensy and the motor controllers. Without them, a lost Wi-Fi connection would leave the rover driving at its last speed. [Stop at three layers](system/teleop-and-control.md#stop-at-three-layers) explains how they work together. This is also why your script sends its command ten times a second instead of once.

## 5. Stop closer to one metre

The rover went 8 cm too far. Work out why before you read on. The script sends zero as soon as the distance reaches one metre, so what happens after that?

![Speed against distance for two runs. In the first, the speed stays at 0.25 m/s up to 1.00 m, then falls to zero at 1.08 m. In the second, the speed starts to fall at about 0.6 m and reaches zero at 1.01 m.](images/drive-one-metre.svg)
*Two runs recorded in the simulation. With a constant speed, the rover is still doing 0.25 m/s when it reaches one metre, so it needs another 8 cm to stop. In the second run it slows down on the way, so it needs only 1 cm.*

A moving rover can't stop at once. The simulation limits how quickly it slows down to 0.5 m/s every second, so it takes half a second to stop from 0.25 m/s. It covers about 6 cm in that time. The rest is the short delay before the zero command takes effect.

Change the script so that the rover slows down as it gets close. You only need to change the line that sets the speed. `DISTANCE - self.travelled` is the distance left. Restart the simulation before each try, and see how close you can get.

<details>
<summary>Show one answer</summary>

Replace `command.twist.linear.x = SPEED` with this line, and keep the same indentation:

```python
command.twist.linear.x = min(SPEED, 0.05 + 0.5 * (DISTANCE - self.travelled))
```

The speed now depends on the distance left. With more than 0.4 m to go, the sum is above 0.25 m/s, so `min` keeps it at `SPEED`. After that, the speed falls as the rover gets closer. The `0.05` keeps it moving at the end. Without it, the speed would get closer and closer to zero and the rover would take a very long time to arrive.

Setting an output from the size of the error that's left is called **proportional control**.

</details>

## Next steps

You've written a node that publishes and subscribes, seen a watchdog stop the rover, and made the rover stop more accurately. If you want to try more, make the rover drive a square, or drive forward one metre and back again.

When you're ready, go to stage 4 of the roadmap and [open your first pull request](roadmap.md#4-open-your-first-pull-request).
