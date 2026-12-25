# AI coding agents

A **coding agent** is an AI program that runs in your terminal or editor and can read files, edit code and run shell commands. Inside Ubuntu 24.04, an agent can read the `innex-1` files, check ROS 2 Jazzy and Gazebo Harmonic docs, edit code and run `colcon build` and `colcon test`.

Run the agent inside your Ubuntu 24.04 environment (the UTM virtual machine on a Mac, or WSL on Windows), not on a separate macOS or Windows copy of the repo. That way the agent sees the same ROS 2 Jazzy packages, URDF files and launch files that your build uses.

## Project instructions and skills

Two short files at the repository root give every coding agent the project's rules:

- [AGENTS.md](../../AGENTS.md) lists the software versions, build and test commands, coding rules and rover safety limits.
- [REVIEW.md](../../REVIEW.md) lists the checks used during pull request review.

Codex, Copilot, Antigravity, OpenCode and Claude Code load `AGENTS.md` automatically at startup. `AGENTS.md` stays short because it is sent on every turn of a conversation.

Longer task-specific guides are stored as **agent skills** in `.agents/skills/`. At startup an agent reads only each skill's short name and description, then loads the full `SKILL.md` file when a task needs it or when you ask for it by name:

| Skill | When to use it |
| --- | --- |
| `ros2-engineering-skills` | Writing, reviewing or debugging any ROS 2 Jazzy package or launch file |
| `verify` | Building, linting and testing before you commit or open a pull request |
| `walkthrough` | Reviewing a pull request or walking through AI-written changes one file at a time |
| `teaching-prose` | Asking an agent to explain a robotics or software topic step by step |
| `technical-docs` | Drafting or editing documentation in `docs/` |

If you repeat the same instructions across several sessions, put them in a skill instead of adding them to `AGENTS.md`. Personal skills go in `~/.agents/skills/`. Shared team skills go in `.agents/skills/` through a pull request, with no names, local paths or credentials.

## Research tools (MCP)

A model's training data often contains more ROS 2 Humble and Gazebo Fortress examples than Jazzy and Harmonic examples. The **Model Context Protocol (MCP)** lets an agent call external documentation and search tools during a session.

The repo's `.mcp.json` file configures two public MCP servers listed in [Research tools](../../CONTRIBUTING.md#research-tools):

- [Context7](https://context7.com/docs/resources/all-clients) (`https://mcp.context7.com/mcp`) returns current library and API docs.
- [Exa](https://exa.ai/docs/get-started/exa-mcp) (`https://mcp.exa.ai/mcp`) searches upstream GitHub issues, ROS Discourse threads, release notes and datasheets.

Neither requires an account to start, though Exa has free rate limits unless you sign in. Name the exact version (`Jazzy`, `Harmonic` or `JetPack 7.2.1`) in every query.

You can also connect your own Linear or GitHub account (for example via the `gh` CLI) to read issues and failing CI logs. Never commit API keys, tokens or personal MCP config files to the repo.

## Next steps

- Follow [Set up a coding agent](setup.md) to pick a tool, connect it to Ubuntu and check that it works.
- Read [Daily workflows](workflows.md) for copyable prompts covering planning, small commits, reviews and debugging.
