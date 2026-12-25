"""Smoke tests for top-level bringup XML launch files."""

from pathlib import Path
import re
import xml.etree.ElementTree as ET

from ament_index_python.packages import get_package_share_directory
from launch.frontend import Parser
import pytest


LAUNCH_DIR = Path(__file__).resolve().parents[1] / 'launch'
FIND_PKG_RE = re.compile(r'^\$\(find-pkg-share ([a-z0-9_]+)\)/(.+)$')


@pytest.mark.parametrize('filename', [
    'sim_autonomy.launch.xml',
    'rover_bringup.launch.xml',
    'operator.launch.xml',
])
def test_bringup_launch_xml_parses(filename):
    launch_file = LAUNCH_DIR / filename
    root_entity, parser = Parser.load(str(launch_file))
    description = parser.parse_description(root_entity)
    assert len(description.entities) > 0


@pytest.mark.parametrize('filename', [
    'sim_autonomy.launch.xml',
    'rover_bringup.launch.xml',
    'operator.launch.xml',
])
def test_bringup_includes_resolve(filename):
    tree = ET.parse(LAUNCH_DIR / filename)
    includes = tree.getroot().findall('include')
    assert includes, f'No <include> entries in {filename}'
    for inc in includes:
        match = FIND_PKG_RE.match(inc.attrib['file'])
        assert match, f'Unexpected include path: {inc.attrib["file"]}'
        pkg_share = Path(get_package_share_directory(match.group(1)))
        target = pkg_share / match.group(2)
        assert target.is_file(), f'Missing included launch file: {target}'


def test_rover_bringup_defaults():
    tree = ET.parse(LAUNCH_DIR / 'rover_bringup.launch.xml')
    defaults = {
        arg.attrib['name']: arg.attrib['default']
        for arg in tree.getroot().findall('arg')
    }
    assert defaults == {
        'description': 'true',
        'drive': 'true',
        'video': 'true',
        'link_meter': 'true',
        'control': 'true',
        'localisation': 'false',
        'perception': 'false',
        'navigation': 'false',
    }


def test_rover_bringup_measures_the_link():
    tree = ET.parse(LAUNCH_DIR / 'rover_bringup.launch.xml')
    meter = tree.getroot().find("node[@exec='link_meter']")
    assert meter.attrib['pkg'] == 'innex_linkmeter'
    assert meter.attrib['if'] == '$(var link_meter)'
