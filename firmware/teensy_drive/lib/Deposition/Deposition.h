#pragma once
#include <cstdint>

// The gate actuator (one MDD10A channel) and the two vibration motors, once per tick.
// A command of zero turns either one off at once, with no ramp down.
namespace deposition {
constexpr uint32_t kGateRampMs = 150;
constexpr uint32_t kGateLimitMs = 5000;        // in one press
constexpr uint32_t kGateStillMs = 400;         // driven without progress: an end, or a jam
constexpr uint32_t kVibrationLimitMs = 60000;  // in one press

constexpr uint8_t kGateUnknown = 255;  // percent() before one press has counted a whole stroke

// A positive command opens. A direct change of direction needs no pause, unlike the lift:
// the MDD10A takes a direction change under PWM, and the ramp starts again from zero.
class Gate {
public:
    explicit Gate(int32_t stroke_counts) : stroke_(stroke_counts) {}
    // Call once per tick. count rises as the gate opens. It changes percent() and nothing else.
    void tick(uint32_t now_ms, int16_t command, int32_t count);
    bool closing() const { return direction_ < 0; }
    uint32_t level() const { return level_; }  // 0 to 1000 of full power
    uint8_t percent() const;  // 0 closed, 100 open, or kGateUnknown
private:
    int32_t near() const { return stroke_ / 16; }  // about 3 mm
    void watch(uint32_t now_ms, int32_t count);
    const int32_t stroke_;
    int direction_ = 0;
    uint32_t level_ = 0;
    uint32_t start_ms_ = 0;
    int32_t start_count_ = 0;
    uint32_t moved_ms_ = 0;
    int32_t moved_count_ = 0;
    int32_t count_ = 0;
    int32_t open_count_ = 0;  // valid when known_
    bool known_ = false;
};

class Vibration {
public:
    // Call once per tick. wheels_still: both wheel targets are zero.
    void tick(uint32_t now_ms, bool command, bool wheels_still);
    bool on() const { return on_; }
private:
    bool on_ = false;
    bool ready_ = false;  // the command was at zero on the last tick, with the wheels still
    uint32_t start_ms_ = 0;
};
}  // namespace deposition
