# Worked examples from `docs/system/localisation.md`

These extracts come from the approved teaching page [`docs/system/localisation.md`](../../../../docs/system/localisation.md). They show the house voice, concrete numbers, plain explanations before names and figure integration.

## 1. Opening from a real need, with plain words before jargon

> Before the rover can steer past a boulder or back up to the berm, its software needs two numbers: where the rover sits on the arena floor, and which way it faces. Together, that position and heading are the rover's **pose**. No single sensor gives a good pose for a whole run on sand, so localisation combines four: the wheel encoders, a gyroscope, the LiDAR and a camera.

What works: starts from what the rover has to do (steer past a boulder, back up to the berm), gives the two numbers in plain words, then names **pose** in bold.

## 2. Saying it outright and naming the method in plain words

> Say the wheels spin in loose sand and the rover stays where it is. The encoders report that it drove forward. The LiDAR measures the same distance to the walls as before, which shows that it didn't move.
>
> This is the idea behind **LiDAR odometry**: compare each new scan with the earlier ones, and work out how far the rover moved from how the walls and boulders shifted. `lidar_odometry_node` does this 10 times a second, once for each turn of the Ouster.

Later, when naming **VGICP**, each word in the acronym gets one plain bullet:

- Iterative closest point: match each scan point to the nearest part of the map, move the scan to bring the pairs closer together, and repeat until it stops improving.
- Generalised: match each point to a small flat patch of wall instead of a single point. Two scans hit different spots on the same wall. Matching point to point would shift the scan along the wall to line up those spots, even if the rover hadn't moved.
- Voxelised: divide the map into 0.3 m cubes, called voxels, and store one patch for each cube. Finding the nearest patch is then quick enough to do 10 times a second.

## 3. Explaining what a figure shows and what caused it

> ![Two views from above. Under First guess, the rover and its scan are turned by the same angle, so the scan points cross the walls in the map. Under After matching, the points lie on the walls and the boulder.](../../../../docs/images/scan-matching.svg)
> *The lines are the walls and boulder in the map. The dots are the new scan. The error in the guess is drawn larger than usual.*
>
> The guess is never exact, because the wheels slip and the gyroscope has a small error. On the left, it has the rover turned 7 degrees from its real heading and a little out of place. The LiDAR measures every point from the rover, so the whole scan is drawn with the same 7 degree error, and its points sit at an angle to the walls. The walls haven't moved, so that angle is the error in the guess.

What works: states what the marks are (lines = map, dots = scan), why the points sit at an angle (same 7 degree error in the guess), and what changes it (turning and moving the scan until the points lie on the walls).

## 4. Letting the single-frame instinct fail before introducing `map` and `odom`

> A **coordinate frame** is an origin and a set of axes to measure positions from. Using one frame for everything causes a problem when the tag comes into view. Suppose the rover drives 3 m across the obstacle zone and picks up 25 cm of sideways drift on loose sand. Halfway past a boulder, the front camera detects the tag and shifts the arena position 25 cm sideways in one update.
>
> With a single frame, the rover's position moves 25 cm off its path in an instant. The path follower corrects this with a sharp turn, which can steer the rover into the boulder. Ignoring the tag avoids the jump, but then the route to the berm is planned from a position that's 25 cm wrong.
>
> The answer is to keep two positions, one for steering and one for planning. Each is measured in its own frame, and ROS has standard names for them ([REP 105](https://www.ros.org/reps/rep-0105.html)). The frame fixed to the rover is called `base_link`.

What works: concrete 3 m drive and 25 cm drift, shows both ways a single frame breaks, then presents `odom` and `map` as the fix.
