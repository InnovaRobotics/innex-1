# Set up a coding agent

Install one coding agent, connect it to Ubuntu 24.04, and verify that it loads `AGENTS.md`, `.agents/skills/`, and the shared research MCP servers. Complete [Onboarding](../../ONBOARDING.md) first so your Ubuntu workspace builds cleanly with `colcon build` and `colcon test`.

## Choose an agent

Every tool in the following sections reads `AGENTS.md` and `.agents/skills/` from the repository. Start with a free UK student option, or use a paid plan for manual selection of stronger coding models.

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

Before paying for a subscription or selecting a model inside an agent, check independent coding benchmarks that grade real repositories instead of marketing charts:

- [FrontierCode 2.0](https://cognition.com/frontiercode) grades whether a maintainer would merge an agent's pull request across real multi-file repositories, checking correctness, tests, scope discipline, and codebase conventions, and plots score against cost.
- [Terminal-Bench](https://www.tbench.ai/) measures how reliably an agent completes real shell, build, and debugging tasks inside a Linux terminal.

Compare both score and cost per task. Models that score well on multi-file pull request mergeability make fewer broken edits across URDF, XML launch files, and Python nodes than models tuned for isolated single-function puzzles.

## Connect to Ubuntu

Edit and run commands inside Ubuntu 24.04 so every build and test runs against ROS 2 Jazzy.

### Mac with a UTM virtual machine

1. Install [VS Code](https://code.visualstudio.com/) on macOS.
2. Open the **Extensions** view and install **Remote - SSH** (`ms-vscode-remote.remote-ssh`).
3. Start your UTM virtual machine and check its IP address (see [Connect over SSH](../setup-mac.md#connect-over-ssh)).
4. Press Cmd+Shift+P, select **Remote-SSH: Connect to Host**, and enter `USERNAME@IP_ADDRESS`.
5. In the remote window, click **Open Folder** and select your cloned `innex-1` repository inside Ubuntu.
6. Run terminal agents (`claude`, `codex`, `agy`, or `opencode`) inside VS Code's integrated terminal or from a macOS terminal connected with `ssh USERNAME@IP_ADDRESS`.

### Windows with WSL

1. Install [VS Code](https://code.visualstudio.com/) on Windows.
2. Open the **Extensions** view and install **WSL** (`ms-vscode-remote.remote-wsl`).
3. Open an Ubuntu 24.04 terminal (see [Open Ubuntu](../setup-windows.md#open-ubuntu)), move into your cloned `innex-1` repository, and run:
   ```bash
   code .
   ```
4. Run terminal agents inside the Ubuntu WSL terminal or VS Code's integrated WSL terminal.

### Native Ubuntu

Open the `innex-1` repository directly in VS Code or start your terminal agent from the repository root inside your ROS 2 workspace.

## Connect research MCP servers

The repository includes a root `.mcp.json` file with the public Context7 and Exa endpoints from [Research tools](../../CONTRIBUTING.md#research-tools). Claude Code and VS Code Copilot read `.mcp.json` automatically when you trust the workspace.

If your agent uses a separate MCP configuration file (such as Codex CLI or OpenCode), add the Context7 and Exa URLs from [Research tools](../../CONTRIBUTING.md#research-tools) in your user-level configuration.

## Add voice input

Speaking a prompt captures more context than typing a single short sentence when you describe a bug or plan a change. Use any of these on your laptop while the agent runs in Ubuntu:

- macOS Dictation: enable in **System Settings** > **Keyboard** > **Dictation** and double-press the Dictation key.
- Windows Voice Typing: press Windows+H in any text field or terminal.
- Built-in microphone button: available in most desktop agent apps and VS Code chat panels.
- [Superwhisper](https://superwhisper.com/) (macOS): local push-to-talk speech-to-text if you dictate technical terms regularly.

## Verify your setup

Open your agent inside the `innex-1` repository on Ubuntu and run these four checks:

1. Ask: `What Ubuntu, ROS 2, Gazebo, and JetPack versions does this repository use?` Confirm that the answer matches [AGENTS.md](../../AGENTS.md#versions).
2. Ask: `Which skills are available in .agents/skills/?` Confirm that it lists `ros2-engineering-skills`, `verify`, `walkthrough`, `teaching-prose`, and `technical-docs`.
3. Ask: `Use Context7 or Exa to check how ROS 2 Jazzy XML launch files declare a launch argument.` Confirm that the agent calls an MCP tool instead of answering from memory alone.
4. Ask: `Run colcon test from the workspace root and report the summary.` Confirm that the agent executes the command inside Ubuntu and reports `0 errors` and `0 failures`.
