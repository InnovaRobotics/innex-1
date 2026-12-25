// The belt and lift rules, ticked every 20 ms as main.cpp does.
#include <initializer_list>
#include <LadderCore.h>
#include <unity.h>

constexpr uint32_t kTick = 20;
constexpr uint32_t kHealthy = 3;  // pulses a tick: 150 a second

// A belt and its speed pulses. per_tick arrive on each tick, whether it is driven or coasting.
struct BeltRig {
    ladder::Belt belt;
    uint32_t now;
    uint32_t pulses = 0;
    uint32_t per_tick = kHealthy;
    explicit BeltRig(uint32_t start = 10000) : now(start) {}
    void run(uint32_t duration, int16_t command) {
        for (uint32_t i = 0; i < duration; i += kTick) {
            now += kTick;
            pulses += per_tick;
            belt.tick(now, command, pulses);
        }
    }
};

struct LiftRig {
    ladder::Lift lift;
    uint32_t now;
    explicit LiftRig(uint32_t start = 10000) : now(start) {}
    void run(uint32_t duration, int16_t command) {
        for (uint32_t i = 0; i < duration; i += kTick) lift.tick(now += kTick, command);
    }
};

void setUp() {}
void tearDown() {}

void assertOff(const ladder::Belt& belt) {
    TEST_ASSERT_FALSE(belt.enabled());
    TEST_ASSERT_EQUAL_UINT32(0, belt.speed());
}

void test_belt_ramps_to_the_dig_speed_and_keeps_running() {
    BeltRig r;
    r.run(200, 0);
    assertOff(r.belt);
    r.run(kTick, 1000);
    TEST_ASSERT_TRUE(r.belt.enabled());
    TEST_ASSERT_FALSE(r.belt.reverse());
    TEST_ASSERT_EQUAL_UINT32(0, r.belt.speed());
    r.run(340, 1000);
    TEST_ASSERT_UINT32_WITHIN(30, 485, r.belt.speed());
    r.run(360, 1000);
    TEST_ASSERT_EQUAL_UINT32(1000, r.belt.speed());
    r.run(20000, 1000);
    TEST_ASSERT_TRUE(r.belt.enabled());
    TEST_ASSERT_FALSE(r.belt.stalled());
}

void test_belt_reverses_at_half_speed() {
    BeltRig r;
    r.per_tick = 0;
    r.run(100, -1000);
    TEST_ASSERT_TRUE(r.belt.reverse());
    r.per_tick = 2;
    r.run(3000, -1000);
    TEST_ASSERT_EQUAL_UINT32(500, r.belt.speed());
    TEST_ASSERT_FALSE(r.belt.stalled());
}

void test_zero_command_turns_the_belt_off_at_once() {
    BeltRig r;
    r.run(3000, 1000);
    TEST_ASSERT_TRUE(r.belt.enabled());
    r.run(kTick, 0);
    assertOff(r.belt);
}

void test_jam_stalls_the_belt_with_no_retry() {
    for (int16_t command : {1000, -1000}) {
        BeltRig r;
        r.per_tick = 0;
        r.run(400, command);  // reverse waits for a belt at rest
        r.per_tick = kHealthy;
        r.run(3000, command);
        TEST_ASSERT_TRUE(r.belt.enabled());
        r.per_tick = 0;
        r.run(1020, command);
        TEST_ASSERT_TRUE(r.belt.stalled());
        assertOff(r.belt);
        r.per_tick = kHealthy;  // the jam clears itself
        r.run(5000, command);
        TEST_ASSERT_TRUE(r.belt.stalled());
        assertOff(r.belt);
    }
}

void test_jam_at_the_start_stalls_after_the_grace_time() {
    BeltRig r;
    r.per_tick = 0;
    r.run(1200, 1000);  // the first tick starts the belt, so this is 1180 ms of running
    TEST_ASSERT_FALSE(r.belt.stalled());
    r.run(kTick, 1000);
    TEST_ASSERT_TRUE(r.belt.stalled());
}

