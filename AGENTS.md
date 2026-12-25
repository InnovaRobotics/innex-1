# Agents

INNEX-1 is a student rover for UK Lunabotics. New students read, run and explain this code. Keep it safe, correct and easy to read, in that order.

## Before you change anything

1. If the person asked a question, answer it. Do not edit files until they ask for a change.
2. Read the code and the official documentation for the exact version you use. Cite it.
3. If the documentation does not answer the question, search upstream source, issues and forums with Exa (`web_search_exa` and `web_fetch_exa`). Put related questions in one search.
4. State what you confirmed and what you could not confirm. Do not guess.
5. State what done means for the task.

If you think the person is wrong, say so and show the evidence.

## Versions

- Ubuntu 24.04, ROS 2 Jazzy, Python 3.12.
- Gazebo Harmonic. The command is `gz`, not `ign`.
- Jetson: JetPack 7.2.1, Jetson Linux R39.2.1.

Do not use answers written for Humble, Fortress or JetPack 6.

## Where to read

Read the matching document before you change a package, topic, frame or launch file. If you change a contract, update that document in the same pull request.

- [docs/system-design.md](docs/system-design.md): hardware layout, subsystems and coordinate frames.
- [docs/interfaces.md](docs/interfaces.md): topics, QoS profiles, Actions, the Teensy protocol and failure modes.
- [docs/rules.md](docs/rules.md) and [docs/safety.md](docs/safety.md): competition limits, banned sensors and the E-stop.
- [docs/jetson.md](docs/jetson.md): SSH routes, power mode and router setup.
- [REVIEW.md](REVIEW.md): review rules and severity.
- `.agents/skills/`: load the skill that matches your task.

## Write simple code

- Choose the smallest change that solves the problem. Prefer deleting code to adding it.
- Use a built-in ROS 2 feature before you write your own thread, queue, wrapper or helper.
- Do not add options, layers or fallbacks that nobody needs yet.
- Handle faults that can happen in a real run. Ignore faults that need several unlikely events at once.
- Choose names that make comments unnecessary. Write a comment only for a reason, unit or hardware fact that the code cannot show.
- Write launch files in XML (`*.launch.xml`), unless a launch needs the Python API. Keep them flat, with independent on and off arguments. Do not add code that waits for nodes to be ready.
- Use `on_exit="shutdown"` only for the nodes that stop the drive (`cmd_vel_watchdog` and `innex_drive_bridge`).

## Test

- Build and test on Ubuntu 24.04. Do not install ROS on macOS or Windows.
- On a shared machine, use your own clone and `ROS_DOMAIN_ID`, and run one simulation at a time. Delete your clone when you finish.
- Run `./scripts/verify.sh`. Add `--sim` for URDF, launch or simulation changes. Add `--docs` for documentation changes.
- Support every claim about behaviour, geometry or speed with a command and its output.
- Add a test only if a realistic mistake makes it fail. Break the code on purpose to check. Do not test the framework or repeat another test.
- If a test fails, find the cause. Do not rerun it until it passes.
- Never weaken a test, delete a golden protocol vector or lengthen a watchdog timeout to make a check pass.

## Work with people

- Split a large change into commits with one job each. Test each commit before you start the next one.
- Write in British English, in plain words and connected sentences.
- Start each report with the result. Say what you did not test.
- When you explain code, cover one file at a time and wait for questions.
- Update the document that already covers a subject. Do not add a second one.
- Show the person a draft before you publish anything in their name, unless they asked you to publish it.
- When you review, report only problems that [REVIEW.md](REVIEW.md) calls Blocking or Warning.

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

- Open a pull request. Do not push to `main`. Merge only when a person asks.
- Follow [CONTRIBUTING.md](CONTRIBUTING.md) for branches, pull requests and commit messages.
- Ask before destructive actions: wiping storage, force pushing, deleting branches or files.
- Do not commit credentials. Do not put credentials in Discord or in prompts.
- This repository is public. Do not commit personal details, private messages or private network addresses.
