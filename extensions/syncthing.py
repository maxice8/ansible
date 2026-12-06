"""Syncthing Quadlet and heartbeat timer definitions."""

from __future__ import annotations

from extensions.common import ExtensionEntry, FileSpec, SymlinkSpec, normalize


def unit_groups(
    service_ids: dict[str, int],
    images: dict[str, str],
) -> dict[str, dict[str, ExtensionEntry]]:
    """Return Syncthing Quadlet and heartbeat timer entries."""
    uid = service_ids["syncthing"]
    image = images["syncthing"]

    return {
        "syncthing.service": {
            "usr/share/containers/systemd/syncthing-data.volume": FileSpec(
                normalize(
                    f"""
[Unit]
Description=Persistent Syncthing config and synchronized folders

[Volume]
User={uid}
Group={uid}
"""
                ),
                mode=0o600,
            ),
            "usr/share/containers/systemd/syncthing.container": FileSpec(
                normalize(
                    f"""
[Unit]
Description=Syncthing File Synchronization
After=network-online.target
Wants=network-online.target

[Container]
Image={image}
ContainerName=syncthing
Label=diun.watch_mode=all
Label=diun.include_tags=^[0-9]+[.][0-9]+$
Network=homelab-pomerium.network
Network=homelab-egress.network
PublishPort=22000:22000/tcp
PublishPort=22000:22000/udp
PublishPort=21027:21027/udp

User={uid}:{uid}
UserNS=auto:size=6000
Timezone=local
Volume=syncthing-data.volume:/var/lib/data/syncthing:idmap
Environment=HOME=/var/lib/data/syncthing
Environment=STNOUPGRADE=1

Exec=serve --home=/var/lib/data/syncthing/config --gui-address=0.0.0.0:8384 --no-browser --no-restart --no-upgrade --no-port-probing

NoNewPrivileges=true
DropCapability=ALL
PodmanArgs=--security-opt=apparmor=unconfined
ReadOnly=true
Tmpfs=/tmp:rw,noexec,nosuid,size=64m

HealthCmd=CMD-SHELL wget -qO- http://127.0.0.1:8384/rest/noauth/health > /dev/null || exit 1
HealthInterval=30s
HealthTimeout=5s
HealthRetries=3
HealthStartPeriod=20s
HealthOnFailure=kill
Notify=healthy

[Service]
Restart=on-failure
RestartSec=5
MemoryHigh=1536M
MemoryMax=2G
IOWeight=50
TasksMax=256
TimeoutStartSec=300

[Install]
WantedBy=multi-user.target
"""
                ),
                mode=0o600,
            ),
        },
        "syncthing-heartbeat.timer": {
            "usr/lib/systemd/system/syncthing-heartbeat.service": FileSpec(
                normalize(
                    """
[Unit]
Description=Send Syncthing uptime heartbeat
After=syncthing.service
Requires=syncthing.service

[Service]
Type=oneshot
ExecCondition=/usr/bin/podman healthcheck run syncthing
ExecStart=/bin/sh -eu -c '/usr/bin/curl --fail --silent --show-error --max-time 10 --output /dev/null --proto "=https" --variable "heartbeat@$CREDENTIALS_DIRECTORY/url" --expand-url "{{heartbeat:trim}}"'
LoadCredential=url:/etc/homelab-secrets/syncthing_heartbeat_url
TimeoutStartSec=30
"""
                )
            ),
            "usr/lib/systemd/system/syncthing-heartbeat.timer": FileSpec(
                normalize(
                    """
[Unit]
Description=Periodic Syncthing uptime heartbeat

[Timer]
OnActiveSec=1min
OnUnitActiveSec=1min
AccuracySec=5s

[Install]
WantedBy=timers.target
"""
                )
            ),
            "usr/lib/systemd/system/timers.target.wants/syncthing-heartbeat.timer": SymlinkSpec(
                "../syncthing-heartbeat.timer"
            ),
        },
    }
