"""Lifecycle startup smoke test for Nav2 in innex_navigation."""

import os
import subprocess
import time

from ament_index_python.packages import (
    get_package_share_directory,
    PackageNotFoundError,
)
import pytest
import rclpy
from rclpy.executors import SingleThreadedExecutor
from std_srvs.srv import Trigger


def _nav2_installed() -> bool:
    for pkg in (
        'nav2_bt_navigator',
        'nav2_controller',
        'nav2_lifecycle_manager',
        'nav2_planner',
        'nav2_behaviors',
        'nav2_velocity_smoother',
    ):
        try:
            get_package_share_directory(pkg)
        except PackageNotFoundError:
            return False
    return True


def test_nav2_lifecycle_activates_and_advertises_stamped_cmd_vel() -> None:
    """Launch Nav2 stack, verify lifecycle activation and TwistStamped topic type."""
    if not _nav2_installed():
        pytest.skip('Nav2 binary packages are not installed in this environment')

    domain_id = 120 + (os.getpid() + 29) % 70
    env = dict(os.environ, ROS_DOMAIN_ID=str(domain_id))

    context = rclpy.Context()
    rclpy.init(context=context, domain_id=domain_id)
    node = rclpy.create_node('test_nav2_startup_observer', context=context)
    executor = SingleThreadedExecutor(context=context)
    executor.add_node(node)

    odom_tf = subprocess.Popen(
        [
            'ros2', 'run', 'tf2_ros', 'static_transform_publisher',
            '--x', '0', '--y', '0', '--z', '0',
            '--roll', '0', '--pitch', '0', '--yaw', '0',
            '--frame-id', 'odom', '--child-frame-id', 'base_link',
        ],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    nav_proc = subprocess.Popen(
        [
            'ros2', 'launch', 'innex_navigation', 'navigation.launch.xml',
            'publish_sim_map_tf:=true',
        ],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )

    try:
        client = node.create_client(Trigger, '/lifecycle_manager_navigation/is_active')
        deadline = time.monotonic() + 25.0
        active = False
        while time.monotonic() < deadline and not active:
            assert nav_proc.poll() is None, (
                f'navigation.launch.xml exited prematurely:\n{nav_proc.stdout.read()}'
            )
            if client.wait_for_service(timeout_sec=0.2):
                future = client.call_async(Trigger.Request())
                while not future.done() and time.monotonic() < deadline:
                    executor.spin_once(timeout_sec=0.05)
                if future.done() and future.result() is not None:
                    active = future.result().success
            else:
                executor.spin_once(timeout_sec=0.1)

        assert active, 'Nav2 lifecycle manager did not reach active state in time'

        pubs = node.get_publishers_info_by_topic('/cmd_vel/nav')
        assert len(pubs) == 1
        assert pubs[0].topic_type == 'geometry_msgs/msg/TwistStamped'
    finally:
        for proc in (nav_proc, odom_tf):
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)
        executor.shutdown()
        node.destroy_node()
        rclpy.shutdown(context=context)