// Runs a belt that gives this many pulses in every 500 ms, and says if it stalled.
bool stallsWith(uint32_t pulses_in_500_ms) {
    BeltRig r;
    r.per_tick = 0;
    for (uint32_t tick = 0; tick < 150; ++tick) {
        if (tick % 25 < pulses_in_500_ms) ++r.pulses;
        r.run(kTick, 1000);
    }
    return r.belt.stalled();
}

void test_fewer_than_15_pulses_in_500_ms_is_a_stall() {
    TEST_ASSERT_TRUE(stallsWith(14));
    TEST_ASSERT_FALSE(stallsWith(15));
}

// Jams a running belt, so that it is stalled.
BeltRig stalledBelt(uint32_t start = 10000) {
    BeltRig r(start);
    r.run(3000, 1000);
    r.per_tick = 0;
    r.run(1100, 1000);
    TEST_ASSERT_TRUE(r.belt.stalled());
    r.per_tick = kHealthy;
    return r;
}

void test_a_wobble_on_the_trigger_does_not_clear_a_stall() {
    BeltRig r = stalledBelt();
    for (int i = 0; i < 5; ++i) {
        r.run(280, 0);
        r.run(100, 1000);
        TEST_ASSERT_TRUE(r.belt.stalled());
        assertOff(r.belt);
    }
}

void test_a_300_ms_release_clears_a_stall() {
    BeltRig r = stalledBelt();
    r.run(300, 0);
    TEST_ASSERT_FALSE(r.belt.stalled());
    r.run(2000, 1000);
    TEST_ASSERT_TRUE(r.belt.enabled());
}

void test_reverse_waits_300_ms_then_sets_direction_before_enable() {
    BeltRig r;
    r.run(3000, 1000);
    r.per_tick = 0;  // the belt stops as soon as it is let go
    r.run(300, -1000);
    TEST_ASSERT_FALSE(r.belt.reverse());
    assertOff(r.belt);
    r.run(kTick, -1000);
    TEST_ASSERT_TRUE(r.belt.reverse());
    assertOff(r.belt);
    r.run(kTick, -1000);
    TEST_ASSERT_TRUE(r.belt.enabled());
    // The same going back to forward.
    r.run(1000, 0);
    r.run(kTick, 1000);
    TEST_ASSERT_FALSE(r.belt.reverse());
    assertOff(r.belt);
}

void test_pulses_while_coasting_hold_off_the_reverse() {
    BeltRig r;
    r.run(3000, 1000);
    r.run(2000, 0);  // still coasting after 2 s
    r.run(1000, -1000);
    TEST_ASSERT_FALSE(r.belt.reverse());
    assertOff(r.belt);
    r.per_tick = 0;
    r.run(280, -1000);
    TEST_ASSERT_FALSE(r.belt.reverse());
    r.run(40, -1000);
    TEST_ASSERT_TRUE(r.belt.reverse());
}

void test_a_driven_belt_with_no_pulses_still_waits_before_reverse() {
    BeltRig r;
    r.per_tick = 0;  // a broken pulse wire
    r.run(1000, 1000);
    r.run(300, -1000);
    TEST_ASSERT_FALSE(r.belt.reverse());
}

void test_forward_pulses_leave_out_reverse() {
    BeltRig r;
    r.run(1000, 1000);
    r.run(100, 0);  // coasting forward still counts
    TEST_ASSERT_EQUAL_UINT32(55 * kHealthy, r.belt.forward_pulses());
    r.per_tick = 0;
    r.run(400, -1000);
    r.per_tick = kHealthy;
    r.run(2000, -1000);
    r.run(200, 0);
    TEST_ASSERT_EQUAL_UINT32(55 * kHealthy, r.belt.forward_pulses());
}

void test_lift_ramps_and_stops_at_once() {
    LiftRig r;
    r.run(kTick, -1000);
    TEST_ASSERT_TRUE(r.lift.lowering());
    TEST_ASSERT_EQUAL_UINT32(0, r.lift.level());
    r.run(160, -1000);
    TEST_ASSERT_UINT32_WITHIN(40, 533, r.lift.level());
    r.run(1000, -1000);
    TEST_ASSERT_EQUAL_UINT32(1000, r.lift.level());
    r.run(kTick, 0);
    TEST_ASSERT_EQUAL_UINT32(0, r.lift.level());
    r.run(kTick, -1000);  // the same way again needs no pause
    r.run(kTick, -1000);
    TEST_ASSERT_GREATER_THAN_UINT32(0, r.lift.level());
}

