# Mashu: Ubuntu + systemd-sysext/confext + Podman Quadlets

This repository configures Mashu (Ubuntu 26.04 ARM64) using **`systemd-sysext`**
and **`systemd-confext`** squashfs images (with write-back mutable overlays)
driven by a thin **Pyinfra** deployment layer, **Podman Quadlets**, and
workstation-side **SOPS** secret management.

## Architecture

- **`systemd-sysext` (`mashu.raw` → `/usr`)**: Ships all 10 Podman Quadlets and
  3 networks (`/usr/share/containers/systemd/`), static app configs and
  `nftables.conf` (`/usr/share/homelab/`), `nftables.service` drop-in, host
  timers and units (`/usr/lib/systemd/system/`), `sysusers.d`, `tmpfiles.d`,
  `sysctl.d`, `journald.conf.d`, `/usr/libexec/homelab/backup-capture`, and a
  per-unit SHA-256 `manifest.json`.
- **`systemd-confext` (`mashu-etc.raw` → `/etc`)**: Strictly additive `/etc`
  policy (`sshd_config.d/10-homelab.conf`, `apt.conf.d/52*`,
  `sources.list.d/tailscale.list`).
- **Write-Back Mutable Overlays**: `/var/lib/extensions.mutable/{usr,etc,opt}`
  symlink to `/{usr,etc,opt}` with `Mutable=auto`, so `apt` and
  `unattended-upgrades` write directly to the real rootfs and stay in sync with
  `dpkg`.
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
- **Thin Pyinfra Layer (`tasks/`)**:
  - `bootstrap`: Base `apt` packages, `/etc/subuid` + `/etc/subgid`, netplan
    IPv6, mutable overlay symlinks, and `systemd-sysext` cold-boot drop-in.
  - `secrets`: Decrypts `secrets/mashu.sops.yaml` locally and syncs Podman
    secrets (`podman secret`) and `/etc/homelab-secrets/*`.
  - `extensions`: Packs and uploads `mashu.raw` + `mashu-etc.raw`, atomically
    swaps symlinks, runs `refresh` with `sshd -t` / `nft --check` rollback
    guards, and restarts only changed units.
  - `runtime`: Configures lingered rootless `podman.socket` for `runner-engine`
    and enrolls `tailscaled`.

## Usage

```sh
make help                              # List helpers and versioned services
make build-extensions                  # Build build/mashu.raw and build/mashu-etc.raw
make update forgejo 17.0.2 dry_run=1   # Preview a version update
make update forgejo 17.0.2             # Update inventory.py and commit
make secret                            # Edit encrypted secrets in secrets/mashu.sops.yaml
make lint                              # Run ruff check and format check
make test                              # Run unit tests

pyinfra --dry --sudo inventory.py deploy.py
pyinfra --sudo inventory.py deploy.py
TASKS=extensions pyinfra --sudo inventory.py deploy.py
```
