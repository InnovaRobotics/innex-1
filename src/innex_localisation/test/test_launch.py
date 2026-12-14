"""Smoke tests for apriltag.launch.xml and config/apriltag.yaml."""

from pathlib import Path

from launch.frontend import Parser
import yaml


def test_apriltag_launch_xml_parses():
    launch_file = Path(__file__).resolve().parents[1] / 'launch' / 'apriltag.launch.xml'
    root_entity, parser = Parser.load(str(launch_file))
    description = parser.parse_description(root_entity)
    assert len(description.entities) > 0


def test_localisation_launch_xml_parses():
    launch_file = Path(__file__).resolve().parents[1] / 'launch' / 'localisation.launch.xml'
    root_entity, parser = Parser.load(str(launch_file))
    description = parser.parse_description(root_entity)
    assert len(description.entities) > 0


def test_apriltag_yaml_assigns_distinct_camera_frames():
    config_file = Path(__file__).resolve().parents[1] / 'config' / 'apriltag.yaml'
    config = yaml.safe_load(config_file.read_text(encoding='utf-8'))

    front = config['/oak_front/apriltag_node']['ros__parameters']['tag']
    rear = config['/oak_rear/apriltag_node']['ros__parameters']['tag']

    assert front['ids'] and len(front['ids']) == len(front['frames'])
    assert rear['ids'] and len(rear['ids']) == len(rear['frames'])
    assert set(front['frames']).isdisjoint(rear['frames'])
