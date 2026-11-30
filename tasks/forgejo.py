"""Deploy Forgejo as a Podman Quadlet with volume-backed repos and SOPS app.ini."""

from pyinfra import host
from pyinfra.operations import systemd

from helpers import deploy_quadlet, sync_podman_secret

uid = host.data.service_ids["forgejo"]
image = host.data.images["forgejo"]

vol_changed = deploy_quadlet(
    "forgejo-data.volume",
    f"""[Unit]
Description=Persistent Forgejo repositories, database, and state

[Volume]
User={uid}
Group={uid}
""",
)

secret_changed = sync_podman_secret("forgejo_app_ini", multiline=True)

container_changed = deploy_quadlet(
    "forgejo.container",
    f"""[Unit]
Description=Forgejo Git Server
After=network-online.target
Wants=network-online.target

[Container]
Image={image}
ContainerName=forgejo
Network=homelab-ingress.network
Network=homelab-egress.network
PublishPort=23:2222

User={uid}:{uid}
UserNS=auto:size=6000
Timezone=local
Volume=forgejo-data.volume:/var/lib/data/forgejo:idmap

Secret=forgejo_app_ini,type=mount,target=/run/secrets/app.ini,uid={uid},gid={uid},mode=0400
Environment=USER_UID={uid}
Environment=USER_GID={uid}
Environment=HOME=/var/lib/data/forgejo/gitea/git
Environment=GITEA_WORK_DIR=/var/lib/data/forgejo
Environment=GITEA_CUSTOM=/var/lib/data/forgejo/gitea
Environment=GITEA_APP_INI=/tmp/app.ini
Environment=FORGEJO_WORK_DIR=/var/lib/data/forgejo
Environment=FORGEJO_CUSTOM=/var/lib/data/forgejo/gitea
Environment=FORGEJO__server__HTTP_ADDR=0.0.0.0
Environment=FORGEJO__server__HTTP_PORT=3000
Environment=FORGEJO__server__SSH_LISTEN_HOST=0.0.0.0
Environment=FORGEJO__server__SSH_LISTEN_PORT=2222

Entrypoint=/bin/sh
Exec=-eu -c 'cp /run/secrets/app.ini /tmp/app.ini && chmod 0600 /tmp/app.ini && exec /usr/bin/dumb-init -- /usr/local/bin/docker-entrypoint.sh'

NoNewPrivileges=true
DropCapability=ALL
ReadOnly=true
Tmpfs=/tmp:rw,nosuid,size=256m
Tmpfs=/run/secrets:rw,noexec,nosuid,size=1m

HealthCmd=CMD-SHELL curl -fsS -m 2 http://127.0.0.1:3000/api/healthz > /dev/null || exit 1
HealthInterval=30s
HealthTimeout=5s
HealthRetries=3
HealthStartPeriod=30s
HealthOnFailure=kill
Notify=healthy

[Service]
Restart=on-failure
RestartSec=5
MemoryHigh=768M
MemoryMax=1G
TasksMax=256
TimeoutStartSec=300

[Install]
WantedBy=multi-user.target
""",
)

changed = vol_changed or secret_changed or container_changed
systemd.service(
    name="Ensure forgejo.service is running",
    service="forgejo.service",
    running=True,
    restarted=changed,
    daemon_reload=changed,
)
