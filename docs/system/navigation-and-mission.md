# Navigation and mission

Knowing where the rover sits and where obstacles lie does not move the wheels on its own. Navigation converts a target zone into a collision-free path around hazards and follows it with `/cmd_vel` commands, while the mission layer sequences the excavation cycle, coordinates automated digging and dumping, and stops cleanly when time runs short or a step fails.

Keeping hazard detection in [Perception](perception.md), pose estimation in [Localisation](localisation.md) and motor watchdogs in [Teleop and rover control](teleop-and-control.md) allows route planning and mission logic to be tested independently in [`innex_sim`](../../src/innex_sim/README.md).

**Status:** Agreed design (Nav2 configuration and `mission_executive` state machine are specified in [Chunk 4 of Software interfaces](../interfaces.md#chunk-4-navigation-and-mission-executive)).

## Costmap inflation

Judges place boulders and craters at random before every round, and the rules forbid pre-programmed "point and traverse" paths. Navigation therefore plans on a live **costmap**: a 2D grid over the arena floor where each cell stores the cost of placing `base_link` on that square.

If a planner treated `base_link` as a zero-width point and routed 5 cm past a boulder cell, INNEX-1's 0.675 m track width and 1.21 m length would drive all three side wheels straight over the rock for a 30-point penalty. Costmaps prevent body collisions through **inflation**, surrounding every lethal obstacle cell with outward rings of decreasing cost:

```text
   10  40  40  40  10
   40  99  99  99  40
   40  99 [XX] 99  40   <- lethal boulder (XX), inscribed ring (99), buffer (40, 10)
   40  99  99  99  40
   10  40  40  40  10
```

Any cell closer than the rover's inscribed half-width (~0.34 m) receives an impassable cost (`99`), preventing the chassis from touching the rock at any heading. Cells slightly farther out receive a gradually decreasing buffer cost (`40`, `10`) that guides routes through open lanes where space allows, while still permitting footprint-checked paths through narrow gaps. As the rover moves forward and uncovers a crater behind a boulder, perception updates the `[XX]` cells and the planner recalculates the lowest-cost route.

## Driving directions

INNEX-1 is asymmetric front to back: the bucket ladder extends 15 cm ahead of the front chassis, while the dump chute empties from the lower rear. The rover therefore enters the excavation zone forwards to dig, and approaches the berm target area (1.5 m × 0.9 m) backwards to dump.

That layout creates a clear trajectory trade-off on the return crossing. Turning 180 degrees on the spot twice per cycle drags the outer tyres sideways across loose sand, burning energy and adding odometry slip (see [Skid-steer kinematics](teleop-and-control.md#skid-steer-kinematics)).

Driving forwards to excavate and reversing across the obstacle zone to the berm eliminates both spot turns. Nav2's `SmacPlannerHybrid` supports this using **Reeds-Shepp curves** (shortest smooth forward-and-reverse paths for vehicles with a turning radius), paired with the rear OAK-D Pro camera for obstacle detection.

## Mission cycle

The mission executive steps through the excavation cycle shown in the diagram, publishing its active stage and transition reason over read-only telemetry to Foxglove.

```mermaid
flowchart TD
    localise["Localise in start zone"] --> travel1["Travel to excavation zone"]
    travel1 --> dig["Dig sand"]
    dig --> travel2["Return to construction zone"]
    travel2 --> dump["Align and dump"]
    dump --> decide{"Time and energy favour another cycle?"}
    decide -->|yes| travel1
    decide -->|no| stop["Stop safely"]
```

Notice the decision step at the bottom of the loop. Under the provisional 4 November organiser clarification, the time `T` in both berm scoring formulas (`4.4 * V / (T * m)` and `1.5 * V / (T * E)`) is the actual run duration when the team ends the run, and full autonomy (600 points) requires at least two complete cycles with a scoring berm. Because total energy `E` only increases over time, stopping cleanly after two fast cycles can score higher than continuing into a slow third pass.

## Readiness and recovery

Before starting an autonomous run, `mission_executive` verifies readiness once: `/odometry/local`, `/odometry/global`, and `/ouster/imu` are arriving at rate, the `map -> odom -> base_link` transform chain is fresh, pose covariance sits within threshold, the tag was seen recently, and camera and LiDAR topics are active. The covariance does not show the age of the last sighting, and `/odometry/local` and the full transform chain are [not published yet](../interfaces.md#architecture-and-transform-ownership). Refusing to start when a check fails prevents missing transforms or silent sensors from masquerading as path-planning defects.

During a run, loose sand or sensor shadows can still stall progress. A **recovery** is a short fallback action (clearing stale costmap cells locally around a blocked pose with Nav2's `ClearCostmapAroundPose` without wiping valid craters elsewhere, backing up 0.4 m, or pausing for a fresh scan) bounded by strict retry and time limits. Reaching those limits stops all motors and reports `FAILED` on `/mission/stage` so the operator can announce failure and resume manual control without draining the battery in a rut.

## Hands-free boundaries

Competition rules define the exact physical boundary where manual control must stop for each autonomy tier (excavation, dump, travel, and full autonomy); see [Autonomy conditions](../rules.md#autonomy-conditions) and [Hands-free rules](../rules.md#hands-free-rules). Beyond that boundary, mission control sends zero commands, pose updates, or obstacle edits.

## Further reading

- [Software interfaces: Chunk 4 (Navigation and mission)](../interfaces.md#chunk-4-navigation-and-mission-executive) and [Competition rules](../rules.md#autonomy-penalties)
- [Nav2 Jazzy documentation](https://docs.nav2.org/)
- [Nav2 Smac Planner](https://docs.nav2.org/configuration/packages/configuring-smac-planner.html) and [Regulated Pure Pursuit](https://docs.nav2.org/configuration/packages/configuring-regulated-pure-pursuit.html)

Autonomy track: Previous [Localisation](localisation.md)
