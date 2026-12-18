# Agents

## Before you change anything

1. Read the official documentation for the exact version you use. Cite it.
2. If the documentation does not answer the question, search upstream issues and forums with Exa (`web_search_exa` and `web_fetch_exa`).
3. State what you confirmed and what you could not confirm.
4. State what done means for the task before you start.
5. Done includes `./scripts/verify.sh` (`--sim` for URDF, launch, or sim changes; `--docs` for doc changes) and executable evidence for every behavioural, geometry, or performance claim.

## Versions

- Ubuntu 24.04, ROS 2 Jazzy, Python 3.12.
- Gazebo Harmonic. The command is `gz`, not `ign`.
- Jetson: JetPack 7.2.1, Jetson Linux R39.2.1.

Do not use answers written for Humble, Fortress or JetPack 6.

## Architecture map

Read the matching reference before changing packages, topics, frames, or launch files, and update the same doc in the pull request when a contract changes:

- [docs/system-design.md](docs/system-design.md): hardware layout, subsystem loop, and coordinate frames.
- [docs/interfaces.md](docs/interfaces.md): ROS 2 topics, QoS profiles, Actions, Teensy protocol, failure modes, and open hardware sign-offs.
- [docs/rules.md](docs/rules.md) and [docs/safety.md](docs/safety.md): competition constraints, banned sensors, E-stop, and run safety.
- [docs/jetson.md](docs/jetson.md): SSH routes, 25 W power rule, and competition router setup.
- [REVIEW.md](REVIEW.md): blocking safety, competition, ROS 2, and firmware review rules.

## Engineering and communication

- Use the repo skills in `.agents/skills/` (`ros2-engineering-skills`, `verify`, `walkthrough`, `teaching-prose`, and `technical-docs`).
- Keep changes minimal and direct. Prefer deleting wrappers and using built-in ROS 2 primitives over adding custom glue code.
- Keep launch files flat with independent boolean toggles and no startup readiness orchestrators. Reserve `on_exit="shutdown"` strictly for safety-critical drive stop paths (`cmd_vel_watchdog`, `innex_drive_bridge`).
- Write standard node launch files in XML (`*.launch.xml`) with `ament_xmllint` checks instead of Python unless a launch genuinely requires the Python API.
- Never weaken tests, delete golden protocol vectors, or lengthen watchdog timeouts to make a check pass.
- For multi-file changes, build and test commit by commit and walk through code one file at a time in plain, connected British English prose instead of walls of bullet points.

## Jetson

- Deploy a known commit to the Jetson.
- Do not edit code on the Jetson. Do not install packages on it.
- Keep the Jetson in 25 W mode.
- Do not select MAXN SUPER (`nvpmodel -m 2`).
- Do not upgrade or unhold `nvidia-l4t-*` packages.
- Do not install firmware capsules.
- Flash the Jetson or the Teensy only when a person asks and is present.

## Motors and actuators

You can send velocity commands to the real rover only when all of these are true:

1. A person is present with the E-stop in reach.
2. The rover is on blocks with its wheels off the ground, or the test area is clear.
3. The run has a fixed duration. Ask for it. If nobody gives one, use 5 seconds.

During a run:

- Resend commands faster than the rover-side timeout.
- Never send one command and leave it running.
- Send a zero command when the run ends.
- Do not disable or lengthen the rover-side timeout.

## Always

- Open a pull request. Do not push to `main`.
- Follow [CONTRIBUTING.md](CONTRIBUTING.md) for branches, pull requests and commit messages.
- Ask before destructive actions: wiping storage, force pushing, deleting branches or files.
- Do not commit credentials. Do not put credentials in Discord or in prompts.
