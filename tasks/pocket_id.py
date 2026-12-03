"""Deploy Pocket ID as a Podman Quadlet with volume-backed state and SOPS secret."""

from pyinfra import host
from pyinfra.operations import systemd

from helpers import deploy_quadlet, sync_podman_secret

uid = host.data.service_ids["pocket-id"]
domain = host.data.domain_name
image = host.data.images["pocket-id"]

vol_changed = deploy_quadlet(
    "pocket-id-data.volume",
    f"""[Unit]
Description=Persistent Pocket ID database and uploads

[Volume]
User={uid}
Group={uid}
""",
)

secret_changed = sync_podman_secret("pocket_id_encryption_key")

container_changed = deploy_quadlet(
    "pocket-id.container",
    f"""[Unit]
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
""",
)

changed = vol_changed or secret_changed or container_changed
systemd.service(
    name="Ensure pocket-id.service is running",
    service="pocket-id.service",
    running=True,
    restarted=changed,
    daemon_reload=changed,
)
