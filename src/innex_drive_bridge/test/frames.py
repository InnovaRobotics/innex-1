"""Read DR version 2 command frames and make ST version 2 status frames, as the Teensy does."""

import binascii
import struct

from innex_drive_bridge.protocol import COMMAND_SIZE


def seal(body):
    """Add the CRC to a frame."""
    return body + struct.pack('<H', binascii.crc_hqx(body, 0xFFFF))


def fields(frame):
    """Check a command frame. Return (flags, sequence, left, right, lift, chain, gate)."""
    assert len(frame) == COMMAND_SIZE and frame[:3] == b'DR\x02', frame
    assert frame == seal(frame[:-2]), frame
    return struct.unpack('<BIiihhh', frame[3:-2])


def decode(frame):
    """Return (sequence, left, right) from a command frame."""
    return fields(frame)[1:4]


def status_frame(flags, ack_seq=0, ticks=(0, 0), belt_pulses=0, gate_percent=0, battery_mv=0,
                 fault_code=0):
    """Return a status frame."""
    return seal(struct.pack(
        '<2sBBIiiIhBxHHh', b'ST', 2, flags, ack_seq, *ticks, belt_pulses, 0, gate_percent,
        battery_mv, fault_code, 0))
