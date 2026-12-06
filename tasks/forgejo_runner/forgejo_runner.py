"""Deploy Forgejo Runner as a Podman Quadlet backed by a lingered rootless podman.socket."""

from pathlib import Path

from pyinfra.operations import files, systemd

from helpers import deploy_file, deploy_quadlet, sync_podman_secret

FILES = Path(__file__).resolve().parent / "files"

files.directory(
    name="Create /etc/forgejo-runner directory",
    path="/etc/forgejo-runner",
    user="root",
    group="root",
    mode="0755",
)

config_changed = deploy_file(
    FILES / "config.json.j2",
    "/etc/forgejo-runner/config.json",
    name="Write Forgejo Runner configuration",
    mode="0644",
)

vol_changed = deploy_quadlet(FILES / "forgejo-runner-data.volume.j2")
secret_changed = sync_podman_secret("forgejo_runner_registration_token")
container_changed = deploy_quadlet(FILES / "forgejo-runner.container.j2")

changed = config_changed or vol_changed or secret_changed or container_changed
systemd.service(
    name="Ensure forgejo-runner.service is running",
    service="forgejo-runner.service",
    running=True,
    restarted=changed,
    daemon_reload=changed,
)
