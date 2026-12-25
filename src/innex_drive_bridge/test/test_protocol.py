"""Test skid-steer wheel conversion, wire framing, and C++ DriveCore compatibility."""

import math
from pathlib import Path
import re
import struct
import subprocess

from frames import fields, status_frame
from hypothesis import given, settings, strategies as st
from innex_drive_bridge.protocol import (
    COMMAND_SIZE,
    encode,
    LIMIT_MRAD_S,
    MAX_WHEEL_RAD_S,
    MECHANISM_LIMIT,
    STATE_SIZE,
    take_state,
    wheel_targets,
)
import pytest

VECTORS = (Path(__file__).resolve().parents[3]
           / 'firmware' / 'teensy_drive' / 'test' / 'protocol_vectors.txt')
WHEEL = st.integers(min_value=-LIMIT_MRAD_S, max_value=LIMIT_MRAD_S)
MECHANISM = st.integers(min_value=-MECHANISM_LIMIT, max_value=MECHANISM_LIMIT)
UINT32 = st.integers(min_value=0, max_value=0xFFFFFFFF)
COMMANDS = st.tuples(UINT32, WHEEL, WHEEL, MECHANISM, MECHANISM, MECHANISM,
                     st.booleans(), st.booleans())


@pytest.fixture(scope='module')
def firmware_runner(tmp_path_factory):
    """Compile DriveCore on main into a small stdin-to-stdout test binary."""
    folder = tmp_path_factory.mktemp('firmware_compatibility')
    repo_root = Path(__file__).resolve().parents[3]
    reference = repo_root / 'firmware' / 'teensy_drive' / 'lib' / 'DriveCore'
    source = folder / 'runner.cpp'
    source.write_text(r"""
#include "DriveCore.h"
#include <cstring>
#include <iostream>
int main(int argc, char** argv) {
    if (argc > 1 && std::strcmp(argv[1], "--limit") == 0) {
        std::cout << drive::kPrototypeLimitMrad << " " << drive::kMechanismLimit << "\n";
        return 0;
    }
    drive::Core core;
    core.tick(0, true);  // the motors have power throughout
    unsigned char event[4 + drive::kCommandSize];
    while (std::cin.read(reinterpret_cast<char*>(event), sizeof(event))) {
        uint32_t now = uint32_t(event[0]) | (uint32_t(event[1]) << 8) |
            (uint32_t(event[2]) << 16) | (uint32_t(event[3]) << 24);
        for (unsigned i = 4; i < sizeof(event); ++i) core.receive(event[i], now);
        core.tick(now, true);
        const drive::Targets& t = core.targets();
        std::cout << t.left_mrad_s << " " << t.right_mrad_s << " " << t.ladder_lift << " "
                  << t.ladder_chain << " " << t.gate << " " << t.vibration << " "
                  << core.armed() << "\n";
    }
}
""")
    binary = folder / 'runner'
    subprocess.run([
        'g++', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-I', str(reference),
        str(source), str(reference / 'DriveCore.cpp'), '-o', str(binary),
    ], check=True, timeout=30, capture_output=True)
    return binary


def run_frames(binary, events):
    """Feed timestamped frames into DriveCore. Return each (targets..., armed)."""
    payload = b''.join(struct.pack('<I', ms) + frame for ms, frame in events)
    result = subprocess.run(
        [str(binary)], input=payload, capture_output=True, check=True, timeout=5)
    return [tuple(map(int, line.split())) for line in result.stdout.splitlines()]


def test_speed_limit_matches_firmware(firmware_runner):
    """Keep the Python wheel and mechanism limits equal to DriveCore's."""
    result = subprocess.run(
        [str(firmware_runner), '--limit'], capture_output=True, text=True, check=True)
    assert [LIMIT_MRAD_S, MECHANISM_LIMIT] == [int(n) for n in result.stdout.split()]
    assert MAX_WHEEL_RAD_S == LIMIT_MRAD_S / 1000.0


