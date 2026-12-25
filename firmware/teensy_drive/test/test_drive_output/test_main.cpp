#include <algorithm>
#include <initializer_list>
#include <utility>
#include <unity.h>
#include <DriveOutput.h>

using namespace drive_output;

void setUp() {}
void tearDown() {}

// Runs one side for some ticks and returns its last power.
int run(Side& side, int32_t target, int ticks) {
    int power = 0;
    for (int i = 0; i < ticks; ++i) power = side.tick(true, target);
    return power;
}

void test_speeds_up_in_320_ms_and_stops_in_160_ms() {
    Side side;
    TEST_ASSERT_EQUAL_INT(25, run(side, 1000, 1));  // 65 mrad/s after the first tick
    TEST_ASSERT_LESS_THAN_INT(383, run(side, 1000, 14));
    TEST_ASSERT_EQUAL_INT(383, run(side, 1000, 1));
    TEST_ASSERT_EQUAL_INT(383, run(side, 1000, 50));  // and holds there
    TEST_ASSERT_GREATER_THAN_INT(0, run(side, 0, 7));
    TEST_ASSERT_EQUAL_INT(0, run(side, 0, 1));
}

void test_reverse_mirrors_forward() {
    Side forward;
    Side reverse;
    for (int i = 0; i < 40; ++i) {
        const int32_t target = i < 20 ? 1000 : 0;
        TEST_ASSERT_EQUAL_INT(forward.tick(true, target), -reverse.tick(true, -target));
    }
}

void test_stops_before_changing_direction() {
    for (int sign : {1, -1}) {
        Side side;
        run(side, sign * 1000, 20);
        TEST_ASSERT_EQUAL_INT(0, run(side, -sign * 1000, 8));  // slows to exactly zero first
        TEST_ASSERT_EQUAL_INT(-sign * 25, run(side, -sign * 1000, 1));
        TEST_ASSERT_EQUAL_INT(-sign * 383, run(side, -sign * 1000, 15));
    }
}

void test_disarm_cuts_power_at_once() {
    Side side;
    run(side, 1000, 20);
    TEST_ASSERT_EQUAL_INT(0, side.tick(false, 1000));
    TEST_ASSERT_EQUAL_INT(25, side.tick(true, 1000));  // and the ramp starts again from zero
}

// One side whose two encoder counts move by a fixed step every tick.
struct Encoded {
    Side side;
    int32_t front = 0;
    int32_t rear = 0;
    int tick(int32_t target, int front_step, int rear_step, bool armed = true) {
        front += front_step;
        rear += rear_step;
        return side.tick(armed, target, front, rear);
    }
    int run(int32_t target, int ticks, int front_step, int rear_step) {
        int power = 0;
        for (int i = 0; i < ticks; ++i) power = tick(target, front_step, rear_step);
        return power;
    }
};

// At 1000 mrad/s the fixed power is 383 and a wheel turns 4.6 counts a tick, so 5 keeps up.

void test_adds_at_most_1200_while_the_wheels_lag() {
    for (int sign : {1, -1}) {
        Encoded rig;
        TEST_ASSERT_GREATER_THAN_INT(383 + 400, sign * rig.run(sign * 1000, 40, sign, sign));
        for (int i = 0; i < 200; ++i) {
            TEST_ASSERT_LESS_OR_EQUAL_INT(383 + 1200, sign * rig.tick(sign * 1000, sign, sign));
        }
        TEST_ASSERT_EQUAL_INT(sign * (383 + 1200), rig.tick(sign * 1000, sign, sign));
    }
}

void test_one_dead_encoder_does_not_stop_the_correction_for_a_slow_wheel() {
    for (const auto& step : {std::pair{1, 0}, std::pair{0, 1}}) {
        Encoded rig;
        TEST_ASSERT_EQUAL_INT(383 + 1200, rig.run(1000, 200, step.first, step.second));
    }
}

void test_wheels_that_run_ahead_get_no_less_than_fixed_power() {
    for (int sign : {1, -1}) {
        Encoded rig;
        TEST_ASSERT_EQUAL_INT(sign * 383, rig.run(sign * 1000, 50, sign * 20, sign * 20));
    }
}

void test_follows_the_wheel_that_moved_further() {
    const int steps[][2] = {{0, 5}, {5, 0}, {-5, 5}, {5, -5}, {1, 5}, {5, 1}};
    for (const auto& step : steps) {
        Encoded rig;
        rig.run(1000, 16, 5, 5);
        for (int i = 0; i < 100; ++i) {
            TEST_ASSERT_EQUAL_INT(383, rig.tick(1000, step[0], step[1]));
        }
    }
}

