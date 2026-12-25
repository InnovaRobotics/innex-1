"""Test the command timing rules with made-up clocks, so no test waits for real time."""

import random

from innex_drive_bridge.command_watchdog import CommandWatchdog, STOP

GO = (500, 500)
MS = 1_000_000


def play(messages):
    """
    Feed in (sent_ms, delay_ms, command, clock_error_ms) messages.

    Return (arrival_ms, command in use) after each one.
    """
    watchdog = CommandWatchdog()
    used = []
    for sent, delay, command, clock_error in messages:
        arrival = sent + delay
        watchdog.expire(int((10_000 + arrival) * MS))
        watchdog.receive(
            command, int((500_000 + sent + clock_error) * MS), int((10_000 + arrival) * MS))
        used.append((arrival, watchdog.command))
    return used


def stream(count, delay=5, clock_error=0):
    """Return one zero, then GO every 50 ms."""
    return [(i * 50, delay, GO if i else STOP, clock_error) for i in range(count)]


def test_needs_a_zero_before_the_first_motion():
    """Ignore a stick that is already held when the bridge starts."""
    held = [(i * 50, 5, GO, 0) for i in range(100)]
    assert all(command == STOP for _, command in play(held))
    assert all(command == GO for _, command in play(stream(100))[1:])


def test_silence_stops_after_500_ms_and_needs_a_zero():
    """Stop at the deadline, then ignore a held stick until it is centred."""
    watchdog = CommandWatchdog()
    watchdog.receive(STOP, 0, 0)
    watchdog.receive(GO, 50 * MS, 50 * MS)
    watchdog.expire(550 * MS - 1)
    assert watchdog.command == GO
    watchdog.expire(550 * MS)
    assert watchdog.command == STOP

    watchdog.receive(GO, 600 * MS, 600 * MS)
    assert watchdog.command == STOP
    watchdog.receive(STOP, 650 * MS, 650 * MS)
    watchdog.receive(GO, 700 * MS, 700 * MS)
    assert watchdog.command == GO


def test_a_short_gap_does_not_stop():
    """Carry on after a gap shorter than 500 ms."""
    messages = stream(20) + [(1400, 5, GO, 0)]
    assert play(messages)[-1][1] == GO


def test_normal_jitter_never_stops():
    """Accept random delays of 1 to 200 ms."""
    random.seed(1)
    arrivals = 0
    messages = []
    for sent, _, command, clock_error in stream(2000):
        delay = random.uniform(1, 200)
        if sent + delay > arrivals:  # the bridge reads only the newest message
            arrivals = sent + delay
            messages.append((sent, delay, command, clock_error))
    assert messages[0][2] == STOP
    assert all(command == GO for _, command in play(messages)[1:])


def test_growing_delay_stops():
    """Stop when each message is a little later than the one before."""
    messages = [(i * 50, max(0, i - 100) * 15, GO if i else STOP, 0) for i in range(300)]
    used = play(messages)
    first_stop = next(arrival for arrival, command in used[1:] if command == STOP)
    # The delay passes 250 ms at 5,850 ms, and the timeout takes 500 ms more.
    assert 6100 < first_stop < 6700
    assert all(command == STOP for arrival, command in used if arrival >= first_stop)


def test_late_stop_is_obeyed_but_does_not_allow_motion():
    """Obey a late zero at once, but do not count it as a centred stick."""
    messages = stream(3) + [(150, 400, STOP, 0)]
    assert play(messages)[-1][1] == STOP

    watchdog = CommandWatchdog()
    watchdog.receive(STOP, 0, 0)
    watchdog.expire(1000 * MS)
    watchdog.receive(STOP, 700 * MS, 1000 * MS)
    assert watchdog.needs_zero


def test_any_constant_clock_error_works():
    """Accept a laptop clock that is wrong by an hour either way."""
    for clock_error in (-3_600_000, 3_600_000):
        assert play(stream(50, clock_error=clock_error))[-1][1] == GO


def test_clock_drift_for_an_hour_never_stops():
    """Accept clocks that slowly move apart by 0.4 ms every second."""
    messages = [(sent, delay, command, -sent * 0.0004)
                for sent, delay, command, _ in stream(72_000)]
    assert all(command == GO for _, command in play(messages)[1:])


def test_clock_that_steps_back_needs_a_zero():
    """Stop when stamps go backwards, as they do if a second laptop takes over."""
    messages = stream(3) + [
        (150, 5, GO, -60_000), (200, 5, GO, -60_000),
        (250, 5, STOP, -60_000), (300, 5, GO, -60_000)]
    assert [command for _, command in play(messages)][3:] == [STOP, STOP, STOP, GO]


def test_start_held_through_a_stop_does_nothing():
    """Take Start, one more mechanism command, only as a fresh press after neutral."""
    neutral, start = (0, 0, 0, False, False), (0, 0, 0, False, True)
    watchdog = CommandWatchdog(neutral)

    def receive(command, sent_ms, delay_ms=0):
        watchdog.expire((sent_ms + delay_ms) * MS)
        watchdog.receive(command, sent_ms * MS, (sent_ms + delay_ms) * MS)
        return watchdog.command

    assert receive(start, 0) == neutral        # held since the bridge started
    assert receive(start, 50) == neutral
    assert receive(neutral, 100) == neutral
    assert receive(start, 150) == start
    assert receive(start, 700) == neutral      # held through a dropout of over 500 ms
    assert receive(neutral, 750) == neutral
    assert receive(start, 800, 300) == neutral  # a late press
    assert receive(start, 1100) == start
    assert receive(start, 900) == neutral      # the laptop's clock went back
