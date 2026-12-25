// The real control rule against a model of the two encoded wheels on one side.
#include <algorithm>
#include <cmath>
#include <functional>
#include <unity.h>
#include <DriveOutput.h>

using drive_output::Side;

// GR-WM4-V3 datasheet: 68 rpm and 0.5 A at no load on 24 V, 18.6 Nm at 13 A.
// Sabertooth settings: 9 A limit, and 2047 units give 18 V.
constexpr double kOhm = 1.06;
constexpr double kVoltsPerRadS = (24 - 0.5 * kOhm) / (68 * 2 * M_PI / 60);
constexpr double kNmPerAmp = 18.6 / 12.5;
constexpr double kInertia = 0.4;  // about 80 kg shared by six wheels, kg m2
constexpr double kRadius = 0.153;

// Speeds and pass limits.
constexpr int32_t kFull = 1634;  // mrad/s: 0.25 m/s, full stick (interface page, section 9)
constexpr int32_t kBelt = 327;   // mrad/s: 0.05 m/s, the belt limit (interface page, section 8)
constexpr double kHold = 0.10;   // the speed holds within 10% (INX-242)
constexpr double kSurgeS = 1.5;  // a surge ends within this (INX-242)
constexpr double kVanishPeak = 0.435;  // an 8 Nm load vanishing gives 43 cm/s (drive report, 4)
constexpr double kRampDownS = 0.26;   // full stick to zero power (drive report, 3)

struct Wheel {
    double speed = 0;  // rad/s
    double angle = 0;  // rad
    int sign = 1;      // encoder: 1 healthy, -1 wired backwards, 0 dead
    double count = 0;

    void step(int power, double load_nm, double dt) {
        const double amps = std::clamp(
            (power / 2047.0 * 18 - kVoltsPerRadS * speed) / kOhm, -9.0, 9.0);
        const double drive = kNmPerAmp * amps;
        const double friction = load_nm + kNmPerAmp * 0.5;
        if (std::fabs(speed) < 1e-3 && std::fabs(drive) <= friction) {
            speed = 0;
        } else {
            const double way = speed > 1e-3 ? 1 : speed < -1e-3 ? -1 : (drive > 0 ? 1 : -1);
            const double next = speed + (drive - way * friction) / kInertia * dt;
            speed = speed * next < 0 ? 0 : next;
        }
        angle += speed * dt;
        count += sign * speed * dt * 1440 / (2 * M_PI);
    }
    double metres_per_second() const { return speed * kRadius; }
};

struct Rover {
    Side side;
    Wheel front, rear;
    bool encoders = true;  // false: the fixed power of a side without encoders
    bool armed = true;
    int32_t target = kFull;
    double load = 4;  // Nm on each wheel. Soft sand asks for 3 to 5 (drive report, 2).
    int power = 0;
    int ms = 0;

    void run(double seconds, const std::function<void()>& check = [] {}) {
        for (const int end = ms + int(std::lround(seconds * 1000)); ms < end; ++ms) {
            if (ms % 20 == 0) {
                power = encoders ? side.tick(armed, target, int32_t(std::floor(front.count)),
                                             int32_t(std::floor(rear.count)))
                                 : side.tick(armed, target);
            }
            front.step(power, load, 0.001);
            rear.step(power, load, 0.001);
            check();
        }
    }
    double seconds() const { return ms / 1000.0; }
};

double commanded(int32_t mrad_s) { return mrad_s / 1000.0 * kRadius; }

void assertHolds(const Rover& rover) {
    const double want = commanded(rover.target);
    TEST_ASSERT_FLOAT_WITHIN(kHold * std::fabs(want), want, rover.front.metres_per_second());
    TEST_ASSERT_FLOAT_WITHIN(kHold * std::fabs(want), want, rover.rear.metres_per_second());
}

void setUp() {}
void tearDown() {}

void test_sand_load() {
    for (int32_t target : {kFull, kBelt, -kFull}) {
        for (double load : {3.0, 4.0, 5.0}) {
            Rover rover;
            rover.target = target;
            rover.load = load;
            rover.run(3);
            rover.run(3, [&] { assertHolds(rover); });
            TEST_ASSERT_FALSE(rover.side.encoder_fault());
        }
    }
}

