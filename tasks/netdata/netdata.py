"""Deploy Netdata as a Podman Quadlet with host metrics mounts, Discord alerts, and heartbeat."""

from pathlib import Path

from pyinfra.operations import files, systemd

from helpers import (
    deploy_file,
    deploy_host_secret,
    deploy_quadlet,
    deploy_unit,
    sync_podman_secret,
)

FILES = Path(__file__).resolve().parent / "files"

files.directory(
    name="Create /etc/netdata directory",
    path="/etc/netdata",
    user="root",
    group="root",
    mode="0755",
)

conf_changed = deploy_file(
    FILES / "netdata.conf",
    "/etc/netdata/netdata.conf",
    name="Write Netdata configuration",
)

lib_vol_changed = deploy_quadlet(FILES / "netdata-lib.volume")
cache_vol_changed = deploy_quadlet(FILES / "netdata-cache.volume")
secret_changed = sync_podman_secret("netdata_health_alarm_notify_conf", multiline=True)
container_changed = deploy_quadlet(FILES / "netdata.container.j2")

changed = (
    conf_changed
    or lib_vol_changed
    or cache_vol_changed
    or secret_changed
    or container_changed
)
systemd.service(
    name="Ensure netdata.service is running",
    service="netdata.service",
    running=True,
    restarted=changed,
    daemon_reload=changed,
)

deploy_host_secret("netdata_heartbeat_url")

hb_service_changed = deploy_unit(FILES / "netdata-heartbeat.service")
hb_timer_changed = deploy_unit(FILES / "netdata-heartbeat.timer")

systemd.service(
    name="Enable netdata-heartbeat.timer",
    service="netdata-heartbeat.timer",
    running=True,
    enabled=True,
    restarted=hb_timer_changed,
    daemon_reload=hb_service_changed or hb_timer_changed,
)
