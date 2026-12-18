---
name: verify
description: Run the deterministic INNEX-1 verification suite before committing or opening a pull request. Use whenever finishing a code, firmware, launch, URDF, or documentation change.
---

# Verify INNEX-1 changes

Run the repository verification script from the Ubuntu 24.04 ROS 2 Jazzy machine before you commit or open a pull request. Do not claim work is done until you observe raw passing output.

## Commands

1. For every code, firmware, config, or test change, run the fast suite:
   ```bash
   ./scripts/verify.sh
   ```
   This runs `tests/test_repo_rules.py`, `pio test -e native`, `colcon build --base-paths src`, and all fast ROS 2 unit, lint, launch, and MCAP replay tests with an isolated `ROS_DOMAIN_ID`.

2. If your change touches URDF/xacro, Gazebo worlds, bridge configs, launch files, or `src/innex_sim`, run the full headless Gazebo suite:
   ```bash
   ./scripts/verify.sh --sim
   ```

3. If your change touches `docs/`, `README.md`, or `site/`, build the static site:
   ```bash
   ./scripts/verify.sh --docs
   ```

## Hard rules

- Prove behavioural, geometry, or performance claims with executable command output, not prose assertions.
- Paste raw passing command summaries into the `## Testing` section of the pull request.
- Never weaken tests, delete golden protocol vectors, or lengthen watchdog timeouts to make a check pass.
- State clearly what you tested automatically and what still needs a human bench or rover check.
- Before opening a pull request, inspect `git diff origin/main` against `REVIEW.md` and fix blocking issues only.
