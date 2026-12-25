#include <unity.h>
#include <DriveCore.h>
#include <cstring>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

using drive::Core;
bool send(Core& core, const drive::Command& command, uint32_t now) {
    uint8_t frame[drive::kCommandSize];
    drive::encode(command, frame);
    bool accepted = false;
    for (uint8_t byte : frame) accepted = core.receive(byte, now);
    return accepted;
}
bool send(Core& core, uint32_t seq, int32_t left, int32_t right, uint32_t now) {
    return send(core, {seq, {left, right}}, now);
}
int32_t left(const Core& core) { return core.targets().left_mrad_s; }
int32_t right(const Core& core) { return core.targets().right_mrad_s; }
bool latched(const Core& core) { return (core.status().flags & drive::kEstopLatched) != 0; }
// A core with motor power and one press of Start behind it. Its next frame can be `sequence`.
Core started(uint32_t sequence = 1, uint32_t now = 0) {
    Core c;
    c.tick(now, true);
    send(c, {sequence - 2U, {}, false}, now);
    send(c, {sequence - 1U, {}, true}, now);
    return c;
}
void setUp() {}
void tearDown() {}

void test_startup_requires_zero() {
    Core c;
    c.tick(0, true);
    TEST_ASSERT_FALSE(c.armed());
    TEST_ASSERT_EQUAL_INT32(0, left(c));
    TEST_ASSERT_FALSE(send(c, 1, 300, 300, 0));  // a stick held at startup
    TEST_ASSERT_TRUE(send(c, 2, 0, 0, 1));
    TEST_ASSERT_TRUE(send(c, {3, {}, true}, 1));
    TEST_ASSERT_TRUE(send(c, 4, -300, 400, 2));
    TEST_ASSERT_EQUAL_INT32(-300, left(c));
    TEST_ASSERT_EQUAL_INT32(400, right(c));
}
void test_mechanisms_follow_the_same_stop_rules() {
    const drive::Targets held[] = {
        {0, 0, 1, 0, 0, false}, {0, 0, 0, 1, 0, false},
        {0, 0, 0, 0, 1, false}, {0, 0, 0, 0, 0, true}};
    for (const auto& targets : held) {
        Core c = started();
        c.disconnect();
        TEST_ASSERT_FALSE(send(c, {1, targets}, 0));
        TEST_ASSERT_FALSE(c.armed());
    }
    Core c = started(); send(c, 1, 0, 0, 0);
    TEST_ASSERT_TRUE(send(c, {2, {0, 0, -1000, 1000, -1000, true}}, 1));
    TEST_ASSERT_EQUAL_INT16(-1000, c.targets().ladder_lift);
    TEST_ASSERT_EQUAL_INT16(1000, c.targets().ladder_chain);
    TEST_ASSERT_EQUAL_INT16(-1000, c.targets().gate);
    TEST_ASSERT_TRUE(c.targets().vibration);
    c.tick(251, true);
    TEST_ASSERT_EQUAL_INT16(0, c.targets().ladder_lift);
    TEST_ASSERT_EQUAL_INT16(0, c.targets().ladder_chain);
    TEST_ASSERT_EQUAL_INT16(0, c.targets().gate);
    TEST_ASSERT_FALSE(c.targets().vibration);
}
void test_timeout_boundary_and_rearm() {
    Core c = started();
    send(c, 1, 0, 0, 0); send(c, 2, 500, 500, 10);
    c.tick(259, true); TEST_ASSERT_EQUAL_INT32(500, left(c));
    c.tick(260, true); TEST_ASSERT_FALSE(c.armed());
    TEST_ASSERT_EQUAL_INT32(0, left(c)); TEST_ASSERT_EQUAL_INT32(0, right(c));
    TEST_ASSERT_FALSE(send(c, 3, 500, 500, 261));
    TEST_ASSERT_TRUE(send(c, 4, 0, 0, 262));
    TEST_ASSERT_TRUE(send(c, 5, 300, 300, 263));
}
void test_old_duplicate_and_ambiguous_do_not_refresh() {
    Core c = started(10);
    send(c, 10, 0, 0, 0); send(c, 11, 200, 400, 1);
    TEST_ASSERT_FALSE(send(c, 10, -200, -200, 100));
    TEST_ASSERT_FALSE(send(c, 11, -200, -200, 200));
    TEST_ASSERT_FALSE(send(c, 11U + 0x80000000U, 0, 0, 220));
    TEST_ASSERT_EQUAL_INT32(200, left(c));
    c.tick(251, true); TEST_ASSERT_FALSE(c.armed());
}
void test_sequence_and_clock_wrap() {
    Core c = started(0xfffffffeU, 0xfffffff0U);
    send(c, 0xfffffffeU, 0, 0, 0xfffffff0U);
    TEST_ASSERT_TRUE(send(c, 0xffffffffU, 100, -100, 0xfffffff5U));
    TEST_ASSERT_TRUE(send(c, 0, 200, -200, 0xfffffff6U));
    c.tick(239, true); TEST_ASSERT_TRUE(c.armed());
    c.tick(240, true); TEST_ASSERT_FALSE(c.armed());
}
void test_bad_crc_stops_and_resynchronises() {
    for (size_t bit = 0; bit < drive::kCommandSize * 8; ++bit) {
        Core c = started();
        send(c, 1, 0, 0, 0); send(c, 2, 200, 200, 1);
        uint8_t frame[drive::kCommandSize]; drive::encode({3, {400, 400}}, frame);
        frame[bit / 8] ^= uint8_t(1U << (bit % 8));
        for (auto byte : frame) TEST_ASSERT_FALSE(c.receive(byte, 10));
        TEST_ASSERT_FALSE(c.armed());
        TEST_ASSERT_FALSE(send(c, 4, 100, 100, 11));
        TEST_ASSERT_TRUE(send(c, 5, 0, 0, 12));
        TEST_ASSERT_TRUE(send(c, 6, 200, 200, 13));
    }
}
void test_split_frame_and_partial_expiry() {
    Core c = started();
    c.disconnect();
    uint8_t frame[drive::kCommandSize]; drive::encode({1, {0, 0}}, frame);
    for (unsigned i = 0; i < 12; ++i) c.receive(frame[i], 0);
    TEST_ASSERT_FALSE(c.armed());
    for (unsigned i = 12; i < 24; ++i) c.receive(frame[i], 20);
    TEST_ASSERT_TRUE(c.armed());
    c.disconnect();
    drive::encode({2, {0, 0}}, frame);
    for (unsigned i = 0; i < 12; ++i) c.receive(frame[i], 30);
    for (unsigned i = 12; i < 24; ++i) c.receive(frame[i], 280);
    TEST_ASSERT_FALSE(c.armed());
    TEST_ASSERT_TRUE(send(c, 3, 0, 0, 281));
}
// Sends a frame with one header byte changed and a matching CRC.
void sendWithHeaderByte(Core& c, unsigned index, uint8_t value, uint32_t seq) {
    uint8_t frame[drive::kCommandSize]; drive::encode({seq, {0, 0}}, frame);
    frame[index] = value;
    const uint16_t crc = drive::crc16(frame, 22);
    frame[22] = uint8_t(crc); frame[23] = uint8_t(crc >> 8);
    for (auto byte : frame) TEST_ASSERT_FALSE(c.receive(byte, 5));
}
void test_invalid_range_and_header() {
    const drive::Targets too_far[] = {
        {1651, 0}, {0, -1651}, {INT32_MIN, 0},
        {0, 0, 1001}, {0, 0, -1001}, {0, 0, 0, 1001}, {0, 0, 0, 0, -1001}};
    for (const auto& targets : too_far) {
        Core c = started(); send(c, 1, 0, 0, 0); send(c, 2, 200, 200, 1);
        TEST_ASSERT_FALSE(send(c, {3, targets}, 2));
        TEST_ASSERT_FALSE(c.armed());
        TEST_ASSERT_TRUE(send(c, 4, 0, 0, 3));
        TEST_ASSERT_TRUE(send(c, 5, 1650, -1650, 4));
    }
    const unsigned header[][2] = {{1, 'T'}, {2, 1}, {2, 3}, {3, 4}};  // magic, version, flags
    for (const auto& change : header) {
        Core c = started(); send(c, 1, 0, 0, 0); send(c, 2, 200, 200, 1);
        sendWithHeaderByte(c, change[0], uint8_t(change[1]), 3);
        TEST_ASSERT_FALSE(c.armed());
    }
}
void test_disconnect_retains_sequence() {
    Core c = started(100); send(c, 100, 0, 0, 0); send(c, 101, 300, 300, 1);
    c.disconnect();
    TEST_ASSERT_EQUAL_INT32(0, left(c));
    TEST_ASSERT_FALSE(send(c, 1, 0, 0, 10));
    TEST_ASSERT_TRUE(send(c, 102, 0, 0, 11));
}
void test_restarted_bridge_accepted_after_silence() {
    // The bridge numbers its frames from the Jetson's uptime, so a reboot makes them small again.
    Core c = started(5000000); send(c, 5000000, 0, 0, 0); send(c, 5000001, 300, 300, 10);
    TEST_ASSERT_FALSE(send(c, 100, 0, 0, 1009));
    TEST_ASSERT_FALSE(send(c, 101, 300, 300, 1010));
    TEST_ASSERT_FALSE(c.armed());
    TEST_ASSERT_TRUE(send(c, 102, 0, 0, 1011));
    TEST_ASSERT_TRUE(send(c, 103, 300, 300, 1012));
    TEST_ASSERT_FALSE(send(c, 102, 400, 400, 1013));
    TEST_ASSERT_EQUAL_INT32(300, left(c));
}
void test_start_held_since_the_teensy_restarted_does_nothing() {
    Core c;
    c.tick(0, true);
    uint32_t seq = 0;
    for (int i = 0; i < 100; ++i) send(c, {++seq, {}, true}, 1);
    send(c, ++seq, 300, 300, 2);
    TEST_ASSERT_TRUE(latched(c));
    TEST_ASSERT_FALSE(c.armed());
    TEST_ASSERT_EQUAL_INT32(0, left(c));
    send(c, {++seq, {}, false}, 3);  // let go of Start
    send(c, {++seq, {}, true}, 3);   // and press it
    TEST_ASSERT_FALSE(latched(c));
    send(c, ++seq, 300, 300, 4);
    TEST_ASSERT_TRUE(c.armed());
    TEST_ASSERT_EQUAL_INT32(300, left(c));
}
void test_power_loss_needs_a_fresh_start() {
    Core c = started(); send(c, 1, 0, 0, 0); send(c, 2, 300, 300, 1);
    c.tick(2, false);
    TEST_ASSERT_FALSE(c.armed());
    TEST_ASSERT_EQUAL_INT32(0, left(c));
    send(c, {3, {}, false}, 3);  // released and pressed while the power is still off
    send(c, {4, {}, true}, 3);
    c.tick(4, false);
    TEST_ASSERT_TRUE(latched(c));
    c.tick(5, true);
    send(c, {5, {}, true}, 5);   // Start held while the power comes back
    send(c, 6, 0, 0, 6);         // and everything at rest, but no press
    TEST_ASSERT_TRUE(latched(c));
    send(c, 7, 300, 300, 7);
    TEST_ASSERT_EQUAL_INT32(0, left(c));
    send(c, {8, {}, false}, 8);
    send(c, {9, {}, true}, 8);
    send(c, 10, 300, 300, 9);
    TEST_ASSERT_EQUAL_INT32(300, left(c));

    Core quiet = started(); send(quiet, 1, 0, 0, 0);  // Start seen released
    quiet.tick(2, false); quiet.tick(3, true);        // no frame arrives while the power is off
    send(quiet, {2, {}, true}, 3);
    TEST_ASSERT_TRUE(latched(quiet));
}
void test_start_with_a_target_held_does_nothing() {
    Core c;
    c.tick(0, true);
    send(c, {1, {}, false}, 1);
    send(c, {2, {0, 0, 0, 1000}, true}, 1);  // Start pressed with the belt trigger held
    send(c, {3, {}, true}, 1);               // trigger released, Start still held
    TEST_ASSERT_TRUE(latched(c));
    send(c, {4, {}, false}, 1);
    send(c, {5, {}, true}, 1);
    TEST_ASSERT_FALSE(latched(c));
}
void test_crc_known_vector() {
    const uint8_t data[] = "123456789";
    TEST_ASSERT_EQUAL_HEX16(0x29b1, drive::crc16(data, 9));
}
static std::vector<uint8_t> decode_hex(const std::string& hex) {
    TEST_ASSERT_EQUAL_UINT32(0, hex.size() % 2);
    std::vector<uint8_t> out;
    out.reserve(hex.size() / 2);
    for (size_t i = 0; i < hex.size(); i += 2) {
        out.push_back(static_cast<uint8_t>(std::stoul(hex.substr(i, 2), nullptr, 16)));
    }
    return out;
}

