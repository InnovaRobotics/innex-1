#!/usr/bin/env bash
set -euo pipefail

REPO="InnovaRobotics/innex-1"
TAG="fixtures-v2"
BASE_URL="https://github.com/${REPO}/releases/download/${TAG}"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT_DIR="${ROOT_DIR}/bags/fixtures"

CI_FILE="moon_yard_ci_15s.mcap"
CI_SHA256="a21b6b767c47d5edb8b8a902cf6d7a5c7479b990f87a1332780413b63aa5347b"

FULL_FILE="moon_yard_cycle.mcap"
FULL_SHA256="de1016418f0cd93c860c1d330cbf890952ebdcbfeb88369fb5555990fb521929"

INCLUDE_FULL=0
for arg in "$@"; do
  case "${arg}" in
    --full) INCLUDE_FULL=1 ;;
    -h|--help)
      echo "Usage: $0 [--full]"
      echo "Download Moon Yard MCAP fixtures from GitHub Release ${TAG} into bags/fixtures/."
      echo "Pass --full to also download the 74-second moon_yard_cycle.mcap benchmark bag."
      exit 0
      ;;
    *)
      echo "Unknown option: ${arg}" >&2
      exit 2
      ;;
  esac
done

sha256_of() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | awk '{print $1}'
  else
    shasum -a 256 "$1" | awk '{print $1}'
  fi
}

fetch_asset() {
  local name="$1"
  local expected="$2"
  local dest="${OUT_DIR}/${name}"
  local tmp="${dest}.part"

  if [ -f "${dest}" ] && [ "$(sha256_of "${dest}")" = "${expected}" ]; then
    echo "OK (cached): ${dest}"
    return 0
  fi

  mkdir -p "${OUT_DIR}"
  echo "Downloading ${name} from release ${TAG}..."
  curl -fsSL --retry 3 --retry-delay 2 -o "${tmp}" "${BASE_URL}/${name}"

  local actual
  actual="$(sha256_of "${tmp}")"
  if [ "${actual}" != "${expected}" ]; then
    rm -f "${tmp}"
    echo "SHA-256 mismatch for ${name}: expected ${expected}, got ${actual}" >&2
    exit 1
  fi

  mv "${tmp}" "${dest}"
  echo "OK: ${dest}"
}

fetch_asset "${CI_FILE}" "${CI_SHA256}"
if [ "${INCLUDE_FULL}" -eq 1 ]; then
  fetch_asset "${FULL_FILE}" "${FULL_SHA256}"
fi
