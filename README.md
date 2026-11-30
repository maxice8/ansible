# Mashu: Ubuntu + Pyinfra + Podman Quadlets

This repository configures Mashu (Ubuntu 26.04 ARM64) with **Pyinfra**,
**Podman Quadlets** (`/etc/containers/systemd/`), and **host-side SOPS** secret
decryption.

## Architecture

- **Applications (Podman Quadlets)**: Traefik, Pomerium, Pocket ID, Forgejo,
  Forgejo Runner, Syncthing, Release Argus, Pingvin Share X, Backrest, and
  Netdata run as systemd-managed Podman Quadlets with persistent `.volume`
  units under `/var/lib/containers/storage/volumes/`.
- **Network Isolation (`.network` Quadlets)**:
  - `homelab-ingress.network` (`Internal=true`): Traefik ↔ Forgejo, Pocket ID,
    Pingvin Share, Pomerium.
  - `homelab-pomerium.network` (`Internal=true`): Pomerium ↔ Argus, Syncthing,
    Backrest, Netdata.
  - `homelab-egress.network`: Outbound NAT bridge attached only to containers
    that require internet access (Pingvin Share has zero internet egress).
- **Host Services**: Native Ubuntu `tailscaled` (preserving
  `/var/lib/data/tailscale/tailscaled.state`), lingered rootless `podman.socket`
  for `runner-engine` in `user-5009.slice`, `homelab-firewall.service`
  (`nftables`), `homelab-backup-capture.timer`, and `sops-secrets.service`.
- **Host-Side SOPS Secrets**: `secrets/mashu.sops.yaml` is uploaded encrypted to
  `/etc/sops/mashu.sops.yaml` and decrypted on Mashu using
  `/etc/sops/age/key.txt` by `/usr/local/sbin/sync-sops-secrets` into:
  - Podman secrets (`podman secret`) for Quadlet `Secret=` directives.
  - `/run/homelab-secrets/` (tmpfs `0400 root:root`) for native systemd
    `LoadCredential=` units.

## Usage

```sh
make dry                         # Preview changes across all tasks
make deploy                      # Apply all tasks to Mashu
make deploy TASKS=traefik,argus  # Apply selected tasks only
make test                        # Verify HTTPS endpoints, containers, and Tailscale SSH
make secret service=pomerium     # Edit encrypted secrets in secrets/mashu.sops.yaml
make lint                        # Run ruff checks
```

## Fresh Host Secret Key

Before the first deployment on a fresh host, install the SOPS age identity:

```sh
ssh ubuntu@2603:c025:4005:8f7e:0:b837:618:268c 'sudo install -d -m 0700 /etc/sops/age &&
  sudo sh -c "set -C; umask 077; cat > /etc/sops/age/key.txt"' < .age-key.txt
```
