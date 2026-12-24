#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
# shellcheck disable=SC1091
source "$root/scripts/env.sh" jetson
# Fast DDS never finds the laptop if ROS 2 starts before the network is ready.
until [[ -n $(ip -4 addr show up to "$INNEX_JETSON_IP") ]]; do
  echo "Waiting for address $INNEX_JETSON_IP. Check the rover Wi-Fi."
  sleep 1
done
exec ros2 launch innex_bringup rover_bringup.launch.xml "$@"