// A version 1 bridge streams 18-byte frames. They must stop the rover and never arm it.
static void assert_version_1_is_refused(const std::vector<uint8_t>& raw) {
    Core moving = started();
    TEST_ASSERT_TRUE(send(moving, 1, 0, 0, 0));
    TEST_ASSERT_TRUE(send(moving, 2, 100, 100, 1));
    Core fresh;
    fresh.tick(0, true);
    for (int copy = 0; copy < 10; ++copy) {
        for (uint8_t byte : raw) {
            TEST_ASSERT_FALSE(moving.receive(byte, 2));
            TEST_ASSERT_FALSE(fresh.receive(byte, 2));
        }
    }
    TEST_ASSERT_FALSE(moving.armed());
    TEST_ASSERT_FALSE(fresh.armed());
    TEST_ASSERT_EQUAL_INT32(0, left(moving));
    TEST_ASSERT_EQUAL_INT32(0, right(moving));
}

void test_shared_golden_vectors() {
    std::ifstream file("test/protocol_vectors.txt");
    TEST_ASSERT_TRUE_MESSAGE(file.is_open(), "Could not open test/protocol_vectors.txt");
    std::string line;
    int old_valid = 0;
    int old_invalid = 0;
    int commands = 0;
    int statuses = 0;
    while (std::getline(file, line)) {
        if (line.empty() || line[0] == '#') continue;
        std::istringstream iss(line);
        std::string kind;
        std::string hex;
        iss >> kind;
        if (kind == "valid") {
            uint32_t seq = 0;
            int32_t ignored = 0;
            TEST_ASSERT_TRUE(bool(iss >> seq >> ignored >> ignored >> hex));
            const auto raw = decode_hex(hex);
            TEST_ASSERT_EQUAL_UINT32(18, raw.size());
            // The CRC is right, so only the version 2 rules can refuse it.
            TEST_ASSERT_EQUAL_HEX16(raw[16] | (raw[17] << 8), drive::crc16(raw.data(), 16));
            assert_version_1_is_refused(raw);
            ++old_valid;
        } else if (kind == "invalid") {
            std::string reason;
            TEST_ASSERT_TRUE(bool(iss >> reason >> hex));
            assert_version_1_is_refused(decode_hex(hex));
            ++old_invalid;
        } else if (kind == "command") {
            drive::Command c{};
            int lift = 0, chain = 0, gate = 0, rearm = 0, vibration = 0;
            TEST_ASSERT_TRUE(bool(iss >> c.sequence >> c.targets.left_mrad_s >>
                c.targets.right_mrad_s >> lift >> chain >> gate >> rearm >> vibration >> hex));
            c.targets.ladder_lift = int16_t(lift);
            c.targets.ladder_chain = int16_t(chain);
            c.targets.gate = int16_t(gate);
            c.targets.vibration = vibration != 0;
            c.rearm = rearm != 0;
            const auto expected = decode_hex(hex);
            TEST_ASSERT_EQUAL_UINT32(drive::kCommandSize, expected.size());
            uint8_t encoded[drive::kCommandSize];
            drive::encode(c, encoded);
            TEST_ASSERT_EQUAL_MEMORY(expected.data(), encoded, drive::kCommandSize);

            Core core;
            core.tick(0, true);
            TEST_ASSERT_TRUE(send(core, c.sequence - 1U, 0, 0, 0));
            bool accepted = false;
            for (uint8_t byte : expected) accepted = core.receive(byte, 1);
            TEST_ASSERT_TRUE(accepted);
            TEST_ASSERT_EQUAL(!c.rearm, latched(core));  // the re-arm bit reaches the latch
            if (!c.rearm) {
                // Press Start, then send the same targets again.
                TEST_ASSERT_TRUE(send(core, {c.sequence + 1U, {}, true}, 1));
                TEST_ASSERT_TRUE(send(core, {c.sequence + 2U, c.targets}, 1));
            }
            TEST_ASSERT_EQUAL_INT32(c.targets.left_mrad_s, left(core));
            TEST_ASSERT_EQUAL_INT32(c.targets.right_mrad_s, right(core));
            TEST_ASSERT_EQUAL_INT16(c.targets.ladder_chain, core.targets().ladder_chain);
            ++commands;
        } else if (kind == "status") {
            drive::Status s{};
            int flags = 0, gate = 0, battery = 0, fault = 0;
            TEST_ASSERT_TRUE(bool(iss >> flags >> s.ack_seq >> s.left_ticks >> s.right_ticks >>
                s.belt_pulses >> gate >> battery >> fault >> hex));
            s.flags = uint8_t(flags);
            s.gate_percent = uint8_t(gate);
            s.battery_mv = uint16_t(battery);
            s.fault_code = uint16_t(fault);
            const auto expected = decode_hex(hex);
            TEST_ASSERT_EQUAL_UINT32(drive::kStatusSize, expected.size());
            uint8_t encoded[drive::kStatusSize];
            drive::encode(s, encoded);
            TEST_ASSERT_EQUAL_MEMORY(expected.data(), encoded, drive::kStatusSize);
            ++statuses;
        } else {
            TEST_FAIL_MESSAGE(("Unknown vector type: " + kind).c_str());
        }
    }
    TEST_ASSERT_GREATER_OR_EQUAL_INT(6, old_valid);
    TEST_ASSERT_GREATER_OR_EQUAL_INT(7, old_invalid);
    TEST_ASSERT_EQUAL_INT(2, commands);
    TEST_ASSERT_EQUAL_INT(1, statuses);
}
int main() {
    UNITY_BEGIN();
    RUN_TEST(test_startup_requires_zero);
    RUN_TEST(test_mechanisms_follow_the_same_stop_rules);
    RUN_TEST(test_timeout_boundary_and_rearm);
    RUN_TEST(test_old_duplicate_and_ambiguous_do_not_refresh);
    RUN_TEST(test_sequence_and_clock_wrap);
    RUN_TEST(test_bad_crc_stops_and_resynchronises);
    RUN_TEST(test_split_frame_and_partial_expiry);
    RUN_TEST(test_invalid_range_and_header);
    RUN_TEST(test_disconnect_retains_sequence);
    RUN_TEST(test_restarted_bridge_accepted_after_silence);
    RUN_TEST(test_start_held_since_the_teensy_restarted_does_nothing);
    RUN_TEST(test_power_loss_needs_a_fresh_start);
    RUN_TEST(test_start_with_a_target_held_does_nothing);
    RUN_TEST(test_crc_known_vector);
    RUN_TEST(test_shared_golden_vectors);
    return UNITY_END();
}
