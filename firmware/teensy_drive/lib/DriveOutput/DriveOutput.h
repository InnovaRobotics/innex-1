#pragma once
#include <cstddef>
#include <cstdint>

// Turns wheel speeds into Sabertooth packets, once every 20 ms.
namespace drive_output {
constexpr uint32_t kTickMs = 20;
// Wheel speed to Sabertooth power, worked out from 68 rpm at 24 V with the boards set to 18 V.
// This is an estimate. Measure it with the wheels on blocks.
constexpr float kPowerPerMrad = 0.383F;
constexpr int32_t kSpeedUpPerTick = 65;    // mrad/s: zero to 1000 in 0.32 s
constexpr int32_t kSlowDownPerTick = 130;  // mrad/s: 1000 to zero in 0.16 s
constexpr size_t kFrameSize = 60;          // three boards, two motors each, 10 bytes per motor

// Decides whether the motors have power, from a pin that is high while they do.
class MotorPower {
public:
    // Call once per tick. Power counts as on after 1 s high, and as off after 60 ms low.
    bool tick(bool pin_high);
private:
    bool on_ = false;
    int ticks_changed_ = 0;
};

// One side of the rover.
class Side {
public:
    // Call once per tick. Returns the power to send, from -2047 to 2047.
    // While armed, the speed ramps towards the target. Otherwise the power is zero at once.
    int tick(bool armed, int32_t target_mrad_s);
private:
    int32_t speed_mrad_s_ = 0;
};

// Writes kFrameSize bytes. On every board, motor 1 is a left wheel and motor 2 a right wheel.
void encodeFrame(int left_power, int right_power, uint8_t* frame);
}  // namespace drive_output
