"""Pure-Python LiDAR odometry: register each scan to a local Gaussian voxel map."""

import math

import numpy as np
import small_gicp

# Units: metres, seconds, radians. Poses are 4x4 matrices.
SCAN_TIME = 0.1

MIN_HEIGHT = 0.14  # filter ground clutter
MAX_HEIGHT = 0.8  # ignore returns above arena walls
MIN_RANGE = 0.8
MAX_RANGE = 10.0
ROVER_BACK, ROVER_FRONT = -0.62, 0.72
ROVER_HALF_WIDTH, ROVER_TOP = 0.44, 1.15
MIN_POINTS = 100

THREADS = 1
POINT_SPACING = 0.1
NEIGHBOURS = 10
VOXEL_SIZE = 0.3
VOXEL_LIFETIME = 36000  # scans (~1 hour at 10 Hz)
MAX_ITERATIONS = 20
STEP_TOLERANCE = 1e-4
UNMATCHED_POINT_COST = 5.6  # equivalent to a 15 cm residual on a planar voxel

# Prior drift rate (1-sigma per second) for the motion prediction.
SPEED_UNCERTAINTY = 0.2
TURN_UNCERTAINTY = math.radians(2.0)
MIN_SLIP = 0.01

STILL_AFTER = 0.5
MIN_WHEEL_CHANGE = 1e-4
MAX_BIAS_READINGS = 200


class TimeSeries:
    """Cumulative signal over time (e.g. yaw or distance) with linear interpolation."""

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

    def trim_before(self, time):
        """Drop samples before time, keeping the last one at or before it for interpolation."""
        old = max(0, int(np.searchsorted(self.times, time)) - 1)
        del self.times[:old], self.totals[:old]


