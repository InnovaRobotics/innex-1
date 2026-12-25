#include <Arduino.h>
#include <DriveCore.h>
#include <DriveOutput.h>

namespace {
constexpr uint8_t kMotorPowerPin = 9;  // high while the E-stop lets power through to the motors
drive::Core core;
drive_output::MotorPower motor_power;
drive_output::Side left_side;
drive_output::Side right_side;
uint32_t last_tick_ms = 0;
}

void setup() {
    pinMode(LED_BUILTIN, OUTPUT);
    pinMode(kMotorPowerPin, INPUT_PULLDOWN);  // a broken wire reads as no power
    Serial1.begin(115200);                    // pin 1, to S1 on all three Sabertooths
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

    core.tick(now_ms);
    // Without motor power, stay disarmed. Driving again then needs a zero command first.
    const bool power_ok = motor_power.tick(digitalRead(kMotorPowerPin) == HIGH);
    if (!power_ok) core.disconnect();

    const int left_power = left_side.tick(core.armed(), core.targets().left_mrad_s);
    const int right_power = right_side.tick(core.armed(), core.targets().right_mrad_s);
    uint8_t frame[drive_output::kFrameSize];
    drive_output::encodeFrame(left_power, right_power, frame);
    // Send zeros too: each Sabertooth stops its motors after 200 ms without a packet.
    // Skip a frame that does not fit, because waiting for space would block this loop.
    if (Serial1.availableForWrite() >= int(sizeof(frame))) Serial1.write(frame, sizeof(frame));

    uint8_t status[drive::kStatusSize];
    drive::encode(core.status(power_ok), status);
    // A USB write can wait 120 ms for room. Send only while the Jetson has the port open, so
    // that no old status sits in a buffer.
    if (Serial && Serial.availableForWrite() >= int(sizeof(status))) {
        Serial.write(status, sizeof(status));
    }
    digitalWrite(LED_BUILTIN, left_power != 0 || right_power != 0 ? HIGH : LOW);
}
