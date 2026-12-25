// Runs the real setup() and loop(): USB frames go in, and the bytes sent on pin 1 come out.
#include <cstring>
#include <unity.h>
#include "../../src/main.cpp"

uint32_t sequence = 0;

void send(int32_t left, int32_t right, bool rearm = false, int16_t lift = 0, int16_t belt = 0,
          int16_t gate = 0, bool shake = false) {
    uint8_t frame[drive::kCommandSize];
    drive::encode({++sequence, {left, right, lift, belt, gate, shake}, rearm}, frame);
    Serial.incoming.insert(Serial.incoming.end(), frame, frame + sizeof(frame));
}

int pulse_every_ms = 0;  // between the belt's speed pulses while it is enabled; 0 is jammed

void waitMs(int duration) {
    for (int i = 0; i < duration; ++i) {
        ++fake_ms;
        const bool turning = pin_level[20] == HIGH && pulse_every_ms;
        if (turning && fake_ms % pulse_every_ms == 0) interrupt_handler[5]();
        // The gate actuator moves 500 counts a second between its end switches.
        if (pwm_value[28] > 0 && fake_ms % 2 == 0) {
            const int32_t next = encoder_count[14] + (pin_level[32] == HIGH ? -1 : 1);
            if (next >= 0 && next <= kGateStrokeCounts) encoder_count[14] = next;
        }
        loop();
    }
}

// Sends the same command every 20 ms, as the Jetson does.
void command(int32_t left, int32_t right, int duration) {
    for (int i = 0; i < duration; i += 20) {
        send(left, right);
        waitMs(20);
    }
}

// The same, for the belt and the lift.
void work(int16_t belt, int16_t lift, int duration) {
    for (int i = 0; i < duration; i += 20) {
        send(0, 0, false, lift, belt);
        waitMs(20);
    }
}

// The same, for the gate and vibration.
void dump(int16_t gate, bool shake, int duration) {
    for (int i = 0; i < duration; i += 20) {
        send(0, 0, false, 0, 0, gate, shake);
        waitMs(20);
    }
}

// Start goes down with everything at rest, then comes up again.
void pressStart() {
    send(0, 0, true);
    waitMs(20);
    command(0, 0, 20);
}

// The power in the newest packet for the left (motor 1) or right (motor 2) of the last board.
int power(int motor) {
    const uint8_t* packet = &Serial1.sent[Serial1.sent.size() - (motor == 1 ? 20 : 10)];
    const int size = packet[4] + 128 * packet[5];
    return packet[2] ? -size : size;
}

void assertPower(int left, int right) {
    TEST_ASSERT_EQUAL_INT(left, power(1));
    TEST_ASSERT_EQUAL_INT(right, power(2));
    TEST_ASSERT_EQUAL_INT(left || right ? HIGH : LOW, pin_level[LED_BUILTIN]);
}

// Every test starts started, armed and still, with the USB connected and the motors powered.
void setUp() {
    Serial.connected = true;
    Serial1.space = 63;
    Serial.space = 6144;
    pin_level[kMotorPowerPin] = HIGH;
    pin_level[27] = HIGH;  // no alarm
    pulse_every_ms = 0;
    command(0, 0, 1200);
    pressStart();
    Serial1.sent.clear();
    Serial.sent.clear();
    counter_writes.clear();
}
void tearDown() {}

int pwm_after_setup[42];

void test_belt_and_lift_pins_start_off() {
    for (int pin : {20, 21, 26}) {
        TEST_ASSERT_EQUAL_INT(OUTPUT, pin_mode[pin]);
        TEST_ASSERT_EQUAL_INT(LOW, level_at_output[pin]);
    }
    TEST_ASSERT_EQUAL_INT(0, pwm_after_setup[22]);
    TEST_ASSERT_EQUAL_INT(0, pwm_after_setup[23]);
    TEST_ASSERT_EQUAL_FLOAT(1000, pwm_hz[22]);
    TEST_ASSERT_EQUAL_FLOAT(18000, pwm_hz[23]);
    TEST_ASSERT_EQUAL_INT(INPUT_PULLUP, pin_mode[5]);
    TEST_ASSERT_EQUAL_INT(INPUT_PULLUP, pin_mode[27]);
    TEST_ASSERT_EQUAL_INT(RISING, interrupt_mode[5]);
}

