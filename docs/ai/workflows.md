# Daily workflows

These workflows combine a coding agent with our repository rules in [AGENTS.md](../../AGENTS.md), [CONTRIBUTING.md](../../CONTRIBUTING.md), and [REVIEW.md](../../REVIEW.md). Unit tests and Gazebo simulation verify software logic and topic wiring, not physical hardware readiness; follow the Jetson and motor rules in [AGENTS.md](../../AGENTS.md) and [Rover safety](../safety.md) whenever you work with real hardware.

## Plan a task

Before editing any file, open a session, point the agent at your Linear issue, and have it verify official documentation first. Dictating the context out loud (see [Add voice input](setup.md#add-voice-input)) is often faster than typing a long prompt.

Example prompt:

```text
Read INX-123 from Linear and check the affected files in this repo.
Use Context7 or Exa to verify the exact ROS 2 Jazzy APIs we need,
state what you confirmed and what remains unconfirmed, and propose
the simplest commit-by-commit plan using built-in ROS 2 primitives
before editing any file.
```

Check the proposed plan before approving edits. If the plan introduces a custom thread, queue, or wrapper class where a ROS 2 timer, QoS profile, YAML parameter file, or `*.launch.xml` file works, ask the agent to drop the wrapper.

## Build commit by commit

Create a branch named after the Linear issue (`inx-<number>-<short-description>`, see [Branches](../../CONTRIBUTING.md#branches)). Work through multi-file changes one small, single-purpose commit at a time instead of generating an entire feature in one turn.

1. Confirm the single job for the commit and the test that verifies it.
2. Let the agent apply the edit and run `colcon build` and `colcon test` inside Ubuntu. When launch files, URDF, or simulation behaviour change, also run a headless Gazebo check (`ros2 launch innex_sim moon_yard.launch.xml gui:=false`) and verify active topics with `ros2 topic list`.
3. Read `git diff` until you understand every changed line, then commit and move to the next step.

## Review a pull request

Invoke the `walkthrough` skill in `.agents/skills/walkthrough/` when reviewing a teammate's pull request or checking your own branch against [REVIEW.md](../../REVIEW.md).

Example prompt:

```text
Use the walkthrough skill to review PR #20 against REVIEW.md.
Group real defects under What needs fixing (with file, line,
failure mode, and fix) and put noisy bot warnings or unnecessary
refactors under What to leave alone.
```

Separating real defects from review noise prevents over-engineered fixes and keeps reviews focused on safety, competition rules, and broken behaviour.

## Walk through AI-written code

Under [Using AI](../../CONTRIBUTING.md#using-ai), you are responsible for explaining every line and test in your pull request. Before opening a pull request on AI-written changes, ask the agent to walk through the diff with you one file at a time while you read each file in VS Code.

Example prompt:

```text
Use the walkthrough skill on my changes on this branch. Tell me
which files are packaging boilerplate I can skip, then walk me
through the first file that does real work and stop so I can ask
questions before moving to the next file.
```

Ask about any unfamiliar line, formula, QoS profile, or byte layout until you can explain it without the agent.

## Debug builds, simulation, and CI

When a build, test, or ROS 2 node fails inside Ubuntu, let the agent run diagnostic commands directly instead of copying cropped logs by hand:

```bash
colcon test-result --verbose
ros2 topic info -v /cmd_vel
ros2 node list
ros2 param dump /drive_bridge
```

When a GitHub Actions check fails on your pull request and the `gh` CLI is authenticated, ask the agent to fetch the failing log directly and reproduce the error inside Ubuntu before pushing a fix:

```bash
gh run view --log-failed
```

## Remove workflow friction

Use the agent to improve your own setup as well as the rover's code. Whenever a step in your daily work feels repetitive (copying files into a VM, checking CI logs in a browser, running the same five launch commands, or repeating a review checklist), ask the agent whether a shell alias, a VS Code task, a CLI tool, or a skill in `.agents/skills/` can replace the manual step.
