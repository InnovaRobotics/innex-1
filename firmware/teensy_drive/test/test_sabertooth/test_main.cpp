#include <initializer_list>
#include <unity.h>
#include <Sabertooth.h>

void setUp() {}
void tearDown() {}

void check(uint8_t address, uint8_t motor, int power, const uint8_t (&expected)[10]) {
    uint8_t packet[sabertooth::kPacketSize];
    sabertooth::encodeMotor(address, motor, power, packet);
    TEST_ASSERT_EQUAL_HEX8_ARRAY(expected, packet, sizeof(packet));
}

// These bytes came from Dimension Engineering's own Arduino library, not from this encoder.
void test_matches_vendor_library() {
    check(128, 1, 383, {0xF0, 0x28, 0x00, 0x0C, 0x7F, 0x02, 0x4D, 0x01, 0x66, 0x29});
    check(128, 2, 192, {0xF0, 0x28, 0x00, 0x0C, 0x40, 0x01, 0x4D, 0x02, 0x7A, 0x21});
    check(130, 2, -383, {0xF2, 0x28, 0x01, 0x35, 0x7F, 0x02, 0x4D, 0x02, 0x14, 0x39});
    check(129, 1, 0, {0xF1, 0x28, 0x00, 0x70, 0x00, 0x00, 0x4D, 0x01, 0x04, 0x45});
    check(128, 1, 2047, {0xF0, 0x28, 0x00, 0x0C, 0x7F, 0x0F, 0x4D, 0x01, 0x33, 0x22});
}

void test_limits_power_to_full_scale() {
    uint8_t asked[sabertooth::kPacketSize];
    uint8_t full[sabertooth::kPacketSize];
    for (int sign : {1, -1}) {
        sabertooth::encodeMotor(128, 1, sign * 5000, asked);
        sabertooth::encodeMotor(128, 1, sign * sabertooth::kFullPower, full);
        TEST_ASSERT_EQUAL_HEX8_ARRAY(full, asked, sizeof(full));
    }
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_matches_vendor_library);
    RUN_TEST(test_limits_power_to_full_scale);
    return UNITY_END();
}
