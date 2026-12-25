import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
import xacro

URDF_XACRO = Path(__file__).resolve().parent.parent / 'urdf' / 'innex_1.urdf.xacro'


@pytest.fixture(scope='module')
def urdf_text():
    return xacro.process_file(str(URDF_XACRO)).toxml()


@pytest.fixture(scope='module')
def robot(urdf_text):
    return ET.fromstring(urdf_text)


def floats(text):
    return [float(value) for value in text.split()]


def drive_joint_names(robot):
    plugin = robot.find('gazebo/plugin[@name="gz::sim::systems::DiffDrive"]')
    return {element.text for tag in ('left_joint', 'right_joint') for element in plugin.iter(tag)}


def test_check_urdf(urdf_text, tmp_path):
    urdf = tmp_path / 'innex_1.urdf'
    urdf.write_text(urdf_text)
    result = subprocess.run(['check_urdf', str(urdf)], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr


def test_root_link_is_base_link(robot):
    links = {link.get('name') for link in robot.findall('link')}
    children = {joint.find('child').get('link') for joint in robot.findall('joint')}
    assert links - children == {'base_link'}


def test_wheel_joints(robot):
    continuous = [joint for joint in robot.findall('joint') if joint.get('type') == 'continuous']
    expected = {
        'front_left_wheel_joint', 'front_right_wheel_joint',
        'middle_left_wheel_joint', 'middle_right_wheel_joint',
        'rear_left_wheel_joint', 'rear_right_wheel_joint',
    }
    assert {joint.get('name') for joint in continuous} == expected
    assert drive_joint_names(robot) == expected

    links = {link.get('name'): link for link in robot.findall('link')}
    for joint in continuous:
        assert floats(joint.find('axis').get('xyz')) == [0, 1, 0], joint.get('name')
        radius = float(links[joint.find('child').get('link')].find('collision/geometry/cylinder').get('radius'))
        assert floats(joint.find('origin').get('xyz'))[2] == pytest.approx(radius), joint.get('name')


def test_drive_limits_are_valid(robot):
    plugin = robot.find('gazebo/plugin[@name="gz::sim::systems::DiffDrive"]')
    for quantity in ('linear_velocity', 'angular_velocity', 'linear_acceleration', 'angular_acceleration'):
        lower, upper = (plugin.findall(f'{bound}_{quantity}') for bound in ('min', 'max'))
        assert len(lower) == len(upper) == 1, quantity
        assert float(lower[0].text) < 0 < float(upper[0].text), quantity


def test_inertials_are_physical(robot):
    inertials = [(link.get('name'), link.find('inertial')) for link in robot.findall('link')
                 if link.find('inertial') is not None]
    assert inertials
    total_mass = 0.0
    for name, inertial in inertials:
        mass = float(inertial.find('mass').get('value'))
        assert mass > 0, name
        total_mass += mass
        inertia = inertial.find('inertia')
        for axis in ('ixx', 'iyy', 'izz'):
            assert float(inertia.get(axis)) > 0, f'{name} {axis}'
    assert 50.0 <= total_mass <= 80.0


def test_oak_d_pro_cameras(robot):
    links = {link.get('name'): link for link in robot.findall('link')}
    joints = {joint.get('name'): joint for joint in robot.findall('joint')}

    for prefix in ('oak_front', 'oak_rear'):
        assert f'{prefix}_mount_frame' in links
        assert f'{prefix}_frame' in links
        assert f'{prefix}_rgb_camera_optical_frame' in links

        mount_joint = joints[f'{prefix}_mount_joint']
        assert mount_joint.find('parent').get('link') == 'chassis'
        assert mount_joint.find('child').get('link') == f'{prefix}_mount_frame'

        joint = joints[f'{prefix}_joint']
        assert joint.find('parent').get('link') == f'{prefix}_mount_frame'
        assert joint.find('child').get('link') == f'{prefix}_frame'
        pitch = floats(joint.find('origin').get('rpy'))[1]
        assert pitch == pytest.approx(15 * 3.14159265 / 180, abs=1e-3)

        optical_joint = joints[f'{prefix}_optical_joint']
        assert optical_joint.find('parent').get('link') == f'{prefix}_frame'
        assert optical_joint.find('child').get('link') == f'{prefix}_rgb_camera_optical_frame'
        rpy = floats(optical_joint.find('origin').get('rpy'))
        assert rpy[0] == pytest.approx(-3.14159265 / 2, abs=1e-3)
        assert rpy[1] == pytest.approx(0.0, abs=1e-3)
        assert rpy[2] == pytest.approx(-3.14159265 / 2, abs=1e-3)

        sensor = robot.find(f'gazebo[@reference="{prefix}_frame"]/sensor[@name="{prefix}"]')
        assert sensor is not None
        assert sensor.get('type') == 'rgbd_camera'
        assert sensor.find('topic').text == prefix
        assert sensor.find('camera/optical_frame_id').text == f'{prefix}_rgb_camera_optical_frame'
        assert sensor.find('camera/depth_camera/clip/near') is not None


def test_ouster_os1_lidar(robot):
    links = {link.get('name'): link for link in robot.findall('link')}
    joints = {joint.get('name'): joint for joint in robot.findall('joint')}

    assert 'os_sensor' in links
    assert 'os_imu' in links
    # The Ouster driver publishes os_lidar itself (pub_static_tf).
    assert 'os_lidar' not in links

    imu_joint = joints['os_sensor_imu_joint']
    assert imu_joint.find('parent').get('link') == 'os_sensor'
    assert imu_joint.find('child').get('link') == 'os_imu'

    sensor_joint = joints['os_sensor_joint']
    assert sensor_joint.find('parent').get('link') == 'chassis'
    assert sensor_joint.find('child').get('link') == 'os_sensor'
    origin = floats(sensor_joint.find('origin').get('xyz'))
    assert origin[0] == pytest.approx(0.576)  # chassis_length / 2 + lidar_corner_x_offset
    assert origin[1] == pytest.approx(0.285)  # chassis_width / 2 + lidar_corner_y_offset
    assert origin[2] == pytest.approx(0.215)  # chassis_height / 2 - lidar_corner_z_drop

    # Origin is at bottom center: visual, collision, and inertial shifted up by half-height
    sensor_link = links['os_sensor']
    sensor_height = 0.0583
    sensor_radius = 0.0425
    sensor_height_with_thermal_cap = 0.0742
    for element_tag in ('visual', 'collision', 'inertial'):
        element = sensor_link.find(element_tag)
        assert floats(element.find('origin').get('xyz')) == pytest.approx([0.0, 0.0, sensor_height / 2])

    # Stowed envelope compliance (<= 0.75 m tall even with thermal cap, <= 0.375 m half-width)
    chassis_joint = joints['chassis_joint']
    chassis_z = floats(chassis_joint.find('origin').get('xyz'))[2]
    total_top_height = chassis_z + origin[2] + sensor_height
    assert total_top_height == pytest.approx(0.7183, abs=1e-3)
    assert chassis_z + origin[2] + sensor_height_with_thermal_cap <= 0.75
    assert abs(origin[1]) + sensor_radius <= 0.375

    sensor = robot.find('gazebo[@reference="os_sensor"]/sensor[@name="os_sensor"]')
    assert sensor is not None
    assert sensor.get('type') == 'gpu_lidar'
    assert sensor.find('topic').text == 'ouster'
    assert sensor.find('gz_frame_id').text == 'os_sensor'
    assert int(sensor.find('lidar/scan/vertical/samples').text) == 128
    assert int(sensor.find('lidar/scan/horizontal/samples').text) == 512

    imu = robot.find('gazebo[@reference="os_sensor"]/sensor[@name="os_imu"]')
    assert imu is not None
    assert imu.get('type') == 'imu'
    assert imu.find('topic').text == 'ouster/imu'
    assert imu.find('gz_frame_id').text == 'os_imu'
    assert not robot.findall('.//sensor[@type="magnetometer"]')


def test_mechanism_joints(robot):
    joints = {joint.get('name'): joint for joint in robot.findall('joint')}
    assert joints['dump_bed_joint'].get('type') == 'fixed'
    assert joints['ladder_lift_joint'].get('type') == 'revolute'

    gate = joints['gate_joint']
    assert gate.get('type') == 'prismatic'
    assert floats(gate.find('axis').get('xyz')) == [0, 0, 1]
    limit = gate.find('limit')
    # 45 mm of travel, 0 to 0.045, inside limits that it never rests on (gazebosim/gz-sim#1684).
    assert (float(limit.get('lower')), float(limit.get('upper'))) == (-0.001, 0.046)

    controllers = robot.findall(
        'gazebo/plugin[@name="gz::sim::systems::JointPositionController"]')
    speed = {p.find('joint_name').text: float(p.find('cmd_max').text) for p in controllers}
    assert speed['gate_joint'] < float(limit.get('velocity'))  # gazebosim/gz-sim#2785
    assert {plugin.find('joint_name').text
            for plugin in controllers} == {'ladder_lift_joint', 'gate_joint'}
    for plugin in controllers:
        assert float(plugin.find('initial_position').text) == pytest.approx(0.0)


def test_oak_d_pro_sensors_can_be_disabled():
    urdf = xacro.process_file(
        str(URDF_XACRO), mappings={'sim_cameras': 'false'}).toxml()
    robot = ET.fromstring(urdf)

    assert not robot.findall('gazebo/sensor[@type="rgbd_camera"]')
    assert not robot.findall('gazebo/sensor[@type="camera"]')


def test_ouster_lidar_sensor_can_be_disabled():
    urdf = xacro.process_file(
        str(URDF_XACRO), mappings={'sim_lidar': 'false'}).toxml()
    robot = ET.fromstring(urdf)

    assert 'os_sensor' in {link.get('name') for link in robot.findall('link')}
    assert not robot.findall('gazebo/sensor[@type="gpu_lidar"]')
    assert robot.find('gazebo[@reference="os_sensor"]/sensor[@name="os_imu"]') is not None
