#include <initializer_list>
#include <unity.h>
#include <DriveOutput.h>
#include <Sabertooth.h>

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

void test_frame_addresses_all_six_motors() {
    uint8_t frame[kFrameSize];
    encodeFrame(383, -192, frame);
    size_t offset = 0;
    for (uint8_t address : {128, 129, 130}) {
        for (uint8_t motor : {1, 2}) {
            uint8_t packet[sabertooth::kPacketSize];
            sabertooth::encodeMotor(address, motor, motor == 1 ? 383 : -192, packet);
            TEST_ASSERT_EQUAL_HEX8_ARRAY(packet, frame + offset, sizeof(packet));
            offset += sizeof(packet);
        }
    }
    TEST_ASSERT_EQUAL_UINT(kFrameSize, offset);
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_speeds_up_in_320_ms_and_stops_in_160_ms);
    RUN_TEST(test_reverse_mirrors_forward);
    RUN_TEST(test_stops_before_changing_direction);
    RUN_TEST(test_disarm_cuts_power_at_once);
    RUN_TEST(test_power_needs_one_unbroken_second);
    RUN_TEST(test_power_lost_after_60_ms);
    RUN_TEST(test_frame_addresses_all_six_motors);
    return UNITY_END();
}
