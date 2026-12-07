# Mashu

Build and manage the Mashu Fedora 45 `bootc` image from `Containerfile` and `rootfs/mashu/`.

The host keeps only `/var/lib/homelab/age.key` (`0400 root:root`) outside the image. `bootc-fetch-apply-updates.timer` applies pushed images automatically. `podman-auto-update.timer` applies container tag updates automatically.

## Commands

```sh
make help                # List commands
make build HOST=mashu    # Build the arm64 bootc image locally
make vm                  # Build local image and start an ephemeral bcvk VM
make bootc-upgrade       # Upgrade Mashu over SSH
make bootstrap           # Show bootstrap script options
make secret              # Edit SOPS secrets for Mashu
make lint                # Lint shell scripts with shellcheck
make test                # Run repository tests
```

`make vm` runs an ephemeral `bcvk` VM without `/var/lib/homelab/age.key`, so secrets and Tailscale skip cleanly.

## Recovery

Use these commands when `git.maxice8.com` is not available.

### Update without the registry

```sh
HOST=mashu

# Build the image and load it on the host.
make build HOST="$HOST" IMAGE_TAG="localhost/$HOST:breakglass"
podman save "localhost/$HOST:breakglass" | ssh "$HOST" sudo podman load

# Switch to the local image and restart the host.
ssh "$HOST" sudo bootc switch --transport containers-storage "localhost/$HOST:breakglass"
ssh "$HOST" sudo reboot

# Switch back after git.maxice8.com is available.
ssh "$HOST" sudo bootc switch "git.maxice8.com/max/$HOST:latest"
```

### Bootstrap a host without the registry

```sh
HOST=mashu
SSH_TARGET="<new-host>"

# Build the image and load it on the target host.
make build HOST="$HOST" IMAGE_TAG="localhost/$HOST:bootstrap"
podman save "localhost/$HOST:bootstrap" | ssh "$SSH_TARGET" sudo podman load

# Install bootc from local storage.
ssh "$SSH_TARGET" sudo bash -s -- --phase install \
  --image "localhost/$HOST:bootstrap" \
  --target-imgref "git.maxice8.com/max/$HOST:latest" \
  --skip-fetch-check < scripts/bootstrap_bootc.sh

# Restart the host, remove old OS directories, and install the age key.
ssh "$SSH_TARGET" sudo reboot
ssh "$HOST" sudo bash -s -- --phase cleanup --confirm-cleanup < scripts/bootstrap_bootc.sh
ssh "$HOST" 'sudo install -d -m 0700 /var/lib/homelab && sudo install -m 0400 /dev/stdin /var/lib/homelab/age.key' < .age-key.txt
ssh "$HOST" sudo systemctl start homelab-secrets.service homelab-tailscale-enroll.service
```
