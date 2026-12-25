#pragma once
// Stands in for PJRC's Encoder library and the wheels behind it. Each read turns a wheel as far
// as the last power on pin 1 would in 20 ms, rounded up, so a healthy wheel never lags. The
// Halls on pin 14 are the gate's, which the test moves itself.
#include <cmath>
#include "Arduino.h"

inline int32_t encoder_count[42];  // by the A channel pin
inline int encoder_b_pin[42];
inline bool encoder_dead[42];

class Encoder {
public:
    Encoder(uint8_t a_pin, uint8_t b_pin) : pin_(a_pin) { encoder_b_pin[a_pin] = b_pin; }
    int32_t read() {
        const bool right = pin_ == 7 || pin_ == 30;
        if (pin_ != 14 && !encoder_dead[pin_] && Serial1.sent.size() >= 60) {
            const uint8_t* packet = &Serial1.sent[Serial1.sent.size() - (right ? 10 : 20)];
            const int power = (packet[2] ? -1 : 1) * (packet[4] + 128 * packet[5]);
            const int moved = int(std::ceil(std::abs(power) * 0.012));  // counts in 20 ms
            // The right motors face the other way, so they count down going forward.
            encoder_count[pin_] += (power < 0) != right ? -moved : moved;
        }
        return encoder_count[pin_];
    }
private:
    uint8_t pin_;
};
