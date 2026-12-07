"""Deploy Pomerium identity-aware proxy as a Podman Quadlet."""

from pathlib import Path

from pyinfra.operations import systemd

from helpers import deploy_file, deploy_quadlet, sync_podman_secret

FILES = Path(__file__).resolve().parent / "files"

config_changed = deploy_file(
    FILES / "config.yaml.j2",
    "/etc/pomerium/config.yaml",
    name="Write Pomerium configuration",
    mode="0644",
)

vol_changed = deploy_quadlet(FILES / "pomerium-data.volume.j2")
secret_changed = any(
    [
        sync_podman_secret("pomerium_cookie_secret"),
        sync_podman_secret("pomerium_shared_secret"),
        sync_podman_secret("pomerium_idp_client_id"),
        sync_podman_secret("pomerium_idp_client_secret"),
    ]
)
container_changed = deploy_quadlet(FILES / "pomerium.container.j2")

changed = config_changed or vol_changed or secret_changed or container_changed
systemd.service(
    name="Ensure pomerium.service is running",
    service="pomerium.service",
    running=True,
    restarted=changed,
    daemon_reload=changed,
)
