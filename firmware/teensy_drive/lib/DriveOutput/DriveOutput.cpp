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

void encodeFrame(int left_power, int right_power, uint8_t* frame) {
    for (uint8_t board = 0; board < kBoards; ++board) {
        const uint8_t address = uint8_t(kFirstAddress + board);
        uint8_t* packets = frame + board * 2 * sabertooth::kPacketSize;
        sabertooth::encodeMotor(address, 1, left_power, packets);
        sabertooth::encodeMotor(address, 2, right_power, packets + sabertooth::kPacketSize);
    }
}
}  // namespace drive_output