void test_lift_pauses_200_ms_before_changing_direction() {
    LiftRig r;
    r.run(1000, -1000);
    r.run(200, 1000);  // straight from lower to raise
    TEST_ASSERT_TRUE(r.lift.lowering());
    TEST_ASSERT_EQUAL_UINT32(0, r.lift.level());
    r.run(kTick, 1000);
    TEST_ASSERT_FALSE(r.lift.lowering());
    TEST_ASSERT_EQUAL_UINT32(0, r.lift.level());
    r.run(320, 1000);
    TEST_ASSERT_EQUAL_UINT32(1000, r.lift.level());
    r.run(100, 0);  // a release counts towards the pause
    r.run(100, -1000);
    TEST_ASSERT_FALSE(r.lift.lowering());
    r.run(kTick, -1000);
    TEST_ASSERT_TRUE(r.lift.lowering());
}

void test_clock_wrap() {
    const uint32_t before_wrap = 0xFFFFFFFFU - 500;
    BeltRig digging(before_wrap - 500);
    digging.run(3000, 1000);
    TEST_ASSERT_TRUE(digging.belt.enabled());
    TEST_ASSERT_EQUAL_UINT32(1000, digging.belt.speed());

    BeltRig jammed(before_wrap);
    jammed.per_tick = 0;
    jammed.run(1200, 1000);
    TEST_ASSERT_FALSE(jammed.belt.stalled());
    jammed.run(kTick, 1000);
    TEST_ASSERT_TRUE(jammed.belt.stalled());

    BeltRig stalled = stalledBelt(0xFFFFFFFFU - 4200);  // the trigger rests across the wrap
    stalled.run(280, 0);
    TEST_ASSERT_TRUE(stalled.belt.stalled());
    stalled.run(40, 0);
    TEST_ASSERT_FALSE(stalled.belt.stalled());

    BeltRig reversing(0xFFFFFFFFU - 1100);
    reversing.run(1000, 1000);
    reversing.per_tick = 0;
    reversing.run(300, -1000);
    TEST_ASSERT_FALSE(reversing.belt.reverse());
    reversing.run(kTick, -1000);
    TEST_ASSERT_TRUE(reversing.belt.reverse());

    LiftRig lift(0xFFFFFFFFU - 1100);
    lift.run(1000, -1000);
    lift.run(200, 1000);
    TEST_ASSERT_TRUE(lift.lift.lowering());
    lift.run(kTick, 1000);
    TEST_ASSERT_FALSE(lift.lift.lowering());
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_belt_ramps_to_the_dig_speed_and_keeps_running);
    RUN_TEST(test_belt_reverses_at_half_speed);
    RUN_TEST(test_zero_command_turns_the_belt_off_at_once);
    RUN_TEST(test_jam_stalls_the_belt_with_no_retry);
    RUN_TEST(test_jam_at_the_start_stalls_after_the_grace_time);
    RUN_TEST(test_fewer_than_15_pulses_in_500_ms_is_a_stall);
    RUN_TEST(test_a_wobble_on_the_trigger_does_not_clear_a_stall);
    RUN_TEST(test_a_300_ms_release_clears_a_stall);
    RUN_TEST(test_reverse_waits_300_ms_then_sets_direction_before_enable);
    RUN_TEST(test_pulses_while_coasting_hold_off_the_reverse);
    RUN_TEST(test_a_driven_belt_with_no_pulses_still_waits_before_reverse);
    RUN_TEST(test_forward_pulses_leave_out_reverse);
    RUN_TEST(test_lift_ramps_and_stops_at_once);
    RUN_TEST(test_lift_pauses_200_ms_before_changing_direction);
    RUN_TEST(test_clock_wrap);
    return UNITY_END();
}
