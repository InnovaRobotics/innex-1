#include <Arduino.h>
#include <DriveCore.h>
#include <DriveOutput.h>
#include <Encoder.h>

namespace {
constexpr uint8_t kMotorPowerPin = 9;  // high while the E-stop lets power through to the motors
drive::Core core;
drive_output::MotorPower motor_power;
drive_output::Side left_side;
drive_output::Side right_side;
// Encoders on the front and rear wheel of each side: channels A and B (interface page, section 7).
Encoder left_front(2, 3);
Encoder left_rear(4, 33);
Encoder right_front(7, 8);
Encoder right_rear(30, 31);
// The motors on the two sides face opposite ways, so one side counts down when it drives
// forward. The bench check confirms these signs.
constexpr int32_t kLeftForward = 1;
constexpr int32_t kRightForward = -1;
uint32_t last_tick_ms = 0;

// WDOG3 is the watchdog in chapter 58, "RTWDOG", of the i.MX RT1060 reference manual (rev. 3).
// It counts the 32 kHz low-power clock, so 8000 counts are 250 ms (244 ms from a 32.768 kHz
// crystal). It resets the Teensy if loop() stops feeding it.
constexpr uint32_t kWatchdogCounts = 8000;

void startWatchdog() {
    CCM_CCGR5 |= CCM_CCGR5_WDOG3(3);  // its clock gate, which is on after a reset
    __disable_irq();                  // the settings must follow the unlock within 128 bus clocks
    // The unlock is one 32-bit write or two 16-bit ones, as NXP's RTWDOG_Unlock() does it.
    if (WDOG3_CS & WDOG_CS_CMD32EN) {
        WDOG3_CNT = 0xD928C520;
    } else {
        auto* half = reinterpret_cast<volatile uint16_t*>(uintptr_t(&WDOG3_CNT));
        *half = 0xC520;
        *half = 0xD928;
    }
    while (!(WDOG3_CS & WDOG_CS_ULK)) {}
    WDOG3_TOVAL = kWatchdogCounts;
    // Without WDOG_CS_UPDATE, nothing can change or stop the watchdog until the next reset.
    WDOG3_CS = WDOG_CS_CMD32EN | WDOG_CS_CLK(1) | WDOG_CS_EN;
    __enable_irq();
    while (!(WDOG3_CS & WDOG_CS_RCS)) {}  // wait until the new settings are in use
}

// One 32-bit write, so that an interrupt cannot split it.
void feedWatchdog() { WDOG3_CNT = 0xB480A602; }
}

void setup() {
    pinMode(LED_BUILTIN, OUTPUT);
    pinMode(kMotorPowerPin, INPUT_PULLDOWN);  // a broken wire reads as no power
    Serial1.begin(115200);                    // pin 1, to S1 on all three Sabertooths
    startWatchdog();                          // last, so that nothing slow in setup() trips it
}

void loop() {
    if (!Serial) core.disconnect();
    // Bound reads per pass so continuous USB bytes cannot starve the timeout check.
    for (unsigned count = 0; count < 64 && Serial && Serial.available(); ++count) {
        const int byte = Serial.read();
        if (byte < 0) break;
        core.receive(static_cast<uint8_t>(byte), millis());
    }

    const uint32_t now_ms = millis();
    if (now_ms - last_tick_ms < drive_output::kTickMs) return;
    last_tick_ms = now_ms;

    // Without motor power the core stops, and then needs Start before it moves again.
    core.tick(now_ms, motor_power.tick(digitalRead(kMotorPowerPin) == HIGH));

    const int left_power = left_side.tick(core.armed(), core.targets().left_mrad_s,
                                          kLeftForward * left_front.read(),
                                          kLeftForward * left_rear.read());
    const int right_power = right_side.tick(core.armed(), core.targets().right_mrad_s,
                                            kRightForward * right_front.read(),
                                            kRightForward * right_rear.read());
    uint8_t frame[drive_output::kFrameSize];
    drive_output::encodeFrame(left_power, right_power, frame);
    // Send zeros too: each Sabertooth stops its motors after 200 ms without a packet.
    // Skip a frame that does not fit, because waiting for space would block this loop.
    if (Serial1.availableForWrite() >= int(sizeof(frame))) Serial1.write(frame, sizeof(frame));

    drive::Status report = core.status();
    report.left_ticks = left_side.ticks();
    report.right_ticks = right_side.ticks();
    report.fault_code = uint16_t((left_side.encoder_fault() ? drive::kLeftEncoderFault : 0) |
                                 (right_side.encoder_fault() ? drive::kRightEncoderFault : 0));
    uint8_t status[drive::kStatusSize];
    drive::encode(report, status);
    // A USB write can wait 120 ms for room. Send only while the Jetson has the port open, so
    // that no old status sits in a buffer.
    if (Serial && Serial.availableForWrite() >= int(sizeof(status))) {
        Serial.write(status, sizeof(status));
    }
    digitalWrite(LED_BUILTIN, left_power != 0 || right_power != 0 ? HIGH : LOW);
    feedWatchdog();  // only after the outputs are written
}
