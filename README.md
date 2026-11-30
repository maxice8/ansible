# Mashu: Ubuntu + Pyinfra + Podman Quadlets

This repository configures Mashu (Ubuntu 26.04 ARM64) with **Pyinfra**,
**Podman Quadlets** (`/etc/containers/systemd/`), and **workstation-side SOPS**
secret management.

## Architecture

- **Applications (Podman Quadlets)**: Traefik, Pomerium, Pocket ID, Forgejo,
  Forgejo Runner, Syncthing, Pingvin Share X, Backrest, Netdata, and Diun run as
  systemd-managed Podman Quadlets with persistent `.volume` units under
  `/var/lib/containers/storage/volumes/`.
- **Network Isolation (`.network` Quadlets)**:
  - `homelab-ingress.network` (`Internal=true`): Traefik ↔ Forgejo, Pocket ID,
    Pingvin Share, Pomerium.
  - `homelab-pomerium.network` (`Internal=true`): Pomerium ↔ Syncthing,
    Backrest, Netdata.
  - `homelab-egress.network`: Outbound NAT bridge attached only to containers
    that require internet access (Pingvin Share has zero internet egress).
- **Host Services**: Native Ubuntu `tailscaled`, lingered rootless
  `podman.socket` for `runner-engine` in `user-5009.slice`, `nftables.service`,
  and `homelab-backup-capture.timer`.
- **Workstation-Side SOPS Secrets**: `secrets/mashu.sops.yaml` is decrypted
  locally during `pyinfra` using `.age-key.txt` (or `SOPS_AGE_KEY_FILE`) and
  synced into:
  - Persistent Podman secrets (`podman secret`) for Quadlet `Secret=` directives,
    restarting only services whose secrets changed.
  - Persistent root-only files in `/etc/homelab-secrets/` (`0400 root:root`) for
    native systemd `LoadCredential=` heartbeat units.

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
