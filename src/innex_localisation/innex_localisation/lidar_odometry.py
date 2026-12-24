"""
Work out how the rover moved by matching LiDAR scans to a map of what it has seen.

There is no ROS in this file, so the maths can be tested on its own. lidar_odometry_node.py uses
it on the rover.

For each scan:

1. Guess where the rover is now: turn from the gyro, distance from the wheels.
2. Undo the smear from the rover moving while the LiDAR took 0.1 s to turn.
3. Slide the scan over the map until it fits, without straying further from the guess than the
   gyro and wheels can be wrong.
4. Add the scan to the map.

The map holds small surface patches, and each point is matched to a patch (VGICP, from small_gicp).
A point on a flat wall can slide along its patch at no cost. Matching single points to single
points, as KISS-ICP does, pulls newly seen wall back to the edge of the wall already mapped. That
turned the rover's heading back whenever it began to spin.

Positions are in metres and angles in radians. Poses are 4 x 4 matrices.
"""

import math

import numpy as np
import small_gicp

SCAN_TIME = 0.1  # s. One turn of the LiDAR at 10 Hz (512x10 mode).

# Which points to use. Heights are above the ground under the rover.
FLOOR = 0.14  # m. Leaves out the ground and its small bumps, which cannot fix x, y or heading.
CEILING = 0.8  # m. Leaves out people looking over the walls. Simulated walls are up to 0.6 m.
NEAR = 0.8  # m from the LiDAR. Leaves out the rover itself and dust at the lens.
FAR = 10.0  # m from the LiDAR. Longer than any view inside the walls.
ROVER_BACK, ROVER_FRONT = -0.62, 0.72  # m from base_link. Points inside this box are the rover.
ROVER_HALF_WIDTH, ROVER_TOP = 0.44, 1.15  # m from base_link.
MIN_POINTS = 100  # A scan with fewer points than this cannot fix a position.

# How to match them.
THREADS = 1  # One core keeps up, and only one was tested.
POINT_SPACING = 0.1  # m, after thinning. 0.13 m lost the rover in heavy dust.
NEIGHBOURS = 10  # Points used to find which way the surface at each point faces.
PATCH_SIZE = 0.3  # m. 0.2 and 0.4 m did about as well.
KEEP_PATCHES_FOR = 36000  # scans, an hour. small_gicp's own default forgets after 10 s.
MAX_STEPS = 20  # A match settles in a few steps. This only stops one that never does.
SETTLED = 1e-4  # m and rad. A step smaller than this no longer matters.
# What one point with no patch near it adds to the cost of a match. A point 15 cm off a flat patch
# costs the same.
STRAY_COST = 5.6

# How wrong the guess can be, as one standard deviation for each second since the last scan.
SPEED_DOUBT = 0.2  # m/s. Half the top speed, for wheels that spin on the spot.
TURN_DOUBT = math.radians(2.0)  # rad/s. A gyro at the edge of its data sheet.
MIN_SLIDE = 0.01  # m. A shorter slide than this is not worth a second match.

# When to trust the gyro's reading as its own error.
STILL_AFTER = 0.5  # s. The rover has stopped rocking this long after its wheels stop.
WHEELS_MOVED = 1e-4  # m or rad between two readings. Smaller changes are rounding.
OFFSET_READINGS = 200  # Average over this many gyro readings, about 2 s.


class Track:
    """A running total against time: radians turned, or metres driven."""

    def __init__(self):
        self.times, self.totals = [], []

    def add(self, time, total):
        if not self.times or time > self.times[-1]:
            self.times.append(time)
            self.totals.append(total)

    def at(self, time):
        return np.interp(time, self.times, self.totals)

    def covers(self, time):
        return bool(self.times) and self.times[0] <= time

    def forget_before(self, time):
        """Drop old readings, but keep the last one before this time."""
        old = max(0, int(np.searchsorted(self.times, time)) - 1)
        del self.times[:old], self.totals[:old]


