#include "DriveCore.h"
#include <cstring>

namespace drive {
namespace {
uint16_t read16(const uint8_t* p) { return uint16_t(p[0] | (p[1] << 8)); }
uint32_t read32(const uint8_t* p) {
    return uint32_t(p[0]) | (uint32_t(p[1]) << 8) |
           (uint32_t(p[2]) << 16) | (uint32_t(p[3]) << 24);
}
// Avoid implementation-defined unsigned-to-signed overflow conversions.
int16_t signed16(const uint8_t* p) {
    const int32_t bits = read16(p);
    return int16_t(bits <= 0x7fff ? bits : bits - 0x10000);
}
int32_t signed32(const uint8_t* p) {
    const uint32_t bits = read32(p);
    return bits <= 0x7fffffffU ? int32_t(bits) : -1 - int32_t(~bits);
}
void write16(uint8_t* p, uint16_t value) {
    p[0] = uint8_t(value);
    p[1] = uint8_t(value >> 8);
}
void write32(uint8_t* p, uint32_t value) {
    for (unsigned i = 0; i < 4; ++i) p[i] = uint8_t(value >> (8 * i));
}
bool within(int32_t value, int32_t limit) { return value >= -limit && value <= limit; }
bool in_range(const Targets& t) {
    return within(t.left_mrad_s, kPrototypeLimitMrad) &&
           within(t.right_mrad_s, kPrototypeLimitMrad) &&
           within(t.ladder_lift, kMechanismLimit) && within(t.ladder_chain, kMechanismLimit) &&
           within(t.gate, kMechanismLimit);
}
bool neutral(const Targets& t) {
    return t.left_mrad_s == 0 && t.right_mrad_s == 0 && t.ladder_lift == 0 &&
           t.ladder_chain == 0 && t.gate == 0 && !t.vibration;
}
}

uint16_t crc16(const uint8_t* data, size_t size) {
    uint16_t crc = 0xffff;
    for (size_t i = 0; i < size; ++i) {
        crc ^= uint16_t(data[i]) << 8;
        for (unsigned bit = 0; bit < 8; ++bit)
            crc = (crc & 0x8000) ? uint16_t((crc << 1) ^ 0x1021) : uint16_t(crc << 1);
    }
    return crc;
}

void encode(const Command& command, uint8_t* frame) {
    const Targets& t = command.targets;
    frame[0] = 'D'; frame[1] = 'R'; frame[2] = 2;
    frame[3] = uint8_t((command.rearm ? 1 : 0) | (t.vibration ? 2 : 0));
    write32(frame + 4, command.sequence);
    write32(frame + 8, uint32_t(t.left_mrad_s));
    write32(frame + 12, uint32_t(t.right_mrad_s));
    write16(frame + 16, uint16_t(t.ladder_lift));
    write16(frame + 18, uint16_t(t.ladder_chain));
    write16(frame + 20, uint16_t(t.gate));
    write16(frame + 22, crc16(frame, 22));
}

void encode(const Status& status, uint8_t* frame) {
    std::memset(frame, 0, kStatusSize);  // the reserved bytes
    frame[0] = 'S'; frame[1] = 'T'; frame[2] = 2; frame[3] = status.flags;
    write32(frame + 4, status.ack_seq);
    write32(frame + 8, uint32_t(status.left_ticks));
    write32(frame + 12, uint32_t(status.right_ticks));
    write32(frame + 16, status.belt_pulses);
    frame[22] = status.gate_percent;
    write16(frame + 24, status.battery_mv);
    write16(frame + 26, status.fault_code);
    write16(frame + 30, crc16(frame, 30));
}

void Core::stop() { armed_ = false; targets_ = Targets{}; }
void Core::disconnect() { stop(); used_ = 0; }
void Core::expire(uint32_t now_ms) {
    // Unsigned subtraction remains valid across millis() wraparound.
    if (armed_ && uint32_t(now_ms - last_valid_ms_) >= kTimeoutMs) {
        stop();
        timed_out_ = true;
    }
}
void Core::tick(uint32_t now_ms, bool motor_power_ok) {
    expire(now_ms);
    power_ok_ = motor_power_ok;
    if (!power_ok_) {
        // The E-stop, a fuse or the battery.
        stop();
        latched_ = true;
        rearm_released_ = false;
    }
}

Status Core::status() const {
    Status s;
    s.flags = uint8_t((armed() ? kArmed : 0) | (power_ok_ ? kMotorPowerOk : 0) |
                      (latched_ ? kEstopLatched : 0) | (timed_out_ ? kTimeoutFault : 0));
    s.ack_seq = last_sequence_;
    return s;
}

bool Core::accept(const Command& c, uint32_t now_ms) {
    if (!in_range(c.targets)) { stop(); return false; }
    if (have_sequence_ && uint32_t(now_ms - last_valid_ms_) < kForgetSequenceMs) {
        const uint32_t delta = c.sequence - last_sequence_;
        if (delta == 0 || delta >= 0x80000000U) return false;
    }
    // A press of Start with everything at rest clears the E-stop latch. A Start that is held,
    // or was pressed before the power came back, does not count.
    if (rearm_released_ && c.rearm && neutral(c.targets)) latched_ = false;
    rearm_released_ = power_ok_ && !c.rearm;
    // Startup and recovery require a fresh explicit zero command first.
    if (!armed_ && !neutral(c.targets)) return false;
    last_sequence_ = c.sequence;
    have_sequence_ = true;
    last_valid_ms_ = now_ms;
    armed_ = true;
    timed_out_ = false;
    targets_ = latched_ ? Targets{} : c.targets;
    return true;
}

bool Core::receive(uint8_t byte, uint32_t now_ms) {
    expire(now_ms);
    if (used_ && uint32_t(now_ms - last_byte_ms_) >= kTimeoutMs) used_ = 0;
    last_byte_ms_ = now_ms;
    buffer_[used_++] = byte;
    if (used_ != kCommandSize) return false;
    const uint8_t flags = buffer_[3];
    const bool valid = buffer_[0] == 'D' && buffer_[1] == 'R' && buffer_[2] == 2 &&
        flags <= 3 && crc16(buffer_, 22) == read16(buffer_ + 22);
    if (!valid) {
        stop();
        // Sliding window recovers after noise, truncation or a corrupt frame.
        std::memmove(buffer_, buffer_ + 1, kCommandSize - 1);
        used_ = kCommandSize - 1;
        return false;
    }
    Command c;
    c.sequence = read32(buffer_ + 4);
    c.targets.left_mrad_s = signed32(buffer_ + 8);
    c.targets.right_mrad_s = signed32(buffer_ + 12);
    c.targets.ladder_lift = signed16(buffer_ + 16);
    c.targets.ladder_chain = signed16(buffer_ + 18);
    c.targets.gate = signed16(buffer_ + 20);
    c.targets.vibration = (flags & 2) != 0;
    c.rearm = (flags & 1) != 0;
    used_ = 0;
    return accept(c, now_ms);
}
}  // namespace drive
