#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
role=laptop
if [[ ${1:-} == local ]]; then
  role=local
  shift
fi
# shellcheck disable=SC1091
source "$root/scripts/env.sh" "$role"
exec ros2 launch innex_bringup operator.launch.xml "$@"