// Enable, speed duty and direction on the belt driver. Duty and direction on the lift.
void assertBelt(int enable, int duty, int reverse) {
    TEST_ASSERT_EQUAL_INT(enable, pin_level[20]);
    TEST_ASSERT_EQUAL_INT(duty, pwm_value[22]);
    TEST_ASSERT_EQUAL_INT(reverse, pin_level[21]);
}

void assertLift(int duty, int lower) {
    TEST_ASSERT_EQUAL_INT(duty, pwm_value[23]);
    TEST_ASSERT_EQUAL_INT(lower, pin_level[26]);
}

void assertBeltAndLiftOff() {
    TEST_ASSERT_EQUAL_INT(LOW, pin_level[20]);
    TEST_ASSERT_EQUAL_INT(0, pwm_value[22]);
    TEST_ASSERT_EQUAL_INT(0, pwm_value[23]);
}

void test_belt_pins() {
    pulse_every_ms = 7;
    work(1000, 0, 1000);
    assertBelt(HIGH, 61, LOW);  // 24% of 255
    work(0, 0, 20);
    assertBelt(LOW, 0, LOW);
    work(-1000, 0, 700);
    assertBelt(HIGH, 30, HIGH);
}

void test_lift_pins() {
    work(0, -1000, 400);
    assertLift(255, HIGH);
    work(0, 1000, 600);
    assertLift(255, LOW);  // low raises
    work(0, 0, 20);
    assertLift(0, LOW);
}

void test_estop_while_digging_stops_belt_and_lift() {
    pulse_every_ms = 7;
    work(1000, -1000, 1000);
    assertBelt(HIGH, 61, LOW);
    pin_level[kMotorPowerPin] = LOW;
    work(1000, -1000, 60);
    assertBeltAndLiftOff();
    pin_level[kMotorPowerPin] = HIGH;
    work(1000, -1000, 3000);  // the trigger and A are still held
    assertBeltAndLiftOff();
    work(0, 0, 100);
    work(1000, -1000, 400);  // Start has not been pressed
    assertBeltAndLiftOff();
    work(0, 0, 20);
    pressStart();
    work(1000, -1000, 1000);
    assertBelt(HIGH, 61, LOW);
    assertLift(255, HIGH);
}

void test_lost_commands_stop_belt_and_lift() {
    pulse_every_ms = 7;
    work(1000, 1000, 1000);
    waitMs(220);
    assertBelt(HIGH, 61, LOW);
    waitMs(50);
    assertBeltAndLiftOff();
    work(1000, 1000, 400);  // still held
    assertBeltAndLiftOff();
    work(0, 0, 20);
    work(1000, 1000, 1000);
    assertBelt(HIGH, 61, LOW);
}

int32_t statusInt(int offset);
const uint8_t* status();

void test_gate_and_vibration_pins_start_off() {
    for (int pin : {32, 6}) {
        TEST_ASSERT_EQUAL_INT(OUTPUT, pin_mode[pin]);
        TEST_ASSERT_EQUAL_INT(LOW, level_at_output[pin]);
    }
    TEST_ASSERT_EQUAL_INT(0, pwm_after_setup[28]);
    TEST_ASSERT_EQUAL_FLOAT(18000, pwm_hz[28]);
    TEST_ASSERT_EQUAL_INT(15, encoder_b_pin[14]);  // the gate's Halls
}

// Duty and direction on the gate's MDD10A, and the vibration MOSFET.
void assertDump(int duty, int closing, int shaking) {
    TEST_ASSERT_EQUAL_INT(duty, pwm_value[28]);
    TEST_ASSERT_EQUAL_INT(closing, pin_level[32]);
    TEST_ASSERT_EQUAL_INT(shaking, pin_level[6]);
    TEST_ASSERT_EQUAL_HEX8(shaking ? drive::kVibrationOn : 0, status()[3] & drive::kVibrationOn);
}

void assertDumpOff() {
    TEST_ASSERT_EQUAL_INT(0, pwm_value[28]);
    TEST_ASSERT_EQUAL_INT(LOW, pin_level[6]);
    TEST_ASSERT_EQUAL_HEX8(0, status()[3] & drive::kVibrationOn);
}

