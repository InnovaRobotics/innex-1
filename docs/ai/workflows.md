# Daily workflows

These steps pair a coding agent with the rules in [AGENTS.md](../../AGENTS.md), [CONTRIBUTING.md](../../CONTRIBUTING.md) and [REVIEW.md](../../REVIEW.md). Tests and simulation check software logic, not real hardware: follow [Rover safety](../safety.md) and the hardware rules in [AGENTS.md](../../AGENTS.md) before touching the Jetson or commanding motors.

## Plan before editing

Start every task with a plan before letting the agent edit files.

```text
Read INX-123 from Linear and check the affected files in this repo.
Use Context7 or Exa to check the exact ROS 2 Jazzy APIs we need,
state what you confirmed and what remains unconfirmed, and propose
a small commit-by-commit plan before editing any file.
```

If the plan adds a custom thread, queue or wrapper where a built-in ROS 2 timer, QoS profile, YAML file or `*.launch.xml` file works, ask the agent to remove it.

## Work in small commits

Create a branch named after the Linear issue (`inx-<number>-<short-description>`, see [Branches](../../CONTRIBUTING.md#branches)).

1. Agree on one change for the commit and the test that checks it.
2. Let the agent edit the files and run `colcon build` and `colcon test` inside Ubuntu. If launch files, URDF or simulation code changed, also run `ros2 launch innex_sim moon_yard.launch.xml gui:=false` and check `ros2 topic list`.
3. Read `git diff` until you understand every changed line, then commit.

## Review a pull request

Use the `walkthrough` skill when reviewing a teammate's pull request or checking your own branch against [REVIEW.md](../../REVIEW.md):

```text
Use the walkthrough skill to review PR #20 against REVIEW.md.
Group real defects under What needs fixing (with file, line,
failure mode and fix) and put style nitpicks or unnecessary
refactors under What to leave alone.
```

## Understand AI-written code

Under [Using AI](../../CONTRIBUTING.md#using-ai), you must be able to explain every line you submit. Before opening a pull request, ask the agent to walk through your diff one file at a time:

```text
Use the walkthrough skill on my changes on this branch. List any
boilerplate I can skip, then explain the first file that does
real work and stop so I can ask questions before moving on.
```

## Debug builds, topics and CI

Let the agent run diagnostic commands directly inside Ubuntu instead of pasting cropped logs:

```bash
colcon test-result --verbose
ros2 topic info -v /cmd_vel
ros2 node list
ros2 param dump /drive_bridge
```

When a GitHub Actions check fails and `gh` is signed in, ask the agent to read the log and reproduce the failure in Ubuntu:

```bash
gh run view --log-failed
```

## Tip: dictate long prompts

Speaking a prompt often gives more context than typing a short line. On macOS, press the Dictation key twice (enable it under **System Settings** > **Keyboard** > **Dictation**). On Windows, press Windows+H.
