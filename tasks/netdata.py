"""Deploy Netdata as a Podman Quadlet with host metrics mounts, Discord alerts, and heartbeat."""

from pyinfra import host
from pyinfra.operations import files, systemd

from helpers import (
    deploy_host_secret,
    deploy_quadlet,
    deploy_unit,
    sync_podman_secret,
    write_etc_file,
)

image = host.data.images["netdata"]

files.directory(
    name="Create /etc/netdata directory",
    path="/etc/netdata",
    user="root",
    group="root",
    mode="0755",
)

conf_changed = write_etc_file(
    "/etc/netdata/netdata.conf",
    """[global]
  hostname = mashu

[db]
  mode = dbengine
  storage tiers = 2
  dbengine tier 0 retention size = 1GiB
  dbengine tier 0 retention time = 7d
  dbengine tier 1 retention size = 1GiB
  dbengine tier 1 retention time = 30d

[web]
  bind to = 0.0.0.0:19999
""",
    name="Write Netdata configuration",
)

lib_vol_changed = deploy_quadlet(
    "netdata-lib.volume",
    """[Unit]
Description=Persistent Netdata lib state

[Volume]
""",
)

cache_vol_changed = deploy_quadlet(
    "netdata-cache.volume",
    """[Unit]
Description=Persistent Netdata dbengine metrics cache

[Volume]
""",
)

secret_changed = sync_podman_secret("netdata_health_alarm_notify_conf", multiline=True)

container_changed = deploy_quadlet(
    "netdata.container",
    f"""[Unit]
Description=Netdata System Monitoring
After=network-online.target
Wants=network-online.target

[Container]
Image={image}
ContainerName=netdata
HostName=mashu
Network=homelab-pomerium.network
Network=homelab-egress.network

Timezone=local
Volume=netdata-lib.volume:/var/lib/netdata
Volume=netdata-cache.volume:/var/cache/netdata
Volume=/etc/netdata/netdata.conf:/etc/netdata/netdata.conf:ro
Volume=/proc:/host/proc:ro
Volume=/sys:/host/sys:ro
Volume=/etc/os-release:/host/etc/os-release:ro

Secret=netdata_health_alarm_notify_conf,type=mount,target=/etc/netdata/health_alarm_notify.conf,mode=0444

Environment=DO_NOT_TRACK=1
Environment=NETDATA_DISABLE_CLOUD=1

DropCapability=ALL
AddCapability=CHOWN
AddCapability=DAC_OVERRIDE
AddCapability=DAC_READ_SEARCH
AddCapability=FOWNER
AddCapability=SETGID
AddCapability=SETUID
AddCapability=SYS_PTRACE
AddCapability=SYS_ADMIN
PodmanArgs=--security-opt=apparmor=unconfined

HealthCmd=CMD-SHELL curl -fsS http://127.0.0.1:19999/api/v1/info > /dev/null || exit 1
HealthInterval=30s
HealthTimeout=5s
HealthRetries=3
HealthStartPeriod=30s
HealthOnFailure=kill
Notify=healthy

[Service]
Restart=on-failure
RestartSec=5
CPUWeight=50
MemoryHigh=768M
MemoryMax=1G
TasksMax=256
TimeoutStartSec=300

[Install]
WantedBy=multi-user.target
""",
)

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

hb_service_changed = deploy_unit(
    "netdata-heartbeat.service",
    """[Unit]
Description=Send Netdata uptime heartbeat
After=netdata.service
Requires=netdata.service

[Service]
Type=oneshot
ExecCondition=/usr/bin/podman healthcheck run netdata
ExecStart=/bin/sh -eu -c '/usr/bin/curl -fsS --max-time 10 --output /dev/null --proto "=https" --variable "heartbeat@$CREDENTIALS_DIRECTORY/url" --expand-url "{{heartbeat:trim}}"'
LoadCredential=url:/etc/homelab-secrets/netdata_heartbeat_url
TimeoutStartSec=30
""",
)

hb_timer_changed = deploy_unit(
    "netdata-heartbeat.timer",
    """[Unit]
Description=Periodic Netdata uptime heartbeat

[Timer]
OnActiveSec=1min
OnUnitActiveSec=1min
AccuracySec=5s

[Install]
WantedBy=timers.target
""",
)

systemd.service(
    name="Enable netdata-heartbeat.timer",
    service="netdata-heartbeat.timer",
    running=True,
    enabled=True,
    restarted=hb_timer_changed,
    daemon_reload=hb_service_changed or hb_timer_changed,
)
