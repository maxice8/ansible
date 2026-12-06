"""Deploy Pocket ID as a Podman Quadlet with volume-backed state and SOPS secret."""

from pathlib import Path

from pyinfra.operations import systemd

from helpers import deploy_quadlet, sync_podman_secret

FILES = Path(__file__).resolve().parent / "files"

vol_changed = deploy_quadlet(FILES / "pocket-id-data.volume.j2")
secret_changed = sync_podman_secret("pocket_id_encryption_key")
container_changed = deploy_quadlet(FILES / "pocket-id.container.j2")

changed = vol_changed or secret_changed or container_changed
systemd.service(
    name="Ensure pocket-id.service is running",
    service="pocket-id.service",
    running=True,
    restarted=changed,
    daemon_reload=changed,
)
