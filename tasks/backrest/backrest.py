"""Deploy Backrest backup orchestrator as a Podman Quadlet with host capture unit."""

from pathlib import Path

from pyinfra.operations import files, systemd

from helpers import deploy_quadlet, deploy_unit, sync_podman_secret

FILES = Path(__file__).resolve().parent / "files"

vol_changed = deploy_quadlet(FILES / "backrest-data.volume")
cache_vol_changed = deploy_quadlet(FILES / "backrest-cache.volume")

secret_changed = any(
    [
        sync_podman_secret("backrest_repository_password"),
        sync_podman_secret("backrest_ssh_key", multiline=True),
        sync_podman_secret("backrest_known_hosts", multiline=True),
    ]
)

container_changed = deploy_quadlet(FILES / "backrest.container.j2")

changed = vol_changed or cache_vol_changed or secret_changed or container_changed
systemd.service(
    name="Ensure backrest.service is running",
    service="backrest.service",
    running=True,
    restarted=changed,
    daemon_reload=changed,
)

files.put(
    name="Install host backup-capture script",
    src=str(FILES / "backup_capture.py"),
    dest="/var/usrlocal/sbin/backup-capture",
    user="root",
    group="root",
    mode="0700",
)

capture_unit_changed = deploy_unit(FILES / "homelab-backup-capture.service")
capture_timer_changed = deploy_unit(FILES / "homelab-backup-capture.timer")

systemd.service(
    name="Enable homelab-backup-capture.timer",
    service="homelab-backup-capture.timer",
    running=True,
    enabled=True,
    restarted=capture_timer_changed,
    daemon_reload=capture_unit_changed or capture_timer_changed,
)
