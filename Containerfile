FROM quay.io/fedora/fedora-bootc:45

LABEL org.opencontainers.image.source="https://git.maxice8.com/max/ansible"

# Install Tailscale, zram defaults, and sqlite CLI; podman, nftables, jq, and curl
# are already present in the Fedora bootc base image.
RUN curl -fsSL https://pkgs.tailscale.com/stable/fedora/tailscale.repo \
      -o /etc/yum.repos.d/tailscale.repo && \
    dnf install -y tailscale zram-generator-defaults sqlite && \
    dnf clean all

COPY --from=ghcr.io/getsops/sops:v3.13.3-alpine /usr/local/bin/sops /usr/bin/sops

RUN useradd -m -u 1000 -G wheel max

ARG HOST=mashu
COPY rootfs/${HOST}/ /

RUN chmod 0440 /etc/sudoers.d/* && \
    chmod 0755 /etc/ssh/authorized_keys /usr/libexec/homelab/* && \
    chmod 0644 /etc/ssh/authorized_keys/* && \
    chmod 0600 /etc/NetworkManager/system-connections/*.nmconnection \
               /usr/share/homelab/nftables.conf \
               /usr/share/homelab/secrets.sops.yaml && \
    sops --version && \
    /usr/lib/systemd/system-generators/podman-system-generator -dryrun -no-kmsg-log >/dev/null && \
    systemctl enable \
      nftables.service \
      tailscaled.service \
      podman.socket \
      podman-auto-update.timer \
      homelab-secrets.service \
      homelab-tailscale-enroll.service \
      homelab-tailscale-serve.service \
      homelab-backup-capture.timer \
      netdata-heartbeat.timer \
      syncthing-heartbeat.timer && \
    systemctl --global enable podman.socket
