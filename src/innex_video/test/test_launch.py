"""Check the Foxglove Bridge settings that keep the operator's view current and read-only."""

from pathlib import Path
import xml.etree.ElementTree as ET


def test_bridge_drops_old_video_and_stays_read_only():
    launch_file = Path(__file__).resolve().parents[1] / 'launch' / 'video.launch.xml'
    bridge = ET.parse(launch_file).getroot().find('include')
    args = {arg.attrib['name']: arg.attrib['value'] for arg in bridge.findall('arg')}
    # With the default of 1024, a slow link shows the operator pictures several seconds old.
    assert args['message_backlog_size'] == '8'
    assert args['capabilities'] == '[connectionGraph]'
    for name in ('client_topic_whitelist', 'service_whitelist', 'param_whitelist'):
        assert args[name] == "['(?!)']"
