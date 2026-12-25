#pragma once
#include <cstdint>

// The digging belt (BLD-510S driver) and the ladder lift (one MDD10A channel), once per tick.
// A command of zero turns either one off at once, with no ramp down.
namespace ladder {
constexpr uint32_t kBeltRampMs = 700;
constexpr uint32_t kStallGraceMs = 700;    // from the start, so that the ramp is over
constexpr uint32_t kStallWindowMs = 500;
constexpr uint32_t kStallMinPulses = 15;   // 6 pulses a motor turn, so 300 rpm
constexpr uint32_t kStallClearMs = 300;    // trigger at rest, so that a wobble does not clear
constexpr uint32_t kReverseQuietMs = 300;  // the driver must not change direction while moving
constexpr uint32_t kLiftRampMs = 300;      // softens the inrush on the 12 V converter
constexpr uint32_t kLiftPauseMs = 200;     // at zero before the other direction

// One fixed speed forward, half of it in reverse, and no retry after a stall.
class Belt {
public:
    // Call once per tick. pulses is a running count of the driver's speed pulses.
    void tick(uint32_t now_ms, int16_t command, uint32_t pulses);
    bool enabled() const { return enabled_; }
    bool reverse() const { return reverse_; }
    uint32_t speed() const { return speed_; }  // 0 to 1000 of the dig speed
    bool stalled() const { return stalled_; }
    // Pulses counted while the direction is forward, coasting included.
    uint32_t forward_pulses() const { return forward_pulses_; }
private:
    void off() {
        enabled_ = false;
        speed_ = 0;
    }
    bool enabled_ = false;
    bool reverse_ = false;
    bool stalled_ = false;
    uint32_t speed_ = 0;
    uint32_t start_ms_ = 0;
    uint32_t moved_ms_ = 0;   // the last tick the belt was driven or a pulse had arrived
    uint32_t pulled_ms_ = 0;  // the last tick with a command
    uint32_t window_ms_ = 0;  // the start of the stall window
    uint32_t window_pulses_ = 0;
    uint32_t last_pulses_ = 0;
    uint32_t forward_pulses_ = 0;
};

// A positive command raises.
class Lift {
public:
    void tick(uint32_t now_ms, int16_t command);
    bool lowering() const { return direction_ < 0; }
    uint32_t level() const { return level_; }  // 0 to 1000 of full power
private:
    int direction_ = 0;  // 0 until the first command
    bool on_ = false;
    uint32_t level_ = 0;
    uint32_t start_ms_ = 0;
    uint32_t off_ms_ = 0;
};
}  // namespace ladder
