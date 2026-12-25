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
if [[ $role == laptop ]]; then
  # Fast DDS never finds the rover if ROS 2 starts before the network is ready.
  until [[ -n $(ip -4 addr show up to "$INNEX_LAPTOP_IP") ]]; do
    echo "Waiting for address $INNEX_LAPTOP_IP. Check the cable to the router."
    sleep 1
  done

  # Keep the laptop awake while driving, even with the lid closed.
  awake=(systemd-inhibit --what=sleep:idle:handle-lid-switch --who=INNEX --why=Driving)
  if "${awake[@]}" true; then
    exec "${awake[@]}" ros2 launch innex_bringup operator.launch.xml "$@"
  fi
  echo 'WARNING: The laptop can go to sleep. Keep the lid open.' >&2
fi
exec ros2 launch innex_bringup operator.launch.xml "$@"
