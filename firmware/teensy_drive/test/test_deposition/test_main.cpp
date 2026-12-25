// The gate and vibration rules, ticked every 20 ms as main.cpp does.
#include <Deposition.h>
#include <algorithm>
#include <unity.h>

using deposition::kGateUnknown;

constexpr uint32_t kTick = 20;
constexpr int32_t kStroke = 800;  // counts from one end switch to the other

// A gate on an actuator with end switches: 5 counts a tick at full power.
struct GateRig {
    deposition::Gate gate{kStroke};
    uint32_t now;
    int32_t at = 0;    // true position, 0 closed
    int32_t jam = kStroke;
    bool dead_hall = false;  // one broken wire: the count only toggles by 1
    int32_t held = 0;        // the count when the wire broke
    uint32_t driven = 0;     // ticks with power on
    explicit GateRig(uint32_t start = 10000) : now(start) {}
    int32_t count() const { return dead_hall ? held + int32_t(now / kTick % 2) : at; }
    void breakHall() {
        held = at;
        dead_hall = true;
    }
    void run(uint32_t duration, int16_t command) {
        for (uint32_t i = 0; i < duration; i += kTick) {
            now += kTick;
            gate.tick(now, command, count());
            const int32_t step = int32_t(gate.level() * 5 / 1000);
            at = std::max<int32_t>(0, std::min(jam, at + (gate.closing() ? -step : step)));
            if (gate.level() > 0) ++driven;
        }
    }
    // One whole press each way, which shows the gate where its ends are.
    void cycle() {
        run(4500, 1000);
        run(100, 0);
        run(4500, -1000);
        run(100, 0);
    }
};

struct VibrationRig {
    deposition::Vibration vibration;
    uint32_t now;
    explicit VibrationRig(uint32_t start = 10000) : now(start) {}
    void run(uint32_t duration, bool command, bool still = true) {
        for (uint32_t i = 0; i < duration; i += kTick) vibration.tick(now += kTick, command, still);
    }
    bool on() const { return vibration.on(); }
};

void setUp() {}
void tearDown() {}

void test_gate_ramps_in_150_ms_and_stops_at_once() {
    GateRig r;
    r.run(kTick, 1000);
    TEST_ASSERT_FALSE(r.gate.closing());
    TEST_ASSERT_EQUAL_UINT32(0, r.gate.level());
    r.run(80, 1000);
    TEST_ASSERT_EQUAL_UINT32(533, r.gate.level());
    r.run(80, 1000);
    TEST_ASSERT_EQUAL_UINT32(1000, r.gate.level());
    r.run(kTick, 0);
    TEST_ASSERT_EQUAL_UINT32(0, r.gate.level());
    r.run(1000, 0);
    TEST_ASSERT_EQUAL_UINT32(0, r.gate.level());
}

void test_gate_reverses_with_no_gap_and_ramps_again() {
    GateRig r;
    r.run(1000, 1000);
    r.run(kTick, -1000);
    TEST_ASSERT_TRUE(r.gate.closing());
    TEST_ASSERT_EQUAL_UINT32(0, r.gate.level());
    r.run(160, -1000);
    TEST_ASSERT_EQUAL_UINT32(1000, r.gate.level());
}

void test_gate_turns_off_after_5_s_in_one_press() {
    GateRig r;
    r.run(5000, 1000);
    TEST_ASSERT_EQUAL_UINT32(1000, r.gate.level());
    r.run(kTick, 1000);
    TEST_ASSERT_EQUAL_UINT32(0, r.gate.level());
}

void test_a_held_button_does_not_restart_the_gate() {
    GateRig r;
    for (int i = 0; i < 500; ++i) {  // 20 s, with a value that moves a little
        r.run(kTick, 1000);
        r.run(kTick, 999);
    }
    TEST_ASSERT_EQUAL_UINT32(249, r.driven);  // 5 s, less the first tick of the ramp
    r.run(kTick, 0);
    r.run(200, 1000);
    TEST_ASSERT_EQUAL_UINT32(1000, r.gate.level());
}

void test_gate_percent_is_unknown_until_one_press_counts_a_whole_stroke() {
    GateRig r;
    TEST_ASSERT_EQUAL_UINT8(kGateUnknown, r.gate.percent());
    r.run(1500, 1000);  // part way
    r.run(100, 0);
    r.run(4500, 1000);  // to the open end, but from part way
    TEST_ASSERT_EQUAL_INT32(kStroke, r.at);
    TEST_ASSERT_EQUAL_UINT8(kGateUnknown, r.gate.percent());
    r.run(100, 0);
    r.run(4500, -1000);
    TEST_ASSERT_EQUAL_UINT8(0, r.gate.percent());
    r.run(100, 0);
    r.run(1500, 1000);
    TEST_ASSERT_EQUAL_UINT8(r.at * 100 / kStroke, r.gate.percent());
    TEST_ASSERT_UINT8_WITHIN(2, 44, r.gate.percent());  // 5 counts a tick for 1.5 s, less the ramp
    r.run(100, 0);
    r.run(4500, 1000);
    TEST_ASSERT_EQUAL_UINT8(100, r.gate.percent());
}

