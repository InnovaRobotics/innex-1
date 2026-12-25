# Set up a coding agent

Complete [Onboarding](../../ONBOARDING.md) first so your Ubuntu 24.04 workspace builds and passes `colcon test`. Then pick one agent, connect it to Ubuntu, and run the four checks at the end of this page.

## Pick an agent

All of the tools below read `AGENTS.md` and `.agents/skills/`. Prices and limits change, so check the linked vendor page before subscribing.

### Start for free

- [GitHub Copilot Student](https://github.com/education/students) is free for verified University of Leicester students. Verify your university email through GitHub Education to use Copilot in VS Code (including Agent mode) and Copilot CLI. It uses automatic model selection and excludes third-party agents (see [GitHub Copilot plans](https://docs.github.com/en/copilot/get-started/plans)).
- [Google Antigravity](https://antigravity.google/docs/getting-started/) has a free individual tier with weekly rate limits across its app, editor extensions and terminal CLI (`agy`). As of December 2026, the free tier includes Gemini Helium and Gemini Hydrogen ([Antigravity pricing](https://antigravity.google/pricing/)). Install the CLI inside Ubuntu:
  ```bash
  curl -fsSL https://antigravity.google/cli/install.sh | bash
  ```

### Paid options

If you hit free rate limits or want to choose stronger models manually, these plans work well with `innex-1`:

- [Google Antigravity with Google AI Pro](https://antigravity.google/pricing/) is the team's recommendation (£18.99/month in the UK as of December 2026 on [Google One](https://one.google.com/intl/en_uk/about/google-ai-plans/)). It adds Gemini Neon, Gemini Carbon, Orchestrator, Claude Sonnet 5.5 (thinking) and Claude Opus 5.5 (thinking), with quotas that reset every 5 hours and higher weekly limits. Check Google's [student AI page](https://one.google.com/intl/en_uk/about/articles/google-ai-for-students/) first, as eligible students can get a year of Google AI Plus (£4.49/month standard UK price) or Google AI Pro free of charge.
- [GitHub Copilot Pro](https://github.com/features/copilot/plans) ($10 USD/month as of December 2026) adds manual model selection, a monthly credit allowance and third-party agents in VS Code and Copilot CLI.
- [Claude Code](https://code.claude.com/docs/en/overview) runs in your terminal, IDE or desktop app with a Claude Pro subscription ($20 USD/month billed monthly before tax as of December 2026, see [Claude pricing](https://claude.com/pricing)). Install inside Ubuntu:
  ```bash
  curl -fsSL https://claude.ai/install.sh | bash
  ```
- [OpenAI Codex CLI](https://learn.chatgpt.com/docs/codex/cli) runs in your terminal or IDE with a ChatGPT Plus subscription (£20/month in the UK as of December 2026). Install inside Ubuntu:
  ```bash
  curl -fsSL https://chatgpt.com/codex/install.sh | sh
  ```

### Open-source option

[OpenCode](https://opencode.ai/docs/) is an open-source terminal, desktop and web agent that reads `AGENTS.md` and `.agents/skills/`. Install it inside Ubuntu and connect your own provider or subscription:

```bash
curl -fsSL https://opencode.ai/v2/install | bash
```

## Compare models with benchmarks

If you want to compare models before paying for one, check two public benchmarks that test real repository and terminal work:

- [FrontierCode 2.0](https://cognition.com/frontiercode) grades whether a maintainer would merge an agent's pull request across multi-file repositories, and plots score against cost.
- [Terminal-Bench](https://www.tbench.ai/) measures how reliably an agent finishes shell, build and debugging tasks in a Linux terminal.

## Connect to Ubuntu

Edit and run commands inside Ubuntu 24.04 so every build and test uses ROS 2 Jazzy.

### Mac with a UTM virtual machine

1. Install [VS Code](https://code.visualstudio.com/) on macOS and add the **Remote - SSH** extension (`ms-vscode-remote.remote-ssh`).
2. Start your UTM virtual machine and find its IP address (see [Connect over SSH](../setup-mac.md#connect-over-ssh)).
3. Press Cmd+Shift+P, choose **Remote-SSH: Connect to Host**, and enter `USERNAME@IP_ADDRESS`.
4. Open your cloned `innex-1` folder inside Ubuntu.
5. Run terminal agents (`agy`, `claude`, `codex` or `opencode`) in VS Code's integrated terminal, or from a macOS terminal over `ssh USERNAME@IP_ADDRESS`.

### Windows with WSL

1. Install [VS Code](https://code.visualstudio.com/) on Windows and add the **WSL** extension (`ms-vscode-remote.remote-wsl`).
2. Open an Ubuntu 24.04 terminal (see [Open Ubuntu](../setup-windows.md#open-ubuntu)), move to your cloned `innex-1` folder, and run `code .`.
3. Run terminal agents in the Ubuntu WSL terminal or VS Code's integrated terminal.

### Native Ubuntu

Open the `innex-1` folder directly in VS Code, or run your terminal agent from the repository root.

## Connect Context7 and Exa

Claude Code and VS Code Copilot read the repo's `.mcp.json` file automatically once you trust the workspace. If your tool uses a separate MCP config file (for example Codex CLI or OpenCode), add the two URLs from [Research tools](../../CONTRIBUTING.md#research-tools) in your user config.

## Check that it works

Start your agent inside the `innex-1` folder in Ubuntu and ask these four prompts:

1. `What Ubuntu, ROS 2, Gazebo, and JetPack versions does this repository use?` Confirm the answer matches [AGENTS.md](../../AGENTS.md#versions).
2. `Which skills are available in .agents/skills/?` Confirm it lists `ros2-engineering-skills`, `verify`, `walkthrough`, `teaching-prose` and `technical-docs`.
3. `Use Context7 or Exa to check how ROS 2 Jazzy XML launch files declare a launch argument.` Confirm it calls an MCP tool.
4. `Run colcon test from the workspace root and report the summary.` Confirm it runs inside Ubuntu and reports `0 errors` and `0 failures`.
