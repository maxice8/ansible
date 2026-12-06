"""Bootstrap Ubuntu host prerequisites, mutable extension overlays, and boot hooks."""

from pyinfra import host
from pyinfra.facts.server import Command
from pyinfra.operations import apt, files, server, systemd

from helpers import write_etc_file

apt.packages(
    name="Install base Ubuntu utilities and Podman",
    packages=[
        "ca-certificates",
        "curl",
        "jq",
        "nftables",
        "podman",
        "python3",
        "squashfs-tools",
        "unattended-upgrades",
    ],
)

key_changed = files.download(
    name="Install the Tailscale APT repository key",
    src="https://pkgs.tailscale.com/stable/ubuntu/resolute.noarmor.gpg",
    dest="/usr/share/keyrings/tailscale-archive-keyring.gpg",
    user="root",
    group="root",
    mode="0644",
).changed

apt.packages(
    name="Install Tailscale package",
    packages=["tailscale"],
    update=key_changed,
)

systemd.service(
    name="Enable and start native tailscaled.service",
    service="tailscaled.service",
    running=True,
    enabled=True,
)

write_etc_file(
    "/etc/netplan/60-public-ipv6.yaml",
    """network:
  version: 2
  ethernets:
    enp0s6:
      accept-ra: true
      dhcp6: true
""",
    name="Configure public IPv6 netplan drop-in",
    mode="0600",
)

for db, entry in (
    ("/etc/subuid", "containers:1000000:1048576"),
    ("/etc/subgid", "containers:1000000:1048576"),
    ("/etc/subuid", "runner-engine:500000:65536"),
    ("/etc/subgid", "runner-engine:500000:65536"),
):
    files.line(
        name=f"Reserve subordinate ID range in {db}",
        path=db,
        line=entry,
    )

for directory in (
    "/var/lib/extensions.mutable",
    "/var/lib/extensions/.store",
    "/var/lib/confexts/.store",
    "/etc/systemd/system/systemd-sysext.service.d",
):
    files.directory(
        name=f"Ensure {directory} directory",
        path=directory,
        user="root",
        group="root",
        mode="0755",
    )

# Route overlay writes back to the real rootfs so apt stays in sync with dpkg.
# Include /opt even when empty so systemd-sysext avoids a single-lowerdir mount error.
for hierarchy in ("usr", "etc", "opt"):
    files.link(
        name=f"Link mutable write-back for /{hierarchy}",
        path=f"/var/lib/extensions.mutable/{hierarchy}",
        target=f"/{hierarchy}",
    )

write_etc_file(
    "/etc/systemd/sysext.conf",
    """[SysExt]
Mutable=auto
""",
    name="Enable mutable auto mode for systemd-sysext",
)

write_etc_file(
    "/etc/systemd/confext.conf",
    """[ConfExt]
Mutable=auto
""",
    name="Enable mutable auto mode for systemd-confext",
)

# Re-apply sysctl, reload units, and enqueue extension targets after early-boot merge.
boot_dropin_changed = write_etc_file(
    "/etc/systemd/system/systemd-sysext.service.d/10-homelab-boot.conf",
    """[Service]
ExecStartPost=/usr/bin/systemctl daemon-reload
ExecStartPost=/usr/lib/systemd/systemd-sysctl
ExecStartPost=/usr/bin/systemctl restart systemd-journald.service
ExecStartPost=/usr/bin/systemctl restart nftables.service
ExecStartPost=/usr/bin/systemctl start --no-block multi-user.target timers.target
""",
    name="Configure systemd-sysext cold-boot activation drop-in",
)

if boot_dropin_changed:
    systemd.daemon_reload(name="Reload systemd for systemd-sysext boot drop-in")

systemd.service(
    name="Enable systemd-confext.service",
    service="systemd-confext.service",
    enabled=True,
)

systemd.service(
    name="Enable systemd-sysext.service",
    service="systemd-sysext.service",
    enabled=True,
)

systemd.service(
    name="Enable podman.socket for Diun",
    service="podman.socket",
    running=True,
    enabled=True,
)

systemd.service(
    name="Enable nftables.service",
    service="nftables.service",
    running=True,
    enabled=True,
)

# Remove legacy Pyinfra-managed files only when extensions are unmerged so overlayfs
# never records whiteout files in the upperdir.
merged_state = host.get_fact(
    Command,
    command=(
        "if mountpoint -q /usr || mountpoint -q /etc; then "
        "printf merged; else printf unmerged; fi"
    ),
)

if (merged_state or "").strip() == "unmerged":
    legacy_paths = [
        "/etc/containers/systemd",
        "/etc/traefik",
        "/etc/pomerium",
        "/etc/forgejo-runner",
        "/etc/netdata/netdata.conf",
        "/etc/sysctl.d/90-homelab.conf",
        "/etc/systemd/journald.conf.d/10-retention.conf",
        "/etc/sysusers.d/homelab.conf",
        "/etc/ssh/sshd_config.d/10-homelab.conf",
        "/etc/apt/apt.conf.d/52homelab-periodic",
        "/etc/apt/apt.conf.d/52unattended-upgrades-local",
        "/etc/apt/sources.list.d/tailscale.list",
        "/etc/systemd/system/usg-audit.service",
        "/etc/systemd/system/usg-audit.timer",
        "/etc/systemd/system/timers.target.wants/usg-audit.timer",
        "/etc/systemd/system/podman-system-prune.service",
        "/etc/systemd/system/podman-system-prune.timer",
        "/etc/systemd/system/timers.target.wants/podman-system-prune.timer",
        "/etc/systemd/system/homelab-backup-capture.service",
        "/etc/systemd/system/homelab-backup-capture.timer",
        "/etc/systemd/system/timers.target.wants/homelab-backup-capture.timer",
        "/etc/systemd/system/netdata-heartbeat.service",
        "/etc/systemd/system/netdata-heartbeat.timer",
        "/etc/systemd/system/timers.target.wants/netdata-heartbeat.timer",
        "/etc/systemd/system/syncthing-heartbeat.service",
        "/etc/systemd/system/syncthing-heartbeat.timer",
        "/etc/systemd/system/timers.target.wants/syncthing-heartbeat.timer",
        "/etc/systemd/system/user-5009.slice.d/10-ci-limits.conf",
        "/usr/local/sbin/backup-capture",
    ]
    server.shell(
        name="Remove legacy host files before initial extension merge",
        commands=[f"rm -rf {' '.join(legacy_paths)}"],
    )
