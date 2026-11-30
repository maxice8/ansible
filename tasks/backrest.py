"""Deploy Backrest backup orchestrator as a Podman Quadlet with host capture unit."""

from pyinfra import host
from pyinfra.operations import files, systemd

from helpers import deploy_quadlet, deploy_unit, migrate_dir_to_volume, remove_nix_unit

image = host.data.images["backrest"]

nix_removed = remove_nix_unit("backrest.service")
remove_nix_unit("homelab-backup-capture.service", include_network=False)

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

if vol_changed or cache_vol_changed:
    systemd.daemon_reload(name="Reload systemd for backrest volumes")

for vol_unit in ("backrest-data-volume.service", "backrest-cache-volume.service"):
    systemd.service(
        name=f"Ensure {vol_unit} is active",
        service=vol_unit,
        running=True,
    )

migrate_dir_to_volume(
    "backrest-data",
    "/var/lib/data/backrest",
    uid=0,
    gid=0,
)

# Backrest runs as root inside its container with read-only access to Quadlet volumes
# and /var/lib/data so it can back up all service UIDs without host-wide root access.
container_changed = deploy_quadlet(
    "backrest.container",
    f"""[Unit]
Description=Backrest Backup Service
After=network-online.target sops-secrets.service homelab-pomerium-network.service homelab-egress-network.service
Wants=network-online.target
Requires=sops-secrets.service

[Container]
Image={image}
ContainerName=backrest
Network=homelab-pomerium.network
Network=homelab-egress.network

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
Environment=TZ=America/Sao_Paulo

NoNewPrivileges=true
DropCapability=ALL
AddCapability=DAC_READ_SEARCH

[Service]
Restart=on-failure
RestartSec=5
MemoryMax=512M
TasksMax=256
TimeoutStartSec=300

[Install]
WantedBy=multi-user.target
""",
)

changed = nix_removed or vol_changed or cache_vol_changed or container_changed
systemd.service(
    name="Ensure backrest.service is running",
    service="backrest.service",
    running=True,
    restarted=changed,
    daemon_reload=changed,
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
ExecStartPre=/usr/bin/systemctl stop argus.service forgejo.service pocket-id.service pingvin-share.service pomerium.service syncthing.service
ExecStart=/usr/bin/python3 /usr/local/sbin/backup-capture
ExecStopPost=/usr/bin/systemctl start argus.service forgejo.service pocket-id.service pingvin-share.service pomerium.service syncthing.service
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
