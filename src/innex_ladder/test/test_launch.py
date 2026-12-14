"""Smoke tests for fake_ladder.launch.xml."""

from pathlib import Path
import xml.etree.ElementTree as ET

from launch.frontend import Parser


def test_fake_ladder_launch_xml_parses():
    launch_file = Path(__file__).resolve().parents[1] / 'launch' / 'fake_ladder.launch.xml'
    root_entity, parser = Parser.load(str(launch_file))
    description = parser.parse_description(root_entity)
    assert len(description.entities) > 0


def test_fake_ladder_launch_starts_controller_and_actuator():
    launch_file = Path(__file__).resolve().parents[1] / 'launch' / 'fake_ladder.launch.xml'
    root = ET.parse(launch_file).getroot()
    executables = {node.attrib['exec'] for node in root.findall('node')}
    assert executables == {
        'game_controller_node',
        'ladder_controller',
        'fake_ladder',
        'ladder_joy',
    }