void test_gate_pins_and_percent() {
    dump(-1000, false, 4000);  // closed, from wherever it was
    dump(0, false, 20);
    TEST_ASSERT_EQUAL_INT32(0, encoder_count[14]);
    dump(1000, false, 4000);
    assertDump(255, LOW, LOW);  // low opens
    TEST_ASSERT_EQUAL_UINT8(100, status()[22]);  // open
    dump(0, false, 20);
    assertDump(0, LOW, LOW);
    dump(-1000, false, 4000);
    assertDump(255, HIGH, LOW);
    TEST_ASSERT_EQUAL_UINT8(0, status()[22]);  // closed
    dump(1000, false, 1000);                   // no gap from close to open
    assertDump(255, LOW, LOW);
    TEST_ASSERT_EQUAL_INT32(encoder_count[14] * 100 / 1400, status()[22]);  // part open
}

void test_vibration_pin_and_flag() {
    dump(0, true, 20);
    assertDump(0, pin_level[32], HIGH);
    dump(0, false, 20);
    assertDump(0, pin_level[32], LOW);
}

void test_wheel_command_stops_vibration_until_a_fresh_press() {
    dump(0, true, 100);
    for (int i = 0; i < 5; ++i) {
        send(200, 200, false, 0, 0, 0, true);
        waitMs(20);
        assertDumpOff();
    }
    dump(0, true, 400);  // the stick is centred, RB still held
    assertDumpOff();
    send(200, 200, false, 0, 0, 0, false);  // let go while driving
    waitMs(20);
    send(200, 200, false, 0, 0, 0, true);  // and press again while driving
    waitMs(20);
    dump(0, true, 100);
    assertDumpOff();
    dump(0, false, 20);
    dump(0, true, 20);
    TEST_ASSERT_EQUAL_INT(HIGH, pin_level[6]);
}

void test_estop_while_dumping_stops_gate_and_vibration() {
    dump(1000, true, 200);
    TEST_ASSERT_EQUAL_INT(255, pwm_value[28]);
    TEST_ASSERT_EQUAL_INT(HIGH, pin_level[6]);
    pin_level[kMotorPowerPin] = LOW;
    dump(1000, true, 60);
    assertDumpOff();
    pin_level[kMotorPowerPin] = HIGH;
    dump(1000, true, 3000);  // X and RB are still held
    assertDumpOff();
    send(0, 0, true, 0, 0, 1000, true);  // and Start
    waitMs(20);
    dump(1000, true, 400);
    assertDumpOff();
    dump(0, false, 20);
    pressStart();
    dump(1000, true, 200);
    TEST_ASSERT_EQUAL_INT(255, pwm_value[28]);
    TEST_ASSERT_EQUAL_INT(HIGH, pin_level[6]);
}

void test_lost_commands_stop_gate_and_vibration() {
    dump(1000, true, 1000);
    waitMs(220);
    TEST_ASSERT_EQUAL_INT(255, pwm_value[28]);
    TEST_ASSERT_EQUAL_INT(HIGH, pin_level[6]);
    waitMs(50);
    assertDumpOff();
    dump(1000, true, 400);  // still held
    assertDumpOff();
    dump(0, false, 20);
    dump(1000, true, 200);
    TEST_ASSERT_EQUAL_INT(255, pwm_value[28]);
    TEST_ASSERT_EQUAL_INT(HIGH, pin_level[6]);
}

void test_status_reports_the_belt() {
    command(0, 0, 20);
    const int32_t before = statusInt(16);
    pulse_every_ms = 10;
    work(1000, 0, 2000);
    TEST_ASSERT_INT32_WITHIN(2, before + 200, statusInt(16));
    TEST_ASSERT_EQUAL_HEX8(0, status()[3] & (drive::kChainStalled | drive::kChainAlarm));
    pulse_every_ms = 0;
    work(1000, 0, 1100);
    TEST_ASSERT_EQUAL_HEX8(drive::kChainStalled, status()[3] & drive::kChainStalled);
    assertBelt(LOW, 0, LOW);
    work(0, 0, 340);
    TEST_ASSERT_EQUAL_HEX8(0, status()[3] & drive::kChainStalled);
    pin_level[27] = LOW;  // ALM pulls low
    work(0, 0, 20);
    TEST_ASSERT_EQUAL_HEX8(drive::kChainAlarm, status()[3] & drive::kChainAlarm);
    pin_level[27] = HIGH;
    work(0, 0, 20);
    TEST_ASSERT_EQUAL_HEX8(0, status()[3] & drive::kChainAlarm);
}

void test_edges_less_than_1_ms_apart_are_ignored() {
    work(1000, 0, 100);  // pulses count while the direction is forward
    work(0, 0, 100);
    const int32_t before = statusInt(16);
    interrupt_handler[5]();
    fake_us += 999;
    interrupt_handler[5]();
    fake_us += 1;
    interrupt_handler[5]();
    command(0, 0, 20);
    TEST_ASSERT_EQUAL_INT32(before + 2, statusInt(16));
}

