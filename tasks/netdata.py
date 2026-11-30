"""Deploy Netdata as a Podman Quadlet with host metrics mounts, Discord alerts, and heartbeat."""

from pyinfra import host
from pyinfra.operations import files, systemd

from helpers import (
    deploy_quadlet,
    deploy_unit,
    migrate_dir_to_volume,
    remove_nix_unit,
    write_etc_file,
)

image = host.data.images["netdata"]

nix_removed = remove_nix_unit("netdata.service")
remove_nix_unit("netdata-heartbeat.service", include_network=False)
remove_nix_unit("netdata-heartbeat.timer", include_network=False)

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

alarm_changed = write_etc_file(
    "/etc/netdata/health_alarm_notify.conf",
    """SEND_EMAIL="NO"
SEND_DISCORD="YES"
DISCORD_WEBHOOK_URL="https://discord.invalid"
curl="/usr/local/bin/netdata-discord-curl"
DEFAULT_RECIPIENT_DISCORD="netdata-alerts"
""",
    name="Write Netdata Discord alarm config",
)

curl_changed = write_etc_file(
    "/etc/netdata/netdata-discord-curl",
    """#!/bin/sh
set -eu
url=$(tr -d '\\r\\n' < /run/secrets/netdata_discord_url)
args=""
for arg in "$@"; do
  if [ "$arg" = "https://discord.invalid/slack" ]; then
    set -- "$@" "${url}/slack"
  else
    set -- "$@" "$arg"
  fi
  shift
done
exec curl "$@"
""",
    name="Write Netdata Discord curl wrapper",
    mode="0755",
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

if lib_vol_changed or cache_vol_changed:
    systemd.daemon_reload(name="Reload systemd for netdata volumes")

for vol_unit in ("netdata-lib-volume.service", "netdata-cache-volume.service"):
    systemd.service(
        name=f"Ensure {vol_unit} is active",
        service=vol_unit,
        running=True,
    )

migrate_dir_to_volume(
    "netdata-lib",
    "/var/lib/data/netdata/lib",
    uid=201,
    gid=201,
    move=True,
)
migrate_dir_to_volume(
    "netdata-cache",
    "/var/lib/data/netdata/cache",
    uid=201,
    gid=201,
    move=True,
)

container_changed = deploy_quadlet(
    "netdata.container",
    f"""[Unit]
Description=Netdata System Monitoring
After=network-online.target sops-secrets.service homelab-pomerium-network.service homelab-egress-network.service
Wants=network-online.target
Requires=sops-secrets.service

[Container]
Image={image}
ContainerName=netdata
HostName=mashu
Network=homelab-pomerium.network
Network=homelab-egress.network

Volume=netdata-lib.volume:/var/lib/netdata
Volume=netdata-cache.volume:/var/cache/netdata
Volume=/etc/netdata/netdata.conf:/etc/netdata/netdata.conf:ro
Volume=/etc/netdata/health_alarm_notify.conf:/etc/netdata/health_alarm_notify.conf:ro
Volume=/etc/netdata/netdata-discord-curl:/usr/local/bin/netdata-discord-curl:ro
Volume=/proc:/host/proc:ro
Volume=/sys:/host/sys:ro
Volume=/etc/os-release:/host/etc/os-release:ro

Secret=netdata_discord_url,type=mount,target=/run/secrets/netdata_discord_url,mode=0444

Environment=DO_NOT_TRACK=1
Environment=NETDATA_DISABLE_CLOUD=1

AddCapability=SYS_PTRACE
AddCapability=SYS_ADMIN

HealthCmd=CMD-SHELL curl -fsS http://127.0.0.1:19999/api/v1/info > /dev/null || exit 1
HealthInterval=30s
HealthTimeout=5s
HealthRetries=3

[Service]
Restart=on-failure
RestartSec=5
MemoryMax=1G
TasksMax=256
TimeoutStartSec=300

[Install]
WantedBy=multi-user.target
""",
)

changed = (
    nix_removed
    or conf_changed
    or alarm_changed
    or curl_changed
    or lib_vol_changed
    or cache_vol_changed
    or container_changed
)
systemd.service(
    name="Ensure netdata.service is running",
    service="netdata.service",
    running=True,
    restarted=changed,
    daemon_reload=changed,
)

hb_service_changed = deploy_unit(
    "netdata-heartbeat.service",
    """[Unit]
Description=Send Netdata uptime heartbeat
After=netdata.service sops-secrets.service
Requires=netdata.service sops-secrets.service

[Service]
Type=oneshot
ExecCondition=/usr/bin/podman healthcheck run netdata
ExecStart=/bin/sh -eu -c '/usr/bin/curl -fsS --max-time 10 --output /dev/null --proto "=https" --variable "heartbeat@$CREDENTIALS_DIRECTORY/url" --expand-url "{{heartbeat:trim}}"'
LoadCredential=url:/run/homelab-secrets/netdata_heartbeat_url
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
