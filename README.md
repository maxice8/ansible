# Mashu: Fedora bootc + Podman Quadlets

This repository builds Mashu (`aarch64`) as a single immutable **Fedora 45
`bootc`** OCI image (`Containerfile` + `rootfs/mashu/`). The image bakes in the
base OS configuration, **Podman Quadlets**, **`nftables`** rules, application
configs, backup and heartbeat timers, `sops`, and the encrypted
`secrets.sops.yaml` file.

## Architecture

- **Base OS and services (`Containerfile` + `rootfs/mashu/`)**:
  - Built from `quay.io/fedora/fedora-bootc:45`, adding `tailscale`,
    `zram-generator-defaults`, and static `sops` (`v3.13.3`).
  - Copies all host files under `rootfs/mashu/`, including users, SSH keys,
    NetworkManager config, `sysctl.d`, `journald.conf.d`, `nftables.conf`,
    systemd timers, `/usr/share/homelab/` app configs, and
    `/usr/share/containers/systemd/` Quadlets.
  - Built and pushed to `git.maxice8.com/max/mashu` as `:latest` and
    `:<commit-sha>` by `.forgejo/workflows/bootc-image.yaml`.
  - On Mashu, `bootc-fetch-apply-updates.timer` polls every 5 minutes and
    applies new builds automatically.
- **Boot-time secrets and Tailscale (`homelab-secrets.service`)**:
  - Mashu stores only one host secret file outside the image: its SOPS age
    private key at `/var/lib/homelab/age.key` (`0400 root:root`).
  - On boot, `/usr/libexec/homelab/sync-secrets` decrypts
    `/usr/share/homelab/secrets.sops.yaml`, updates changed Podman secrets, and
    writes host credentials (`netdata_heartbeat_url`,
    `syncthing_heartbeat_url`, `tailscale_auth_key`) to `/run/credstore/`.
  - `homelab-tailscale-enroll.service` runs once if `tailscaled` is not yet
    connected.
- **Network Isolation (`.network` Quadlets)**:
  - `homelab-ingress.network` (`Internal=true`): Traefik ↔ Forgejo, Pocket ID,
    Pingvin Share, Pomerium.
  - `homelab-pomerium.network` (`Internal=true`): Pomerium ↔ Syncthing,
    Backrest, Netdata.
  - `homelab-egress.network`: Outbound NAT bridge attached only to containers
    that require internet access (Pingvin Share has zero internet egress).

## Usage

```sh
make help                              # List helpers
make build HOST=mashu                  # Build git.maxice8.com/max/mashu:latest (arm64)
make vm                                # Build local image and boot an ephemeral bcvk VM
make bootc-upgrade                     # Run bootc upgrade on mashu over SSH
make bootstrap                         # Show pristine host bootc bootstrap usage
make secret                            # Edit encrypted secrets in rootfs/mashu
make lint                              # Run shellcheck on shell scripts
make test                              # Run unit tests
```

`make vm` builds the host image for your local CPU architecture (`VM_ARCH`), adds a local-only SSH drop-in for `bcvk ephemeral run-ssh` without modifying the production image, and starts an ephemeral VM (`VM_MEMORY=4G`, `VM_VCPUS=2`) that shuts down on exit. Because `/var/lib/homelab/age.key` is absent inside the VM, `homelab-secrets.service` and `homelab-tailscale-enroll.service` skip cleanly.

Patch and floating-tag container updates are sent by `diun` and applied 5
minutes later by `podman-auto-update.timer`. For major tag bumps, app config
edits, or secret rotation, update the files under `rootfs/mashu/` and merge to
`master`.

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

# Restart the host, clean old OS directories, and install the host age key.
ssh "$SSH_TARGET" sudo reboot
ssh "$HOST" sudo bash -s -- --phase cleanup --confirm-cleanup < scripts/bootstrap_bootc.sh
ssh "$HOST" 'sudo install -d -m 0700 /var/lib/homelab && sudo install -m 0400 /dev/stdin /var/lib/homelab/age.key' < .age-key.txt
ssh "$HOST" sudo systemctl start homelab-secrets.service homelab-tailscale-enroll.service
```
