#pragma once
// The parts of Arduino that src/main.cpp uses, faked so the whole program runs on a computer.
#include <cstddef>
#include <cstdint>
#include <deque>
#include <vector>

constexpr int LOW = 0;
constexpr int HIGH = 1;
constexpr int OUTPUT = 1;
constexpr int INPUT_PULLDOWN = 3;
constexpr int LED_BUILTIN = 13;

inline uint32_t fake_ms = 0;
inline int pin_level[42];
inline int pin_mode[42];
inline uint32_t millis() { return fake_ms; }
inline void pinMode(int pin, int mode) { pin_mode[pin] = mode; }
inline int digitalRead(int pin) { return pin_level[pin]; }
inline void digitalWrite(int pin, int level) { pin_level[pin] = level; }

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
