"""Deploy Diun as a Podman Quadlet for Discord image update notifications."""

from pathlib import Path

from pyinfra.operations import systemd

from helpers import deploy_quadlet, sync_podman_secret

FILES = Path(__file__).resolve().parent / "files"

vol_changed = deploy_quadlet(FILES / "diun-data.volume")
secret_changed = sync_podman_secret("diun_discord_webhook_url")
container_changed = deploy_quadlet(FILES / "diun.container.j2")

changed = vol_changed or secret_changed or container_changed
systemd.service(
    name="Ensure diun.service is running",
    service="diun.service",
    running=True,
    restarted=changed,
    daemon_reload=changed,
)
