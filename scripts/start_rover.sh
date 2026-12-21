#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
# shellcheck disable=SC1091
source "$root/scripts/env.sh" jetson
exec ros2 launch innex_bringup rover_bringup.launch.xml "$@"
