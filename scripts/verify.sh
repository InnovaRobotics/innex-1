#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

RUN_SIM=0
RUN_DOCS=0
SKIP_FIRMWARE=0

for arg in "$@"; do
  case "${arg}" in
    --sim) RUN_SIM=1 ;;
    --docs) RUN_DOCS=1 ;;
    --skip-firmware) SKIP_FIRMWARE=1 ;;
    -h|--help)
      cat <<'EOF'
Usage: ./scripts/verify.sh [--sim] [--docs] [--skip-firmware]

Default (fast loop):
  1. Static repository rule linter (tests/test_repo_rules.py)
  2. Teensy native firmware tests (pio test -e native)
  3. ROS 2 build (colcon build --base-paths src)
  4. Fast ROS 2 unit, lint, launch, and MCAP replay tests (skips Gazebo)

Options:
  --sim            Also run full headless Gazebo simulation tests under xvfb-run.
  --docs           Also build the static docs site (node site/build.mjs).
  --skip-firmware  Skip PlatformIO native firmware tests.
EOF
      exit 0
      ;;
    *)
      echo "Unknown option: ${arg}" >&2
      exit 2
      ;;
  esac
done

export ROS_DOMAIN_ID="${ROS_DOMAIN_ID:-$((100 + $$ % 100))}"

find_pio() {
  if command -v pio >/dev/null 2>&1; then
    command -v pio
    return 0
  fi
  for candidate in \
    "${HOME}/.venvs/innex-pio/bin/pio" \
    "${HOME}/.platformio/penv/bin/pio" \
    "${HOME}/.local/bin/pio"; do
    if [ -x "${candidate}" ]; then
      echo "${candidate}"
      return 0
    fi
  done
  return 1
}

echo "==> [1/4] Static repository rule linter"
if [ -f /opt/ros/jazzy/setup.bash ]; then
  # shellcheck disable=SC1091
  set +u
  source /opt/ros/jazzy/setup.bash
  set -u
fi
pytest -v tests/test_repo_rules.py

if [ "${SKIP_FIRMWARE}" -eq 0 ]; then
  echo "==> [2/4] Teensy DriveCore native tests"
  if PIO_BIN="$(find_pio)"; then
    (cd firmware/teensy_drive && "${PIO_BIN}" test -e native)
  else
    echo "ERROR: PlatformIO (pio) not found. Install into a venv:" >&2
    echo "  python3 -m venv ~/.venvs/innex-pio && ~/.venvs/innex-pio/bin/pip install platformio" >&2
    echo "Or pass --skip-firmware if testing ROS packages only." >&2
    exit 1
  fi
else
  echo "==> [2/4] Teensy DriveCore native tests (skipped)"
fi

if [ ! -f /opt/ros/jazzy/setup.bash ]; then
  echo "ERROR: /opt/ros/jazzy/setup.bash not found. Run ./scripts/verify.sh on Ubuntu 24.04 with ROS 2 Jazzy." >&2
  exit 1
fi

echo "==> [3/4] Build ROS 2 workspace"
# shellcheck disable=SC1091
set +u
source /opt/ros/jazzy/setup.bash
set -u
colcon build --base-paths src

echo "==> [4/4] Run ROS 2 tests (ROS_DOMAIN_ID=${ROS_DOMAIN_ID})"
# shellcheck disable=SC1091
set +u
source install/setup.bash
set -u

if [ "${RUN_SIM}" -eq 1 ]; then
  if command -v xvfb-run >/dev/null 2>&1; then
    xvfb-run -a colcon test --base-paths src --event-handlers console_direct+
  else
    colcon test --base-paths src --event-handlers console_direct+
  fi
else
  colcon test --base-paths src --packages-skip innex_sim --event-handlers console_direct+
  colcon test --base-paths src --packages-select innex_sim \
    --ctest-args -E "test_rover_sim|test_worlds" --event-handlers console_direct+
fi
colcon test-result --verbose

if [ "${RUN_DOCS}" -eq 1 ]; then
  echo "==> [docs] Build static documentation site"
  node site/build.mjs
fi
