#pragma once
// The parts of Arduino that src/main.cpp uses, faked so the whole program runs on a computer.
#include <cstddef>
#include <cstdint>
#include <deque>
#include <vector>

constexpr int LOW = 0;
constexpr int HIGH = 1;
constexpr int OUTPUT = 1;
constexpr int INPUT_PULLUP = 2;
constexpr int INPUT_PULLDOWN = 3;
constexpr int RISING = 3;
constexpr int LED_BUILTIN = 13;

inline uint32_t fake_ms = 0;
inline int pin_level[42];
inline int pin_mode[42];
inline int level_at_output[42];  // what a pin showed when it became an output
inline int pwm_value[42];
inline float pwm_hz[42];
inline void (*interrupt_handler[42])();
inline int interrupt_mode[42];
inline uint32_t fake_us = 0;  // on top of fake_ms
inline uint32_t millis() { return fake_ms; }
inline uint32_t micros() { return fake_ms * 1000 + fake_us; }
inline void pinMode(int pin, int mode) {
    if (mode == OUTPUT) level_at_output[pin] = pin_level[pin];
    pin_mode[pin] = mode;
}
inline void analogWrite(int pin, int value) { pwm_value[pin] = value; }
inline void analogWriteFrequency(int pin, float hz) { pwm_hz[pin] = hz; }
inline int digitalPinToInterrupt(int pin) { return pin; }
inline void attachInterrupt(int pin, void (*handler)(), int mode) {
    interrupt_handler[pin] = handler;
    interrupt_mode[pin] = mode;
}
inline int digitalRead(int pin) { return pin_level[pin]; }
// As on the Teensy 4.1: digitalWrite() on an input pin only sets its pull resistor, and
// digitalWriteFast() sets the output whatever the pin's direction.
inline void digitalWrite(int pin, int level) {
    if (pin_mode[pin] == OUTPUT) pin_level[pin] = level;
}
inline void digitalWriteFast(int pin, int level) { pin_level[pin] = level; }

struct FakeUsb {
    bool connected = false;
    std::deque<uint8_t> incoming;
    int space = 6144;  // what a real, idle USB port reports
    std::vector<uint8_t> sent;
    int availableForWrite() const { return space; }
    void write(const uint8_t* data, size_t size) { sent.insert(sent.end(), data, data + size); }
    explicit operator bool() const { return connected; }
    int available() const { return int(incoming.size()); }
    int read() {
        const uint8_t byte = incoming.front();
        incoming.pop_front();
        return byte;
    }
};
inline FakeUsb Serial;

struct FakeUart {
    uint32_t baud = 0;
    int space = 63;  // what a real, empty Serial1 reports
    std::vector<uint8_t> sent;
    void begin(uint32_t rate) { baud = rate; }
    int availableForWrite() const { return space; }
    void write(const uint8_t* data, size_t size) { sent.insert(sent.end(), data, data + size); }
};
inline FakeUart Serial1;

// The watchdog registers, with the Teensy core's names for their bits.
constexpr uint16_t WDOG_CS_UPDATE = 1 << 5;
constexpr uint16_t WDOG_CS_EN = 1 << 7;
constexpr uint16_t WDOG_CS_RCS = 1 << 10;
constexpr uint16_t WDOG_CS_ULK = 1 << 11;
constexpr uint16_t WDOG_CS_CMD32EN = 1 << 13;
#define WDOG_CS_CLK(n) uint16_t(((n) & 3) << 8)
#define CCM_CCGR5_WDOG3(n) uint32_t(((n) & 3) << 4)
inline uint32_t CCM_CCGR5 = 0;
inline void __disable_irq() {}
inline void __enable_irq() {}

struct FakeControlRegister {
    uint32_t value = 0x2980;  // the reset value in the reference manual
    operator uint32_t() const { return value; }
    // The real register reports these two bits itself.
    void operator=(uint32_t written) { value = written | WDOG_CS_RCS | WDOG_CS_ULK; }
};
inline FakeControlRegister WDOG3_CS;
inline uint32_t WDOG3_TOVAL = 0x400;

// Every write to the counter, and how many bytes had gone out by then.
struct Write {
    uint32_t value;
    size_t to_drivers;
    size_t to_jetson;
};
inline std::vector<Write> counter_writes;
struct FakeCounterRegister {
    void operator=(uint32_t value) {
        counter_writes.push_back({value, Serial1.sent.size(), Serial.sent.size()});
    }
};
inline FakeCounterRegister WDOG3_CNT;
