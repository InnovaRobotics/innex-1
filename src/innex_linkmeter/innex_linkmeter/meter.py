"""Measure Linux network interface byte counters and compute link rates. No ROS here."""

from dataclasses import dataclass
from pathlib import Path

RED = '\033[31m'
RESET = '\033[0m'
DEFAULT_INTERFACE = 'wlP1p1s0'  # The Jetson's Wi-Fi card.
DEFAULT_LIMIT_KBPS = 3600.0
DEFAULT_STATS_DIR = '/sys/class/net'


def kbps(num_bytes, seconds):
    """Return kilobits per second, with 1 kbps = 1,000 bits per second."""
    if seconds <= 0 or num_bytes <= 0:
        return 0.0
    return num_bytes * 8 / 1000 / seconds


def read_nic_bytes(interface, stats_dir=DEFAULT_STATS_DIR):
    """Read (rx_bytes, tx_bytes) from Linux sysfs counters for an interface."""
    base = Path(stats_dir) / interface / 'statistics'
    rx_bytes = int((base / 'rx_bytes').read_text().strip())
    tx_bytes = int((base / 'tx_bytes').read_text().strip())
    return rx_bytes, tx_bytes


@dataclass(frozen=True)
class Reading:
    """Instantaneous and run-average link rates for one network interface."""

    interface: str
    rx_kbps: float
    tx_kbps: float
    total_kbps: float
    average_kbps: float
    limit_kbps: float

    @property
    def over_limit(self):
        """Return True when the run average exceeds the configured warning limit."""
        return self.average_kbps > self.limit_kbps


class NicLinkMeter:
    """Sample Linux NIC rx_bytes and tx_bytes and compute instant and run-average kbps."""

    def __init__(
        self,
        interface=DEFAULT_INTERFACE,
        limit_kbps=DEFAULT_LIMIT_KBPS,
        stats_dir=DEFAULT_STATS_DIR,
    ):
        self.interface = interface
        self.limit_kbps = float(limit_kbps)
        self.stats_dir = stats_dir
        self._start = None
        self._last = None
        self._last_rx = None
        self._last_tx = None
        self._total_bytes = 0

    def sample(self, now):
        """Read current counters and return the instant and run-average Reading."""
        rx, tx = read_nic_bytes(self.interface, self.stats_dir)
        if self._last is None:
            self._start = now
            self._last = now
            self._last_rx = rx
            self._last_tx = tx
            return Reading(
                interface=self.interface,
                rx_kbps=0.0,
                tx_kbps=0.0,
                total_kbps=0.0,
                average_kbps=0.0,
                limit_kbps=self.limit_kbps,
            )

        dt = now - self._last
        drx = rx - self._last_rx if rx >= self._last_rx else 0
        dtx = tx - self._last_tx if tx >= self._last_tx else 0
        self._total_bytes += drx + dtx
        self._last = now
        self._last_rx = rx
        self._last_tx = tx

        return Reading(
            interface=self.interface,
            rx_kbps=kbps(drx, dt),
            tx_kbps=kbps(dtx, dt),
            total_kbps=kbps(drx + dtx, dt),
            average_kbps=kbps(self._total_bytes, now - self._start),
            limit_kbps=self.limit_kbps,
        )


def format_reading(reading):
    """Return a concise terminal summary for a NIC reading, one string per line."""
    lines = [
        f'Interface: {reading.interface}',
        f'RX:                  {reading.rx_kbps:>10,.1f} kbps',
        f'TX:                  {reading.tx_kbps:>10,.1f} kbps',
        f'Total:               {reading.total_kbps:>10,.1f} kbps',
        f'Average since start: {reading.average_kbps:>10,.1f} kbps',
    ]
    if reading.over_limit:
        lines.append(
            f'{RED}Over the limit: the average is {reading.average_kbps:,.1f} kbps, '
            f'the limit is {reading.limit_kbps:,.1f} kbps{RESET}')
    return lines
