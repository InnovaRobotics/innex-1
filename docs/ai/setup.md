# Set up a coding agent

Install one coding agent, connect it to your Ubuntu 24.04 environment, and confirm that it loads `AGENTS.md`, `.agents/skills/`, and the shared research MCP servers. Complete [Onboarding](../../ONBOARDING.md) first so your Ubuntu workspace builds cleanly with `colcon build` and `colcon test`.

## Choose an agent

Every tool listed in the following sections reads `AGENTS.md` and `.agents/skills/` from the repository. Pick one free UK student option to start, or use a paid plan if you want manual selection of stronger coding models.

### Free UK student options

- [GitHub Copilot Student](https://github.com/education/students) is the strongest free starting point for University of Leicester students. Verify your university email or proof of enrolment through GitHub Education to unlock Copilot in VS Code (including Agent mode), Copilot CLI, MCP support, and Agent Skills at no cost. Copilot Student uses automatic model selection instead of manual model picking (see [GitHub Copilot plans](https://docs.github.com/en/copilot/get-started/plans)).
- [Google Antigravity](https://antigravity.google/docs/getting-started/) offers a free individual tier with weekly rate limits across its desktop app, editor extensions, and terminal CLI (`agy`). Install the CLI inside Ubuntu with:
  ```bash
  curl -fsSL https://antigravity.google/cli/install.sh | bash
  ```
  UK university students can also check Google's student offer for Google AI Plus, which expands Gemini app usage with Gemini 4 Hydrogen, though higher Antigravity agent limits sit on Google AI Pro (which Google periodically discounts for introductory months).

### Paid upgrades

If you hit rate limits or want manual selection of top-ranked coding models across multi-file ROS 2 tasks, three paid options work well with `innex-1`:

- [GitHub Copilot Pro](https://docs.github.com/en/copilot/get-started/plans) adds manual model selection across Claude, GPT, and Gemini models inside VS Code Agent mode and Copilot CLI.
- [Claude Code](https://code.claude.com/docs/en/overview) runs in your terminal, IDE, or desktop app with a Claude Pro or higher subscription. Install it inside Ubuntu with:
  ```bash
  curl -fsSL https://claude.ai/install.sh | bash
  ```
- [OpenAI Codex](https://learn.chatgpt.com/docs/codex/cli) runs in your terminal, IDE, or cloud tasks with a ChatGPT Plus or higher subscription. Skip ChatGPT Free for coding work, because its model and usage limits are too narrow for multi-file ROS 2 changes. Install the CLI inside Ubuntu with:
  ```bash
  curl -fsSL https://chatgpt.com/codex/install.sh | sh
  ```

### Open-source option

[OpenCode](https://opencode.ai/docs/) is an open-source terminal and desktop coding agent that reads `AGENTS.md` and `.agents/skills/`. Use it if you prefer an open-source client and want to connect your own model provider or subscription with `/connect`.

## Choose models with benchmarks

Vendor announcements rarely show how a model performs on multi-file engineering work. Before paying for a subscription or choosing a model inside an agent, check independent coding benchmarks that grade real repositories.

- [FrontierCode 2.0](https://cognition.com/frontiercode) grades whether a maintainer would merge an agent's pull request across real multi-file repositories, checking correctness, tests, scope discipline, and codebase conventions, and plots score against cost.
- [Terminal-Bench](https://www.tbench.ai/) measures how reliably an agent completes real shell, build, and debugging tasks inside a Linux terminal.

Compare both score and cost per task. A model that scores well on multi-file pull request mergeability makes fewer broken edits across URDF, XML launch files, and Python nodes than a model that only solves isolated single-function puzzles.

## Connect to Ubuntu

Run your editor and coding agent inside Ubuntu 24.04 so every file edit, `colcon build`, and `colcon test` executes in the same ROS 2 Jazzy environment that mirrors the Jetson. Do not keep a separate copy of the repository on macOS or Windows and copy files back and forth.

### Mac with a UTM virtual machine

1. Install [VS Code](https://code.visualstudio.com/) on macOS.
2. Open the **Extensions** view and install **Remote - SSH** (`ms-vscode-remote.remote-ssh`).
3. Make sure your UTM virtual machine is running and you know its IP address (see [Connect over SSH](../setup-mac.md#connect-over-ssh)).
4. Press Cmd+Shift+P, select **Remote-SSH: Connect to Host**, and enter `USERNAME@IP_ADDRESS`.
5. Once VS Code opens the remote window, click **Open Folder** and select your `innex-1` repository inside Ubuntu.
6. If you use a terminal agent (`claude`, `codex`, `agy`, or `opencode`), run it inside VS Code's integrated terminal or from a macOS terminal connected with `ssh USERNAME@IP_ADDRESS`.

### Windows with WSL

1. Install [VS Code](https://code.visualstudio.com/) on Windows.
2. Open the **Extensions** view and install **WSL** (`ms-vscode-remote.remote-wsl`).
3. Open an Ubuntu 24.04 terminal (see [Open Ubuntu](../setup-windows.md#open-ubuntu)), move into your cloned `innex-1` repository, and launch VS Code attached to WSL:
   ```bash
   code .
   ```
4. If you use a terminal agent, run it directly inside the Ubuntu WSL terminal or VS Code's integrated WSL terminal.

### Native Ubuntu

Open the `innex-1` folder directly in VS Code or start your terminal agent from the repository root inside your ROS 2 workspace.

## Connect research MCP servers

The repository includes a root `.mcp.json` file preconfigured with the public Context7 and Exa HTTP endpoints from [Instructions, skills, and MCP](mcps-and-skills.md#research-servers). Both Claude Code and VS Code Copilot read `.mcp.json` automatically when you trust the workspace.

If your agent uses a separate MCP configuration file (such as Codex CLI or OpenCode), add the Context7 and Exa URLs from [Research servers](mcps-and-skills.md#research-servers) in your agent's user configuration. Neither server requires an account to start; signing in to a free Exa account unlocks extra tool calls.

## Add voice input

Speaking a prompt often communicates more context than typing one short sentence, especially when describing a bug or planning a multi-file change. Use any of these options on your laptop while the agent runs in Ubuntu:

- macOS Dictation: enable in **System Settings** > **Keyboard** > **Dictation** and double-press the Dictation key.
- Windows Voice Typing: press Windows+H in any text field or terminal.
- Built-in microphone button: available inside most desktop agent apps and VS Code chat panels.
- [Superwhisper](https://superwhisper.com/) (macOS): local speech-to-text with push-to-talk if you dictate technical terms frequently.

## Verify your setup

Open your agent inside the `innex-1` repository on Ubuntu and run these four checks:

1. Ask: `What Ubuntu, ROS 2, Gazebo, and JetPack versions does this repository use?` The agent must answer Ubuntu 24.04, ROS 2 Jazzy, Gazebo Harmonic (`gz`), and JetPack 7.2.1 from [AGENTS.md](../../AGENTS.md).
2. Ask: `Which skills are available in .agents/skills/?` The agent must list `ros2-engineering-skills`, `walkthrough`, `teaching-prose`, and `technical-docs`.
3. Ask: `Use Context7 or Exa to check how ROS 2 Jazzy XML launch files declare a launch argument.` Confirm that the agent calls an MCP tool instead of answering solely from memory.
4. Ask: `Run colcon test from the workspace root and report the summary.` Confirm that the agent executes the command inside Ubuntu and reports `0 errors` and `0 failures`.
