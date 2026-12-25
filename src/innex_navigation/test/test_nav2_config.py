"""Configuration and contract tests for innex_navigation."""

import ast
from pathlib import Path
import xml.etree.ElementTree as ET

import yaml

_PKG_DIR = Path(__file__).resolve().parents[1]


def _load_params() -> dict:
    params_path = _PKG_DIR / 'config' / 'nav2_params.yaml'
    with params_path.open('r', encoding='utf-8') as handle:
        return yaml.safe_load(handle)


def _collect_plugin_strings(obj) -> list:
    plugins = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key == 'plugin' and isinstance(value, str):
                plugins.append(value)
            else:
                plugins.extend(_collect_plugin_strings(value))
    elif isinstance(obj, list):
        for item in obj:
            plugins.extend(_collect_plugin_strings(item))
    return plugins


def test_jazzy_plugin_names_and_stamped_cmd_vel() -> None:
    """All Nav2 plugins use Jazzy :: syntax and TwistStamped is enabled everywhere."""
    params = _load_params()

    plugins = _collect_plugin_strings(params)
    assert len(plugins) > 0
    for plugin in plugins:
        assert '::' in plugin, f'Plugin must use Jazzy :: separator: {plugin}'
        assert '/' not in plugin, f'Pre-Jazzy / separator found: {plugin}'

    for server in ('controller_server', 'behavior_server', 'velocity_smoother'):
        assert params[server]['ros__parameters']['enable_stamped_cmd_vel'] is True


def test_planner_and_controller_limits_match_rover() -> None:
    """Planner and controller support reversing within Gazebo/URDF kinematic bounds."""
    params = _load_params()

    planner = params['planner_server']['ros__parameters']['GridBased']
    assert planner['plugin'] == 'nav2_smac_planner::SmacPlannerHybrid'
    assert planner['motion_model_for_search'] == 'REEDS_SHEPP'
    assert planner['allow_unknown'] is True
    assert 1.0 <= planner['reverse_penalty'] <= 1.5

    rpp = params['controller_server']['ros__parameters']['FollowPath']
    assert rpp['plugin'] == (
        'nav2_regulated_pure_pursuit_controller::RegulatedPurePursuitController'
    )
    assert rpp['allow_reversing'] is True
    assert rpp['use_rotate_to_heading'] is True
    assert rpp['use_cancel_deceleration'] is True
    assert 0.0 < rpp['desired_linear_vel'] <= 0.4
    assert 0.0 < rpp['rotate_to_heading_angular_vel'] <= 0.8

    smoother = params['velocity_smoother']['ros__parameters']
    assert smoother['max_velocity'][0] <= 0.4
    assert smoother['min_velocity'][0] >= -0.4
    assert smoother['max_velocity'][2] <= 0.8
    assert smoother['max_accel'][0] <= 0.3
    assert smoother['max_decel'][0] >= -0.5


def test_mapless_costmaps_and_chunk3_layers() -> None:
    """Local and global costmaps omit static_layer and isolate crater clearing."""
    params = _load_params()

    global_cm = params['global_costmap']['global_costmap']['ros__parameters']
    assert global_cm['global_frame'] == 'map'
    assert global_cm['robot_base_frame'] == 'base_link'
    assert global_cm['rolling_window'] is True
    assert global_cm['track_unknown_space'] is True
    assert global_cm['publish_frequency'] <= 1.0
    assert global_cm['width'] >= 20 and global_cm['height'] >= 20
    assert 'static_layer' not in global_cm['plugins']

    local_cm = params['local_costmap']['local_costmap']['ros__parameters']
    assert local_cm['global_frame'] == 'odom'
    assert local_cm['robot_base_frame'] == 'base_link'
    assert local_cm['rolling_window'] is True

    for cm in (local_cm, global_cm):
        assert cm['plugins'] == ['voxel_layer', 'crater_layer', 'inflation_layer']
        footprint = ast.literal_eval(cm['footprint'])
        assert len(footprint) == 4
        assert cm['inflation_layer']['inflation_radius'] > 0.70

        voxel = cm['voxel_layer']
        assert voxel['boulders']['topic'] == '/perception/boulders'
        assert voxel['boulders']['marking'] is True
        assert voxel['boulders']['clearing'] is False
        assert voxel['clearing']['topic'] == '/perception/clearing'
        assert voxel['clearing']['marking'] is False
        assert voxel['clearing']['clearing'] is True

        crater = cm['crater_layer']
        assert crater['craters']['topic'] == '/perception/craters'
        assert crater['craters']['marking'] is True
        assert crater['craters']['clearing'] is False


def test_bounded_behavior_tree_xml() -> None:
    """Custom BT uses BT.CPP v4, bounded retries, ClearCostmapAroundPose, and no Spin."""
    bt_path = _PKG_DIR / 'config' / 'navigate_to_pose_innex.xml'
    tree = ET.parse(bt_path)
    root = tree.getroot()

    assert root.attrib.get('BTCPP_format') == '4'
    outer = root.find(".//RecoveryNode[@name='NavigateRecovery']")
    assert outer is not None
    assert int(outer.attrib['number_of_retries']) <= 3

    clear_pose_nodes = root.findall('.//ClearCostmapAroundPose')
    assert len(clear_pose_nodes) >= 1
    for node in clear_pose_nodes:
        assert node.attrib['service_name'] == 'global_costmap/clear_around_pose_global_costmap'
        assert node.attrib['pose'] == '{goal}'
        assert 'plugins' not in node.attrib

    assert root.find('.//Spin') is None


def test_navigation_launch_remaps_and_defaults() -> None:
    """XML launch defaults sim TF off and routes Nav2 commands via velocity_smoother."""
    launch_path = _PKG_DIR / 'launch' / 'navigation.launch.xml'
    root = ET.parse(launch_path).getroot()

    args = {el.attrib['name']: el.attrib.get('default') for el in root.findall('arg')}
    assert args['publish_sim_map_tf'] == 'false'
    assert args['sim_x'] == '0.0'
    assert args['sim_y'] == '0.0'
    assert args['sim_yaw'] == '0.0'
    assert args['cmd_vel_out'] == '/cmd_vel/nav'
    assert args['odom_topic'] == '/odometry/local'

    ctrl = root.find(".//node[@name='controller_server']")
    beh = root.find(".//node[@name='behavior_server']")
    smoother = root.find(".//node[@name='velocity_smoother']")
    assert ctrl is not None and beh is not None and smoother is not None

    ctrl_remaps = {r.attrib['from']: r.attrib['to'] for r in ctrl.findall('remap')}
    beh_remaps = {r.attrib['from']: r.attrib['to'] for r in beh.findall('remap')}
    smoother_remaps = {r.attrib['from']: r.attrib['to'] for r in smoother.findall('remap')}

    assert ctrl_remaps['cmd_vel'] == '/cmd_vel/nav_raw'
    assert beh_remaps['cmd_vel'] == '/cmd_vel/nav_raw'
    assert smoother_remaps['cmd_vel'] == '/cmd_vel/nav_raw'
    assert smoother_remaps['cmd_vel_smoothed'] == '$(var cmd_vel_out)'
