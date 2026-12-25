"""Check the Foxglove Bridge settings and the operator's layout."""

import ast
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET


def bridge_args():
    launch_file = Path(__file__).resolve().parents[1] / 'launch' / 'video.launch.xml'
    bridge = ET.parse(launch_file).getroot().find('include')
    return {arg.attrib['name']: arg.attrib['value'] for arg in bridge.findall('arg')}


def topics_in(node):
    """Yield each topic the layout names, without the message path after the first dot."""
    if isinstance(node, dict):
        node = list(node.values())
    if isinstance(node, list):
        for child in node:
            yield from topics_in(child)
    elif isinstance(node, str) and node.startswith('/'):
        yield node.split('.')[0]


def test_bridge_sends_every_topic_in_the_operator_layout():
    layout_file = Path(__file__).resolve().parents[3] / 'config' / 'foxglove_operator.json'
    topics = set(topics_in(json.loads(layout_file.read_text())))
    assert topics
    patterns = ast.literal_eval(bridge_args()['topic_whitelist'])
    hidden = [t for t in sorted(topics) if not any(re.fullmatch(p, t) for p in patterns)]
    assert not hidden


def test_bridge_drops_old_video_and_stays_read_only():
    args = bridge_args()
    # With the default of 1024, a slow link shows the operator pictures several seconds old.
    assert args['message_backlog_size'] == '8'
    assert args['capabilities'] == '[connectionGraph]'
    for name in ('client_topic_whitelist', 'service_whitelist', 'param_whitelist'):
        assert args[name] == "['(?!)']"
