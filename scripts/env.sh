#!/usr/bin/env bash
# Source this file in each Bash terminal before you start ROS 2.
if [[ ${BASH_SOURCE[0]} == "$0" ]]; then
  echo 'Source this file instead. Use source scripts/env.sh <jetson|laptop|local>.' >&2
  exit 2
fi

_innex_env() {
  local root setup peer='' nounset=0
  if [[ $# != 1 || ! $1 =~ ^(jetson|laptop|local)$ ]]; then
    echo 'Use source scripts/env.sh <jetson|laptop|local>.' >&2
    return 2
  fi
  root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd) || return 1
  if [[ -f $root/config/network.env ]]; then
    # shellcheck disable=SC1091
    source "$root/config/network.env" || return 1
  fi
  case $1 in
    jetson) peer=${INNEX_LAPTOP_IP:-} ;;
    laptop) peer=${INNEX_JETSON_IP:-} ;;
  esac
  if [[ $1 != local && -z $peer ]]; then
    echo 'Set the peer address in config/network.env.' >&2
    return 1
  fi

  # Some setup hooks read unset variables. Restore the caller's option on failure too.
  [[ $- == *u* ]] && nounset=1
  for setup in /opt/ros/jazzy/setup.bash "$root/install/setup.bash"; do
    [[ -f $setup ]] || continue
    set +u
    # shellcheck disable=SC1090
    if ! source "$setup"; then
      if (( nounset )); then set -u; fi
      return 1
    fi
    if (( nounset )); then set -u; fi
  done

  unset ROS_LOCALHOST_ONLY ROS_DISCOVERY_SERVER
  unset FASTDDS_DEFAULT_PROFILES_FILE
  # Load the 32 MB Fast DDS shared-memory profile so large LiDAR clouds are not dropped.
  export FASTRTPS_DEFAULT_PROFILES_FILE="${INNEX_FASTRTPS_PROFILE:-$root/config/fastdds_large_clouds.xml}"
  export RMW_IMPLEMENTATION=rmw_fastrtps_cpp
  export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
  export ROS_DOMAIN_ID="${ROS_DOMAIN_ID:-${INNEX_DOMAIN_ID:-42}}"
  if [[ -n $peer ]]; then
    export ROS_STATIC_PEERS="$peer"
  else
    unset ROS_STATIC_PEERS
  fi
  printf '%s | Fast DDS | domain %s | peer %s | If you changed role or peer, run ros2 daemon stop.\n' \
    "$1" "$ROS_DOMAIN_ID" "${peer:-none}"
}

_innex_env "$@" || return $?
unset -f _innex_env
