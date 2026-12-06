"""Host policy definitions: OpenSSH, APT periodic, sysctl, journald, and USG audit."""

from __future__ import annotations

from extensions.common import ExtensionEntry, FileSpec, SymlinkSpec, normalize


def confext_entries() -> dict[str, ExtensionEntry]:
    """Return strictly additive /etc host policy files."""
    return {
        "etc/ssh/sshd_config.d/10-homelab.conf": FileSpec(
            normalize(
                """
AuthenticationMethods publickey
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
"""
            )
        ),
        "etc/apt/apt.conf.d/52homelab-periodic": FileSpec(
            normalize(
                """
APT::Periodic::Enable "1";
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
APT::Periodic::AutocleanInterval "7";
"""
            )
        ),
        "etc/apt/apt.conf.d/52unattended-upgrades-local": FileSpec(
            normalize(
                """
Unattended-Upgrade::Remove-Unused-Kernel-Packages "true";
Unattended-Upgrade::Remove-New-Unused-Dependencies "true";
Unattended-Upgrade::Remove-Unused-Dependencies "true";
Unattended-Upgrade::Automatic-Reboot "false";
"""
            )
        ),
        "etc/apt/sources.list.d/tailscale.list": FileSpec(
            "deb [signed-by=/usr/share/keyrings/tailscale-archive-keyring.gpg] "
            "https://pkgs.tailscale.com/stable/ubuntu resolute main\n"
        ),
    }


def sysext_base_entries() -> dict[str, ExtensionEntry]:
    """Return host sysctl policy files for /usr."""
    return {
        "usr/lib/sysctl.d/90-homelab.conf": FileSpec(
            normalize(
                """
fs.inotify.max_user_instances = 8192
fs.inotify.max_user_watches = 524288
net.ipv6.conf.all.accept_ra = 2
net.ipv6.conf.default.accept_ra = 2
"""
            )
        ),
    }


def unit_groups() -> dict[str, dict[str, ExtensionEntry]]:
    """Return journald and USG audit units keyed by systemd unit."""
    return {
        "systemd-journald.service": {
            "usr/lib/systemd/journald.conf.d/10-retention.conf": FileSpec(
                normalize(
                    """
[Journal]
Storage=persistent
Compress=yes
SystemMaxUse=512M
SystemKeepFree=5G
SystemMaxFileSize=64M
MaxRetentionSec=7day
MaxFileSec=1day
"""
                )
            ),
        },
        "usg-audit.timer": {
            "usr/lib/systemd/system/usg-audit.service": FileSpec(
                normalize(
                    """
[Unit]
Description=Audit Ubuntu CIS Level 1 Server compliance
ConditionFileIsExecutable=/usr/sbin/usg

[Service]
Type=oneshot
ExecStart=/bin/sh -eu -c 'if [ -d /var/lib/usg ]; then /usr/bin/find /var/lib/usg -maxdepth 1 -type f \\( -name "*.html" -o -name "*.xml" \\) -mtime +90 -delete; fi; /usr/sbin/usg audit cis_level1_server'
Nice=10
IOSchedulingClass=idle
UMask=0077
TimeoutStartSec=2h
"""
                )
            ),
            "usr/lib/systemd/system/usg-audit.timer": FileSpec(
                normalize(
                    """
[Unit]
Description=Run the Ubuntu CIS audit each day

[Timer]
OnCalendar=*-*-* 00:00:00
Persistent=true
AccuracySec=1s

[Install]
WantedBy=timers.target
"""
                )
            ),
            "usr/lib/systemd/system/timers.target.wants/usg-audit.timer": SymlinkSpec(
                "../usg-audit.timer"
            ),
        },
    }
