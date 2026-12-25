#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
# shellcheck disable=SC1091
source config/network.env

usage() {
  cat <<HELP
Usage: ./scripts/deploy_jetson.sh <git-ref> [--host $INNEX_LAN_HOST|$INNEX_USB_HOST]
       [--no-build] [--comm-check] [--band 2.4|5] [--allow-tailscale]
The default host is $INNEX_LAN_HOST. Use --allow-tailscale with --host $INNEX_TAILSCALE_HOST.
--comm-check is read-only: it verifies the deployed commit (default HEAD), the Wi-Fi band,
and clock drift without transferring files, stepping the clock, or writing a log entry.
--band is the band the comm check expects: 5 (GHz, the default) or 2.4 (channel 1 only).
HELP
}
die() { echo "$*" >&2; exit 1; }
host=$INNEX_LAN_HOST ref='' build=1 check=0 tailscale=0 band=5
while (( $# )); do
  case $1 in
    -h|--help) usage; exit 0 ;;
    --host) host=${2:?Give the SSH host after --host.}; shift ;;
    --no-build) build=0 ;;
    --comm-check) check=1; build=0 ;;
    --band) band=${2:?Give 2.4 or 5 after --band.}; shift ;;
    --allow-tailscale) tailscale=1 ;;
    -*) die "Unknown option $1" ;;
    *) [[ -z $ref ]] || die 'Give one Git reference.'; ref=$1 ;;
  esac
  shift
done
case $host in
  "$INNEX_TAILSCALE_HOST") (( tailscale )) || die 'Tailscale requires --allow-tailscale.' ;;
  "$INNEX_LAN_HOST"|"$INNEX_USB_HOST") ;;
  *) die "Unknown SSH host $host" ;;
esac
[[ $band == 2.4 || $band == 5 ]] || die 'Give 2.4 or 5 after --band.'
if [[ -z $ref && $check == 0 ]]; then usage >&2; exit 2; fi
ref=${ref:-HEAD}
sha=$(git rev-parse --verify "${ref}^{commit}")
remote=(ssh -o BatchMode=yes -l "$INNEX_JETSON_USER" "$host")
# SSH joins arguments into one shell command. Quote each value for the Jetson's Bash.
printf -v args ' %q' "$INNEX_JETSON_WS" "$sha" "$check" "$INNEX_JETSON_IP" \
  "$INNEX_JETSON_ETH_IP" "$INNEX_CPU_LIMIT" "${INNEX_SSID:-}" "$band"
head=$("${remote[@]}" "bash -s --$args" <<'PREFLIGHT'
set -euo pipefail
export LC_ALL=C
exec 3>&1 >&2
die() { echo "$*"; exit 1; }
cd "${1/#\~\//$HOME/}"
status=$(git status --porcelain)
[[ -z $status ]] || die 'The Jetson workspace has local changes. Stop deployment.'
head=$(git rev-parse HEAD)
[[ $3 == 0 || $head == "$2" ]] || die "Expected $2 on the Jetson. Found $head."
mode=$(sudo -n nvpmodel -q)
echo "$mode"
[[ $mode =~ (^|[[:space:]])25W([[:space:]]|$) && $mode != *MAXN* ]] || die 'The Jetson must use 25 W mode.'
limit=$(tr -d '[:space:]' < "$6")
echo "CPU limit $limit kHz"
[[ $limit =~ ^[0-9]+$ ]] || die "Cannot read CPU frequency limit from $6."
(( limit <= 1350000 )) || die "CPU limit $limit kHz exceeds 25 W limit (1344000 kHz). Check nvpmodel.service and nvidia-cdi-refresh.service."
systemctl is-active nvpmodel.service || die 'Check nvpmodel.service and nvidia-cdi-refresh.service.'

wifi=$(iw dev | awk '$1 == "Interface" && !found++ {print $2}')
[[ $(iw dev "$wifi" get power_save) == *': off' ]] || die 'Switch off Wi-Fi power saving.'
rfkill -rn -o TYPE,SOFT,HARD | awk '$1=="bluetooth" && $2!="blocked" && $3!="blocked" {exit 1}' ||
  die 'Block Bluetooth before deployment.'
ips=$(ip -o -4 addr show up | awk -F'[ /]+' '{print $4}')
if grep -Fxq "$4" <<<"$ips" && grep -Fxq "$5" <<<"$ips"; then
  die 'Disconnect one of the two links to the rover router.'
fi
if (( $3 )); then
  link=$(iw dev "$wifi" link)
  echo "$link"
  ssid=$(sed -n 's/^[[:space:]]*SSID: //p' <<<"$link")
  [[ -n $ssid && $ssid == "${7:-$ssid}" ]] || die 'Check the assigned Wi-Fi name.'
  if [[ $8 == 2.4 ]]; then
    freq=2412 fix='switch on 2.4 GHz, then move the Jetson to rover-24'  # channel 1
  else
    freq='5[0-8][0-9]{2}' fix='move the Jetson to rover-5, then switch off 2.4 GHz'
  fi
  grep -Eq "^[[:space:]]*freq: $freq([.]0+)?\$" <<<"$link" || die "Wrong Wi-Fi band: $fix."
  listener=$(ss -H -ltn 'sport = :8765')
  if [[ -z $listener ]] && pgrep -f foxglove_bridge >/dev/null; then
    die 'Foxglove Bridge is running without a listener on port 8765.'
  fi
  echo "${listener:-Foxglove Bridge is off. Check port 8765 when it runs.}"
fi

python3 -c 'import small_gicp' ||
  echo 'Warning: LiDAR odometry cannot start. See "Install the LiDAR matcher" in docs/jetson.md.'
if command -v chronyc >/dev/null; then chronyc tracking || echo 'No chrony tracking data.'; fi
echo "$head" >&3
PREFLIGHT
)

