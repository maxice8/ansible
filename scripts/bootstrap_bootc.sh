#!/usr/bin/env bash
# Assimilate a pristine OCI Ubuntu or Fedora host onto Mashu Fedora bootc.
set -euo pipefail

PHASE=""
IMAGE_REF=""
TARGET_IMGREF=""
SKIP_FETCH_CHECK=0
CONFIRM_CLEANUP=0

usage() {
  cat <<'EOF'
Usage: bootstrap_bootc.sh --phase <install|cleanup> [OPTIONS]

Phases:
  install  Install the Mashu Fedora bootc image onto the existing root filesystem
           of a pristine host.
  cleanup  Remove leftover pristine OS directories under /sysroot after rebooting
           into Fedora bootc (requires --confirm-cleanup).

Options:
  --image <ref>          Container image to install (required for --phase install)
  --target-imgref <ref>  Registry ref for future bootc upgrades
  --skip-fetch-check     Pass --skip-fetch-check to bootc install
  --confirm-cleanup      Required with --phase cleanup
  -h, --help             Show this help message
EOF
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --phase)
      PHASE="${2:-}"
      shift 2
      ;;
    --phase=*)
      PHASE="${1#*=}"
      shift
      ;;
    --image)
      IMAGE_REF="${2:-}"
      shift 2
      ;;
    --target-imgref)
      TARGET_IMGREF="${2:-}"
      shift 2
      ;;
    --skip-fetch-check)
      SKIP_FETCH_CHECK=1
      shift
      ;;
    --confirm-cleanup)
      CONFIRM_CLEANUP=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

run_install() {
  if [ -z "$IMAGE_REF" ]; then
    echo "--image is required for --phase install" >&2
    exit 2
  fi

  if ! command -v podman >/dev/null 2>&1; then
    echo "podman is required to run bootc install." >&2
    exit 1
  fi

  mkdir -p /var/lib/containers

  local -a podman_args=(
    run --rm --privileged --pid=host
    -v /:/target -v /dev:/dev -v /var/lib/containers:/var/lib/containers
  )
  if command -v selinuxenabled >/dev/null 2>&1 && selinuxenabled; then
    podman_args+=(--security-opt "label=type:unconfined_t")
  fi

  local -a bootc_args=(
    bootc install to-existing-root
    --acknowledge-destructive
  )
  if [ "$SKIP_FETCH_CHECK" -eq 1 ]; then
    bootc_args+=(--skip-fetch-check)
  fi
  if [ -n "$TARGET_IMGREF" ]; then
    bootc_args+=("--target-imgref=$TARGET_IMGREF")
  fi

  podman "${podman_args[@]}" "$IMAGE_REF" "${bootc_args[@]}"

  echo "bootc install complete. Verify serial console and reboot into Fedora bootc,"
  echo "then run --phase cleanup --confirm-cleanup and copy the host age key to"
  echo "/var/lib/homelab/age.key (mode 0400) before rebooting or starting services."
}

run_cleanup() {
  if [ "$CONFIRM_CLEANUP" -ne 1 ]; then
    echo "Pass --confirm-cleanup to remove old OS directories under /sysroot." >&2
    exit 2
  fi

  if [ ! -d /sysroot/ostree/deploy/default/var ]; then
    echo "Expected /sysroot/ostree/deploy/default/var; is the host booted into bootc?" >&2
    exit 1
  fi

  mount -o remount,rw /sysroot
  trap 'mount -o remount,ro /sysroot 2>/dev/null || true' RETURN

  for legacy in /sysroot/bin /sysroot/etc /sysroot/home /sysroot/lib /sysroot/lib64 \
                /sysroot/opt /sysroot/root /sysroot/sbin /sysroot/snap /sysroot/srv \
                /sysroot/usr /sysroot/var; do
    if [ -e "$legacy" ] || [ -L "$legacy" ]; then
      rm -rf "$legacy"
    fi
  done

  echo "Cleanup complete. Install /var/lib/homelab/age.key (mode 0400) and run"
  echo "'systemctl start homelab-secrets.service homelab-tailscale-enroll.service'."
}

if [ "$(id -u)" -ne 0 ]; then
  echo "Run this script as root." >&2
  exit 1
fi

case "$PHASE" in
  install)
    run_install
    ;;
  cleanup)
    run_cleanup
    ;;
  *)
    usage >&2
    exit 2
    ;;
esac