void test_setup() {
    TEST_ASSERT_EQUAL_INT(INPUT_PULLDOWN, pin_mode[9]);
    TEST_ASSERT_EQUAL_UINT32(115200, Serial1.baud);
}

void test_watchdog_runs_for_250_ms_and_cannot_be_changed() {
    TEST_ASSERT_EQUAL_UINT32(8000, WDOG3_TOVAL);  // counts of a 32 kHz clock
    TEST_ASSERT_EQUAL_HEX32(WDOG_CS_CMD32EN | WDOG_CS_CLK(1) | WDOG_CS_EN,
                            WDOG3_CS.value & ~(WDOG_CS_RCS | WDOG_CS_ULK));
}

void test_watchdog_fed_once_a_tick_after_the_outputs() {
    command(1000, 1000, 100);
    TEST_ASSERT_EQUAL_UINT(5, counter_writes.size());
    for (size_t tick = 0; tick < 5; ++tick) {
        TEST_ASSERT_EQUAL_HEX32(0xB480A602, counter_writes[tick].value);
        TEST_ASSERT_EQUAL_UINT((tick + 1) * 60, counter_writes[tick].to_drivers);
        TEST_ASSERT_EQUAL_UINT((tick + 1) * 32, counter_writes[tick].to_jetson);
    }
    // A full buffer is no reason to reset the Teensy.
    Serial1.space = 0;
    Serial.space = 0;
    command(1000, 1000, 100);
    TEST_ASSERT_EQUAL_UINT(10, counter_writes.size());
}

void test_exact_bytes_every_20_ms() {
    command(1000, 500, 1000);
    TEST_ASSERT_EQUAL_UINT(50 * 60, Serial1.sent.size());
    const uint8_t expected[60] = {
        0xF0, 0x28, 0x00, 0x0C, 0x7F, 0x02, 0x4D, 0x01, 0x66, 0x29,
        0xF0, 0x28, 0x00, 0x0C, 0x40, 0x01, 0x4D, 0x02, 0x7A, 0x21,
        0xF1, 0x28, 0x00, 0x70, 0x7F, 0x02, 0x4D, 0x01, 0x66, 0x29,
        0xF1, 0x28, 0x00, 0x70, 0x40, 0x01, 0x4D, 0x02, 0x7A, 0x21,
        0xF2, 0x28, 0x00, 0x19, 0x7F, 0x02, 0x4D, 0x01, 0x66, 0x29,
        0xF2, 0x28, 0x00, 0x19, 0x40, 0x01, 0x4D, 0x02, 0x7A, 0x21,
    };
    TEST_ASSERT_EQUAL_HEX8_ARRAY(expected, &Serial1.sent[Serial1.sent.size() - 60], 60);
    assertPower(383, 192);
}

void test_zero_command_ramps_down() {
    command(1000, -1000, 400);
    assertPower(383, -383);
    command(0, 0, 20);
    TEST_ASSERT_GREATER_THAN_INT(0, power(1));
    TEST_ASSERT_LESS_THAN_INT(0, power(2));
    command(0, 0, 160);
    assertPower(0, 0);
}

void test_stops_when_usb_goes_quiet_and_waits_for_zero() {
    command(1000, 1000, 400);
    waitMs(220);
    assertPower(383, 383);
    waitMs(50);
    assertPower(0, 0);
    command(1000, 1000, 400);  // the stick is still held
    assertPower(0, 0);
    command(0, 0, 20);
    command(1000, 1000, 400);
    assertPower(383, 383);
}

void test_stops_when_usb_is_unplugged_and_waits_for_zero() {
    command(1000, 1000, 400);
    Serial.connected = false;
    waitMs(20);
    assertPower(0, 0);
    Serial.connected = true;
    command(1000, 1000, 400);
    assertPower(0, 0);
    command(0, 0, 20);
    command(1000, 1000, 400);
    assertPower(383, 383);
}

void test_estop_release_with_stick_held_does_not_move() {
    command(1000, 1000, 400);
    pin_level[kMotorPowerPin] = LOW;
    command(1000, 1000, 60);
    assertPower(0, 0);
    pin_level[kMotorPowerPin] = HIGH;
    command(1000, 1000, 3000);
    assertPower(0, 0);
    command(0, 0, 100);  // centred, but Start has not been pressed
    command(1000, 1000, 400);
    assertPower(0, 0);
    command(0, 0, 20);
    pressStart();
    command(1000, 1000, 400);
    assertPower(383, 383);
}

