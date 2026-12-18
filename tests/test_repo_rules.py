"""Fast static checks for INNEX-1 safety, competition, ROS 2 Jazzy, and doc invariants.

Every failure message explains why the rule exists, names the governing rule in
REVIEW.md or AGENTS.md, and states the exact fix so humans and AI coding agents
converge without extra round trips.
"""

import os
from pathlib import Path
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / 'src'
SCRIPTS_DIR = REPO_ROOT / 'scripts'
FIRMWARE_DIR = REPO_ROOT / 'firmware' / 'teensy_drive'

CODE_SUFFIXES = {'.py', '.cpp', '.hpp', '.c', '.h', '.xml', '.xacro', '.yaml', '.yml', '.sdf', '.sh'}
AUTONOMY_PACKAGES = ('innex_control', 'innex_localisation', 'innex_perception', 'innex_navigation')
PRUNED_DIRS = {'build', 'install', 'log', '__pycache__', '.pio', '.git'}


def iter_files(root: Path, suffixes: set[str], *, skip_tests: bool = False):
    """Yield matching files under root, pruning build and cache directories."""
    if not root.exists():
        return
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            d for d in dirnames
            if not d.startswith('.') and d not in PRUNED_DIRS and not (skip_tests and d == 'test')
        )
        for name in sorted(filenames):
            if skip_tests and name.startswith('test_'):
                continue
            path = Path(dirpath) / name
            if path.suffix in suffixes:
                yield path


def strip_line_comment(line: str, suffix: str) -> str:
    """Remove single-line comments so prose notes do not trigger code-pattern checks."""
    stripped = line.strip()
    if suffix in {'.py', '.yaml', '.yml', '.sh'}:
        if stripped.startswith('#'):
            return ''
        return line.split('#', 1)[0]
    if suffix in {'.cpp', '.hpp', '.c', '.h'}:
        if stripped.startswith('//'):
            return ''
        return line.split('//', 1)[0]
    if suffix in {'.xml', '.xacro', '.sdf'} and stripped.startswith('<!--'):
        return ''
    return line


def test_no_legacy_gazebo_or_humble_tokens():
    """Block Gazebo Classic, Fortress, and ROS 2 Humble APIs."""
    banned = re.compile(r'\b(ign|gazebo_ros|ros_ign|gz-ignition)\b|ignition::')
    hits = []
    for base in (SRC_DIR, SCRIPTS_DIR):
        for path in iter_files(base, CODE_SUFFIXES, skip_tests=False):
            for lineno, raw in enumerate(path.read_text(errors='ignore').splitlines(), 1):
                code = strip_line_comment(raw, path.suffix)
                if banned.search(code):
                    hits.append(f'{path.relative_to(REPO_ROOT)}:{lineno}: {raw.strip()}')
    assert not hits, (
        'Found Gazebo Classic/Fortress or Humble tokens:\n  '
        + '\n  '.join(hits)
        + '\nFix: Use Gazebo Harmonic (`gz`) and `ros_gz_sim` / `ros_gz_bridge` APIs '
        '(AGENTS.md Versions; REVIEW.md ROS 2 rule 11).'
    )


def test_no_blocking_delay_in_teensy_firmware():
    """Block delay() and delayMicroseconds() in Teensy drive firmware."""
    banned = re.compile(r'\b(delay|delayMicroseconds)\s*\(')
    hits = []
    for sub in ('src', 'lib'):
        for path in iter_files(FIRMWARE_DIR / sub, {'.cpp', '.hpp', '.c', '.h'}):
            for lineno, raw in enumerate(path.read_text(errors='ignore').splitlines(), 1):
                code = strip_line_comment(raw, path.suffix)
                if banned.search(code):
                    hits.append(f'{path.relative_to(REPO_ROOT)}:{lineno}: {raw.strip()}')
    assert not hits, (
        'Blocking delay() call found in Teensy firmware:\n  '
        + '\n  '.join(hits)
        + '\nFix: Remove delay()/delayMicroseconds() and use non-blocking millis() '
        'elapsed checks so DriveCore::tick() never stalls the 250 ms safety timeout '
        '(REVIEW.md Firmware rule 15).'
    )


def test_no_magnetometer_in_rover_code():
    """Block magnetometer subscriptions and MagneticField types in rover packages."""
    banned = re.compile(r'\bMagneticField\b|/imu/mag\b|\bmagnetometer\b', re.IGNORECASE)
    hits = []
    for path in iter_files(SRC_DIR, CODE_SUFFIXES, skip_tests=True):
        for lineno, raw in enumerate(path.read_text(errors='ignore').splitlines(), 1):
            code = strip_line_comment(raw, path.suffix)
            if banned.search(code):
                hits.append(f'{path.relative_to(REPO_ROOT)}:{lineno}: {raw.strip()}')
    assert not hits, (
        'Magnetometer usage found in rover code:\n  '
        + '\n  '.join(hits)
        + '\nFix: Remove magnetometer topics and sensor_msgs/msg/MagneticField. '
        'Use gyro and accelerometer data or game rotation vector only '
        '(REVIEW.md Competition rule 8; docs/rules.md).'
    )


