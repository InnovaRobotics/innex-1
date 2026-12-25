# Agents

INNEX-1 is a student rover for UK Lunabotics. New students read, run and explain this code. Keep it safe, correct and easy to read, in that order.

## Commands

Run these on Ubuntu 24.04. Do not install ROS on macOS or Windows.

```bash
./scripts/fetch_fixtures.sh   # Once in each new clone.
./scripts/verify.sh           # Before every commit.
./scripts/verify.sh --sim     # After a URDF, launch or simulation change.
./scripts/verify.sh --docs    # After a documentation change.
```

Test one package or one file while you work:

```bash
source /opt/ros/jazzy/setup.bash
colcon build --base-paths src --packages-up-to innex_teleop
source install/setup.bash
colcon test --base-paths src --packages-select innex_teleop --event-handlers console_direct+
pytest src/innex_teleop/test/test_joy_teleop.py
```

On a shared machine, use your own clone and `ROS_DOMAIN_ID`, and run one simulation at a time.

## Versions

- Ubuntu 24.04, ROS 2 Jazzy, Python 3.12.
- Gazebo Harmonic. The command is `gz`, not `ign`.
- Jetson: JetPack 7.2.1, Jetson Linux R39.2.1.

Read the documentation for these exact versions, and cite it. Do not use answers written for Humble, Fortress or JetPack 6.

## Write simple code

- Make the smallest change that solves the problem. Prefer deleting code to adding it.
- Use a built-in ROS 2 feature before you write your own thread, queue, wrapper or helper.
- Handle faults that can happen in a real run. Do not add options, layers or fallbacks that nobody needs yet.
- Write a comment only for a reason, unit or hardware fact that the code cannot show.
- Write launch files in XML (`*.launch.xml`), unless a launch needs the Python API. Keep them flat. Do not add code that waits for nodes to be ready.
- Use `on_exit="shutdown"` only for the nodes that stop the drive (`cmd_vel_watchdog` and `drive_bridge`), and for Gazebo and its main bridge in `innex_sim`.
- If you change a topic, frame, parameter or protocol, update its page in [docs/interfaces/](docs/interfaces/) or [docs/system-design.md](docs/system-design.md) in the same pull request.

## Test

- Add a test only if a realistic mistake makes it fail. Break the code on purpose to check.
- If a test fails, find the cause. Do not rerun it until it passes.
- Never weaken a test, delete a golden protocol vector or lengthen a watchdog timeout to make a check pass.
- Support every claim about behaviour, geometry or speed with a command and its output. Say what you did not test.

## Work with people

- If the person asked a question, answer it before you edit files. If you think they are wrong, say so and show the evidence.
- Write in plain British English. Start with the result.
- When you review, report only problems that [REVIEW.md](REVIEW.md) calls Blocking or Warning.

## Jetson

Read [docs/jetson.md](docs/jetson.md) before you connect.

- Deploy a known commit. Do not edit code or install packages on the Jetson.
- Keep it in 25 W mode. Do not select MAXN SUPER (`nvpmodel -m 2`).
- Do not upgrade or unhold `nvidia-l4t-*` packages. Do not install firmware capsules.
- Flash the Jetson or the Teensy only when a person asks and is present. Follow the flashing rules in [docs/safety.md](docs/safety.md) first.

## Motors and actuators

Read [docs/safety.md](docs/safety.md) before you move a motor or actuator.

You can send velocity commands to the real rover only when all of these are true:

1. A person is present with the E-stop in reach.
2. The rover is on blocks with its wheels off the ground, or the test area is clear.
3. The run has a fixed duration. Ask for it. If nobody gives one, use 5 seconds.

During a run, resend commands faster than the rover-side timeout. Never send one command and leave it running. Send a zero command when the run ends. Do not disable or lengthen the rover-side timeout.

## Always

- Open a pull request that follows [CONTRIBUTING.md](CONTRIBUTING.md). Do not push to `main`. Merge only when a person asks.
- Ask before destructive actions: wiping storage, force pushing, deleting branches or files.
- This repository is public. Do not commit credentials, personal details, or home, campus or VPN addresses. Do not put credentials in Discord or in prompts.
- Do not break the competition limits in [docs/rules.md](docs/rules.md), such as the ban on compass data.
