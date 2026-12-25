#include "Deposition.h"
#include <algorithm>

namespace deposition {
void Gate::tick(uint32_t now_ms, int16_t command, int32_t count) {
    // The sign only, so that a change from 1000 to 999 is not a new press.
    const int wanted = (command > 0) - (command < 0);
    if (wanted != direction_) {
        direction_ = wanted;
        start_ms_ = moved_ms_ = now_ms;
        start_count_ = moved_count_ = count;
    }
    count_ = count;
    level_ = 0;
    // Unsigned subtraction remains valid across millis() wraparound.
    if (direction_ == 0 || now_ms - start_ms_ >= kGateLimitMs) return;
    level_ = std::min(now_ms - start_ms_, kGateRampMs) * 1000 / kGateRampMs;
    watch(now_ms, count);
}

// Display only: finds where the open end is, and forgets it when the counts stop making sense.
void Gate::watch(uint32_t now_ms, int32_t count) {
    // One press that counts a whole stroke is at that end.
    if ((count - start_count_) * direction_ > stroke_ - near()) {
        open_count_ = direction_ > 0 ? count : count + stroke_;
        known_ = true;
    }
    const int32_t end = direction_ > 0 ? open_count_ : open_count_ - stroke_;
    // Only a new furthest count is progress, so a dead Hall wire that toggles by 1 is not.
    if ((count - moved_count_) * direction_ > 0) {
        moved_count_ = count;
        moved_ms_ = now_ms;
    } else if (now_ms - moved_ms_ >= kGateStillMs && (end - count) * direction_ > near()) {
        known_ = false;  // stopped short: a jam and a dead Hall wire look the same
    }
}

uint8_t Gate::percent() const {
    if (!known_) return kGateUnknown;
    const int32_t opened = count_ - (open_count_ - stroke_);
    if (opened < near()) return 0;
    if (opened > stroke_ - near()) return 100;
    return uint8_t(opened * 100 / stroke_);
}

void Vibration::tick(uint32_t now_ms, bool command, bool wheels_still) {
    if (command && wheels_still && ready_) {  // a fresh press
        on_ = true;
        start_ms_ = now_ms;
    }
    if (!command || !wheels_still || now_ms - start_ms_ >= kVibrationLimitMs) on_ = false;
    // A release while the wheels turn does not count.
    ready_ = !command && wheels_still;
}
}  // namespace deposition