class LidarOdometry:
    """Estimate the rover pose relative to the first accepted LiDAR scan."""

    def __init__(self, base_from_lidar):
        self.lidar_rotation = base_from_lidar[:3, :3].astype(np.float32)
        self.lidar_position = base_from_lidar[:3, 3].astype(np.float32)
        self.map = small_gicp.GaussianVoxelMap(VOXEL_SIZE)
        self.map.set_lru(horizon=VOXEL_LIFETIME, clear_cycle=100)

        self.gyro_turn = TimeSeries()
        self.gyro_rate = None
        self.gyro_bias = 0.0
        self.bias_readings = 0

        self.wheel_distance = TimeSeries()
        self.wheel_pose = None
        self.wheels_moved_at = 0.0

        self.pose = np.eye(4)
        self.last_scan_time = None
        self.step = np.eye(4)  # relative motion over the previous scan interval
        self.step_time = SCAN_TIME
        self.wheel_step = np.zeros(3)  # wheel-reported translation delta
        self.slip_velocity = np.zeros(3)  # velocity the wheels missed

    def add_gyro(self, time, rate):
        """Integrate a yaw-rate measurement (rad/s)."""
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
        """Return True when recent wheel odometry shows the rover is stationary."""
        return (self.wheel_pose is not None
                and time - self.wheels_moved_at > STILL_AFTER
                and time - self.wheel_distance.times[-1] < STILL_AFTER)

    def add_wheels(self, time, x, y, yaw):
        """Record a wheel odometry pose, integrating only signed forward travel."""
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
        Register one scan and return (x, y, yaw), or None if rejected.

        points is Nx3 float32 in the LiDAR frame. point_times are offsets in seconds from start.
        Returns the pose at scan end when point_times is given, otherwise at scan start.
        """
        now = start if point_times is None else start + SCAN_TIME
        if self.last_scan_time is not None and now <= self.last_scan_time:
            return None
        points, kept = self.filter_points(points)
        if len(points) < MIN_POINTS:
            return None

        is_first_scan = self.last_scan_time is None
        if not is_first_scan:
            self.predict_step(now)
        self.last_scan_time = now
        if point_times is not None:
            time_to_end = (point_times[kept] - SCAN_TIME).astype(np.float32)
            points = self.deskew(points, time_to_end)
        cloud, _ = small_gicp.preprocess_points(
            points.astype(np.float64), POINT_SPACING, NEIGHBOURS, THREADS)

        if not is_first_scan:
            new_pose = self.estimate_pose(cloud)
            self.step = np.linalg.inv(self.pose) @ new_pose
            self.pose = new_pose
            if self.wheel_distance.times:
                self.slip_velocity = (self.step[:3, 3] - self.wheel_step) / self.step_time
        self.map.insert(cloud, self.pose)
        self.gyro_turn.trim_before(now - 2 * SCAN_TIME)
        self.wheel_distance.trim_before(now - 2 * SCAN_TIME)
        return pose_to_xy_yaw(self.pose)

    def speed(self):
        """Return (vx, vy, wz) in the rover frame over the last scan interval."""
        x, y, yaw = pose_to_xy_yaw(self.step)
        return x / self.step_time, y / self.step_time, yaw / self.step_time

    def filter_points(self, points):
        """Filter points by height, range, and rover box; return base_link points and indices."""
        # Invalid returns (NaN/Inf) evaluate False in range/height comparisons.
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

    def predict_step(self, now):
        """Predict the scan-to-scan delta using gyro yaw and wheel travel."""
        step_time = now - self.last_scan_time
        self.step[:3, 3] *= step_time / self.step_time  # fallback when wheels are unavailable
        self.step_time = step_time
        if self.wheel_distance.covers(self.last_scan_time):
            self.wheel_step[0] = self.wheel_distance.between(self.last_scan_time, now)
            self.step[:3, 3] = self.wheel_step
        if self.gyro_turn.covers(self.last_scan_time):
            turn = self.gyro_turn.between(self.last_scan_time, now)
            self.step[:3, :3] = xy_yaw_to_pose(0, 0, turn)[:3, :3]

    def deskew(self, points, time_to_end):
        """Transform points to the scan-end frame using gyro yaw and last linear velocity."""
        # Sample yaw at 33 timestamps and interpolate (faster than per-point lookup).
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

    def estimate_pose(self, cloud):
        """Align the scan to the map, also testing a slip-compensated prior when slipping."""
        cost, pose = self.align(cloud, self.pose @ self.step)
        slip = self.slip_velocity * self.step_time
        if np.linalg.norm(slip) > MIN_SLIP:
            slipping_step = self.step.copy()
            slipping_step[:3, 3] += slip
            slipping_cost, slipping_pose = self.align(cloud, self.pose @ slipping_step)
            if slipping_cost < cost:
                return slipping_pose
        return pose

    def align(self, cloud, guess):
        """
        Align the scan to the map from guess, allowing only x, y and yaw to change.

        Returns (cost, pose). Moving away from guess adds a penalty based on the motion prior.
        """
        uncertainty = np.array([TURN_UNCERTAINTY, SPEED_UNCERTAINTY, SPEED_UNCERTAINTY])
        guess_weight = np.diag(1 / (uncertainty * self.step_time)**2)
        guess_inverse = np.linalg.inv(guess)
        pose = guess
        for _ in range(MAX_ITERATIONS):
            # small_gicp emits the 6-DoF Hessian H and gradient b ordered [rx, ry, rz, tx, ty, tz];
            # solve only the planar (yaw, x, y) block.
            fit = small_gicp.align(
                self.map, cloud, pose, num_threads=THREADS, max_iterations=1)
            x, y, yaw = pose_to_xy_yaw(guess_inverse @ pose)
            from_guess = np.array([yaw, x, y])
            turn, x, y = np.linalg.solve(
                fit.H[2:5, 2:5] + guess_weight, -fit.b[2:5] - guess_weight @ from_guess)
            pose = pose @ xy_yaw_to_pose(x, y, turn)
            if max(abs(turn), abs(x), abs(y)) < STEP_TOLERANCE:
                break
        unmatched_points = cloud.size() - fit.num_inliers
        cost = (fit.error + from_guess @ guess_weight @ from_guess / 2
                + UNMATCHED_POINT_COST * unmatched_points)
        return cost, xy_yaw_to_pose(*pose_to_xy_yaw(pose))


def xy_yaw_to_pose(x, y, yaw):
    """Build a 4x4 planar pose matrix."""
    cos, sin = math.cos(yaw), math.sin(yaw)
    return np.array([[cos, -sin, 0, x], [sin, cos, 0, y], [0, 0, 1, 0], [0, 0, 0, 1]])


def pose_to_xy_yaw(pose):
    """Extract (x, y, yaw) from a 4x4 pose matrix."""
    return pose[0, 3], pose[1, 3], math.atan2(pose[1, 0], pose[0, 0])
