"""Smoke test that apriltag.launch.xml parses cleanly with ROS 2 launch."""

from pathlib import Path

from launch.frontend import Parser


def test_apriltag_launch_xml_parses():
    launch_file = Path(__file__).resolve().parents[1] / 'launch' / 'apriltag.launch.xml'
    root_entity, parser = Parser.load(str(launch_file))
    description = parser.parse_description(root_entity)
    assert len(description.entities) > 0
