#pragma once
#include <cstddef>
#include <cstdint>

namespace drive {
constexpr uint32_t kTimeoutMs = 250;
// After this long with no accepted frame, a bridge that restarted may number from anywhere.
constexpr uint32_t kForgetSequenceMs = 1000;
constexpr size_t kCommandSize = 24;  // DR version 2, Jetson to Teensy
constexpr size_t kStatusSize = 32;   // ST version 2, Teensy to Jetson
// Prototype limit only, NOT a measured rover speed limit.
constexpr int32_t kPrototypeLimitMrad = 1650;
constexpr int32_t kMechanismLimit = 1000;  // full power, either way

// Bits of the flags byte in a status frame.
constexpr uint8_t kArmed = 1;
constexpr uint8_t kMotorPowerOk = 2;
constexpr uint8_t kEstopLatched = 4;
constexpr uint8_t kTimeoutFault = 8;
constexpr uint8_t kChainStalled = 16;  // the chain is the digging belt
constexpr uint8_t kChainAlarm = 32;
constexpr uint8_t kVibrationOn = 64;
// Bits of the fault code. Each stays set until the Teensy restarts.
constexpr uint16_t kLeftEncoderFault = 1;
constexpr uint16_t kRightEncoderFault = 2;

struct Targets {
    int32_t left_mrad_s = 0;
    int32_t right_mrad_s = 0;
    int16_t ladder_lift = 0;
    int16_t ladder_chain = 0;  // the digging belt
    int16_t gate = 0;
    bool vibration = false;
};
struct Command {
    uint32_t sequence = 0;
    Targets targets;
    bool rearm = false;  // the operator's Start button
};
// A field that nothing measures yet keeps this value, which means not known.
struct Status {
    uint8_t flags = 0;
    uint32_t ack_seq = 0;
    int32_t left_ticks = 0;
    int32_t right_ticks = 0;
    uint32_t belt_pulses = 0;
    uint8_t gate_percent = 255;
    uint16_t battery_mv = 0;
    uint16_t fault_code = 0;
};
uint16_t crc16(const uint8_t* data, size_t size);
void encode(const Command& command, uint8_t* frame);  // writes kCommandSize bytes
void encode(const Status& status, uint8_t* frame);    // writes kStatusSize bytes

class Core {
public:
    // A complete, valid frame is the only route to changing a target.
    bool receive(uint8_t byte, uint32_t now_ms);
    // Call once per tick, with true when the motors have had power for a second.
    void tick(uint32_t now_ms, bool motor_power_ok);
    void disconnect();
    // All zero unless armed.
    const Targets& targets() const { return targets_; }
    // False while the E-stop latch is set: after power-up or a loss of motor power, only a
    // press of Start clears it.
    bool armed() const { return armed_ && !latched_; }
    Status status() const;
private:
    void expire(uint32_t now_ms);
    bool accept(const Command& command, uint32_t now_ms);
    void stop();
    uint8_t buffer_[kCommandSize]{};
    size_t used_ = 0;
    uint32_t last_byte_ms_ = 0;
    uint32_t last_valid_ms_ = 0;
    uint32_t last_sequence_ = 0;
    bool have_sequence_ = false;
    bool armed_ = false;
    bool timed_out_ = false;
    bool power_ok_ = false;
    bool latched_ = true;
    bool rearm_released_ = false;  // Start was up in the last frame, with the power on
    Targets targets_;
};
}  // namespace drive
