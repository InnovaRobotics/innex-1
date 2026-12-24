"""LiDAR odometry maths, without ROS: match each scan to a map of what the rover has seen."""

import math

import numpy as np
import small_gicp

# Metres, seconds and radians throughout. Poses are 4 x 4 matrices.
SCAN_TIME = 0.1

MIN_HEIGHT = 0.14  # above the ground, to skip small bumps
MAX_HEIGHT = 0.8  # to skip people looking over the walls
MIN_RANGE = 0.8
MAX_RANGE = 10.0
ROVER_BACK, ROVER_FRONT = -0.62, 0.72
ROVER_HALF_WIDTH, ROVER_TOP = 0.44, 1.15
MIN_POINTS = 100

THREADS = 1
POINT_SPACING = 0.1
NEIGHBOURS = 10
PATCH_SIZE = 0.3
PATCH_LIFETIME = 36000  # scans, which is an hour
MAX_ITERATIONS = 20
CONVERGED = 1e-4
UNMATCHED_POINT_COST = 5.6  # the same as a point 15 cm off a flat patch

# How far the guess can drift from the truth in one second (one standard deviation).
SPEED_UNCERTAINTY = 0.2
TURN_UNCERTAINTY = math.radians(2.0)
MIN_SLIDE = 0.01

STILL_AFTER = 0.5
MIN_WHEEL_CHANGE = 1e-4
MAX_BIAS_READINGS = 200


class RunningTotal:
    """A total that grows over time, such as distance driven, and can be read at any moment."""

    def __init__(self):
        self.times, self.totals = [], []

    def add(self, time, total):
        if not self.times or time > self.times[-1]:
            self.times.append(time)
            self.totals.append(total)

    def at(self, time):
        return np.interp(time, self.times, self.totals)

    def between(self, start, end):
        return self.at(end) - self.at(start)

    def covers(self, time):
        return bool(self.times) and self.times[0] <= time

    def forget_before(self, time):
        """Drop old readings, but keep the last one before this time."""
        old = max(0, int(np.searchsorted(self.times, time)) - 1)
        del self.times[:old], self.totals[:old]


