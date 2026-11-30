# Mashu: Ubuntu + Pyinfra + Podman Quadlets

This repository configures Mashu (Ubuntu 26.04 ARM64) with **Pyinfra**,
**Podman Quadlets** (`/etc/containers/systemd/`), and **host-side SOPS** secret
decryption.

## Architecture

- **Applications (Podman Quadlets)**: Traefik, Pomerium, Pocket ID, Forgejo,
  Forgejo Runner, Syncthing, Pingvin Share X, Backrest, and Netdata run as
  systemd-managed Podman Quadlets with persistent `.volume` units under
  `/var/lib/containers/storage/volumes/`.
- **Network Isolation (`.network` Quadlets)**:
  - `homelab-ingress.network` (`Internal=true`): Traefik ↔ Forgejo, Pocket ID,
    Pingvin Share, Pomerium.
  - `homelab-pomerium.network` (`Internal=true`): Pomerium ↔ Syncthing,
    Backrest, Netdata.
  - `homelab-egress.network`: Outbound NAT bridge attached only to containers
    that require internet access (Pingvin Share has zero internet egress).
- **Host Services**: Native Ubuntu `tailscaled` (preserving
  `/var/lib/data/tailscale/tailscaled.state`), lingered rootless `podman.socket`
  for `runner-engine` in `user-5009.slice`, `podcheck.timer` (daily notify-only
  Podman image update checks via Discord), `homelab-firewall.service`
  (`nftables`), `homelab-backup-capture.timer`, and `sops-secrets.service`.
- **Host-Side SOPS Secrets**: `secrets/mashu.sops.yaml` is uploaded encrypted to
  `/etc/sops/mashu.sops.yaml` and decrypted on Mashu using
  `/etc/sops/age/key.txt` by `/usr/local/sbin/sync-sops-secrets` into:
  - Podman secrets (`podman secret`) for Quadlet `Secret=` directives.
  - `/run/homelab-secrets/` (tmpfs `0400 root:root`) for native systemd
    `LoadCredential=` units.

## Usage

Update pinned versions or secrets with Make, then run Pyinfra directly:

```sh
make help                              # List versioned and secret services
make update forgejo 17.0.2 dry_run=1   # Preview a version update
make update forgejo 17.0.2             # Update inventory.py and commit
make secret service=pomerium           # Edit encrypted secrets in secrets/mashu.sops.yaml
make check-updates                     # Validate update mappings
make lint                              # Run ruff checks

pyinfra --dry --sudo inventory.py deploy.py
pyinfra --sudo inventory.py deploy.py
TASKS=forgejo pyinfra --sudo inventory.py deploy.py
```

## Fresh Host Secret Key

Before the first deployment on a fresh host, install the SOPS age identity:

```sh
ssh ubuntu@2603:c025:4005:8f7e:0:b837:618:268c 'sudo install -d -m 0700 /etc/sops/age &&
  sudo sh -c "set -C; umask 077; cat > /etc/sops/age/key.txt"' < .age-key.txt
```
