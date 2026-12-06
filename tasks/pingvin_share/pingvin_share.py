"""Deploy Pingvin Share X as an internal-only Podman Quadlet (zero internet egress)."""

from pathlib import Path

from pyinfra.operations import systemd

from helpers import deploy_quadlet

FILES = Path(__file__).resolve().parent / "files"

data_vol_changed = deploy_quadlet(FILES / "pingvin-share-data.volume")
images_vol_changed = deploy_quadlet(FILES / "pingvin-share-images.volume")
container_changed = deploy_quadlet(FILES / "pingvin-share.container.j2")

changed = data_vol_changed or images_vol_changed or container_changed
systemd.service(
    name="Ensure pingvin-share.service is running",
    service="pingvin-share.service",
    running=True,
    restarted=changed,
    daemon_reload=changed,
)
