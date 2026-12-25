#include "LadderCore.h"
#include <algorithm>

namespace ladder {
void Belt::tick(uint32_t now_ms, int16_t command, uint32_t pulses) {
    // Unsigned subtraction remains valid across millis() wraparound.
    if (enabled_ || pulses != last_pulses_) moved_ms_ = now_ms;
    if (!reverse_) forward_pulses_ += pulses - last_pulses_;
    last_pulses_ = pulses;
    if (command != 0) {
        pulled_ms_ = now_ms;
    } else if (now_ms - pulled_ms_ >= kStallClearMs) {
        stalled_ = false;
    }

    if (command == 0 || stalled_) {
        off();
        return;
    }
    if ((command < 0) != reverse_) {
        off();
        // The direction pin changes one tick before the enable pin.
        if (now_ms - moved_ms_ >= kReverseQuietMs) reverse_ = command < 0;
        return;
    }
    if (!enabled_) {
        enabled_ = true;
        start_ms_ = now_ms;
        window_ms_ = now_ms + kStallGraceMs;
    }
    const uint32_t ramped = std::min(now_ms - start_ms_, kBeltRampMs) * 1000 / kBeltRampMs;
    speed_ = std::min<uint32_t>(ramped, reverse_ ? 500 : 1000);

    if (int32_t(now_ms - window_ms_) <= 0) {  // still in the grace time
        window_pulses_ = pulses;
    } else if (now_ms - window_ms_ >= kStallWindowMs) {
        stalled_ = pulses - window_pulses_ < kStallMinPulses;
        if (stalled_) off();
        window_ms_ = now_ms;
        window_pulses_ = pulses;
    }
}

void Lift::tick(uint32_t now_ms, int16_t command) {
    const int wanted = (command > 0) - (command < 0);
    if (on_ && wanted != direction_) {
        on_ = false;
        level_ = 0;
        off_ms_ = now_ms;
    }
    if (wanted == 0) return;
    if (!on_) {
        const bool turning_back = direction_ != 0 && wanted != direction_;
        if (turning_back && now_ms - off_ms_ < kLiftPauseMs) return;
        direction_ = wanted;
        on_ = true;
        start_ms_ = now_ms;
    }
    level_ = std::min(now_ms - start_ms_, kLiftRampMs) * 1000 / kLiftRampMs;
}
}  // namespace ladder
