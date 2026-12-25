# Navigation and mission

During an autonomous run, the rover has to cross a field of random boulders and craters, dig sand, drive back to the berm and dump. Navigation picks a clear path and steers along it with `/cmd_vel` commands. A mission loop decides which step comes next and when to stop.

`src/innex_navigation` holds no nodes. This page explains the ideas and competition constraints that a navigation and mission stack for INNEX-1 must handle, not running code.

## Costmap inflation

Judges place boulders and craters at random before each round, and competition rules forbid pre-programmed paths across the arena. A planner therefore builds a live **costmap**: a 2D grid over the floor where each square stores a cost for placing the rover's centre there.

If a planner treated the rover as a single point and routed 5 cm past a boulder, the tyres would clip the rock for a 30-point penalty. Costmaps avoid this through **inflation**, which wraps each boulder in two bands around its centre.

![Seen from above, a boulder with two rings round it. The rover is a rectangle on a path. Its centre stays outside the inner ring, which is half the rover wide, so its side clears the boulder.](../images/costmap-inflation.svg)
*The hatched inner ring marks places where any heading hits the boulder. The dashed outer ring costs more to drive through, so the path of the rover's centre curves below it.*

INNEX-1 is `0.80 m` wide across the outside of the tyres (`0.675 m` between wheel centres) and `1.37 m` long from the rear tyres to the front of the bucket ladder. Half its width is `0.40 m`.

If the rover's centre enters the hatched inner ring (closer than `0.40 m` to the boulder), some part of the rover hits the rock whichever way it faces. That band is always blocked.

Further out, between half the width and half the length, whether the rover hits depends on the way it faces, because it's longer than it is wide. There the planner checks the rover's full rectangular outline against the boulder.

The dashed outer ring gives those nearby squares a higher cost than open sand. That nudges routes into wide lanes when room allows, while still letting the rover slip through tighter gaps when it fits. As the rover drives and uncovers hidden craters, the costmap updates live and the planner picks a fresh route.

## Driving directions

INNEX-1 is asymmetric front to back. The bucket ladder extends `0.15 m` ahead of the chassis, and the dump chute empties from the rear. The rover must enter the excavation zone forwards to dig, and back up to the berm (`1.5 m × 0.9 m`) to dump.

Turning 180 degrees on the spot twice per cycle drags the outer paddle tyres sideways across loose sand. That wastes energy and adds wheel slip to odometry ([Skid-steer kinematics](teleop-and-control.md#skid-steer-kinematics)). Driving forwards to dig and reversing back to the berm avoids both spot turns.

A planner built for this layout uses the rover's rectangular outline and shortest smooth paths that mix forward and reverse driving. Those paths are called **Reeds-Shepp curves**. Reversing across obstacles also depends on the rear OAK-D Pro camera to detect boulders and craters behind the rover.

## Mission cycle

One autonomous run repeats a loop between the excavation zone and the construction zone.

![The arena from above. The rover drives from the start zone, round boulders and craters, to the excavation zone at the far end. It digs, drives back to the construction zone and dumps on the berm. The next cycle starts from the berm.](../images/mission-cycle.svg)
*The solid arrow shows the rover driving out around boulders and craters to dig. The dashed arrow shows it driving back to dump on the hatched berm.*

Under the provisional 4 November organiser clarification, run time `T` in both berm scoring formulas (`4.4 * V / (T * m)` and `1.5 * V / (T * E)`) is the elapsed time when the team ends the run. Full autonomy (600 points) requires at least two complete cycles with a scoring berm. Because total energy `E` only rises with time, stopping cleanly after two fast cycles can score higher than starting a slow third pass.

Before moving in autonomy, a mission controller must confirm that odometry and arena poses are arriving at rate and that the `map -> odom -> base_link` transform chain is fresh. It also checks that the beacon tag was detected recently (because covariance doesn't grow while the tag is out of view) and that no E-stop is latched.

During a run, loose sand or sensor shadows can stall progress. Any recovery (such as clearing stale marks around the rover, backing up briefly, or pausing for a fresh scan) needs strict retry and time limits. Once those limits run out, the rover stops and reports failure.

## Hands-free boundaries

Competition rules define the exact point where manual control must stop for each autonomy tier (excavation, dump, travel and full autonomy). See [Autonomy conditions](../rules.md#autonomy-conditions) and [Hands-free rules](../rules.md#hands-free-rules). Past that boundary, the operator laptop must send zero commands, pose updates or obstacle edits.

## Further reading

- [Perception and sensor interfaces](../interfaces/perception.md#limits-and-gaps) and [Competition rules: Autonomy penalties](../rules.md#autonomy-penalties)
- [Nav2 Jazzy documentation](https://docs.nav2.org/)
- [Nav2 Smac Planner](https://docs.nav2.org/configuration/packages/configuring-smac-planner.html) and [Regulated Pure Pursuit](https://docs.nav2.org/configuration/packages/configuring-regulated-pure-pursuit.html)

Autonomy track: Previous [Localisation](localisation.md)