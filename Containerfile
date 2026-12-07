FROM quay.io/fedora/fedora-bootc:45

LABEL org.opencontainers.image.source="https://git.maxice8.com/max/ansible"

# Install Tailscale from upstream repository; podman, nftables, jq, curl, and python3
# are already present in the Fedora bootc base image.
RUN curl -fsSL https://pkgs.tailscale.com/stable/fedora/tailscale.repo \
      -o /etc/yum.repos.d/tailscale.repo && \
    dnf install -y tailscale zram-generator-defaults && \
    dnf clean all

RUN useradd -m -u 1000 -G wheel max

ARG HOST=mashu
COPY rootfs/${HOST}/ /

RUN chmod 0440 /etc/sudoers.d/* && \
    chmod 0755 /etc/ssh/authorized_keys && \
    chmod 0644 /etc/ssh/authorized_keys/* && \
    chmod 0600 /etc/NetworkManager/system-connections/*.nmconnection \
               /usr/share/homelab/nftables.conf && \
    systemctl enable nftables.service tailscaled.service podman.socket podman-auto-update.timer && \
    systemctl --global enable podman.socket
