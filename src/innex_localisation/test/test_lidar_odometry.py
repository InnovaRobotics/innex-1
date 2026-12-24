"""Check the LiDAR matching in a made-up room, where the rover's true position is known."""

import math

import fake_room
from innex_localisation.lidar_odometry import LidarOdometry, SCAN_TIME
import numpy as np
import pytest


def worst_error(rover_at, wheels_at=None, seconds=3.0, **room):
    """Drive, and return the worst position error in metres and heading error in degrees."""
    wheels_at = wheels_at or rover_at
    odometry = LidarOdometry(fake_room.MOUNT)
    reading, distance, heading = 0, 0.0, 0.0
    for start in np.arange(0, seconds, SCAN_TIME):
        end = start + SCAN_TIME
        while reading * 0.01 <= end:  # the gyro and wheels at 100 Hz
            t = reading * 0.01
            odometry.add_gyro(t, (rover_at(t + 1e-4)[2] - rover_at(t - 1e-4)[2]) / 2e-4)
            odometry.add_wheels(t, *wheels_at(t))
            reading += 1
        x, y, yaw = odometry.add_scan(start, *fake_room.scan(rover_at, start, **room))
        true_x, true_y, true_yaw = rover_at(end)
        distance = max(distance, math.hypot(x - true_x, y - true_y))
        heading = max(heading, abs(math.degrees(yaw - true_yaw)))
    return distance, heading


def still(t):
    return 0.0, 0.0, 0.0


def test_follows_a_curved_drive():
    def curve(t):
        t = max(0.0, t - 0.2)  # start at rest
        return 0.4 * math.sin(t), 0.2 * (1 - math.cos(t)), 0.7 * t

    distance, heading = worst_error(curve)
    assert distance < 0.04
    assert heading < 0.5


def test_undoes_the_smear_of_a_spin():
    """A spin at 46 degrees a second turns the rover 4.6 degrees during one scan."""
    # The pose is relative to the end of the first scan, so take that turn off the truth.
    distance, heading = worst_error(lambda t: (0.0, 0.0, 0.8 * (t - SCAN_TIME)))
    assert distance < 0.005
    assert heading < 0.2


def test_notices_a_slide_that_the_wheels_do_not_report():
    """The rover slides along a corridor with its wheels still, so the guess is 5 cm short."""
    distance, _ = worst_error(
        lambda t: (0.5 * max(0.0, t - 1), 0.0, 0.0), wheels_at=still, seconds=2.0,
        walls=fake_room.CORRIDOR)
    assert distance < 0.15


def test_trusts_the_wheels_where_the_scan_shows_nothing():
    """In a bare corridor the scan looks the same however far the rover drives along it."""
    distance, _ = worst_error(
        lambda t: (0.4 * (t - SCAN_TIME), 0.0, 0.0), walls=fake_room.CORRIDOR, boulders=())
    assert distance < 0.02


def test_silent_wheels_are_not_taken_for_still_wheels():
    """The wheel topic drops out in a turn. The gyro must not learn the turn as its own error."""
    odometry = LidarOdometry(fake_room.MOUNT)
    for t in np.arange(0, 3, 0.01):
        odometry.add_gyro(t, 0.8)
        if t < 1:
            odometry.add_wheels(t, 0.0, 0.0, 0.8 * t)
    assert odometry.turned.at(2.99) == pytest.approx(0.8 * 2.99)


def test_an_instant_scan_needs_no_point_times():
    odometry = LidarOdometry(fake_room.MOUNT)
    for start in np.arange(0, 1, SCAN_TIME):
        rover = (0.4 * start, 0.0, 0.0)
        odometry.add_gyro(start, 0.0)
        odometry.add_wheels(start, *rover)
        points, _ = fake_room.scan(lambda t, rover=rover: rover, start)  # an instant scan
        assert odometry.add_scan(start, points) == pytest.approx(rover, abs=0.01)


@pytest.mark.parametrize('no_return', [np.nan, np.inf, -np.inf])
def test_ignores_points_with_no_return(no_return):
    """The Ouster driver marks them as NaN and the simulator as infinity."""
    points, times = fake_room.scan(still, 0.0)
    invalid = np.isnan(points[:, 0])
    assert invalid.any()
    marked = points.copy()
    marked[invalid] = no_return
    with_them, without_them = LidarOdometry(fake_room.MOUNT), LidarOdometry(fake_room.MOUNT)
    for start in (0.0, 0.1, 0.2):
        assert with_them.add_scan(start, marked, times) == without_them.add_scan(
            start, points[~invalid], times[~invalid])


def test_skips_a_scan_with_nothing_to_match():
    odometry = LidarOdometry(fake_room.MOUNT)
    points, times = fake_room.scan(still, 0.0)
    assert odometry.add_scan(0.0, np.full_like(points, np.nan), times) is None
    assert odometry.add_scan(0.1, points, times) is not None
    assert odometry.add_scan(0.1, points, times) is None  # the same scan again