void test_start_in_the_first_second_of_power_does_nothing() {
    pin_level[kMotorPowerPin] = LOW;
    command(0, 0, 100);
    pin_level[kMotorPowerPin] = HIGH;
    command(0, 0, 500);
    pressStart();
    command(0, 0, 1000);
    command(1000, 1000, 2000);
    assertPower(0, 0);
}

void test_never_moves_without_the_motor_power_wire() {
    pin_level[kMotorPowerPin] = LOW;
    for (int i = 0; i < 20; ++i) {
        command(0, 0, 100);
        pressStart();
        command(1000, 1000, 400);
        assertPower(0, 0);
    }
    TEST_ASSERT_EQUAL_UINT(20 * 27 * 60, Serial1.sent.size());  // zeros still go out
}

void test_corrupt_frame_stops() {
    command(1000, 1000, 400);
    send(1000, 1000);
    Serial.incoming.back() ^= 1;
    waitMs(20);
    assertPower(0, 0);
}

// The newest status frame sent to the Jetson.
const uint8_t* status() { return &Serial.sent[Serial.sent.size() - drive::kStatusSize]; }

void test_status_frame_every_20_ms() {
    command(1000, 1000, 1000);
    TEST_ASSERT_EQUAL_UINT(50 * 32, Serial.sent.size());
    TEST_ASSERT_EQUAL_HEX8('S', status()[0]);
    TEST_ASSERT_EQUAL_HEX8('T', status()[1]);
    TEST_ASSERT_EQUAL_HEX8(2, status()[2]);
    TEST_ASSERT_EQUAL_HEX8(drive::kArmed | drive::kMotorPowerOk, status()[3]);
    TEST_ASSERT_EQUAL_UINT8(uint8_t(sequence), status()[4]);  // the last accepted command
    waitMs(280);
    TEST_ASSERT_EQUAL_HEX8(drive::kMotorPowerOk | drive::kTimeoutFault, status()[3]);
    command(0, 0, 100);  // a dropout needs no Start
    TEST_ASSERT_EQUAL_HEX8(drive::kArmed | drive::kMotorPowerOk, status()[3]);
    pin_level[kMotorPowerPin] = LOW;
    command(0, 0, 100);
    TEST_ASSERT_EQUAL_HEX8(drive::kEstopLatched, status()[3]);
    pin_level[kMotorPowerPin] = HIGH;
    command(0, 0, 1100);
    TEST_ASSERT_EQUAL_HEX8(drive::kMotorPowerOk | drive::kEstopLatched, status()[3]);
}

void test_status_frame_never_waits_for_usb() {
    Serial.space = 31;
    command(0, 0, 100);
    TEST_ASSERT_EQUAL_UINT(0, Serial.sent.size());
    Serial.space = 32;
    command(0, 0, 20);
    TEST_ASSERT_EQUAL_UINT(32, Serial.sent.size());
    Serial.connected = false;  // nothing has the port open
    command(0, 0, 100);
    TEST_ASSERT_EQUAL_UINT(32, Serial.sent.size());
}

void test_full_buffer_skips_the_whole_frame() {
    Serial1.space = 59;
    command(1000, 1000, 400);
    TEST_ASSERT_EQUAL_UINT(0, Serial1.sent.size());
    Serial1.space = 60;
    command(1000, 1000, 20);
    TEST_ASSERT_EQUAL_UINT(60, Serial1.sent.size());
}

void test_endless_usb_noise_does_not_delay_the_stop() {
    command(1000, 1000, 400);
    Serial1.sent.clear();
    Serial.incoming.assign(100000, 0xFF);
    loop();
    TEST_ASSERT_EQUAL_UINT(100000 - 64, Serial.incoming.size());  // one pass reads only a little
    waitMs(200);
    TEST_ASSERT_EQUAL_UINT(10 * 60, Serial1.sent.size());
    assertPower(0, 0);
    Serial.incoming.clear();
}

void test_clock_wrap() {
    fake_ms = 0xFFFFFFFF - 200;  // millis() wraps to zero after 49.7 days
    command(0, 0, 20);
    command(1000, 1000, 400);
    assertPower(383, 383);
    waitMs(270);
    assertPower(0, 0);
}

