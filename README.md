# Mashu: Fedora bootc + Pyinfra + Podman Quadlets

This repository manages Mashu (`aarch64`) using a minimal, immutable **Fedora 45
`bootc`** base OS image paired with **Pyinfra** (`tasks/`), **Podman Quadlets**
(`/etc/containers/systemd/`), per-service **`nftables.d`** ingress drop-ins, and
workstation-side **SOPS** secret management.

## Architecture

- **Base OS Image (`Containerfile` + `rootfs/mashu/`)**:
  - Built from `quay.io/fedora/fedora-bootc:45`, adding `tailscale`, the `max`
    admin user with authorized SSH keys, NetworkManager config for `enp0s6`,
    hardened `sshd`, base `nftables` policy (`include "/etc/nftables.d/*.nft"`),
    `sysctl.d`, `journald.conf.d`, `sysusers.d`, `tmpfiles.d`, and
    `user-5009.slice.d` CI resource limits. Built and pushed to
    `git.maxice8.com/max/mashu` as `:latest` and `:<commit-sha>` by
    `.forgejo/workflows/bootc-image.yaml`.
- **Applications (Pyinfra + Podman Quadlets)**:
  - Each service in `tasks/<service>/` keeps its Quadlets, configs, units, and
    `nftables` drop-ins under `files/` and manages its own `.volume` and
    `.container` Quadlets under `/etc/containers/systemd/`, static app configs
    under `/etc/<app>/`, SOPS secrets (`podman secret` or `/etc/homelab-secrets/`),
    host timers, and any public `/etc/nftables.d/<service>.nft` ingress rules.
  - Traefik, Pomerium, Pocket ID, Forgejo, Forgejo Runner, Syncthing, Pingvin
    Share X, Backrest, Netdata, and Diun run as systemd-managed Podman Quadlets.
- **Network Isolation (`.network` Quadlets)**:
  - `homelab-ingress.network` (`Internal=true`): Traefik ↔ Forgejo, Pocket ID,
    Pingvin Share, Pomerium.
  - `homelab-pomerium.network` (`Internal=true`): Pomerium ↔ Syncthing,
    Backrest, Netdata.
  - `homelab-egress.network`: Outbound NAT bridge attached only to containers
    that require internet access (Pingvin Share has zero internet egress).

## Usage

```sh
make help                              # List helpers and versioned services
make build-image                       # Build git.maxice8.com/max/mashu:latest (arm64)
make deploy                            # Deploy Quadlets, secrets, and firewall rules
make bootc-upgrade                     # Run bootc upgrade on mashu over SSH
make bootstrap                         # Show pristine host bootc bootstrap usage
make update forgejo 17.0.2 dry_run=1   # Preview a version update
make update forgejo 17.0.2             # Update inventory.py and commit
make secret                            # Edit encrypted secrets in secrets/mashu.sops.yaml
make lint                              # Run ruff check and format check
make test                              # Run unit tests

TASKS=forgejo make deploy              # Deploy only Forgejo and its nftables rule
```