void test_correction_resets_at_zero_speed_and_when_disarmed() {
    Encoded stopped;
    stopped.run(1000, 100, 1, 1);
    stopped.run(0, 20, 0, 0);
    TEST_ASSERT_EQUAL_INT(25, stopped.tick(1000, 5, 5));

    Encoded disarmed;
    disarmed.run(1000, 100, 1, 1);
    TEST_ASSERT_EQUAL_INT(0, disarmed.tick(1000, 1, 1, false));
    TEST_ASSERT_EQUAL_INT(25, disarmed.tick(1000, 5, 5));
}

void test_fixed_power_when_neither_encoder_counts_forward() {
    for (int step : {0, -1}) {  // dead, or wired backwards
        Encoded rig;
        int peak = 0;
        for (int i = 0; i < 100; ++i) peak = std::max(peak, rig.tick(1000, step, step));
        TEST_ASSERT_GREATER_THAN_INT(383 + 700, peak);  // it waited until nearly 100 counts behind
        TEST_ASSERT_LESS_THAN_INT(383 + 800, peak);     // and not beyond
        TEST_ASSERT_EQUAL_INT(383, rig.run(1000, 1, step, step));
        TEST_ASSERT_EQUAL_INT(383, rig.run(1000, 100, 1, 1));  // even if counts come back
        rig.run(0, 20, 0, 0);
        TEST_ASSERT_GREATER_THAN_INT(383, rig.run(1000, 40, 1, 1));  // until the speed was zero
    }
}

void test_fixed_power_when_both_counts_only_flicker() {
    for (int target : {1000, -1000}) {
        Encoded rig;
        rig.run(0, 1, 7, 7);  // the counts at the start are not zero
        for (int i = 0; i < 100; ++i) rig.tick(target, i % 2 ? -1 : 1, i % 2 ? 1 : -1);
        TEST_ASSERT_EQUAL_INT(target > 0 ? 383 : -383, rig.tick(target, 0, 0));
        TEST_ASSERT_TRUE(rig.side.encoder_fault());
    }
}

void test_one_forward_count_every_200_ms_is_enough() {
    for (int period : {10, 11}) {
        Encoded rig;
        int power = 0;
        for (int i = 1; i <= 300; ++i) {
            const int step = i % period == 0 ? 1 : 0;
            power = rig.tick(1000, step, step);
        }
        TEST_ASSERT_EQUAL_INT(period == 10 ? 383 + 1200 : 383, power);
    }
}

void test_reversal_passes_through_zero_and_starts_the_correction_again() {
    for (int sign : {1, -1}) {
        Encoded rig;
        rig.run(sign * 1000, 100, sign, sign);  // far behind
        int power = sign;
        int ticks = 0;
        while (power != 0) {
            power = rig.tick(-sign * 1000, 0, 0);
            TEST_ASSERT_GREATER_OR_EQUAL_INT(0, sign * power);  // no push backwards yet
            TEST_ASSERT_LESS_THAN_INT(20, ++ticks);
        }
        TEST_ASSERT_EQUAL_INT(-sign * 25, rig.tick(-sign * 1000, -sign * 5, -sign * 5));
    }
}

void test_total_stays_within_full_power() {
    for (int sign : {1, -1}) {
        Encoded rig;
        TEST_ASSERT_EQUAL_INT(sign * 2047, rig.run(sign * 4000, 200, sign, sign));
    }
}

void test_ticks_are_the_front_encoder_total() {
    Encoded rig;
    rig.run(1000, 100, 3, 4);
    TEST_ASSERT_EQUAL_INT32(300, rig.side.ticks());
    rig.tick(0, -7, -7, false);  // counted while disarmed too
    TEST_ASSERT_EQUAL_INT32(293, rig.side.ticks());
    TEST_ASSERT_FALSE(rig.side.encoder_fault());
}

void test_rear_takes_over_from_a_silent_front_without_a_jump() {
    Encoded rig;
    rig.run(1000, 10, 5, 5);
    rig.run(1000, 287, 0, 5);  // the rear turns 1435 counts alone
    TEST_ASSERT_EQUAL_INT32(50, rig.side.ticks());
    TEST_ASSERT_FALSE(rig.side.encoder_fault());
    rig.tick(1000, 0, 5);  // a whole turn
    TEST_ASSERT_TRUE(rig.side.encoder_fault());
    TEST_ASSERT_INT32_WITHIN(5, 50, rig.side.ticks());
    const int32_t before = rig.side.ticks();
    rig.run(1000, 10, 3, 5);  // the front comes back, but stays distrusted
    TEST_ASSERT_EQUAL_INT32(before + 50, rig.side.ticks());
}

