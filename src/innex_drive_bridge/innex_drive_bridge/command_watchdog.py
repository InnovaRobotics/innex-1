"""Decide which command is safe to use now. Times are in nanoseconds."""

STOP = (0, 0)
TIMEOUT_NS = 500_000_000
LATE_NS = 250_000_000
# The laptop and Jetson clocks can drift apart by about 0.5 ms every second.
CLOCK_DRIFT = 0.0005


class CommandWatchdog:
    """
    Hold the newest command, and stop when commands go quiet or arrive late.

    At the start, and after a timeout or a backwards timestamp, motion needs a stop command
    first. A stick or button that is still held therefore cannot move the rover when the link
    comes back.
    """

    def __init__(self, stop=STOP):
        """Start stopped, and wait for a stop command."""
        self.stop = stop
        self.command = stop
        self.needs_zero = True
        self.late_ns = 0
        self.received_ns = None
        self._stamp_ns = None
        self._best_offset_ns = None
        self._deadline_ns = 0

    def receive(self, command, stamp_ns, now_ns):
        """
        Take a command that the laptop stamped at stamp_ns and that arrived at now_ns.

        The two clocks may differ by any amount. That difference stays the same from one
        message to the next, so a larger offset than the best one seen is extra delay.
        """
        offset_ns = now_ns - stamp_ns
        if self._stamp_ns is None or stamp_ns < self._stamp_ns:
            # This is the first message, or the laptop's clock went back. Learn the offset again.
            self._best_offset_ns = offset_ns
            self.command = self.stop
            self.needs_zero = True
        else:
            drift_ns = (now_ns - self.received_ns) * CLOCK_DRIFT
            self._best_offset_ns = min(offset_ns, self._best_offset_ns + drift_ns)
        self._stamp_ns = stamp_ns
        self.received_ns = now_ns
        self.late_ns = offset_ns - self._best_offset_ns

        if command == self.stop:
            self.command = self.stop  # obey a stop, however late it is
        if self.late_ns > LATE_NS:
            return  # a late command does not keep the rover moving

        self._deadline_ns = now_ns + TIMEOUT_NS
        if command == self.stop:
            self.needs_zero = False
        elif not self.needs_zero:
            self.command = command

    def silent(self, now_ns):
        """Return True if no command, late or not, has arrived for 500 ms."""
        return self.received_ns is None or now_ns - self.received_ns > TIMEOUT_NS

    def expire(self, now_ns):
        """Stop after 500 ms without a command that arrived on time."""
        if now_ns >= self._deadline_ns:
            self.command = self.stop
            self.needs_zero = True
