"""Netdata monitoring Quadlet, config, and heartbeat timer definitions."""

from __future__ import annotations

from extensions.common import ExtensionEntry, FileSpec, SymlinkSpec, normalize


def unit_groups(images: dict[str, str]) -> dict[str, dict[str, ExtensionEntry]]:
    """Return Netdata configuration, Quadlet, and heartbeat timer entries."""
    image = images["netdata"]

    return {
        "netdata.service": {
            "usr/share/homelab/netdata/netdata.conf": FileSpec(
                normalize(
                    """
[global]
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
"""
                )
            ),
            "usr/share/containers/systemd/netdata-lib.volume": FileSpec(
                normalize(
                    """
[Unit]
Description=Persistent Netdata lib state

[Volume]
"""
                ),
                mode=0o600,
            ),
            "usr/share/containers/systemd/netdata-cache.volume": FileSpec(
                normalize(
                    """
[Unit]
Description=Persistent Netdata dbengine metrics cache

[Volume]
"""
                ),
                mode=0o600,
            ),
            "usr/share/containers/systemd/netdata.container": FileSpec(
                normalize(
                    f"""
[Unit]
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
Volume=/usr/share/homelab/netdata/netdata.conf:/etc/netdata/netdata.conf:ro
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
"""
                ),
                mode=0o600,
            ),
        },
        "netdata-heartbeat.timer": {
            "usr/lib/systemd/system/netdata-heartbeat.service": FileSpec(
                normalize(
                    """
[Unit]
Description=Send Netdata uptime heartbeat
After=netdata.service
Requires=netdata.service

[Service]
Type=oneshot
ExecCondition=/usr/bin/podman healthcheck run netdata
ExecStart=/bin/sh -eu -c '/usr/bin/curl -fsS --max-time 10 --output /dev/null --proto "=https" --variable "heartbeat@$CREDENTIALS_DIRECTORY/url" --expand-url "{{heartbeat:trim}}"'
LoadCredential=url:/etc/homelab-secrets/netdata_heartbeat_url
TimeoutStartSec=30
"""
                )
            ),
            "usr/lib/systemd/system/netdata-heartbeat.timer": FileSpec(
                normalize(
                    """
[Unit]
Description=Periodic Netdata uptime heartbeat

[Timer]
OnActiveSec=1min
OnUnitActiveSec=1min
AccuracySec=5s

[Install]
WantedBy=timers.target
"""
                )
            ),
            "usr/lib/systemd/system/timers.target.wants/netdata-heartbeat.timer": SymlinkSpec(
                "../netdata-heartbeat.timer"
            ),
        },
    }
