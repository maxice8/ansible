"""Deploy Syncthing as a Podman Quadlet with host heartbeat timer."""

from pyinfra import host
from pyinfra.operations import systemd

from helpers import deploy_host_secret, deploy_quadlet, deploy_unit

uid = host.data.service_ids["syncthing"]
image = host.data.images["syncthing"]

vol_changed = deploy_quadlet(
    "syncthing-data.volume",
    f"""[Unit]
Description=Persistent Syncthing config and synchronized folders

[Volume]
User={uid}
Group={uid}
""",
)

container_changed = deploy_quadlet(
    "syncthing.container",
    f"""[Unit]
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
""",
)

changed = vol_changed or container_changed
systemd.service(
    name="Ensure syncthing.service is running",
    service="syncthing.service",
    running=True,
    restarted=changed,
    daemon_reload=changed,
)

deploy_host_secret("syncthing_heartbeat_url")

hb_service_changed = deploy_unit(
    "syncthing-heartbeat.service",
    """[Unit]
Description=Send Syncthing uptime heartbeat
After=syncthing.service
Requires=syncthing.service

[Service]
Type=oneshot
ExecCondition=/usr/bin/podman healthcheck run syncthing
ExecStart=/bin/sh -eu -c '/usr/bin/curl --fail --silent --show-error --max-time 10 --output /dev/null --proto "=https" --variable "heartbeat@$CREDENTIALS_DIRECTORY/url" --expand-url "{{heartbeat:trim}}"'
LoadCredential=url:/etc/homelab-secrets/syncthing_heartbeat_url
TimeoutStartSec=30
""",
)

hb_timer_changed = deploy_unit(
    "syncthing-heartbeat.timer",
    """[Unit]
Description=Periodic Syncthing uptime heartbeat

[Timer]
OnActiveSec=1min
OnUnitActiveSec=1min
AccuracySec=5s

[Install]
WantedBy=timers.target
""",
)

systemd.service(
    name="Enable syncthing-heartbeat.timer",
    service="syncthing-heartbeat.timer",
    running=True,
    enabled=True,
    restarted=hb_timer_changed,
    daemon_reload=hb_service_changed or hb_timer_changed,
)