void test_gate_percent_is_known_when_the_button_is_let_go_at_the_end() {
    GateRig r;
    r.run(3300, 1000);
    TEST_ASSERT_EQUAL_INT32(kStroke, r.at);
    r.run(100, 0);
    TEST_ASSERT_EQUAL_UINT8(100, r.gate.percent());
}

void test_holding_the_gate_against_its_end_keeps_the_percent() {
    GateRig r;
    r.cycle();
    r.run(2000, -1000);
    TEST_ASSERT_EQUAL_UINT8(0, r.gate.percent());
}

void test_a_dead_hall_wire_changes_the_percent_and_not_the_output() {
    GateRig good, broken;
    broken.breakHall();
    for (int i = 0; i < 300; ++i) {
        good.run(kTick, 1000);
        broken.run(kTick, 1000);
        TEST_ASSERT_EQUAL_UINT32(good.gate.level(), broken.gate.level());
    }
    TEST_ASSERT_EQUAL_UINT8(100, good.gate.percent());
    TEST_ASSERT_EQUAL_UINT8(kGateUnknown, broken.gate.percent());
}

void test_a_hall_wire_that_breaks_later_loses_the_percent() {
    GateRig r;
    r.cycle();
    r.breakHall();  // at the closed end
    r.run(4500, 1000);
    TEST_ASSERT_EQUAL_UINT8(kGateUnknown, r.gate.percent());
}

void test_a_jam_loses_the_percent_and_keeps_the_limit() {
    GateRig r;
    r.cycle();
    r.jam = 300;
    r.run(4500, 1000);
    TEST_ASSERT_EQUAL_UINT32(1000, r.gate.level());
    TEST_ASSERT_EQUAL_UINT8(kGateUnknown, r.gate.percent());
    r.run(1000, 1000);
    TEST_ASSERT_EQUAL_UINT32(0, r.gate.level());
}

void test_vibration_needs_a_fresh_press() {
    VibrationRig r;
    r.run(1000, true);  // held since the Teensy started
    TEST_ASSERT_FALSE(r.on());
    r.run(kTick, false);
    r.run(kTick, true);
    TEST_ASSERT_TRUE(r.on());
    r.run(kTick, false);
    TEST_ASSERT_FALSE(r.on());
}

void test_vibration_stops_when_the_wheels_turn_and_waits_for_a_fresh_press() {
    VibrationRig r;
    r.run(100, false);
    r.run(100, true);
    r.run(kTick, true, false);  // the wheels are commanded
    TEST_ASSERT_FALSE(r.on());
    r.run(1000, true);
    TEST_ASSERT_FALSE(r.on());
    r.run(kTick, false);
    r.run(kTick, true);
    TEST_ASSERT_TRUE(r.on());
}

void test_a_release_while_the_wheels_turn_does_not_count() {
    VibrationRig r;
    r.run(100, false, false);
    r.run(100, true);
    TEST_ASSERT_FALSE(r.on());
}

void test_vibration_turns_off_after_60_s_in_one_press() {
    VibrationRig r;
    r.run(100, false);
    r.run(60000, true);
    TEST_ASSERT_TRUE(r.on());
    r.run(kTick, true);
    TEST_ASSERT_FALSE(r.on());
    r.run(10000, true);
    TEST_ASSERT_FALSE(r.on());
    r.run(kTick, false);
    r.run(kTick, true);
    TEST_ASSERT_TRUE(r.on());
}

void test_clock_wrap() {
    GateRig gate(0xFFFFFFFFU - 2000);
    gate.run(5000, 1000);
    TEST_ASSERT_EQUAL_UINT32(1000, gate.gate.level());
    TEST_ASSERT_EQUAL_UINT8(100, gate.gate.percent());
    gate.run(kTick, 1000);
    TEST_ASSERT_EQUAL_UINT32(0, gate.gate.level());

    VibrationRig vibration(0xFFFFFFFFU - 30000);
    vibration.run(100, false);
    vibration.run(60000, true);
    TEST_ASSERT_TRUE(vibration.on());
    vibration.run(kTick, true);
    TEST_ASSERT_FALSE(vibration.on());
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_gate_ramps_in_150_ms_and_stops_at_once);
    RUN_TEST(test_gate_reverses_with_no_gap_and_ramps_again);
    RUN_TEST(test_gate_turns_off_after_5_s_in_one_press);
    RUN_TEST(test_a_held_button_does_not_restart_the_gate);
    RUN_TEST(test_gate_percent_is_unknown_until_one_press_counts_a_whole_stroke);
    RUN_TEST(test_gate_percent_is_known_when_the_button_is_let_go_at_the_end);
    RUN_TEST(test_holding_the_gate_against_its_end_keeps_the_percent);
    RUN_TEST(test_a_dead_hall_wire_changes_the_percent_and_not_the_output);
    RUN_TEST(test_a_hall_wire_that_breaks_later_loses_the_percent);
    RUN_TEST(test_a_jam_loses_the_percent_and_keeps_the_limit);
    RUN_TEST(test_vibration_needs_a_fresh_press);
    RUN_TEST(test_vibration_stops_when_the_wheels_turn_and_waits_for_a_fresh_press);
    RUN_TEST(test_a_release_while_the_wheels_turn_does_not_count);
    RUN_TEST(test_vibration_turns_off_after_60_s_in_one_press);
    RUN_TEST(test_clock_wrap);
    return UNITY_END();
}
