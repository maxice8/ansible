"""Deploy Forgejo as a Podman Quadlet with volume-backed repos, secrets, and firewall."""

from pathlib import Path

from pyinfra.operations import systemd

from helpers import deploy_nftables_dropin, deploy_quadlet, sync_podman_secret

FILES = Path(__file__).resolve().parent / "files"

vol_changed = deploy_quadlet(FILES / "forgejo-data.volume.j2")
secret_changed = any(
    [
        sync_podman_secret("forgejo_internal_token"),
        sync_podman_secret("forgejo_lfs_jwt_secret"),
        sync_podman_secret("forgejo_oauth2_jwt_secret"),
    ]
)
container_changed = deploy_quadlet(FILES / "forgejo.container.j2")

deploy_nftables_dropin(FILES / "forgejo.nft")

changed = vol_changed or secret_changed or container_changed
systemd.service(
    name="Ensure forgejo.service is running",
    service="forgejo.service",
    running=True,
    restarted=changed,
    daemon_reload=changed,
)