void test_encoder_pins() {
    TEST_ASSERT_EQUAL_INT(3, encoder_b_pin[2]);    // left front
    TEST_ASSERT_EQUAL_INT(33, encoder_b_pin[4]);   // left rear
    TEST_ASSERT_EQUAL_INT(8, encoder_b_pin[7]);    // right front
    TEST_ASSERT_EQUAL_INT(31, encoder_b_pin[30]);  // right rear
}

int32_t statusInt(int offset) {
    int32_t value = 0;
    std::memcpy(&value, status() + offset, sizeof(value));
    return value;
}

void test_ticks_count_the_front_wheels_going_forward() {
    command(0, 0, 20);
    const int32_t left = statusInt(8);
    const int32_t right = statusInt(12);
    // Wheels turned by hand. The right motors face the other way.
    encoder_count[2] += 100;
    encoder_count[4] += 7;
    encoder_count[7] -= 200;
    encoder_count[30] -= 9;
    command(0, 0, 20);
    TEST_ASSERT_EQUAL_INT32(left + 100, statusInt(8));
    TEST_ASSERT_EQUAL_INT32(right + 200, statusInt(12));
}

void test_dead_encoders_show_in_the_fault_code() {
    TEST_ASSERT_EQUAL_HEX8(0, status()[26]);  // the fault code: bit 0 left, bit 1 right
    encoder_dead[7] = encoder_dead[30] = true;
    command(1000, 1000, 2000);
    TEST_ASSERT_EQUAL_HEX8(0x02, status()[26]);
    assertPower(383, 383);  // fixed power on the right
    command(0, 0, 200);
    encoder_dead[7] = encoder_dead[30] = false;
    encoder_dead[2] = encoder_dead[4] = true;
    command(1000, 1000, 2000);
    TEST_ASSERT_EQUAL_HEX8(0x03, status()[26]);
    encoder_dead[2] = encoder_dead[4] = false;
}

int main() {
    for (int& level : pin_level) level = HIGH;  // so that setup() has to write each low
    for (int& value : pwm_value) value = -1;
    setup();
    std::memcpy(pwm_after_setup, pwm_value, sizeof(pwm_value));
    UNITY_BEGIN();
    RUN_TEST(test_setup);
    RUN_TEST(test_belt_and_lift_pins_start_off);
    RUN_TEST(test_belt_pins);
    RUN_TEST(test_lift_pins);
    RUN_TEST(test_estop_while_digging_stops_belt_and_lift);
    RUN_TEST(test_lost_commands_stop_belt_and_lift);
    RUN_TEST(test_gate_and_vibration_pins_start_off);
    RUN_TEST(test_gate_pins_and_percent);
    RUN_TEST(test_vibration_pin_and_flag);
    RUN_TEST(test_wheel_command_stops_vibration_until_a_fresh_press);
    RUN_TEST(test_estop_while_dumping_stops_gate_and_vibration);
    RUN_TEST(test_lost_commands_stop_gate_and_vibration);
    RUN_TEST(test_status_reports_the_belt);
    RUN_TEST(test_edges_less_than_1_ms_apart_are_ignored);
    RUN_TEST(test_encoder_pins);
    RUN_TEST(test_ticks_count_the_front_wheels_going_forward);
    RUN_TEST(test_dead_encoders_show_in_the_fault_code);
    RUN_TEST(test_watchdog_runs_for_250_ms_and_cannot_be_changed);
    RUN_TEST(test_watchdog_fed_once_a_tick_after_the_outputs);
    RUN_TEST(test_exact_bytes_every_20_ms);
    RUN_TEST(test_zero_command_ramps_down);
    RUN_TEST(test_stops_when_usb_goes_quiet_and_waits_for_zero);
    RUN_TEST(test_stops_when_usb_is_unplugged_and_waits_for_zero);
    RUN_TEST(test_estop_release_with_stick_held_does_not_move);
    RUN_TEST(test_start_in_the_first_second_of_power_does_nothing);
    RUN_TEST(test_never_moves_without_the_motor_power_wire);
    RUN_TEST(test_corrupt_frame_stops);
    RUN_TEST(test_status_frame_every_20_ms);
    RUN_TEST(test_status_frame_never_waits_for_usb);
    RUN_TEST(test_full_buffer_skips_the_whole_frame);
    RUN_TEST(test_endless_usb_noise_does_not_delay_the_stop);
    RUN_TEST(test_clock_wrap);
    return UNITY_END();
}
