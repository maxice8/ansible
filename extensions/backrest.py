"""Backrest backup Quadlet and host backup-capture timer definitions."""

from __future__ import annotations

from extensions.common import (
    REPO_ROOT,
    ExtensionEntry,
    FileSpec,
    SymlinkSpec,
    normalize,
)

BACKUP_CAPTURE_SOURCE = REPO_ROOT / "scripts/backup_capture.py"


def sysext_base_entries() -> dict[str, ExtensionEntry]:
    """Return tmpfiles config for the host backup-capture root directory."""
    return {
        "usr/lib/tmpfiles.d/backrest.conf": FileSpec(
            normalize("d /var/lib/data 0711 root root -")
        ),
    }


def unit_groups(images: dict[str, str]) -> dict[str, dict[str, ExtensionEntry]]:
    """Return Backrest Quadlet and backup-capture timer entries."""
    image = images["backrest"]

    return {
        "backrest.service": {
            "usr/share/containers/systemd/backrest-data.volume": FileSpec(
                normalize(
                    """
[Unit]
Description=Persistent Backrest configuration and oplog database

[Volume]
"""
                ),
                mode=0o600,
            ),
            "usr/share/containers/systemd/backrest-cache.volume": FileSpec(
                normalize(
                    """
[Unit]
Description=Backrest Restic cache volume

[Volume]
"""
                ),
                mode=0o600,
            ),
            "usr/share/containers/systemd/backrest.container": FileSpec(
                normalize(
                    f"""
[Unit]
Description=Backrest Backup Service
After=network-online.target
Wants=network-online.target

[Container]
Image={image}
ContainerName=backrest
Label=diun.watch_mode=all
Label=diun.include_tags=^v[0-9]+[.][0-9]+$
Network=homelab-pomerium.network
Network=homelab-egress.network

Timezone=America/Sao_Paulo
Volume=backrest-data.volume:/var/lib/data/backrest
Volume=backrest-cache.volume:/var/cache/backrest
Volume=/var/lib/containers/storage/volumes:/var/lib/containers/storage/volumes:ro
Volume=/var/lib/data:/var/lib/data:ro

Secret=backrest_repository_password,type=mount,target=/run/secrets/repository-password,mode=0400
Secret=backrest_ssh_key,type=mount,target=/root/.ssh/id_ed25519,mode=0600
Secret=backrest_known_hosts,type=mount,target=/root/.ssh/known_hosts,mode=0644

Environment=BACKREST_CONFIG=/var/lib/data/backrest/config.json
Environment=BACKREST_DATA=/var/lib/data/backrest
Environment=BACKREST_PORT=0.0.0.0:9898
Environment=RESTIC_PASSWORD_FILE=/run/secrets/repository-password
Environment=XDG_CACHE_HOME=/var/cache/backrest

NoNewPrivileges=true
DropCapability=ALL
AddCapability=DAC_READ_SEARCH
ReadOnly=true
Tmpfs=/tmp:rw,nosuid,size=128m
Tmpfs=/run/secrets:rw,noexec,nosuid,size=1m
Tmpfs=/root/.ssh:rw,noexec,nosuid,size=1m

HealthCmd=CMD-SHELL wget -qO- http://127.0.0.1:9898/ > /dev/null || exit 1
HealthInterval=30s
HealthTimeout=5s
HealthRetries=3
HealthStartPeriod=20s
HealthOnFailure=kill
Notify=healthy

[Service]
Restart=on-failure
RestartSec=5
CPUWeight=50
IOWeight=50
MemoryMax=512M
TasksMax=256
TimeoutStartSec=300

[Install]
WantedBy=multi-user.target
"""
                ),
                mode=0o600,
            ),
        },
        "homelab-backup-capture.timer": {
            "usr/libexec/homelab/backup-capture": FileSpec(
                BACKUP_CAPTURE_SOURCE.read_text(encoding="utf-8"),
                mode=0o700,
            ),
            "usr/lib/systemd/system/homelab-backup-capture.service": FileSpec(
                normalize(
                    """
[Unit]
Description=Capture consistent database snapshots from Podman Quadlet volumes

[Service]
Type=oneshot
ExecStartPre=/usr/bin/systemctl stop syncthing.service
ExecStart=/usr/bin/python3 /usr/libexec/homelab/backup-capture
ExecStopPost=/usr/bin/systemctl start syncthing.service
TimeoutStartSec=5min
"""
                )
            ),
            "usr/lib/systemd/system/homelab-backup-capture.timer": FileSpec(
                normalize(
                    """
[Unit]
Description=Run consistent database backup capture daily before Backrest

[Timer]
OnCalendar=*-*-* 05:50:00
Persistent=true

[Install]
WantedBy=timers.target
"""
                )
            ),
            "usr/lib/systemd/system/timers.target.wants/homelab-backup-capture.timer": SymlinkSpec(
                "../homelab-backup-capture.timer"
            ),
        },
    }