# Sample after SSH connects. A slow login must not trigger a clock correction.
clock_delta() {
  local epoch
  epoch=$("${remote[@]}" 'date -u +%s') || return 1
  [[ $epoch =~ ^[0-9]+$ ]] || die 'Cannot read the Jetson clock.'
  echo $((epoch - $(date -u +%s)))
}
step_clock() {
  "${remote[@]}" "bash -s -- $1" <<'CLOCK'
set -eu
# Check both launch commands and standalone nodes that load ROS libraries.
busy() { echo 'Cannot rule out an active ROS node. Leave the clock unchanged.' >&2; exit 1; }
if pgrep -f 'ros2|rover_bringup|--ros-args' >/dev/null; then busy
else [[ $? == 1 ]] || busy
fi
sudo -n awk '/\/librcl(cpp)?\.so/ {exit 2}' /proc/[0-9]*/maps || busy
if [[ $1 == chrony ]]; then sudo -n chronyc makestep || true
else sudo -n date -u -s "@$(($(date -u +%s) - $1))"
fi
CLOCK
}
delta=$(clock_delta)
echo "Jetson clock difference $delta s"
if (( delta < -1 || delta > 1 )); then
  if (( check )); then
    die "Jetson clock difference is $delta s (must be within [-1, 1] s)."
  fi
  step_clock chrony
  delta=$(clock_delta)
  if (( delta < -1 || delta > 1 )); then
    step_clock "$delta"
    delta=$(clock_delta)
  fi
  (( delta >= -1 && delta <= 1 )) || die "Jetson clock difference is still $delta s."
fi

if (( ! check )); then
  bundle=/dev/null tip=''
  if [[ $head != "$sha" ]]; then
    bundle=$(mktemp)
    # A bundle needs a named ref even when the operator gives a raw SHA.
    tip=refs/innex-deploy/${bundle##*/}
    trap 'git update-ref -d "$tip" "$sha"; rm -f "$bundle"' EXIT
    git update-ref "$tip" "$sha" ''
    git bundle create "$bundle" "$tip"
  fi
  printf -v args ' %q' "$INNEX_JETSON_WS" "$sha" "$ref" "$tip" "$build" "$delta"
  # Keep standard input free for the binary bundle.
  printf -v finish '%q' "$(cat <<'FINISH'
set -eo pipefail
cd "${1/#\~\//$HOME/}"
if [[ -n $4 ]]; then
  bundle=$(mktemp)
  trap 'rm -f "$bundle"' EXIT
  cat >"$bundle"
  git fetch --no-tags "$bundle" "$4"
  status=$(git status --porcelain)
  [[ -z $status ]] || exit 1
  git checkout --detach "$2"
fi
[[ $(git rev-parse HEAD) == "$2" ]] || exit 1
if (( $5 )); then
  # shellcheck disable=SC1091
  source /opt/ros/jazzy/setup.bash
  colcon build --base-paths src
fi
printf '%s | %s | %s | 25W | %s | %s\n' "$(date -u +%FT%TZ)" "$2" "$3" "$(uname -r)" "$6" >> ~/innex-deploy.log
FINISH
)"
  "${remote[@]}" "bash -c $finish deploy$args" <"$bundle"
fi
echo "Verified $sha on $host."
if (( check )); then
  echo 'UKL comm check (15 minutes)
1. Show the judges every wireless component on the rover.
2. Demonstrate wireless control from the laptop.
3. On request, move the Jetson to rover-5, then switch off 2.4 GHz. Drive again on 5 GHz.'
fi
