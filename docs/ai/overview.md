# AI coding agents

A **coding agent** is an AI tool that runs in your terminal or editor with direct access to your files and command line. On `innex-1`, an agent running inside your Ubuntu 24.04 environment can read files across the repository, query live ROS 2 Jazzy and Gazebo Harmonic documentation, edit code on disk, and run `colcon build` and `colcon test` to verify its changes.

Most people start with ChatGPT or Claude in a web browser, pasting an error message or a single file into chat and copying the reply back into an editor. A web chat has no access to your URDF, your launch files, your topic names, or the ROS 2 packages installed in Ubuntu. Without those files, the model often produces code written for older ROS 2 Humble or Gazebo Fortress releases, invents parameters that do not exist in Jazzy, and forces you to copy terminal output back and forth after every failed build.

Moving the model into your Ubuntu workspace removes that manual loop. Supported agents include GitHub Copilot in VS Code, Copilot CLI, Google Antigravity, Claude Code, OpenAI Codex, and OpenCode.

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

Because ROS 2 Jazzy and Gazebo Harmonic run in Ubuntu 24.04, edit the repository inside your VM or WSL environment instead of keeping a separate copy on macOS or Windows. On a Mac, connect VS Code to the UTM virtual machine with the Remote - SSH extension, or open an SSH terminal into the VM. On Windows, open the repository from an Ubuntu WSL terminal with `code .`. Every build and test then runs against the same Ubuntu 24.04 environment that mirrors the Jetson.

## Repository components

Four parts work together to keep an agent accurate on `innex-1`.

### Project instructions

Short Markdown files at the repository root define the rules for every session. [AGENTS.md](../../AGENTS.md) lists our required versions (Ubuntu 24.04, ROS 2 Jazzy, Gazebo Harmonic, and JetPack 7.2.1), our XML launch file convention, and our hardware safety boundaries. [REVIEW.md](../../REVIEW.md) lists the criteria used to judge whether a pull request is safe to merge. Compatible agents load `AGENTS.md` automatically at startup, so you do not have to repeat project constraints in every prompt.

### Agent skills

Project instructions load on every turn, so keeping `AGENTS.md` short avoids filling the model's context window with unused text. Longer, task-specific guidance lives in `.agents/skills/` as four **agent skills**: `ros2-engineering-skills`, `walkthrough`, `teaching-prose`, and `technical-docs`. At startup, the agent reads only each skill's short description and loads the full file when a task matches it. That gives the agent detailed ROS 2 Jazzy patterns or pull request review steps on demand without adding unrelated instructions to every session.

### MCP servers

A model's training data goes out of date and contains nothing about your team's issue tracker. The **Model Context Protocol (MCP)** lets an agent call external tools directly during a session. In `innex-1`, Context7 retrieves library and API documentation, while Exa searches upstream GitHub issues, forums, release notes, and hardware datasheets (see [Research tools](../../CONTRIBUTING.md#research-tools)). You can also connect your own Linear and GitHub accounts so the agent can read your assigned issue, check pull request diffs, and inspect failing CI logs.

### Verification loop

After editing code, the agent runs `colcon build`, `colcon test`, and headless Gazebo checks inside Ubuntu, reads any compiler or test failure directly, and fixes the cause before you review the commit. Each change is verified against the compiler and test suite before it enters a commit.

## Planning and workflow questions

Use an agent during planning as well as during debugging. Before editing any file, open a session to compare approaches, verify that a ROS 2 Jazzy package or parameter exists in official documentation, and define the tests that will prove the change works.

You can also ask the agent about your own workflow. If a step in your setup feels repetitive, such as transferring files into a VM, checking build logs in a browser, or repeating a review checklist, ask whether a CLI tool, an editor extension, or a skill can automate it. Speaking prompts with macOS or Windows dictation, an app's built-in microphone button, or a dictation tool like Superwhisper often captures more context than typing short commands.

## What to set up first

Start with the tools in the first row and add the rest as you need them.

| Stage | Tools | What it gives you |
|---|---|---|
| First session | VS Code Remote (SSH or WSL), GitHub Copilot Student or Google Antigravity, plus the repository's `AGENTS.md`, `.agents/skills/`, Context7, and Exa | Direct file access, version-checked Jazzy and Harmonic documentation, and `colcon` builds inside Ubuntu |
| First pull request | Add the `gh` CLI and Linear MCP, use dictation during planning, and run the `walkthrough` skill before opening a pull request | Direct links between Linear issues, branches, tests, and pull request reviews |
| Regular workflow | Run a terminal agent (Claude Code, Codex, Copilot CLI, or OpenCode) over SSH inside Ubuntu, check coding benchmarks such as [FrontierCode 2.0](https://cognition.com/frontiercode) when selecting models, and add skills for repeated tasks | Faster edit-build-test cycles with headless simulation checks and reusable team workflows |

## Review and safety rules

As [CONTRIBUTING.md](../../CONTRIBUTING.md#using-ai) states, you are responsible for every line you submit, whether you wrote it by hand or with an agent. Reviewers can ask what any function or test does and why you chose that design.

Build multi-file changes in small, single-purpose commits. Build and test each commit, and review the diff until you understand it before starting the next change. Before opening a pull request on AI-written code, invoke the `walkthrough` skill so the agent explains each changed file one at a time. If a change introduces custom wrapper code where a built-in ROS 2 timer, parameter, or QoS profile works, remove the wrapper before merging.

Hardware boundaries apply to people and agents alike. An agent must never edit code on the Jetson, install packages on it, or send velocity commands to the physical rover unless a person is present with the E-stop in reach and every condition in [AGENTS.md](../../AGENTS.md#motors-and-actuators) is met.