def test_no_keep_all_qos_on_cmd_vel():
    """Block KEEP_ALL history QoS in files that touch /cmd_vel."""
    hits = []
    for path in iter_files(SRC_DIR, {'.py', '.cpp', '.hpp', '.yaml', '.yml'}, skip_tests=True):
        text = path.read_text(errors='ignore')
        if '/cmd_vel' not in text:
            continue
        for lineno, raw in enumerate(text.splitlines(), 1):
            code = strip_line_comment(raw, path.suffix)
            if 'KEEP_ALL' in code:
                hits.append(f'{path.relative_to(REPO_ROOT)}:{lineno}: {raw.strip()}')
    assert not hits, (
        'KEEP_ALL QoS found in a file referencing /cmd_vel:\n  '
        + '\n  '.join(hits)
        + '\nFix: Keep only the newest drive command, e.g. '
        'QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT) '
        '(REVIEW.md ROS 2 rule 13).'
    )


def test_no_hardcoded_arena_dimensions_in_autonomy():
    """Block hardcoded arena dimension constants inside autonomy pod packages."""
    banned = re.compile(
        r'\b(ARENA_WIDTH|ARENA_LENGTH|ARENA_X_MAX|ARENA_Y_MAX|PIT_WIDTH|PIT_LENGTH)\b'
    )
    hits = []
    for pkg in AUTONOMY_PACKAGES:
        for path in iter_files(SRC_DIR / pkg, CODE_SUFFIXES, skip_tests=True):
            for lineno, raw in enumerate(path.read_text(errors='ignore').splitlines(), 1):
                code = strip_line_comment(raw, path.suffix)
                if banned.search(code):
                    hits.append(f'{path.relative_to(REPO_ROOT)}:{lineno}: {raw.strip()}')
    assert not hits, (
        'Hardcoded arena dimension constant found in an autonomy package:\n  '
        + '\n  '.join(hits)
        + '\nFix: Sense obstacles and arena boundaries live instead of encoding '
        'fixed Moon Yard dimensions (REVIEW.md Competition rule 7; docs/rules.md).'
    )


def test_all_src_packages_documented_in_readme():
    """Ensure README.md enumerates every ROS 2 package under src/."""
    readme = (REPO_ROOT / 'README.md').read_text()
    missing = []
    for pkg_xml in sorted(SRC_DIR.glob('*/package.xml')):
        pkg_name = pkg_xml.parent.name
        if f'`src/{pkg_name}`' not in readme:
            missing.append(pkg_name)
    assert not missing, (
        'Packages under src/ are missing from README.md: '
        + ', '.join(missing)
        + '\nFix: Add each package to the Packages section of README.md so '
        'contributors and agents see the real workspace layout.'
    )


def test_all_launch_xml_well_formed():
    """Check every *.launch.xml under src/ parses as XML and passes ament_xmllint."""
    launch_files = sorted(SRC_DIR.glob('*/launch/*.launch.xml'))
    assert launch_files, 'No *.launch.xml files found under src/*/launch/'
    for path in launch_files:
        try:
            ET.parse(path)
        except ET.ParseError as exc:
            raise AssertionError(
                f'Malformed XML launch file {path.relative_to(REPO_ROOT)}: {exc}\n'
                'Fix: Repair the XML syntax and re-run ament_xmllint.'
            ) from exc

    xmllint = shutil.which('ament_xmllint')
    if xmllint:
        result = subprocess.run(
            [xmllint, *(str(p) for p in launch_files)],
            capture_output=True, text=True, check=False,
        )
        assert result.returncode == 0, (
            'ament_xmllint failed on launch files:\n'
            + result.stdout + result.stderr
            + '\nFix: Resolve the XML validation error reported above '
            '(AGENTS.md Engineering and communication).'
        )


def test_safety_watchdog_and_golden_vectors_not_weakened():
    """Prevent accidental lengthening of the Teensy timeout or deletion of golden vectors."""
    header = (FIRMWARE_DIR / 'lib' / 'DriveCore' / 'DriveCore.h').read_text()
    match = re.search(r'kTimeoutMs\s*=\s*(\d+)', header)
    assert match, 'Could not find kTimeoutMs in firmware/teensy_drive/lib/DriveCore/DriveCore.h'
    timeout_ms = int(match.group(1))
    assert 0 < timeout_ms <= 250, (
        f'DriveCore kTimeoutMs is {timeout_ms} ms (must be <= 250 ms).\n'
        'Fix: Do not lengthen or disable the rover-side timeout '
        '(AGENTS.md Motors and actuators; REVIEW.md Safety rule 2).'
    )

    vectors = (FIRMWARE_DIR / 'test' / 'protocol_vectors.txt').read_text().splitlines()
    valid = [ln for ln in vectors if ln.strip().startswith('valid ')]
    invalid = [ln for ln in vectors if ln.strip().startswith('invalid ')]
    assert len(valid) >= 6 and len(invalid) >= 7, (
        f'protocol_vectors.txt has {len(valid)} valid and {len(invalid)} invalid vectors '
        '(expected at least 6 valid and 7 invalid).\n'
        'Fix: Do not weaken or delete shared C++/Python protocol golden vectors.'
    )
