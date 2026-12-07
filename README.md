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
    under `/etc/<app>/`, SOPS secrets (`podman secret` or `/etc/credstore/`),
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
uv venv && uv pip install -r requirements.txt  # Install local CLI and test tools
make help                              # List helpers
make build HOST=mashu                  # Build git.maxice8.com/max/mashu:latest (arm64)
make deploy                            # Deploy Quadlets, secrets, and firewall rules
make bootc-upgrade                     # Run bootc upgrade on mashu over SSH
make bootstrap                         # Show pristine host bootc bootstrap usage
make requirements                      # Compile requirements.txt from requirements.in with uv
make secret                            # Edit encrypted secrets in secrets/mashu.sops.yaml
make lint                              # Run ruff check and format check
make test                              # Run unit tests

TASKS=forgejo make deploy              # Deploy only Forgejo and its nftables rule
```

## Break-glass recovery

Use these procedures when `git.maxice8.com` is not available. Set `HOST` to the target host name (`mashu` or another host under `rootfs/`).

### Update a running host without the registry

```bash
HOST=mashu

# Build the image locally and transfer it to the host container storage.
make build HOST="$HOST" IMAGE_TAG="localhost/$HOST:breakglass"
podman save "localhost/$HOST:breakglass" | ssh "$HOST" sudo podman load

# Switch bootc to the local image and restart the host.
ssh "$HOST" sudo bootc switch --transport containers-storage "localhost/$HOST:breakglass"
ssh "$HOST" sudo reboot

# After git.maxice8.com is available, switch back to the registry image.
ssh "$HOST" sudo bootc switch "git.maxice8.com/max/$HOST:latest"
```

### Bootstrap a new host without the registry

```bash
HOST=mashu
SSH_TARGET="<new-host>"

# Build the image locally and transfer it to the new host.
make build HOST="$HOST" IMAGE_TAG="localhost/$HOST:bootstrap"
podman save "localhost/$HOST:bootstrap" | ssh "$SSH_TARGET" sudo podman load

# Install bootc from local storage and set the future registry reference.
ssh "$SSH_TARGET" sudo bash -s -- --phase install \
  --image "localhost/$HOST:bootstrap" \
  --target-imgref "git.maxice8.com/max/$HOST:latest" \
  --skip-fetch-check < scripts/bootstrap_bootc.sh

# Restart the host, then remove the previous OS directories and deploy services.
ssh "$SSH_TARGET" sudo reboot
ssh "$HOST" sudo bash -s -- --phase cleanup --confirm-cleanup < scripts/bootstrap_bootc.sh
make deploy
```
