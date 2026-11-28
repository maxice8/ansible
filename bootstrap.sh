#!/bin/sh
set -eu

if [ "$#" -ne 1 ] || [ -z "$1" ]; then
  printf '%s\n' 'Usage: ./bootstrap.sh <ssh-host>' >&2
  exit 1
fi

ssh -- "$1" 'sudo -n sh -seu' <<'REMOTE'
if [ -z "${SUDO_USER:-}" ]; then
  printf '%s\n' 'Run bootstrap through an administrator account with sudo.' >&2
  exit 1
fi
apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y \
  ca-certificates nix-bin nix-setup-systemd uidmap unattended-upgrades \
  apparmor python3 curl
usermod -aG nix-users "$SUDO_USER"
if [ ! -L /etc/nix/homelab.conf ]; then
  printf 'extra-experimental-features = nix-command flakes\nextra-trusted-users = %s\n' \
    "$SUDO_USER" > /etc/nix/homelab.conf
  chmod 0644 /etc/nix/homelab.conf
fi
if [ ! -f /etc/nix/nix.conf ] || ! grep -qxF '!include /etc/nix/homelab.conf' /etc/nix/nix.conf; then
  printf '\n%s\n' '!include /etc/nix/homelab.conf' >> /etc/nix/nix.conf
fi
systemctl enable nix-daemon.service
systemctl restart nix-daemon.service
REMOTE
