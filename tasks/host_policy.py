"""Manage Ubuntu host policies: SSH, journald, APT, sysctl, netplan, and USG."""

from pyinfra.operations import apt, server, systemd

from helpers import deploy_unit, write_etc_file

apt.packages(
    name="Install base Ubuntu utilities",
    packages=[
        "ca-certificates",
        "curl",
        "jq",
        "nftables",
        "python3",
        "unattended-upgrades",
    ],
)

ssh_changed = write_etc_file(
    "/etc/ssh/sshd_config.d/10-homelab.conf",
    """AuthenticationMethods publickey
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitEmptyPasswords no
PermitRootLogin no
AllowUsers ubuntu
X11Forwarding no
AllowAgentForwarding no
AllowTcpForwarding local
PermitTunnel no
MaxAuthTries 3
LoginGraceTime 30
""",
    name="Configure hardened OpenSSH drop-in",
)

if ssh_changed:
    server.shell(
        name="Validate OpenSSH configuration before reload",
        commands=["/usr/sbin/sshd -t"],
    )
    systemd.service(
        name="Reload OpenSSH",
        service="ssh.service",
        running=True,
        reloaded=True,
    )

journald_changed = write_etc_file(
    "/etc/systemd/journald.conf.d/10-retention.conf",
    """[Journal]
Storage=persistent
Compress=yes
SystemMaxUse=512M
SystemKeepFree=5G
SystemMaxFileSize=64M
MaxRetentionSec=7day
MaxFileSec=1day
""",
    name="Configure journald retention",
)

if journald_changed:
    systemd.service(
        name="Restart systemd-journald",
        service="systemd-journald.service",
        running=True,
        restarted=True,
    )

write_etc_file(
    "/etc/apt/apt.conf.d/52homelab-periodic",
    """APT::Periodic::Enable "1";
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
APT::Periodic::AutocleanInterval "7";
""",
    name="Configure periodic unattended upgrades",
)

write_etc_file(
    "/etc/apt/apt.conf.d/52unattended-upgrades-local",
    """Unattended-Upgrade::Remove-Unused-Kernel-Packages "true";
Unattended-Upgrade::Remove-New-Unused-Dependencies "true";
Unattended-Upgrade::Remove-Unused-Dependencies "true";
Unattended-Upgrade::Automatic-Reboot "false";
""",
    name="Configure unattended upgrade cleanup",
)

sysctl_changed = write_etc_file(
    "/etc/sysctl.d/90-homelab.conf",
    """fs.inotify.max_user_instances = 8192
fs.inotify.max_user_watches = 524288
net.ipv6.conf.all.accept_ra = 2
net.ipv6.conf.default.accept_ra = 2
""",
    name="Configure homelab sysctl settings",
)

if sysctl_changed:
    server.shell(
        name="Apply homelab sysctl settings",
        commands=["/usr/lib/systemd/systemd-sysctl /etc/sysctl.d/90-homelab.conf"],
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

usg_service_changed = deploy_unit(
    "usg-audit.service",
    """[Unit]
Description=Audit Ubuntu CIS Level 1 Server compliance
ConditionFileIsExecutable=/usr/sbin/usg

[Service]
Type=oneshot
ExecStart=/bin/sh -eu -c 'if [ -d /var/lib/usg ]; then /usr/bin/find /var/lib/usg -maxdepth 1 -type f \\( -name "*.html" -o -name "*.xml" \\) -mtime +90 -delete; fi; /usr/sbin/usg audit cis_level1_server'
Nice=10
IOSchedulingClass=idle
UMask=0077
TimeoutStartSec=2h
""",
)

usg_timer_changed = deploy_unit(
    "usg-audit.timer",
    """[Unit]
Description=Run the Ubuntu CIS audit each day

[Timer]
OnCalendar=*-*-* 00:00:00
Persistent=true
AccuracySec=1s

[Install]
WantedBy=timers.target
""",
)

systemd.service(
    name="Enable usg-audit.timer",
    service="usg-audit.timer",
    running=True,
    enabled=True,
    restarted=usg_timer_changed,
    daemon_reload=usg_service_changed or usg_timer_changed,
)
