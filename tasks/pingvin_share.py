"""Deploy Pingvin Share X as an internal-only Podman Quadlet (zero internet egress)."""

from pyinfra import host
from pyinfra.operations import systemd

from helpers import deploy_quadlet, migrate_dir_to_volume, remove_nix_unit

image = host.data.images["pingvin-share"]

nix_backend_removed = remove_nix_unit("pingvin-share.service")
nix_frontend_removed = remove_nix_unit(
    "pingvin-share-frontend.service", include_network=False
)

data_vol_changed = deploy_quadlet(
    "pingvin-share-data.volume",
    """[Unit]
Description=Persistent Pingvin Share database and uploads

[Volume]
""",
)

images_vol_changed = deploy_quadlet(
    "pingvin-share-images.volume",
    """[Unit]
Description=Persistent Pingvin Share custom images

[Volume]
""",
)

if data_vol_changed or images_vol_changed:
    systemd.daemon_reload(name="Reload systemd for pingvin-share volumes")

for vol_unit in (
    "pingvin-share-data-volume.service",
    "pingvin-share-images-volume.service",
):
    systemd.service(
        name=f"Ensure {vol_unit} is active",
        service=vol_unit,
        running=True,
    )

# The upstream pingvin-share-x container runs as UID/GID 1000 by default (PUID/PGID).
migrate_dir_to_volume(
    "pingvin-share-data",
    "/var/lib/data/pingvin-share/data",
    uid=1000,
    gid=1000,
)
migrate_dir_to_volume(
    "pingvin-share-images",
    "/var/lib/data/pingvin-share/images",
    uid=1000,
    gid=1000,
)

# Attached ONLY to homelab-ingress.network (Internal=true): zero internet egress.
container_changed = deploy_quadlet(
    "pingvin-share.container",
    f"""[Unit]
Description=Pingvin Share X File Sharing
After=network-online.target homelab-ingress-network.service
Wants=network-online.target

[Container]
Image={image}
ContainerName=pingvin-share
Network=homelab-ingress.network

Volume=pingvin-share-data.volume:/opt/app/backend/data
Volume=pingvin-share-images.volume:/opt/app/frontend/public/img

Environment=TRUST_PROXY=true

Tmpfs=/tmp:rw,nosuid

HealthCmd=CMD-SHELL wget -qO- http://127.0.0.1:3000/api/health > /dev/null || exit 1
HealthInterval=30s
HealthTimeout=5s
HealthRetries=3

[Service]
Restart=on-failure
RestartSec=5
MemoryMax=768M
TasksMax=256
TimeoutStartSec=300

[Install]
WantedBy=multi-user.target
""",
)

changed = (
    nix_backend_removed
    or nix_frontend_removed
    or data_vol_changed
    or images_vol_changed
    or container_changed
)
systemd.service(
    name="Ensure pingvin-share.service is running",
    service="pingvin-share.service",
    running=True,
    restarted=changed,
    daemon_reload=changed,
)
