#pragma once
#include <cstddef>
#include <cstdint>

// Motor commands for the Sabertooth 2x32, in the CRC form of its Packet Serial protocol.
// https://www.dimensionengineering.com/datasheets/USBSabertoothPacketSerialReference.pdf
namespace sabertooth {
constexpr size_t kPacketSize = 10;
constexpr int kFullPower = 2047;

// address: 128 to 135. motor: 1 or 2. power: -2047 (full reverse) to 2047 (full forward).
void encodeMotor(uint8_t address, uint8_t motor, int power, uint8_t* packet);
}  // namespace sabertooth
