"""Smoke test for navigation.launch.xml."""

from pathlib import Path

from launch.frontend import Parser


def test_navigation_launch_xml_parses():
    launch_file = Path(__file__).resolve().parents[1] / 'launch' / 'navigation.launch.xml'
    root_entity, parser = Parser.load(str(launch_file))
    description = parser.parse_description(root_entity)
    assert len(description.entities) > 0
