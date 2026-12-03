"""Deploy Backrest backup orchestrator as a Podman Quadlet with host capture unit."""

from pyinfra import host
from pyinfra.operations import files, systemd

from helpers import deploy_quadlet, deploy_unit, sync_podman_secret

image = host.data.images["backrest"]

vol_changed = deploy_quadlet(
    "backrest-data.volume",
    """[Unit]
Description=Persistent Backrest configuration and oplog database

[Volume]
""",
)

cache_vol_changed = deploy_quadlet(
    "backrest-cache.volume",
    """[Unit]
Description=Backrest Restic cache volume

[Volume]
""",
)

secret_changed = any(
    [
        sync_podman_secret("backrest_repository_password"),
        sync_podman_secret("backrest_ssh_key", multiline=True),
        sync_podman_secret("backrest_known_hosts", multiline=True),
    ]
)

container_changed = deploy_quadlet(
    "backrest.container",
    f"""[Unit]
Description=Backrest Backup Service
After=network-online.target
Wants=network-online.target

[Container]
Image={image}
ContainerName=backrest
Label=diun.watch_mode=all
Label=diun.include_tags=^v[0-9]+[.][0-9]+$
Network=homelab-pomerium.network
Network=homelab-egress.network

Timezone=America/Sao_Paulo
Volume=backrest-data.volume:/var/lib/data/backrest
Volume=backrest-cache.volume:/var/cache/backrest
Volume=/var/lib/containers/storage/volumes:/var/lib/containers/storage/volumes:ro
Volume=/var/lib/data:/var/lib/data:ro

Secret=backrest_repository_password,type=mount,target=/run/secrets/repository-password,mode=0400
Secret=backrest_ssh_key,type=mount,target=/root/.ssh/id_ed25519,mode=0600
Secret=backrest_known_hosts,type=mount,target=/root/.ssh/known_hosts,mode=0644

Environment=BACKREST_CONFIG=/var/lib/data/backrest/config.json
Environment=BACKREST_DATA=/var/lib/data/backrest
Environment=BACKREST_PORT=0.0.0.0:9898
Environment=RESTIC_PASSWORD_FILE=/run/secrets/repository-password
Environment=XDG_CACHE_HOME=/var/cache/backrest

NoNewPrivileges=true
DropCapability=ALL
AddCapability=DAC_READ_SEARCH
ReadOnly=true
Tmpfs=/tmp:rw,nosuid,size=128m
Tmpfs=/run/secrets:rw,noexec,nosuid,size=1m
Tmpfs=/root/.ssh:rw,noexec,nosuid,size=1m

HealthCmd=CMD-SHELL wget -qO- http://127.0.0.1:9898/ > /dev/null || exit 1
HealthInterval=30s
HealthTimeout=5s
HealthRetries=3
HealthStartPeriod=20s
HealthOnFailure=kill
Notify=healthy

[Service]
Restart=on-failure
RestartSec=5
CPUWeight=50
IOWeight=50
MemoryMax=512M
TasksMax=256
TimeoutStartSec=300

[Install]
WantedBy=multi-user.target
""",
)

changed = vol_changed or cache_vol_changed or secret_changed or container_changed
systemd.service(
    name="Ensure backrest.service is running",
    service="backrest.service",
    running=True,
    restarted=changed,
    daemon_reload=changed,
)

files.directory(
    name="Ensure /var/lib/data root directory",
    path="/var/lib/data",
    user="root",
    group="root",
    mode="0711",
)

files.put(
    name="Install host backup-capture script",
    src="scripts/backup_capture.py",
    dest="/usr/local/sbin/backup-capture",
    user="root",
    group="root",
    mode="0700",
)

capture_unit_changed = deploy_unit(
    "homelab-backup-capture.service",
    """[Unit]
Description=Capture consistent database snapshots from Podman Quadlet volumes

[Service]
Type=oneshot
ExecStartPre=/usr/bin/systemctl stop syncthing.service
ExecStart=/usr/bin/python3 /usr/local/sbin/backup-capture
ExecStopPost=/usr/bin/systemctl start syncthing.service
TimeoutStartSec=5min
""",
)

capture_timer_changed = deploy_unit(
    "homelab-backup-capture.timer",
    """[Unit]
Description=Run consistent database backup capture daily before Backrest

[Timer]
OnCalendar=*-*-* 05:50:00
Persistent=true

[Install]
WantedBy=timers.target
""",
)

systemd.service(
    name="Enable homelab-backup-capture.timer",
    service="homelab-backup-capture.timer",
    running=True,
    enabled=True,
    restarted=capture_timer_changed,
    daemon_reload=capture_unit_changed or capture_timer_changed,
)