class LidarOdometry:
    """Track the rover from where it was at the first scan."""

    def __init__(self, base_from_lidar):
        self.lidar_rotation = base_from_lidar[:3, :3].astype(np.float32)
        self.lidar_position = base_from_lidar[:3, 3].astype(np.float32)
        self.map = small_gicp.GaussianVoxelMap(PATCH_SIZE)
        self.map.set_lru(horizon=KEEP_PATCHES_FOR, clear_cycle=100)

        self.turned, self.driven = Track(), Track()
        self.gyro_rate = None  # last reading, rad/s, with the offset taken off
        self.gyro_offset = 0.0  # what the gyro reads when the rover is still, rad/s
        self.offset_readings = 0
        self.wheel_pose = None  # last reading: x, y, yaw
        self.wheels_moved_at = 0.0

        self.last_time = None  # when the rover was at self.pose
        self.pose = np.eye(4)
        self.step = np.eye(4)  # movement between the last two scans
        self.gap = SCAN_TIME  # seconds between the last two scans
        self.wheel_step = np.zeros(3)  # the part of the step that the wheels reported
        self.slide_speed = np.zeros(3)  # the part they did not, in m/s

    def add_gyro(self, time, rate):
        """Take a turn rate about the vertical axis, in rad/s."""
        # Silent wheels may be turning, so only a recent reading counts as standing still.
        if (self.wheel_pose is not None and time - self.wheels_moved_at > STILL_AFTER
                and time - self.driven.times[-1] < STILL_AFTER):
            # The rover is still, so whatever the gyro reads is its offset.
            self.offset_readings = min(self.offset_readings + 1, OFFSET_READINGS)
            self.gyro_offset += (rate - self.gyro_offset) / self.offset_readings
        rate -= self.gyro_offset
        if self.gyro_rate is None:
            self.turned.add(time, 0.0)
        elif time > self.turned.times[-1]:
            turn = (rate + self.gyro_rate) / 2 * (time - self.turned.times[-1])
            self.turned.add(time, self.turned.totals[-1] + turn)
        self.gyro_rate = rate

    def add_wheels(self, time, x, y, yaw):
        """Take a wheel odometry pose. Only the forward distance between poses is used."""
        driven = 0.0
        if self.wheel_pose is None:
            self.wheels_moved_at = time
        else:
            x0, y0, yaw0 = self.wheel_pose
            turn = math.remainder(yaw - yaw0, 2 * math.pi)
            middle = yaw0 + turn / 2
            driven = (self.driven.totals[-1]
                      + math.cos(middle) * (x - x0) + math.sin(middle) * (y - y0))
            if max(abs(x - x0), abs(y - y0), abs(turn)) > WHEELS_MOVED:
                self.wheels_moved_at = time
        self.driven.add(time, driven)
        self.wheel_pose = (x, y, yaw)

    def add_scan(self, start, xyz, point_times=None):
        """
        Match one scan. Return the rover's x, y and yaw, or None if the scan was no use.

        xyz is N x 3, float32, in the LiDAR's frame. point_times is when each point was measured,
        in seconds after start. With point times, the pose is for the end of the scan. Without
        them, the scan is taken as instant and the pose is for the start.
        """
        now = start if point_times is None else start + SCAN_TIME
        if self.last_time is not None and now <= self.last_time:
            return None
        points, kept = self.keep_useful(xyz)
        if len(points) < MIN_POINTS:
            return None

        first = self.last_time is None
        if not first:
            self.guess_step(now)
        self.last_time = now
        if point_times is not None:
            before_end = (point_times[kept] - SCAN_TIME).astype(np.float32)
            points = self.undo_smear(points, before_end)
        cloud, _ = small_gicp.preprocess_points(
            points.astype(np.float64), POINT_SPACING, NEIGHBOURS, THREADS)

        if not first:
            new_pose = self.find_pose(cloud)
            self.step = np.linalg.inv(self.pose) @ new_pose
            self.pose = new_pose
            if self.driven.times:
                self.slide_speed = (self.step[:3, 3] - self.wheel_step) / self.gap
        self.map.insert(cloud, self.pose)
        self.turned.forget_before(now - 2 * SCAN_TIME)
        self.driven.forget_before(now - 2 * SCAN_TIME)
        return x_y_yaw(self.pose)

    def keep_useful(self, xyz):
        """Keep walls and boulders. Return the points in the rover's frame, and their indices."""
        # Height first, because it removes most points before any more work is done. A point with
        # no return is NaN from the Ouster driver and infinity from the simulator. Both fail here.
        with np.errstate(invalid='ignore'):
            height = xyz @ self.lidar_rotation[2] + self.lidar_position[2]
        kept = np.flatnonzero((height > FLOOR) & (height < CEILING))
        points = xyz[kept]
        range_squared = np.einsum('ij,ij->i', points, points)
        in_range = (range_squared > NEAR**2) & (range_squared < FAR**2)
        kept = kept[in_range]
        points = points[in_range] @ self.lidar_rotation.T + self.lidar_position
        x, y, z = points.T
        on_rover = ((x > ROVER_BACK) & (x < ROVER_FRONT)
                    & (np.abs(y) < ROVER_HALF_WIDTH) & (z < ROVER_TOP))
        return points[~on_rover], kept[~on_rover]

    def guess_step(self, now):
        """Guess the movement since the last scan: turn from the gyro, distance from the wheels."""
        gap = now - self.last_time
        self.step[:3, 3] *= gap / self.gap  # with no wheel data, assume the speed has not changed
        self.gap = gap
        if self.driven.covers(self.last_time):
            self.wheel_step[0] = self.driven.at(now) - self.driven.at(self.last_time)
            self.step[:3, 3] = self.wheel_step
        if self.turned.covers(self.last_time):
            turn = self.turned.at(now) - self.turned.at(self.last_time)
            self.step[:3, :3] = flat_pose(0, 0, turn)[:3, :3]

    def undo_smear(self, points, before_end):
        """
        Move each point to where it would have been seen at the end of the scan.

        before_end is the time from the end of the scan to each point, so it is never positive.
        """
        # Look the turn up at 33 moments (every 3 ms), then share those between all the points.
        moments = np.linspace(-SCAN_TIME, 0, 33)
        turned = np.zeros(33)
        if self.turned.times:
            turned = self.turned.at(self.last_time + moments) - self.turned.at(self.last_time)
        angle = np.interp(before_end, moments, turned).astype(np.float32)
        cos, sin = np.cos(angle), np.sin(angle)
        speed_x, speed_y = (self.step[:2, 3] / self.gap).astype(np.float32)
        x, y, z = points.T
        return np.stack([cos * x - sin * y + speed_x * before_end,
                         sin * x + cos * y + speed_y * before_end, z], 1)

    def find_pose(self, cloud):
        """Match the scan from the guess and, if the rover was sliding, from a second one."""
        cost, pose = self.match(cloud, self.pose @ self.step)
        slide = self.slide_speed * self.gap
        if np.linalg.norm(slide) > MIN_SLIDE:
            # Boulders and loose sand can push the rover in ways the wheels do not report. Since
            # the last scan the slide has either stopped, which is the match above, or carried on.
            still_sliding = self.step.copy()
            still_sliding[:3, 3] += slide
            other_cost, other_pose = self.match(cloud, self.pose @ still_sliding)
            if other_cost < cost:
                return other_pose
        return pose

    def match(self, cloud, guess):
        """
        Move the scan from the guess to where it fits the map. Return the cost and the pose.

        This is Gauss-Newton for heading, x and y only. Left free to tilt, the matcher sometimes
        leaned the rover by 30 degrees and jumped 15 to 30 cm in one scan. Leaving the guess has a
        cost too. Without it, a scan that sees one direction poorly could slide the rover 30 cm in
        0.1 s, when it can only drive 4 cm.
        """
        doubt = np.array([TURN_DOUBT, SPEED_DOUBT, SPEED_DOUBT]) * self.gap
        hold = np.diag(1 / doubt**2)
        guess_inverse = np.linalg.inv(guess)
        pose = guess
        for _ in range(MAX_STEPS):
            # One step of small_gicp's own solver, only for its equations (H and b) at this pose.
            # Its six unknowns are the turns about x, y and z, then x, y and z. We solve 2 to 4.
            fit = small_gicp.align(
                self.map, cloud, pose, num_threads=THREADS, max_iterations=1)
            x, y, yaw = x_y_yaw(guess_inverse @ pose)
            moved = np.array([yaw, x, y])
            turn, x, y = np.linalg.solve(fit.H[2:5, 2:5] + hold, -fit.b[2:5] - hold @ moved)
            pose = pose @ flat_pose(x, y, turn)
            if max(abs(turn), abs(x), abs(y)) < SETTLED:
                break
        strays = cloud.size() - fit.num_inliers
        cost = fit.error + moved @ hold @ moved / 2 + STRAY_COST * strays
        return cost, flat_pose(*x_y_yaw(pose))


def flat_pose(x, y, yaw):
    """Make a 4 x 4 pose on level ground."""
    cos, sin = math.cos(yaw), math.sin(yaw)
    return np.array([[cos, -sin, 0, x], [sin, cos, 0, y], [0, 0, 1, 0], [0, 0, 0, 1]])


def x_y_yaw(pose):
    """Return the parts of a 4 x 4 pose that matter on level ground."""
    return pose[0, 3], pose[1, 3], math.atan2(pose[1, 0], pose[0, 0])