void test_one_dead_encoder() {
    for (double load : {0.0, 4.0}) {
        Rover rover;
        rover.load = load;
        rover.run(3);
        rover.front.sign = 0;
        rover.run(8, [&] { assertHolds(rover); });
        TEST_ASSERT_TRUE(rover.side.encoder_fault());
        // The rear encoder carries the total on. 1440 counts were lost while finding out.
        const int32_t before = rover.side.ticks();
        const double angle = rover.rear.angle;
        rover.run(2);
        TEST_ASSERT_INT32_WITHIN(10, int32_t((rover.rear.angle - angle) * 1440 / (2 * M_PI)),
                                 rover.side.ticks() - before);
    }
}

void test_one_reversed_encoder() {
    for (double load : {0.0, 4.0}) {
        Rover rover;
        rover.load = load;
        rover.rear.sign = -1;
        rover.run(3);
        rover.run(5, [&] { assertHolds(rover); });
    }
}

void test_both_encoders_dead() {
    for (int32_t target : {kFull, kBelt}) {
        for (double load : {0.0, 4.0}) {
            Rover fixed;
            fixed.encoders = false;
            fixed.target = target;
            fixed.load = load;
            fixed.run(6);

            Rover rover;
            rover.target = target;
            rover.load = load;
            rover.run(3);
            rover.front.sign = rover.rear.sign = 0;
            rover.run(kSurgeS);
            rover.run(1, [&] {  // the surge is over
                TEST_ASSERT_TRUE(rover.front.metres_per_second() <=
                                 (1 + kHold) * commanded(target));
            });
            const double normal = fixed.front.metres_per_second();
            rover.run(2, [&] {  // and the speed is the one with no encoders at all
                TEST_ASSERT_FLOAT_WITHIN(kHold * commanded(target), normal,
                                         rover.front.metres_per_second());
            });
            TEST_ASSERT_TRUE(rover.side.encoder_fault());
        }
    }
}

// Nothing is carried through zero, so a reversal is no worse than a start from rest.
void test_reversal() {
    for (double load : {0.0, 4.0, 8.0}) {
        Rover rover;
        rover.load = load;
        double start = 0;
        rover.run(4, [&] { start = std::max(start, rover.front.metres_per_second()); });
        rover.target = -kFull;
        double back = 0;
        rover.run(4, [&] { back = std::max(back, -rover.front.metres_per_second()); });
        TEST_ASSERT_TRUE(back <= start * 1.01);
        assertHolds(rover);
        TEST_ASSERT_FALSE(rover.side.encoder_fault());
    }
}

void test_load_that_vanishes() {
    Rover rover;
    rover.load = 8;
    rover.run(4);
    rover.load = 0;
    double fastest = 0;
    rover.run(kSurgeS, [&] { fastest = std::max(fastest, rover.front.metres_per_second()); });
    TEST_ASSERT_TRUE(fastest <= kVanishPeak);
    rover.run(2, [&] { assertHolds(rover); });
}

void test_stop() {
    for (double load : {0.0, 8.0}) {
        for (bool release : {true, false}) {
            Rover rover;
            rover.load = load;
            rover.run(4);
            const double start = rover.seconds();  // full stick, up to speed
            if (release) rover.target = 0;
            else rover.armed = false;
            rover.run(1, [&] {
                const double since = rover.seconds() - start;
                if (!release || since > kRampDownS) TEST_ASSERT_EQUAL_INT(0, rover.power);
                TEST_ASSERT_TRUE(rover.power >= 0);  // never a push backwards
            });
        }
    }
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_sand_load);
    RUN_TEST(test_one_dead_encoder);
    RUN_TEST(test_one_reversed_encoder);
    RUN_TEST(test_both_encoders_dead);
    RUN_TEST(test_reversal);
    RUN_TEST(test_load_that_vanishes);
    RUN_TEST(test_stop);
    return UNITY_END();
}
