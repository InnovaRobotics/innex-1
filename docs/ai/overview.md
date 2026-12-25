# AI coding agents

A **coding agent** is an AI tool that runs in your terminal or editor with direct access to your files and command line. Inside your Ubuntu 24.04 environment, an agent can read files across `innex-1`, query live ROS 2 Jazzy and Gazebo Harmonic documentation, edit code on disk, and run `colcon build` and `colcon test` to verify its changes.

Running the agent directly inside Ubuntu 24.04 gives it live access to your URDFs, launch files, and ROS 2 Jazzy packages instead of guessing from outdated ROS 2 Humble examples in a web browser.

## Workspace architecture

The following diagram shows how your laptop connects to the coding agent inside Ubuntu 24.04 and how the agent connects to external documentation and project tools.

```mermaid
flowchart LR
    laptop["Your laptop (VS Code or terminal)"] <-->|SSH or WSL| agent["Coding agent (Ubuntu 24.04)"]
    rules["AGENTS.md and .agents/skills/"] --> agent
    agent -->|edit files| verify["colcon build, colcon test, Gazebo"]
    verify -->|test output| agent
    agent <-->|MCP and CLI| docs["Context7 and Exa"]
    agent <-->|MCP and CLI| github["GitHub (PRs and CI)"]
    agent <-->|MCP and CLI| linear["Linear (issues)"]
```

Because ROS 2 Jazzy and Gazebo Harmonic run in Ubuntu 24.04, edit the repository inside your virtual machine or WSL environment instead of keeping a separate copy on macOS or Windows. Every build and test then runs against the same Ubuntu 24.04 environment that mirrors the Jetson. See [Set up a coding agent](setup.md#connect-to-ubuntu) for the Remote - SSH and WSL steps.

## Project instructions

Two short Markdown files at the repository root supply project-wide rules without you repeating them in every prompt:

- [AGENTS.md](../../AGENTS.md) gives the build and test commands, software versions, coding and testing rules, and hardware safety boundaries for every session.
- [REVIEW.md](../../REVIEW.md) defines the checks and severity definitions applied during pull request reviews.

OpenAI Codex, GitHub Copilot, Devin, Cursor, and recent Claude Code releases load `AGENTS.md` automatically at startup. Because project instructions are sent on every turn of a conversation, `AGENTS.md` stays short so it does not fill the model's context window with material that only applies to specific tasks. [A 2026 study](https://arxiv.org/abs/2602.11988) found that agents follow these files, but that repository overviews don't help them. Add a rule only when an agent can't learn it from the code and has got it wrong before.

## Agent skills

Longer, task-specific guidance lives in `.agents/skills/` as **agent skills**. Each skill is a folder containing a `SKILL.md` file with a short YAML header (`name` and `description`) plus optional reference files. At startup, the agent reads only those short headers and loads the full playbook when a task matches it or when you invoke the skill by name.

`innex-1` includes five shared skills in `.agents/skills/`:

| Skill | What it contains | When to use it |
|---|---|---|
| `ros2-engineering-skills` | Thirteen ROS 2 Jazzy reference guides covering `rclcpp`/`rclpy`, `colcon`, XML launch files, QoS and DDS, `tf2` and URDF, Gazebo Harmonic, perception, Nav2, watchdogs, and testing | Writing, reviewing, or debugging any ROS 2 package or launch file |
| `verify` | The commands that build, lint and test the repository | Finishing any change, before you commit or open a pull request |
| `walkthrough` | Rules for reviewing pull requests (`What needs fixing` paired with `What to leave alone`), building multi-file changes commit by commit, and explaining code one file at a time | Reviewing a pull request, simplifying over-engineered code, or walking through AI-written files before opening a PR |
| `teaching-prose` | Learning-science guidelines for breaking down unfamiliar robotics or software concepts step by step in connected prose | Asking an agent to explain a concept, algorithm, or subsystem from first principles |
| `technical-docs` | Voice, register, and automated style and link checks for the `innex-1` handbook and internal engineering reviews | Drafting or updating documentation in `docs/` and `docs/system/` |

### Create a skill

If you type the same multi-step instructions across several sessions, package them as a skill instead of lengthening `AGENTS.md`. Each skill follows the open [Agent Skills specification](https://agentskills.io/specification). Keep personal habits in your home directory (such as `~/.agents/skills/`), and commit workflows useful to the whole team under `.agents/skills/` via a pull request without personal names, local paths, or credentials.

## Model Context Protocol (MCP)

A model's training data stops months before you open a session, and public robotics datasets contain far more ROS 2 Humble and Gazebo Fortress examples than Jazzy and Harmonic examples. The **Model Context Protocol (MCP)** lets a coding agent call external tools directly during a session instead of guessing from memory.

`innex-1` uses two public research servers listed in [Research tools](../../CONTRIBUTING.md#research-tools): **Context7** for official library and API documentation, and **Exa** for upstream GitHub issues, ROS Discourse threads, release notes, and datasheets. Neither requires an account to start, though signing in to a free Exa account unlocks extra tool calls. Name the exact version (`Jazzy`, `Harmonic`, or `JetPack 7.2.1`) in every query, and combine related questions into one Exa search to stay within rate limits.

You can also connect your personal **Linear** account (through Linear MCP) so the agent can read assigned issues and "done when" criteria, and your **GitHub** account (through the `gh` CLI or GitHub MCP) to inspect pull request diffs and failing CI logs. Never commit personal API keys, OAuth tokens, or account-bound MCP files to the repository (see [AGENTS.md](../../AGENTS.md#always)); shared repository config holds public endpoints only.

## Next steps

- Follow [Set up a coding agent](setup.md) to choose a tool, connect VS Code or a terminal to Ubuntu, and verify your setup.
- Read [Daily workflows](workflows.md) for copyable prompts covering planning, commit-by-commit builds, pull request reviews, and debugging.