void test_silent_rear_is_a_fault_and_the_front_still_counts() {
    Encoded rig;
    rig.run(1000, 288, 5, 0);
    TEST_ASSERT_TRUE(rig.side.encoder_fault());
    TEST_ASSERT_EQUAL_INT32(1440, rig.side.ticks());
    rig.run(0, 20, 0, 0);
    rig.tick(0, 0, 0, false);
    TEST_ASSERT_TRUE(rig.side.encoder_fault());  // kept until a restart
}

void test_encoder_with_one_broken_wire_is_a_fault() {
    Encoded rig;
    for (int i = 0; i < 300; ++i) rig.tick(1000, i % 2 ? -1 : 1, 5);  // flickers on one edge
    TEST_ASSERT_TRUE(rig.side.encoder_fault());
}

void test_two_still_wheels_that_flicker_are_no_fault() {
    Encoded rig;
    for (int i = 0; i < 5000; ++i) rig.tick(0, i % 2 ? -1 : 1, i % 2 ? -1 : 1);
    TEST_ASSERT_FALSE(rig.side.encoder_fault());
}

void test_fixed_power_fallback_is_a_fault() {
    Encoded rig;
    rig.run(1000, 100, 0, 0);
    TEST_ASSERT_TRUE(rig.side.encoder_fault());
    rig.run(0, 20, 0, 0);
    TEST_ASSERT_TRUE(rig.side.encoder_fault());
}

void test_power_needs_one_unbroken_second() {
    MotorPower power;
    for (int i = 0; i < 49; ++i) TEST_ASSERT_FALSE(power.tick(true));
    TEST_ASSERT_FALSE(power.tick(false));  // one low reading starts the second again
    for (int i = 0; i < 49; ++i) TEST_ASSERT_FALSE(power.tick(true));
    TEST_ASSERT_TRUE(power.tick(true));
}

void test_power_lost_after_60_ms() {
    MotorPower power;
    for (int i = 0; i < 50; ++i) power.tick(true);
    TEST_ASSERT_TRUE(power.tick(false));
    TEST_ASSERT_TRUE(power.tick(false));
    TEST_ASSERT_TRUE(power.tick(true));  // a short bounce is ignored
    TEST_ASSERT_TRUE(power.tick(false));
    TEST_ASSERT_TRUE(power.tick(false));
    TEST_ASSERT_FALSE(power.tick(false));
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_speeds_up_in_320_ms_and_stops_in_160_ms);
    RUN_TEST(test_reverse_mirrors_forward);
    RUN_TEST(test_stops_before_changing_direction);
    RUN_TEST(test_disarm_cuts_power_at_once);
    RUN_TEST(test_adds_at_most_1200_while_the_wheels_lag);
    RUN_TEST(test_one_dead_encoder_does_not_stop_the_correction_for_a_slow_wheel);
    RUN_TEST(test_wheels_that_run_ahead_get_no_less_than_fixed_power);
    RUN_TEST(test_follows_the_wheel_that_moved_further);
    RUN_TEST(test_correction_resets_at_zero_speed_and_when_disarmed);
    RUN_TEST(test_fixed_power_when_neither_encoder_counts_forward);
    RUN_TEST(test_fixed_power_when_both_counts_only_flicker);
    RUN_TEST(test_one_forward_count_every_200_ms_is_enough);
    RUN_TEST(test_reversal_passes_through_zero_and_starts_the_correction_again);
    RUN_TEST(test_total_stays_within_full_power);
    RUN_TEST(test_ticks_are_the_front_encoder_total);
    RUN_TEST(test_rear_takes_over_from_a_silent_front_without_a_jump);
    RUN_TEST(test_silent_rear_is_a_fault_and_the_front_still_counts);
    RUN_TEST(test_encoder_with_one_broken_wire_is_a_fault);
    RUN_TEST(test_two_still_wheels_that_flicker_are_no_fault);
    RUN_TEST(test_fixed_power_fallback_is_a_fault);
    RUN_TEST(test_power_needs_one_unbroken_second);
    RUN_TEST(test_power_lost_after_60_ms);
    return UNITY_END();
}
