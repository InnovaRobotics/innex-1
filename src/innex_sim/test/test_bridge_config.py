from pathlib import Path
import xml.etree.ElementTree as ET

import yaml

PKG_DIR = Path(__file__).resolve().parent.parent


def load_yaml(name):
    return yaml.safe_load((PKG_DIR / 'config' / name).read_text())


def test_bridge_yaml_uses_wheel_odom_and_separates_tf():
    entries = load_yaml('bridge.yaml')
    ros_topics = {entry['ros_topic_name'] for entry in entries}
    assert '/wheel/odom' in ros_topics
    assert '/ouster/imu' in ros_topics
    assert '/ouster/points' in ros_topics
    assert '/sim/ground_truth_pose' in ros_topics
    assert '/odom' not in ros_topics
    assert '/tf' not in ros_topics

    tf_entries = load_yaml('bridge_odom_tf.yaml')
    assert len(tf_entries) == 1
    assert tf_entries[0]['ros_topic_name'] == '/tf'
    assert tf_entries[0]['gz_topic_name'] == '/model/innex_1/tf'


def test_camera_bridge_includes_depth_and_excludes_points():
    entries = load_yaml('bridge_cameras.yaml')
    ros_topics = {entry['ros_topic_name'] for entry in entries}
    gz_topics = {entry['gz_topic_name'] for entry in entries}
    for prefix in ('oak_front', 'oak_rear'):
        assert f'/{prefix}/rgb/image_raw' in ros_topics
        assert f'/{prefix}/rgb/camera_info' in ros_topics
        assert f'/{prefix}/depth/image_raw' in ros_topics
        assert f'/{prefix}/depth/camera_info' in ros_topics
    assert not any(topic.endswith('/points') for topic in ros_topics | gz_topics)


def test_moon_yard_launch_gates_sim_odom_tf():
    root = ET.parse(PKG_DIR / 'launch' / 'moon_yard.launch.xml').getroot()
    arg = root.find('arg[@name="publish_sim_odom_tf"]')
    assert arg is not None
    assert arg.get('default') == 'true'

    node = root.find('node[@name="odom_tf_bridge"]')
    assert node is not None
    assert node.get('if') == '$(var publish_sim_odom_tf)'
