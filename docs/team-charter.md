# Software Team Charter

This working agreement covers how our 2-to-3-person, AI-assisted INNEX-1 software team ships reliable code from PDR to competition without stalling on coursework or drifting out of sync. It pairs with [CONTRIBUTING.md](../CONTRIBUTING.md), [Software interfaces](interfaces.md), and [Set up a coding agent](ai/setup.md).

## How we work

- One active branch and pull request per person. Hold at most one ticket in `In Progress` in Linear at a time; finish it, open a pull request, or move it back to `Todo` before starting another.
- Pre-authorised takeover when coursework hits. Stepping back for deadlines carries zero stigma. Post a one-line note in Discord when your week fills up; any blocking ticket or pull request left untouched for `5` to `7` calendar days can be picked up, finished, and merged by a teammate.
- One 15-minute weekly sync and a flat milestone queue (`PDR -> CDR -> PoL`). No multi-week sprint ceremonies or formal demos: check blockers, pick the next critical-path ticket, and book shared hardware bench time under [Rover safety](safety.md).
- Two-minute live pull request walkthrough before merge. Run `./scripts/verify.sh` locally in Ubuntu 24.04 (`--sim` for URDF, launch, or simulation edits; `--docs` for documentation edits), wait for green CI, and explain your diff live in your own words. You can use any coding agent configured through [Set up a coding agent](ai/setup.md), and you remain responsible for every line you submit (see [CONTRIBUTING.md](../CONTRIBUTING.md#using-ai)).

## Non-negotiable guardrails

- `docs/interfaces.md` is law. Any pull request that changes a topic, frame, QoS profile, Action, or Teensy serial byte updates [Software interfaces](interfaces.md) in the same pull request.
- One owner per package. Each ROS 2 package and firmware target has a single owner so parallel AI-assisted work stays out of merge conflicts; hand off ownership explicitly in Discord before crossing into another package.
- Hard safety red lines. Every pull request obeys [REVIEW.md](../REVIEW.md) and [AGENTS.md](../AGENTS.md): never weaken watchdogs or golden protocol vectors, never subscribe to a magnetometer, never use `KEEP_ALL` QoS on `/cmd_vel`, and never command real motors without a person at the E-stop and a fixed run duration.
