"""Deploy Diun as a Podman Quadlet for Discord image update notifications."""

from pyinfra import host
from pyinfra.operations import systemd

from helpers import deploy_quadlet, sync_podman_secret

image = host.data.images["diun"]

systemd.service(
    name="Enable Podman API socket for Diun",
    service="podman.socket",
    running=True,
    enabled=True,
)

vol_changed = deploy_quadlet(
    "diun-data.volume",
    """[Unit]
Description=Persistent Diun image manifest database

[Volume]
""",
)

secret_changed = sync_podman_secret("diun_discord_webhook_url")

container_changed = deploy_quadlet(
    "diun.container",
    f"""[Unit]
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
""",
)

changed = vol_changed or secret_changed or container_changed
systemd.service(
    name="Ensure diun.service is running",
    service="diun.service",
    running=True,
    restarted=changed,
    daemon_reload=changed,
)