class LidarOdometry:
    """Track the rover's position from where it was at the first scan."""

    def __init__(self, base_from_lidar):
        self.lidar_rotation = base_from_lidar[:3, :3].astype(np.float32)
        self.lidar_position = base_from_lidar[:3, 3].astype(np.float32)
        self.map = small_gicp.GaussianVoxelMap(PATCH_SIZE)
        self.map.set_lru(horizon=PATCH_LIFETIME, clear_cycle=100)

        self.gyro_turn = RunningTotal()
        self.gyro_rate = None
        self.gyro_bias = 0.0
        self.bias_readings = 0

        self.wheel_distance = RunningTotal()
        self.wheel_pose = None
        self.wheels_moved_at = 0.0

        self.pose = np.eye(4)
        self.last_scan_time = None
        self.step = np.eye(4)  # movement between the last two scans
        self.step_time = SCAN_TIME
        self.wheel_step = np.zeros(3)  # the part of the step that the wheels reported
        self.slide_speed = np.zeros(3)  # the part that they missed

    def add_gyro(self, time, rate):
        """Add a turn rate about the vertical axis."""
        if self.is_still(time):
            self.bias_readings = min(self.bias_readings + 1, MAX_BIAS_READINGS)
            self.gyro_bias += (rate - self.gyro_bias) / self.bias_readings
        rate -= self.gyro_bias

        if self.gyro_rate is None:
            self.gyro_turn.add(time, 0.0)
        elif time > self.gyro_turn.times[-1]:
            turn = (rate + self.gyro_rate) / 2 * (time - self.gyro_turn.times[-1])
            self.gyro_turn.add(time, self.gyro_turn.totals[-1] + turn)
        self.gyro_rate = rate

    def is_still(self, time):
        """Return whether the wheels say the rover has stopped. Silent wheels do not count."""
        return (self.wheel_pose is not None
                and time - self.wheels_moved_at > STILL_AFTER
                and time - self.wheel_distance.times[-1] < STILL_AFTER)

    def add_wheels(self, time, x, y, yaw):
        """Add a wheel odometry pose. Only the distance driven forwards is used."""
        distance = 0.0
        if self.wheel_pose is None:
            self.wheels_moved_at = time
        else:
            last_x, last_y, last_yaw = self.wheel_pose
            turn = math.remainder(yaw - last_yaw, 2 * math.pi)
            direction = last_yaw + turn / 2
            distance = (self.wheel_distance.totals[-1]
                        + math.cos(direction) * (x - last_x) + math.sin(direction) * (y - last_y))
            if max(abs(x - last_x), abs(y - last_y), abs(turn)) > MIN_WHEEL_CHANGE:
                self.wheels_moved_at = time
        self.wheel_distance.add(time, distance)
        self.wheel_pose = (x, y, yaw)

    def add_scan(self, start, points, point_times=None):
        """
        Match one scan and return the rover's x, y and yaw, or None if the scan was no use.

        points is N x 3, float32, in the LiDAR's frame. point_times is in seconds after start.
        The pose is for the end of the scan, or for its start if there are no point times.
        """
        now = start if point_times is None else start + SCAN_TIME
        if self.last_scan_time is not None and now <= self.last_scan_time:
            return None
        points, kept = self.keep_walls_and_boulders(points)
        if len(points) < MIN_POINTS:
            return None

        is_first_scan = self.last_scan_time is None
        if not is_first_scan:
            self.guess_step(now)
        self.last_scan_time = now
        if point_times is not None:
            time_to_end = (point_times[kept] - SCAN_TIME).astype(np.float32)
            points = self.undo_smear(points, time_to_end)
        cloud, _ = small_gicp.preprocess_points(
            points.astype(np.float64), POINT_SPACING, NEIGHBOURS, THREADS)

        if not is_first_scan:
            new_pose = self.find_pose(cloud)
            self.step = np.linalg.inv(self.pose) @ new_pose
            self.pose = new_pose
            if self.wheel_distance.times:
                self.slide_speed = (self.step[:3, 3] - self.wheel_step) / self.step_time
        self.map.insert(cloud, self.pose)
        self.gyro_turn.forget_before(now - 2 * SCAN_TIME)
        self.wheel_distance.forget_before(now - 2 * SCAN_TIME)
        return x_y_yaw(self.pose)

    def speed(self):
        """Return the forward, sideways and turning speed over the last step."""
        x, y, yaw = x_y_yaw(self.step)
        return x / self.step_time, y / self.step_time, yaw / self.step_time

    def keep_walls_and_boulders(self, points):
        """Return the useful points in the rover's frame, and their indices."""
        # Points with no return are NaN or infinite, and fail these comparisons.
        with np.errstate(invalid='ignore'):
            height = points @ self.lidar_rotation[2] + self.lidar_position[2]
        kept = np.flatnonzero((height > MIN_HEIGHT) & (height < MAX_HEIGHT))
        points = points[kept]
        range_squared = np.einsum('ij,ij->i', points, points)
        in_range = (range_squared > MIN_RANGE**2) & (range_squared < MAX_RANGE**2)
        kept = kept[in_range]
        points = points[in_range] @ self.lidar_rotation.T + self.lidar_position
        x, y, z = points.T
        on_rover = ((x > ROVER_BACK) & (x < ROVER_FRONT)
                    & (np.abs(y) < ROVER_HALF_WIDTH) & (z < ROVER_TOP))
        return points[~on_rover], kept[~on_rover]

    def guess_step(self, now):
        """Guess the movement since the last scan: turn from the gyro, distance from the wheels."""
        step_time = now - self.last_scan_time
        self.step[:3, 3] *= step_time / self.step_time  # used if the wheels are silent
        self.step_time = step_time
        if self.wheel_distance.covers(self.last_scan_time):
            self.wheel_step[0] = self.wheel_distance.between(self.last_scan_time, now)
            self.step[:3, 3] = self.wheel_step
        if self.gyro_turn.covers(self.last_scan_time):
            turn = self.gyro_turn.between(self.last_scan_time, now)
            self.step[:3, :3] = flat_pose(0, 0, turn)[:3, :3]

    def undo_smear(self, points, time_to_end):
        """Move each point to where it would have been seen at the end of the scan."""
        # Looking up the turn at 33 moments and sharing them is much faster than once per point.
        moments = np.linspace(-SCAN_TIME, 0, 33)
        turns = np.zeros(33)
        if self.gyro_turn.times:
            turns = self.gyro_turn.between(self.last_scan_time, self.last_scan_time + moments)
        angle = np.interp(time_to_end, moments, turns).astype(np.float32)
        cos, sin = np.cos(angle), np.sin(angle)
        speed_x, speed_y = (self.step[:2, 3] / self.step_time).astype(np.float32)
        x, y, z = points.T
        return np.stack([cos * x - sin * y + speed_x * time_to_end,
                         sin * x + cos * y + speed_y * time_to_end, z], 1)

    def find_pose(self, cloud):
        """Match the scan. If the rover was sliding, also try a guess where it keeps sliding."""
        cost, pose = self.match(cloud, self.pose @ self.step)
        slide = self.slide_speed * self.step_time
        if np.linalg.norm(slide) > MIN_SLIDE:
            sliding_step = self.step.copy()
            sliding_step[:3, 3] += slide
            sliding_cost, sliding_pose = self.match(cloud, self.pose @ sliding_step)
            if sliding_cost < cost:
                return sliding_pose
        return pose

    def match(self, cloud, guess):
        """
        Move the scan from the guess until it fits the map. Return the cost and the pose.

        Only x, y and yaw can change. Moving away from the guess adds to the cost, so a poor scan
        cannot move the rover further than it could have driven.
        """
        uncertainty = np.array([TURN_UNCERTAINTY, SPEED_UNCERTAINTY, SPEED_UNCERTAINTY])
        guess_weight = np.diag(1 / (uncertainty * self.step_time)**2)
        guess_inverse = np.linalg.inv(guess)
        pose = guess
        for _ in range(MAX_ITERATIONS):
            # small_gicp solves for roll, pitch, yaw, x, y and z. We take its equations (H and b)
            # and solve only the middle three.
            fit = small_gicp.align(
                self.map, cloud, pose, num_threads=THREADS, max_iterations=1)
            x, y, yaw = x_y_yaw(guess_inverse @ pose)
            from_guess = np.array([yaw, x, y])
            turn, x, y = np.linalg.solve(
                fit.H[2:5, 2:5] + guess_weight, -fit.b[2:5] - guess_weight @ from_guess)
            pose = pose @ flat_pose(x, y, turn)
            if max(abs(turn), abs(x), abs(y)) < CONVERGED:
                break
        unmatched_points = cloud.size() - fit.num_inliers
        cost = (fit.error + from_guess @ guess_weight @ from_guess / 2
                + UNMATCHED_POINT_COST * unmatched_points)
        return cost, flat_pose(*x_y_yaw(pose))


def flat_pose(x, y, yaw):
    """Make a 4 x 4 pose on level ground."""
    cos, sin = math.cos(yaw), math.sin(yaw)
    return np.array([[cos, -sin, 0, x], [sin, cos, 0, y], [0, 0, 1, 0], [0, 0, 0, 1]])


def x_y_yaw(pose):
    """Return the x, y and yaw of a 4 x 4 pose."""
    return pose[0, 3], pose[1, 3], math.atan2(pose[1, 0], pose[0, 0])
