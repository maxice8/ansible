"""Deploy Syncthing as a Podman Quadlet with host heartbeat timer."""

from pyinfra import host
from pyinfra.operations import systemd

from helpers import deploy_quadlet, deploy_unit, migrate_dir_to_volume, remove_nix_unit

uid = host.data.service_ids["syncthing"]
image = host.data.images["syncthing"]

nix_removed = remove_nix_unit("syncthing.service")
remove_nix_unit("syncthing-heartbeat.service", include_network=False)
remove_nix_unit("syncthing-heartbeat.timer", include_network=False)

vol_changed = deploy_quadlet(
    "syncthing-data.volume",
    f"""[Unit]
Description=Persistent Syncthing config and synchronized folders

[Volume]
User={uid}
Group={uid}
""",
)

if vol_changed:
    systemd.daemon_reload(name="Reload systemd for syncthing-data.volume")

systemd.service(
    name="Ensure syncthing-data-volume.service is active",
    service="syncthing-data-volume.service",
    running=True,
)

migrate_dir_to_volume(
    "syncthing-data",
    "/var/lib/data/syncthing",
    uid=uid,
    gid=uid,
    move=True,
)

container_changed = deploy_quadlet(
    "syncthing.container",
    f"""[Unit]
Description=Syncthing File Synchronization
After=network-online.target homelab-pomerium-network.service homelab-egress-network.service
Wants=network-online.target

[Container]
Image={image}
ContainerName=syncthing
Network=homelab-pomerium.network
Network=homelab-egress.network
PublishPort=22000:22000/tcp
PublishPort=22000:22000/udp
PublishPort=21027:21027/udp

User={uid}:{uid}
Volume=syncthing-data.volume:/var/lib/data/syncthing
Environment=HOME=/var/lib/data/syncthing
Environment=STNOUPGRADE=1

Exec=serve --home=/var/lib/data/syncthing/config --gui-address=0.0.0.0:8384 --no-browser --no-restart --no-upgrade --no-port-probing

NoNewPrivileges=true
DropCapability=ALL
ReadOnly=true
Tmpfs=/tmp:rw,noexec,nosuid

HealthCmd=CMD-SHELL wget -qO- http://127.0.0.1:8384/rest/noauth/health > /dev/null || exit 1
HealthInterval=30s
HealthTimeout=5s
HealthRetries=3

[Service]
Restart=on-failure
RestartSec=5
MemoryMax=2G
TasksMax=256
TimeoutStartSec=300

[Install]
WantedBy=multi-user.target
""",
)

changed = nix_removed or vol_changed or container_changed
systemd.service(
    name="Ensure syncthing.service is running",
    service="syncthing.service",
    running=True,
    restarted=changed,
    daemon_reload=changed,
)

hb_service_changed = deploy_unit(
    "syncthing-heartbeat.service",
    """[Unit]
Description=Send Syncthing uptime heartbeat
After=syncthing.service sops-secrets.service
Requires=syncthing.service sops-secrets.service

[Service]
Type=oneshot
ExecCondition=/usr/bin/podman healthcheck run syncthing
ExecStart=/bin/sh -eu -c '/usr/bin/curl --fail --silent --show-error --max-time 10 --output /dev/null --proto "=https" --variable "heartbeat@$CREDENTIALS_DIRECTORY/url" --expand-url "{{heartbeat:trim}}"'
LoadCredential=url:/run/homelab-secrets/syncthing_heartbeat_url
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
