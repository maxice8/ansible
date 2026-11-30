"""Deploy Pocket ID as a Podman Quadlet with volume-backed state and SOPS secret."""

from pyinfra import host
from pyinfra.operations import systemd

from helpers import deploy_quadlet, migrate_dir_to_volume, remove_nix_unit

uid = host.data.service_ids["pocket-id"]
domain = host.data.domain_name
image = host.data.images["pocket-id"]

nix_removed = remove_nix_unit("pocket-id.service")

vol_changed = deploy_quadlet(
    "pocket-id-data.volume",
    f"""[Unit]
Description=Persistent Pocket ID database and uploads

[Volume]
User={uid}
Group={uid}
""",
)

if vol_changed:
    systemd.daemon_reload(name="Reload systemd for pocket-id-data.volume")

systemd.service(
    name="Ensure pocket-id-data-volume.service is active",
    service="pocket-id-data-volume.service",
    running=True,
)

migrate_dir_to_volume(
    "pocket-id-data",
    "/var/lib/data/pocket-id",
    uid=uid,
    gid=uid,
)

container_changed = deploy_quadlet(
    "pocket-id.container",
    f"""[Unit]
Description=Pocket ID (OIDC Provider)
After=network-online.target sops-secrets.service homelab-ingress-network.service homelab-egress-network.service
Wants=network-online.target
Requires=sops-secrets.service

[Container]
Image={image}
ContainerName=pocket-id
Network=homelab-ingress.network
Network=homelab-egress.network

User={uid}:{uid}
Volume=pocket-id-data.volume:/app/data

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
ReadOnly=true
Tmpfs=/tmp:rw,noexec,nosuid

HealthCmd=/app/pocket-id healthcheck
HealthInterval=30s
HealthTimeout=5s
HealthRetries=3

[Service]
Restart=on-failure
RestartSec=5
MemoryMax=512M
TasksMax=128
TimeoutStartSec=300

[Install]
WantedBy=multi-user.target
""",
)

changed = nix_removed or vol_changed or container_changed
systemd.service(
    name="Ensure pocket-id.service is running",
    service="pocket-id.service",
    running=True,
    restarted=changed,
    daemon_reload=changed,
)
