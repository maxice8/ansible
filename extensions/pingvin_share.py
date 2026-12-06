"""Pingvin Share X internal-only Quadlet definitions."""

from __future__ import annotations

from extensions.common import ExtensionEntry, FileSpec, normalize


def unit_groups(images: dict[str, str]) -> dict[str, dict[str, ExtensionEntry]]:
    """Return Pingvin Share Quadlet entries."""
    image = images["pingvin-share"]

    return {
        "pingvin-share.service": {
            "usr/share/containers/systemd/pingvin-share-data.volume": FileSpec(
                normalize(
                    """
[Unit]
Description=Persistent Pingvin Share database and uploads

[Volume]
"""
                ),
                mode=0o600,
            ),
            "usr/share/containers/systemd/pingvin-share-images.volume": FileSpec(
                normalize(
                    """
[Unit]
Description=Persistent Pingvin Share custom images

[Volume]
"""
                ),
                mode=0o600,
            ),
            "usr/share/containers/systemd/pingvin-share.container": FileSpec(
                normalize(
                    f"""
[Unit]
Description=Pingvin Share X File Sharing
After=network-online.target
Wants=network-online.target

[Container]
Image={image}
ContainerName=pingvin-share
Label=diun.watch_mode=all
Label=diun.include_tags=^v[0-9]+[.][0-9]+$
Network=homelab-ingress.network

UserNS=auto
Timezone=local
Volume=pingvin-share-data.volume:/opt/app/backend/data:idmap
Volume=pingvin-share-images.volume:/opt/app/frontend/public/img:idmap

Environment=TRUST_PROXY=true

Tmpfs=/tmp:rw,nosuid,size=128m

HealthCmd=CMD-SHELL wget -qO- http://127.0.0.1:3000/api/health > /dev/null || exit 1
HealthInterval=30s
HealthTimeout=5s
HealthRetries=3
HealthStartPeriod=30s
HealthOnFailure=kill
Notify=healthy

[Service]
Restart=on-failure
RestartSec=5
MemoryMax=768M
TasksMax=256
TimeoutStartSec=300

[Install]
WantedBy=multi-user.target
"""
                ),
                mode=0o600,
            ),
        },
    }
