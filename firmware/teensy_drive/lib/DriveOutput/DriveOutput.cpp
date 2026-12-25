#include "DriveOutput.h"
#include <Sabertooth.h>
#include <algorithm>
#include <cmath>
#include <cstdlib>

namespace drive_output {
namespace {
constexpr int kPowerOnTicks = 50;  // 1 s
constexpr int kPowerOffTicks = 3;  // 60 ms, so contact bounce does not stop the rover
constexpr uint8_t kFirstAddress = 128;
constexpr uint8_t kBoards = 3;
// GR-WM4-V3 encoder: 360 pulses per channel per wheel turn, and every edge of both is counted.
constexpr int32_t kCountsPerTurn = 1440;
constexpr float kCountsPerMradTick = kCountsPerTurn / 6283.185F * kTickMs / 1000;
constexpr float kPowerPerCount = 8.0F;
constexpr float kMaxExtraPower = 1200.0F;
constexpr float kMaxLag = kMaxExtraPower / kPowerPerCount;  // counts
// Behind by this much with no forward count for 0.2 s: both encoders have failed, or the
// wheels cannot turn.
constexpr float kDeadLag = 100.0F;
constexpr int kDeadTicks = 10;

int32_t ramp(int32_t now, int32_t target) {
    // Stop before changing direction.
    if ((now > 0 && target < 0) || (now < 0 && target > 0)) target = 0;
    const int32_t step = std::abs(target) > std::abs(now) ? kSpeedUpPerTick : kSlowDownPerTick;
    return std::clamp(target, now - step, now + step);
}
}  // namespace

bool MotorPower::tick(bool pin_high) {
    ticks_changed_ = pin_high == on_ ? 0 : ticks_changed_ + 1;
    if (ticks_changed_ >= (on_ ? kPowerOffTicks : kPowerOnTicks)) {
        on_ = pin_high;
        ticks_changed_ = 0;
    }
    return on_;
}

int Side::tick(bool armed, int32_t target_mrad_s) {
    speed_mrad_s_ = armed ? ramp(speed_mrad_s_, target_mrad_s) : 0;
    return int(std::lround(float(speed_mrad_s_) * kPowerPerMrad));
}

bool Side::Silence::full_turn(int32_t own_now, int32_t other_now) {
    // One count either way is not movement: with one wire broken, the count flickers.
    if (std::abs(own_now - own) > 1) {
        own = own_now;
        other = other_now;
    }
    return std::abs(other_now - other) >= kCountsPerTurn;
}

int Side::tick(bool armed, int32_t target_mrad_s, int32_t front, int32_t rear) {
    int power = tick(armed, target_mrad_s);
    const int32_t front_moved = front - last_front_;
    const int32_t rear_moved = rear - last_rear_;
    last_front_ = front;
    last_rear_ = rear;

    if (front_silence_.full_turn(front, rear)) front_faulty_ = fault_ = true;
    if (rear_silence_.full_turn(rear, front)) fault_ = true;
    ticks_ += front_faulty_ ? rear_moved : front_moved;

    if (speed_mrad_s_ == 0) {
        front_best_ = front;
        rear_best_ = rear;
        front_lag_ = rear_lag_ = 0;
        ticks_without_forward_count_ = 0;
        fixed_power_ = false;
        return 0;
    }
    const int sign = speed_mrad_s_ > 0 ? 1 : -1;
    const float expected = float(std::abs(speed_mrad_s_)) * kCountsPerMradTick;
    front_lag_ = std::clamp(front_lag_ + expected - float(sign * front_moved), 0.0F, kMaxLag);
    rear_lag_ = std::clamp(rear_lag_ + expected - float(sign * rear_moved), 0.0F, kMaxLag);
    // Trust the wheel that moved further, so one bad encoder cannot keep the power up.
    const float lag = std::min(front_lag_, rear_lag_);

    // Only a new furthest count is progress: with one wire broken, the count flickers in place.
    ++ticks_without_forward_count_;
    if (sign * (front - front_best_) > 0) {
        front_best_ = front;
        ticks_without_forward_count_ = 0;
    }
    if (sign * (rear - rear_best_) > 0) {
        rear_best_ = rear;
        ticks_without_forward_count_ = 0;
    }
    if (ticks_without_forward_count_ >= kDeadTicks && lag >= kDeadLag) {
        fixed_power_ = fault_ = true;
    }
    if (!fixed_power_) power += sign * int(std::lround(lag * kPowerPerCount));
    return std::clamp(power, -sabertooth::kFullPower, sabertooth::kFullPower);
}

void encodeFrame(int left_power, int right_power, uint8_t* frame) {
    for (uint8_t board = 0; board < kBoards; ++board) {
        const uint8_t address = uint8_t(kFirstAddress + board);
        uint8_t* packets = frame + board * 2 * sabertooth::kPacketSize;
        sabertooth::encodeMotor(address, 1, left_power, packets);
        sabertooth::encodeMotor(address, 2, right_power, packets + sabertooth::kPacketSize);
    }
}
}  // namespace drive_output
