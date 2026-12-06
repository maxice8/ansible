"""Deploy Traefik reverse proxy as a Podman Quadlet with Cloudflare DNS-01 ACME and firewall."""

from pathlib import Path

from pyinfra.operations import files, systemd

from helpers import (
    deploy_file,
    deploy_nftables_dropin,
    deploy_quadlet,
    sync_podman_secret,
)

FILES = Path(__file__).resolve().parent / "files"

files.directory(
    name="Create /etc/traefik directory",
    path="/etc/traefik",
    user="root",
    group="root",
    mode="0755",
)

static_changed = deploy_file(
    FILES / "traefik.yaml.j2",
    "/etc/traefik/traefik.yaml",
    name="Write Traefik static configuration",
    mode="0644",
)

routes_changed = deploy_file(
    FILES / "routes.yaml.j2",
    "/etc/traefik/routes.yaml",
    name="Write Traefik dynamic routes",
    mode="0644",
)

vol_changed = deploy_quadlet(FILES / "traefik-data.volume.j2")
secret_changed = sync_podman_secret("cloudflare_dns_api_token")
container_changed = deploy_quadlet(FILES / "traefik.container.j2")

deploy_nftables_dropin(FILES / "traefik.nft")

changed = (
    static_changed
    or routes_changed
    or vol_changed
    or secret_changed
    or container_changed
)
systemd.service(
    name="Ensure traefik.service is running",
    service="traefik.service",
    running=True,
    restarted=changed,
    daemon_reload=changed,
)
