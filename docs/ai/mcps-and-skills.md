# Instructions, skills, and MCP

A coding agent with access to your repository can read and edit files, but on its own it still lacks two things: the rules specific to `innex-1` and up-to-date information outside the repository. Three mechanisms supply that missing context: project instructions at the repository root, on-demand agent skills in `.agents/skills/`, and external tools connected through the Model Context Protocol (MCP).

## Project instructions

Every coding agent needs a short, reliable specification of our stack and safety rules before it touches a file. On `innex-1`, those rules live in two root Markdown files:

- [AGENTS.md](../../AGENTS.md) sets our required versions (Ubuntu 24.04, ROS 2 Jazzy, Gazebo Harmonic, Python 3.12, and JetPack 7.2.1), requires reading official documentation before editing code, sets XML (`*.launch.xml`) as the default launch format, requires commit-by-commit testing, and enforces our Jetson and motor safety boundaries.
- [REVIEW.md](../../REVIEW.md) defines the 18 checks applied to every pull request across safety, competition rules, ROS 2, firmware, and test evidence, along with exact definitions for `Blocking`, `Warning`, and `Nit` findings.

OpenAI Codex, GitHub Copilot, Devin, Cursor, and recent Claude Code releases load `AGENTS.md` automatically when you open the repository. Because project instructions are included on every turn of a conversation, `AGENTS.md` stays short so it does not fill the model's context window with material that only applies to certain tasks.

## Agent skills

Detailed engineering guidance for ROS 2, documentation style, or pull request reviews is far too long to include in every prompt. An **agent skill** solves this by packaging a repeatable workflow and its reference material into a folder under `.agents/skills/` with a `SKILL.md` file at its root.

Each `SKILL.md` starts with a short YAML header containing a `name` and a `description`. At startup, the agent reads only those short headers. When your request matches a skill, or when you invoke the skill by name, the agent loads the full `SKILL.md` and only the specific reference files needed for that task.

`innex-1` ships four shared skills in `.agents/skills/`:

| Skill | What it contains | When to use it |
|---|---|---|
| `ros2-engineering-skills` | Thirteen ROS 2 Jazzy reference guides covering `rclcpp`/`rclpy`, `colcon`, XML launch files, QoS and DDS, `tf2` and URDF, Gazebo Harmonic, perception, Nav2, watchdogs, and testing | Writing, reviewing, or debugging any ROS 2 package or launch file |
| `walkthrough` | Rules for reviewing pull requests (`What needs fixing` paired with `What to leave alone`), building multi-file changes commit by commit, and explaining code one file at a time | Reviewing a pull request, simplifying over-engineered code, or walking through AI-written files before opening a PR |
| `teaching-prose` | Learning-science guidelines for breaking down unfamiliar robotics or software concepts step by step in connected prose | Asking an agent to explain a concept, algorithm, or subsystem from first principles |
| `technical-docs` | Voice, register, and automated style and link checks for the `innex-1` handbook and internal engineering reviews | Drafting or updating documentation in `docs/` and `docs/system/` |

### Create a skill

If you find yourself typing the same multi-step instructions across several sessions, turn them into a skill instead of expanding `AGENTS.md`. A minimal skill is a directory containing a `SKILL.md` file that follows the open [Agent Skills specification](https://agentskills.io/specification).

Keep personal habits (such as editor shortcuts or private workflows) in your home directory (for example `~/.agents/skills/` or your agent's user skills folder). Commit workflows that benefit the whole team under `.agents/skills/` through a pull request, and keep every reference file free of personal names, local paths, or credentials.

## Model Context Protocol (MCP)

A model's training data stops months before you open a session. In robotics, that gap causes frequent errors because ROS 2 Humble and Gazebo Fortress examples far outnumber ROS 2 Jazzy and Gazebo Harmonic examples in public datasets. Without live lookup, an agent often suggests deprecated Humble APIs or `ign` commands that fail on Ubuntu 24.04.

The **Model Context Protocol (MCP)** is an open standard that lets a coding agent call external tools and services directly during a session. Instead of guessing from memory or asking you to paste web pages into chat, the agent queries a documentation index, searches upstream GitHub issues, or reads your Linear ticket directly.

### Research servers

`innex-1` uses two shared research MCP servers listed in [CONTRIBUTING.md](../../CONTRIBUTING.md#research-tools). Neither requires an account to start.

| Tool | Use it for | MCP URL |
|---|---|---|
| Context7 | Official library and API documentation | `https://mcp.context7.com/mcp` |
| Exa | Upstream GitHub issues, ROS Discourse threads, release notes, and hardware datasheets | `https://mcp.exa.ai/mcp?tools=web_search_exa,web_fetch_exa,web_search_advanced_exa` |

Signing in to a free Exa account unlocks a higher allowance of tool calls, which helps during longer debugging sessions. Always name the exact version in every query (`Jazzy`, `Harmonic`, or `JetPack 7.2.1`) so the search filters out older releases. Because Exa enforces rate limits, combine related questions into a single search instead of running many narrow queries back to back.

### Project tools

Beyond public documentation, connecting your personal project accounts lets the agent work directly with our issue tracker and repository history:

- Linear MCP lets the agent read your assigned issue, check its "done when" criteria, break work into sub-issues, and update issue status without switching windows.
- The GitHub CLI (`gh`) or GitHub MCP lets the agent inspect pull request diffs, read reviewer comments, open pull requests, and fetch failing GitHub Actions build logs directly inside your terminal.

### Credentials and security

Never commit personal API keys, OAuth tokens, private network addresses, or account-bound MCP configurations to `innex-1` (see [AGENTS.md](../../AGENTS.md#always)). Shared repository MCP files hold unauthenticated public endpoints such as Context7 and Exa only. Store personal Linear, GitHub, or paid Exa credentials in your user-level agent configuration or local environment variables, and grant each tool only the permissions your task requires.

## Further reading

- [AGENTS.md](../../AGENTS.md), [REVIEW.md](../../REVIEW.md), and [CONTRIBUTING.md](../../CONTRIBUTING.md#research-tools)
- [Agent Skills specification](https://agentskills.io/specification)
- [Model Context Protocol](https://modelcontextprotocol.io/)
