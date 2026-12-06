"""Deploy Syncthing as a Podman Quadlet with host heartbeat timer and firewall."""

from pathlib import Path

from pyinfra.operations import systemd

from helpers import (
    deploy_host_secret,
    deploy_nftables_dropin,
    deploy_quadlet,
    deploy_unit,
)

FILES = Path(__file__).resolve().parent / "files"

vol_changed = deploy_quadlet(FILES / "syncthing-data.volume.j2")
container_changed = deploy_quadlet(FILES / "syncthing.container.j2")

deploy_nftables_dropin(FILES / "syncthing.nft")

changed = vol_changed or container_changed
systemd.service(
    name="Ensure syncthing.service is running",
    service="syncthing.service",
    running=True,
    restarted=changed,
    daemon_reload=changed,
)

deploy_host_secret("syncthing_heartbeat_url")

hb_service_changed = deploy_unit(FILES / "syncthing-heartbeat.service")
hb_timer_changed = deploy_unit(FILES / "syncthing-heartbeat.timer")

systemd.service(
    name="Enable syncthing-heartbeat.timer",
    service="syncthing-heartbeat.timer",
    running=True,
    enabled=True,
    restarted=hb_timer_changed,
    daemon_reload=hb_service_changed or hb_timer_changed,
)