@pytest.mark.parametrize('linear,angular,expected', [
    (0.0, 0.0, (0, 0)),
    (0.153, 0.0, (1000, 1000)),
    (-0.0765, 0.0, (-500, -500)),
    (0.0, 0.4, (-882, 882)),
    (0.0, -0.4, (882, -882)),
    (1.53, 0.0, (1650, 1650)),
])
def test_wheel_targets(linear, angular, expected):
    """Check units, turn signs, and symmetric clamping."""
    assert wheel_targets(linear, angular) == expected


def test_curvature_preserved():
    """Scale both wheels together when saturated so turning radius stays unchanged."""
    assert wheel_targets(0.3, 0.5, radius=0.1, track=0.4) == (825, 1650)


@pytest.mark.parametrize('kwargs', [
    {'radius': 0.0},
    {'track': -1.0},
    {'radius': math.nan},
])
def test_invalid_geometry(kwargs):
    """Reject geometry that is not positive and finite."""
    with pytest.raises(ValueError):
        wheel_targets(0.0, 0.0, **kwargs)


@pytest.mark.parametrize('value', [math.nan, math.inf, -math.inf, 1e308])
def test_invalid_velocity(value):
    """Reject non-finite inputs and float overflow."""
    with pytest.raises(ValueError):
        wheel_targets(value, value)


def test_golden_vectors():
    """Make each version 2 command and read each status in the file that C++ also reads."""
    names = ('flags', 'ack_seq', 'left_ticks', 'right_ticks', 'belt_pulses', 'gate_percent',
             'battery_mv', 'fault_code')  # the columns of a status line
    commands = states = 0
    for line in VECTORS.read_text().splitlines():
        parts = line.split()
        if parts[:1] == ['command']:
            seq, left, right, lift, chain, gate, rearm, vibration = map(int, parts[1:-1])
            frame = encode(seq, left, right, lift, chain, gate, bool(vibration), bool(rearm))
            assert frame.hex() == parts[-1]
            commands += 1
        elif parts[:1] == ['status']:
            state = take_state(bytearray.fromhex(parts[-1]))
            assert [getattr(state, name) for name in names] == list(map(int, parts[1:-1]))
            states += 1
    assert (commands, states) == (2, 1)


@settings(max_examples=25, deadline=None)
@given(commands=st.lists(COMMANDS, min_size=1, max_size=20))
def test_fuzz_firmware_reads_what_the_host_sends(firmware_runner, commands):
    """Carry any valid wheel and mechanism targets to the firmware unchanged."""
    events = [(0, encode(1, 0, 0)), (10, encode(2, 0, 0, rearm=True))]  # press Start
    expected = [(0, 0, 0, 0, 0, 0, 0), (0, 0, 0, 0, 0, 0, 1)]
    for index, (_, left, right, lift, chain, gate, vibration, rearm) in enumerate(commands):
        # A zero first, so that the firmware is armed for any targets.
        start = 2000 * (index + 1)
        events += [(start, encode(1, 0, 0)),
                   (start + 20, encode(2, left, right, lift, chain, gate, vibration, rearm))]
        expected += [(0, 0, 0, 0, 0, 0, 1),
                     (left, right, lift, chain, gate, vibration, 1)]
    assert run_frames(firmware_runner, events) == expected


@settings(max_examples=100, deadline=None)
@given(command=COMMANDS)
def test_fuzz_command_layout(command):
    """Put every field at its offset, with the flags in byte 3."""
    seq, left, right, lift, chain, gate, vibration, rearm = command
    frame = encode(*command[:6], vibration, rearm)
    assert len(frame) == COMMAND_SIZE
    assert fields(frame) == (rearm | vibration << 1, seq, left, right, lift, chain, gate)


@settings(max_examples=100, deadline=None)
@given(flags=st.integers(0, 255), ack=UINT32,
       bit=st.integers(min_value=0, max_value=STATE_SIZE * 8 - 1))
