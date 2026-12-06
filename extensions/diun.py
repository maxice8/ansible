"""Diun container image update notifier Quadlet definitions."""

from __future__ import annotations

from extensions.common import ExtensionEntry, FileSpec, normalize


def unit_groups(images: dict[str, str]) -> dict[str, dict[str, ExtensionEntry]]:
    """Return Diun Quadlet entries."""
    image = images["diun"]

    return {
        "diun.service": {
            "usr/share/containers/systemd/diun-data.volume": FileSpec(
                normalize(
                    """
[Unit]
Description=Persistent Diun image manifest database

[Volume]
"""
                ),
                mode=0o600,
            ),
            "usr/share/containers/systemd/diun.container": FileSpec(
                normalize(
                    f"""
[Unit]
Description=Diun Container Image Update Notifier
After=network-online.target podman.socket
Wants=network-online.target
Requires=podman.socket

[Container]
Image={image}
ContainerName=diun
HostName=mashu
Network=homelab-egress.network

Timezone=America/Sao_Paulo
Volume=diun-data.volume:/data
Volume=/run/podman/podman.sock:/var/run/docker.sock:ro

Secret=diun_discord_webhook_url,type=env,target=DIUN_NOTIF_DISCORD_WEBHOOKURL
Environment="DIUN_WATCH_SCHEDULE=0 */6 * * *"
Environment=DIUN_PROVIDERS_DOCKER=true
Environment=DIUN_PROVIDERS_DOCKER_WATCHBYDEFAULT=true
Environment=DIUN_DEFAULTS_WATCHMODE=tag
Environment=DIUN_DEFAULTS_SORTTAGS=semver
Environment=DIUN_DEFAULTS_MAXTAGS=2

Label=diun.watch_mode=all
Label=diun.include_tags=^[0-9]+[.][0-9]+$

NoNewPrivileges=true
DropCapability=ALL
ReadOnly=true
Tmpfs=/tmp:rw,noexec,nosuid,size=32m

[Service]
Restart=on-failure
RestartSec=5
MemoryMax=128M
TasksMax=64
TimeoutStartSec=300

[Install]
WantedBy=multi-user.target
"""
                ),
                mode=0o600,
            ),
        },
    }
