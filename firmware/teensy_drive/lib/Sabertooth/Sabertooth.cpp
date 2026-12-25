#include "Sabertooth.h"
#include <algorithm>
#include <cstdlib>

namespace sabertooth {
namespace {
// The board checks a 7-bit CRC over the header and a 14-bit CRC over the data.
uint16_t crc(const uint8_t* data, size_t size, uint16_t all_ones, uint16_t polynomial) {
    uint16_t value = all_ones;
    for (size_t i = 0; i < size; ++i) {
        value ^= data[i];
        for (int bit = 0; bit < 8; ++bit)
            value = (value & 1) ? uint16_t((value >> 1) ^ polynomial) : uint16_t(value >> 1);
    }
    return value ^ all_ones;
}
}  // namespace

void encodeMotor(uint8_t address, uint8_t motor, int power, uint8_t* packet) {
    power = std::clamp(power, -kFullPower, kFullPower);
    const unsigned magnitude = unsigned(std::abs(power));
    packet[0] = uint8_t(address + 112);      // adding 112 marks a CRC packet
    packet[1] = 40;                          // command 40: set a value
    packet[2] = power < 0 ? 1 : 0;           // the sign travels here
    packet[3] = uint8_t(crc(packet, 3, 0x7F, 0x76));
    packet[4] = uint8_t(magnitude & 0x7F);   // only the address may use a byte's top bit,
    packet[5] = uint8_t(magnitude >> 7);     // so the magnitude is sent 7 bits at a time
    packet[6] = 'M';
    packet[7] = motor;                       // the number 1 or 2, not the character
    const uint16_t tail = crc(packet + 4, 4, 0x3FFF, 0x22F0);
    packet[8] = uint8_t(tail & 0x7F);
    packet[9] = uint8_t(tail >> 7);
}
}  // namespace sabertooth
