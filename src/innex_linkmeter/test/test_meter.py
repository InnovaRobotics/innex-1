"""Unit tests for Linux NIC byte-counter link metering."""

from innex_linkmeter.meter import format_reading, kbps, NicLinkMeter, RED
import pytest


def write_counters(root, interface, rx_bytes, tx_bytes):
    stats = root / interface / 'statistics'
    stats.mkdir(parents=True, exist_ok=True)
    (stats / 'rx_bytes').write_text(f'{rx_bytes}\n')
    (stats / 'tx_bytes').write_text(f'{tx_bytes}\n')


def test_kbps_counts_8_bits_per_byte_and_1000_bits_per_kilobit():
    assert kbps(1000, 1.0) == pytest.approx(8.0)
    assert kbps(500_000, 2.0) == pytest.approx(2000.0)
    assert kbps(1000, 0.0) == 0.0
    assert kbps(-100, 1.0) == 0.0


def test_nic_meter_computes_instant_and_run_average_kbps(tmp_path):
    write_counters(tmp_path, 'wlan0', 1000, 2000)
    meter = NicLinkMeter('wlan0', limit_kbps=3600.0, stats_dir=tmp_path)

    first = meter.sample(now=10.0)
    assert first.total_kbps == 0.0
    assert first.average_kbps == 0.0
    assert not first.over_limit

    # +100,000 RX and +150,000 TX in 1 s = 250,000 B/s = 2,000 kbps.
    write_counters(tmp_path, 'wlan0', 101_000, 152_000)
    second = meter.sample(now=11.0)
    assert second.rx_kbps == pytest.approx(800.0)
    assert second.tx_kbps == pytest.approx(1200.0)
    assert second.total_kbps == pytest.approx(2000.0)
    assert second.average_kbps == pytest.approx(2000.0)

    # Idle for 3 s -> instant 0 kbps, run average 250,000 B / 4 s = 500 kbps.
    third = meter.sample(now=14.0)
    assert third.total_kbps == pytest.approx(0.0)
    assert third.average_kbps == pytest.approx(500.0)


def test_nic_meter_handles_counter_reset_without_negative_rates(tmp_path):
    write_counters(tmp_path, 'wlan0', 500_000, 500_000)
    meter = NicLinkMeter('wlan0', limit_kbps=3600.0, stats_dir=tmp_path)
    meter.sample(now=0.0)

    # Interface reset drops counters back to low values.
    write_counters(tmp_path, 'wlan0', 1000, 2000)
    reset_reading = meter.sample(now=1.0)
    assert reset_reading.rx_kbps == 0.0
    assert reset_reading.tx_kbps == 0.0
    assert reset_reading.total_kbps == 0.0
    assert reset_reading.average_kbps == 0.0

    # Subsequent traffic resumes normally from the new baseline.
    write_counters(tmp_path, 'wlan0', 11_000, 2000)
    next_reading = meter.sample(now=2.0)
    assert next_reading.rx_kbps == pytest.approx(80.0)
    assert next_reading.total_kbps == pytest.approx(80.0)


def test_nic_meter_missing_interface_raises_file_not_found(tmp_path):
    meter = NicLinkMeter('missing0', limit_kbps=3600.0, stats_dir=tmp_path)
    with pytest.raises(FileNotFoundError):
        meter.sample(now=0.0)


def test_nic_meter_warns_above_3600_kbps(tmp_path):
    write_counters(tmp_path, 'wlan0', 0, 0)
    meter = NicLinkMeter('wlan0', limit_kbps=3600.0, stats_dir=tmp_path)
    meter.sample(now=0.0)

    # 500,000 bytes in 1 s = 4,000 kbps (> 3,600 kbps warning limit).
    write_counters(tmp_path, 'wlan0', 250_000, 250_000)
    reading = meter.sample(now=1.0)
    assert reading.total_kbps == pytest.approx(4000.0)
    assert reading.average_kbps == pytest.approx(4000.0)
    assert reading.over_limit

    lines = format_reading(reading)
    assert lines[-1].startswith(RED)
    assert 'Over the limit' in lines[-1]
