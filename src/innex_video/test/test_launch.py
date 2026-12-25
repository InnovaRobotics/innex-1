"""Check the Foxglove Bridge settings and the operator's layout."""

import ast
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET


REPO = Path(__file__).resolve().parents[3]
LAYOUT = json.loads((REPO / 'config' / 'foxglove_operator.json').read_text())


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
    scripts = ''.join(node['sourceCode'] for node in LAYOUT['userNodes'].values())
    made_on_the_laptop = set(re.findall(r'output = "(.+?)"', scripts))
    topics = set(topics_in(LAYOUT)) | set(re.findall(r'"(/.+?)"', scripts))
    topics -= made_on_the_laptop
    assert topics
    patterns = ast.literal_eval(bridge_args()['topic_whitelist'])
    hidden = [t for t in sorted(topics) if not any(re.fullmatch(p, t) for p in patterns)]
    assert not hidden


def test_rover_and_gamepad_panels_know_the_sentences_the_code_sends():
    senders = {'rover': 'innex_drive_bridge/innex_drive_bridge/drive_bridge.py',
               'teleop': 'innex_teleop/scripts/teleop.py'}
    for panel, file in senders.items():
        code = (REPO / 'src' / file).read_text()
        for rule in LAYOUT['configById'][f'Indicator!{panel}']['rules']:
            # The bridge fills in which wheels got stuck.
            sentence = re.sub('The (left and right|left|right) ', 'The {sides} ', rule['rawValue'])
            assert f"'{sentence}'" in code


def test_bridge_drops_old_video_and_stays_read_only():
    args = bridge_args()
    # With the default of 1024, a slow link shows the operator pictures several seconds old.
    assert args['message_backlog_size'] == '8'
    assert args['capabilities'] == '[connectionGraph]'
    for name in ('client_topic_whitelist', 'service_whitelist', 'param_whitelist'):
        assert args[name] == "['(?!)']"