def test_fuzz_single_bit_flip_rejected(flags, ack, bit):
    """Reject any single-bit corruption in a status frame."""
    corrupted = bytearray(status_frame(flags, ack))
    corrupted[bit // 8] ^= 1 << (bit % 8)
    assert take_state(corrupted) is None


@settings(max_examples=100, deadline=None)
@given(raw=st.binary(min_size=STATE_SIZE, max_size=200))
def test_fuzz_arbitrary_bytes_never_crash_or_pile_up(raw):
    """Never crash on arbitrary bytes, and never keep more than part of one frame."""
    buffer = bytearray(raw)
    take_state(buffer)
    assert len(buffer) < STATE_SIZE


def test_status_parser_resynchronises():
    """Find the newest good frame after noise, a cut frame and a corrupt one, however split."""
    corrupt = bytearray(status_frame(1, 3))
    corrupt[9] ^= 1
    stream = (b'noise ST' + status_frame(1, 1) + status_frame(1, 2)[:11] + bytes(corrupt)
              + status_frame(1, 4) + status_frame(1, 5)[:31])
    for size in (1, 7, len(stream)):
        buffer, seen = bytearray(), []
        for start in range(0, len(stream), size):
            buffer += stream[start:start + size]
            state = take_state(buffer)
            if state:
                seen.append(state.ack_seq)
        assert seen == ([4] if size == len(stream) else [1, 4])
        assert buffer == status_frame(1, 5)[:31]


@pytest.mark.parametrize('args', [
    (-1, 0, 0), (2**32, 0, 0), (1, LIMIT_MRAD_S + 1, 0),
    (1, 0, -LIMIT_MRAD_S - 1), (1, 0.5, 0), (True, 0, 0),
    (1, 0, 0, MECHANISM_LIMIT + 1), (1, 0, 0, 0, -MECHANISM_LIMIT - 1),
    (1, 0, 0, 0, 0, 0.5),
])
def test_bad_encoder_values(args):
    """Reject out-of-range, float, or boolean arguments before packing bytes."""
    with pytest.raises(ValueError):
        encode(*args)


def test_host_frames_drive_firmware_and_recover(firmware_runner):
    """Verify arming, motion, old-sequence rejection, CRC stop, and restart jump."""
    left, right = wheel_targets(0.0765, 0.1)
    corrupt = bytearray(encode(4, 300, 300))
    corrupt[8] ^= 1
    events = [
        (0, encode(1, 0, 0)),
        (10, encode(2, 0, 0, rearm=True)),
        (20, encode(3, left, right)),
        (30, encode(1, 800, 800)),
        (40, bytes(corrupt)),
        (1060, encode(1060, 0, 0)),
        (1080, encode(1061, -300, 400)),
    ]
    assert [(line[0], line[1], line[-1]) for line in run_frames(firmware_runner, events)] == [
        (0, 0, 0),
        (0, 0, 1),
        (279, 721, 1),
        (279, 721, 1),
        (0, 0, 0),
        (0, 0, 1),
        (-300, 400, 1),
    ]


def test_geometry_matches_urdf():
    """Keep drive_bridge.yaml wheel radius and track aligned with the URDF."""
    repo_root = Path(__file__).resolve().parents[3]
    urdf = (repo_root / 'src' / 'innex_description' / 'urdf' / 'innex_1.urdf.xacro').read_text()
    cfg = (Path(__file__).resolve().parents[1] / 'config' / 'drive_bridge.yaml').read_text()

    urdf_radius = float(re.search(r'name="wheel_radius"\s+value="([0-9.]+)"', urdf).group(1))
    urdf_track = float(re.search(r'name="track"\s+value="([0-9.]+)"', urdf).group(1))
    cfg_radius = float(re.search(r'wheel_radius_m:\s*([0-9.]+)', cfg).group(1))
    cfg_track = float(re.search(r'track_width_m:\s*([0-9.]+)', cfg).group(1))

    assert cfg_radius == pytest.approx(urdf_radius)
    assert cfg_track == pytest.approx(urdf_track)
