"""Pocket ID OIDC provider Quadlet definitions."""

from __future__ import annotations

from extensions.common import ExtensionEntry, FileSpec, normalize


def unit_groups(
    domain: str,
    service_ids: dict[str, int],
    images: dict[str, str],
) -> dict[str, dict[str, ExtensionEntry]]:
    """Return Pocket ID Quadlet entries."""
    uid = service_ids["pocket-id"]
    image = images["pocket-id"]

    return {
        "pocket-id.service": {
            "usr/share/containers/systemd/pocket-id-data.volume": FileSpec(
                normalize(
                    f"""
[Unit]
Description=Persistent Pocket ID database and uploads

[Volume]
User={uid}
Group={uid}
"""
                ),
                mode=0o600,
            ),
            "usr/share/containers/systemd/pocket-id.container": FileSpec(
                normalize(
                    f"""
[Unit]
Description=Pocket ID (OIDC Provider)
After=network-online.target
Wants=network-online.target

[Container]
Image={image}
ContainerName=pocket-id
Label=diun.watch_mode=all
Label=diun.include_tags=^v[0-9]+$
Network=homelab-ingress.network
Network=homelab-egress.network

User={uid}:{uid}
UserNS=auto:size=6000
Timezone=local
Volume=pocket-id-data.volume:/app/data:idmap

Secret=pocket_id_encryption_key,type=env,target=ENCRYPTION_KEY
Environment=APP_URL=https://id.{domain}
Environment=HOST=0.0.0.0
Environment=PORT=1411
Environment=ACTORS_HOST=127.0.0.1
Environment=ACTORS_PORT=1414
Environment=TRUST_PROXY=true
Environment=DB_CONNECTION_STRING=/app/data/pocket-id.db
Environment=UPLOAD_PATH=/app/data/uploads
Environment=GEOLITE_DB_PATH=/app/data/GeoLite2-City.mmdb
Environment=VERSION_CHECK_DISABLED=true
Environment=ANALYTICS_DISABLED=true

NoNewPrivileges=true
DropCapability=ALL
PodmanArgs=--security-opt=apparmor=unconfined
ReadOnly=true
Tmpfs=/tmp:rw,noexec,nosuid,size=64m

HealthCmd=/app/pocket-id healthcheck
HealthInterval=30s
HealthTimeout=5s
HealthRetries=3
HealthStartPeriod=20s
HealthOnFailure=kill
Notify=healthy

[Service]
Restart=on-failure
RestartSec=5
MemoryMax=512M
TasksMax=128
TimeoutStartSec=300

[Install]
WantedBy=multi-user.target
"""
                ),
                mode=0o600,
            ),
        },
    }
