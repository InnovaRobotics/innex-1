"""A small made-up room for the LiDAR tests: four walls, three boulders and a moving rover."""

import math

from innex_localisation.lidar_odometry import SCAN_TIME
import numpy as np

# Back, front, right and left walls, in metres. Neither is the size of any arena.
ROOM = (-3.0, 5.0, -2.0, 3.5)
CORRIDOR = (-30.0, 30.0, -2.0, 3.5)  # Only the boulders show how far along it the rover is.
BOULDERS = ((2.0, 1.2, 0.3), (-1.0, -1.4, 0.25), (0.7, 0.9, 0.3))  # m: x, y, radius
WALL_HEIGHT = 0.6  # m
COLUMNS = 512  # one turn of the LiDAR in 512x10 mode
BEAMS = np.radians(np.linspace(-20, 20, 64))

MOUNT = np.eye(4)  # The LiDAR on the rover: turned round, like os_lidar, near the front left.
MOUNT[:3, :3] = np.diag([-1.0, -1.0, 1.0])
MOUNT[:3, 3] = 0.6, 0.28, 0.7


def scan(rover_at, start, walls=ROOM, boulders=BOULDERS):
    """
    Return the points of one scan and the time of each, in seconds after start.

    rover_at(t) gives the rover's true x, y and yaw. Each column is seen from where the rover was
    at that moment, so a moving rover smears the scan as a real one does. No return is NaN.
    """
    times = np.arange(COLUMNS) / COLUMNS * SCAN_TIME
    x, y, yaw = np.array([rover_at(start + t) for t in times]).T
    lidar_x = x + np.cos(yaw) * MOUNT[0, 3] - np.sin(yaw) * MOUNT[1, 3]
    lidar_y = y + np.sin(yaw) * MOUNT[0, 3] + np.cos(yaw) * MOUNT[1, 3]
    column_angle = -times / SCAN_TIME * 2 * math.pi  # clockwise, in the LiDAR's own frame
    angle = yaw + math.pi + column_angle
    away_x, away_y = np.cos(angle), np.sin(angle)

    back, front, right, left = walls
    with np.errstate(divide='ignore'):
        flat = np.minimum(np.where(away_x > 0, front - lidar_x, back - lidar_x) / away_x,
                          np.where(away_y > 0, left - lidar_y, right - lidar_y) / away_y)
    for boulder_x, boulder_y, radius in boulders:
        to_x, to_y = boulder_x - lidar_x, boulder_y - lidar_y
        along = to_x * away_x + to_y * away_y
        inside = radius**2 - (to_x**2 + to_y**2 - along**2)
        hit = (inside > 0) & (along > 0)
        flat[hit] = np.minimum(flat[hit], along[hit] - np.sqrt(inside[hit]))

    rise = flat * np.tan(BEAMS)[:, None]
    height = MOUNT[2, 3] + rise
    points = np.stack(np.broadcast_arrays(
        flat * np.cos(column_angle), flat * np.sin(column_angle), rise), axis=2)
    points[(height < 0) | (height > WALL_HEIGHT)] = np.nan
    return points.reshape(-1, 3).astype(np.float32), np.tile(times, len(BEAMS))
