# Contributing

This page covers branches, pull requests and commit messages. For how we choose and share tasks, see [How we work](docs/how-we-work.md).

## Branches

Name each branch after its issue. Use the branch name that Linear suggests, or use `inx-<number>-<short-description>`. If there's no issue, use a short description, such as `fix-setup-typo`. Use lowercase letters and hyphens.

## Pull requests

1. Create a branch from the latest `main`.
   ```bash
   cd ~/innex_ws/src/innex-1
   git switch main
   git pull
   git switch -c inx-123-short-description
   ```
2. Make your change. Keep each pull request to one feature or one fix.
3. [Run the checks](#run-the-checks) on your Ubuntu machine.
4. Commit your change and push the branch. `git status` lists the files you changed. Put their paths in place of `path/to/file`, and describe your change in the message.
   ```bash
   git status
   git add path/to/file
   git commit -m "Say what changes"
   git push -u origin HEAD
   ```
5. Open the pull request on GitHub. Fill in both headings of the template, and paste the summary from the checks into **Testing**.
6. Wait for the **Build and test** check to pass. It runs `colcon build` and `colcon test` on GitHub.
7. Get one approval from someone who didn't write the change.
8. Merge with **Squash and merge**.

Make every change through a pull request. Don't push to `main`. [AGENTS.md](AGENTS.md) applies the same rule to AI agents.

In the description, put `Fixes INX-123` on its own line to link the Linear issue. Say what changes and why. Say how you tested it. If the change affects how the rover moves, how it sends commands to the Teensy, the sensors or mission control, say what someone must check before the next run on the rover. Keep the description short enough that a reviewer reads all of it.

## Run the checks

`verify.sh` runs the repository tests and the Teensy tests, builds the ROS 2 workspace, and runs the ROS 2 tests without Gazebo. Run it from the repo folder.

```bash
./scripts/fetch_fixtures.sh
./scripts/verify.sh
```

`fetch_fixtures.sh` downloads recorded sensor data for the tests. You only need it once. Add an option if your change needs one:

| Option | When to use it |
|---|---|
| `--sim` | You edited the URDF, launch files or simulation code. It also runs the Gazebo tests. |
| `--docs` | You edited documentation. It also builds the docs site, and needs Node.js (`sudo apt install nodejs`). |
| `--skip-firmware` | You haven't changed the Teensy firmware and don't have PlatformIO installed. |

## Commit messages

Squash and merge turns the pull request title and description into the commit on `main`. So the title and the description follow the rules for commit messages.

The title is a short command that says what changes. For example: `Stop the drive motors when Teensy messages stop`. Start with a capital letter. Keep the title under about 50 characters. Don't end it with a full stop. Titles such as `Fix bug`, `Update code` or `Phase 1` don't explain what changed.

After a blank line, explain why you made the change. The diff already shows how. Spend your words on the problem, your decision, and anything a reviewer or a future reader needs. That includes test results and a link to the issue.

Two guides explain the reasoning: Chris Beams' [How to write a Git commit message](https://cbea.ms/git-commit/), and Google's guide to [change descriptions](https://google.github.io/eng-practices/review/developer/cl-descriptions.html).

## Using AI

You can use AI tools. You decide how you use them.

This repository ships shared agent rules in [AGENTS.md](AGENTS.md) and auto-discovered skills in `.agents/skills/` (`ros2-engineering-skills`, `verify`, `walkthrough`, `teaching-prose` and `technical-docs`), which Devin, Claude Code, Codex, Cursor and Copilot load automatically when you open the repo. See [AI coding agents](docs/ai/overview.md) for setup and workflows.

You are responsible for every line you submit. You must be able to explain what your code does and why it works. Before you open a pull request on AI-written code, ask your agent to walk through the files with you one at a time so you can explain every line and test in review.

## Research tools

Agents and people use these MCP servers, preconfigured in `.mcp.json` at the repository root. Neither needs an account (signing in to a free Exa account unlocks extra tool calls).

| Use it for | Tool | MCP URL |
|---|---|---|
| Library and API docs | Context7 | `https://mcp.context7.com/mcp` |
| Forums, issues, release notes, datasheets | Exa | `https://mcp.exa.ai/mcp?tools=web_search_exa,web_fetch_exa,web_search_advanced_exa` |

Name the version in every question. For example: Jazzy, Harmonic or JetPack 7.2.1. Exa has usage limits, so put several questions in one search.

## Style

We write docs to the [Google developer documentation style guide](https://developers.google.com/style), with British spelling. Standard package launch files use XML (`*.launch.xml`) validated with `ament_xmllint`. The pull request rules follow the [ROS 2 Jazzy developer guide](https://docs.ros.org/en/jazzy/The-ROS2-Project/Contributing/Developer-Guide.html).
