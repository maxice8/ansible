"""Deploy Pingvin Share X as an internal-only Podman Quadlet (zero internet egress)."""

from pyinfra import host
from pyinfra.operations import systemd

from helpers import deploy_quadlet

image = host.data.images["pingvin-share"]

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

# Attached ONLY to homelab-ingress.network (Internal=true): zero internet egress.
container_changed = deploy_quadlet(
    "pingvin-share.container",
    f"""[Unit]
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
""",
)

changed = data_vol_changed or images_vol_changed or container_changed
systemd.service(
    name="Ensure pingvin-share.service is running",
    service="pingvin-share.service",
    running=True,
    restarted=changed,
    daemon_reload=changed,
)
