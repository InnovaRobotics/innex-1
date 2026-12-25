"""Convert body velocity into wheel targets, and speak version 2 with the Teensy."""

import binascii
from collections import namedtuple
import math
import struct

COMMAND_SIZE = 24  # DR, Jetson to Teensy
STATE_SIZE = 32    # ST, Teensy to Jetson
LIMIT_MRAD_S = 1650
MAX_WHEEL_RAD_S = LIMIT_MRAD_S / 1000.0
MECHANISM_LIMIT = 1000  # full power, either way

# Bits of the fault code.
LEFT_ENCODER_FAULT, RIGHT_ENCODER_FAULT = 1, 2

# Bits of the status flags byte.
(ARMED, MOTOR_POWER_OK, ESTOP_LATCHED, TIMEOUT_FAULT,
 CHAIN_STALLED, CHAIN_ALARM, VIBRATION_ON, LADDER_AT_UP) = (1 << bit for bit in range(8))

State = namedtuple('State', (
    'flags ack_seq left_ticks right_ticks belt_pulses gate_state battery_mv fault_code'))
_STATE = struct.Struct('<2sBBIiiIhBxHHh')


def wheel_targets(
    linear_x: float,
    angular_z: float,
    radius: float = 0.153,
    track: float = 0.675,
) -> tuple[int, int]:
    """Return integer (left, right) mrad/s, scaling both wheels together at the cap."""
    for value in (radius, track):
        if not math.isfinite(value) or value <= 0:
            raise ValueError('Geometry must be finite and positive')

    if not math.isfinite(linear_x) or not math.isfinite(angular_z):
        raise ValueError('Body velocities must be finite')

    left = (linear_x - angular_z * track / 2.0) / radius
    right = (linear_x + angular_z * track / 2.0) / radius

    if not math.isfinite(left) or not math.isfinite(right):
        raise ValueError('Wheel conversion overflowed')

    scale = max(1.0, abs(left) / MAX_WHEEL_RAD_S, abs(right) / MAX_WHEEL_RAD_S)
    return round(left / scale * 1000), round(right / scale * 1000)


def encode(
    sequence: int,
    left_mrad_s: int,
    right_mrad_s: int,
    lift: int = 0,
    chain: int = 0,
    gate: int = 0,
    vibration: bool = False,
    rearm: bool = False,
) -> bytes:
    """Make one command frame, ending in a little-endian CRC-16/CCITT-FALSE."""
    if type(sequence) is not int or not 0 <= sequence <= 0xFFFFFFFF:
        raise ValueError('Sequence must be a uint32 integer')

    for value in (left_mrad_s, right_mrad_s):
        if type(value) is not int or not -LIMIT_MRAD_S <= value <= LIMIT_MRAD_S:
            raise ValueError(f'Wheel targets must be integer mrad/s within +/-{LIMIT_MRAD_S}')

    for value in (lift, chain, gate):
        if type(value) is not int or not -MECHANISM_LIMIT <= value <= MECHANISM_LIMIT:
            raise ValueError(f'Mechanism targets must be integers within +/-{MECHANISM_LIMIT}')

    flags = bool(rearm) | bool(vibration) << 1
    payload = struct.pack(
        '<2sBBIiihhh', b'DR', 2, flags, sequence, left_mrad_s, right_mrad_s, lift, chain, gate)
    return payload + struct.pack('<H', binascii.crc_hqx(payload, 0xFFFF))


def take_state(buffer: bytearray) -> State | None:
    """
    Remove whole status frames from the buffer, and return the newest good one.

    After noise or a bad CRC, the search moves on to the next frame header. A frame that has
    only partly arrived stays in the buffer.
    """
    newest = None
    while len(buffer) >= STATE_SIZE:
        start = buffer.find(b'ST\x02')
        if start < 0:
            del buffer[:-2]  # these two bytes could begin a header
            break
        del buffer[:start]
        if len(buffer) < STATE_SIZE:
            break
        frame = bytes(buffer[:STATE_SIZE])
        if binascii.crc_hqx(frame[:-2], 0xFFFF) != int.from_bytes(frame[-2:], 'little'):
            del buffer[0]
            continue
        del buffer[:STATE_SIZE]
        (_, _, flags, ack, left, right, belt, _, gate, battery, fault,
         _) = _STATE.unpack(frame[:-2])
        newest = State(flags, ack, left, right, belt, gate, battery, fault)
    return newest
