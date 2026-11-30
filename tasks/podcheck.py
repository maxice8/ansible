"""Install podcheck and regctl for daily notify-only Podman Quadlet update checks."""

from pyinfra import host
from pyinfra.facts.files import File
from pyinfra.operations import apt, files, server, systemd

from helpers import deploy_unit, write_etc_file

podcheck_cfg = host.data.podcheck
regctl_cfg = host.data.regctl

apt.packages(
    name="Install jq for podcheck Discord notifications",
    packages=["jq"],
)

files.download(
    name=f"Install regctl {regctl_cfg['version']}",
    src=regctl_cfg["url"],
    dest="/usr/local/bin/regctl",
    sha256sum=regctl_cfg["sha256"],
    user="root",
    group="root",
    mode="0755",
)

files.directory(
    name="Create /opt/podcheck directory",
    path="/opt/podcheck",
    user="root",
    group="root",
    mode="0755",
)

tarball_changed = files.download(
    name=f"Download podcheck {podcheck_cfg['version']}",
    src=podcheck_cfg["url"],
    dest="/opt/podcheck/podcheck.tar.gz",
    sha256sum=podcheck_cfg["sha256"],
    user="root",
    group="root",
    mode="0644",
).changed

if tarball_changed or not host.get_fact(File, path="/opt/podcheck/podcheck.sh"):
    server.shell(
        name=f"Extract podcheck {podcheck_cfg['version']}",
        commands=[
            "tar -xzf /opt/podcheck/podcheck.tar.gz -C /opt/podcheck",
            "chmod 0755 /opt/podcheck/podcheck.sh",
        ],
    )

files.link(
    name="Expose podcheck in /usr/local/bin",
    path="/usr/local/bin/podcheck",
    target="/opt/podcheck/podcheck.sh",
)

write_etc_file(
    "/opt/podcheck/podcheck.config",
    """NOTIFY_CHANNELS="discord"
""",
    name="Configure podcheck Discord notifications",
    mode="0644",
)

service_changed = deploy_unit(
    "podcheck.service",
    """[Unit]
Description=Check Podman Quadlet containers for image updates
After=network-online.target sops-secrets.service
Wants=network-online.target
Requires=sops-secrets.service

[Service]
Type=oneshot
WorkingDirectory=/opt/podcheck
Environment=HOME=/root
LoadCredential=webhook-id:/run/homelab-secrets/argus_discord_webhook_id
LoadCredential=webhook-token:/run/homelab-secrets/argus_discord_token
ExecStart=/bin/bash -euo pipefail -c 'id=$$(tr -d "\\r\\n" < "$$CREDENTIALS_DIRECTORY/webhook-id"); tok=$$(tr -d "\\r\\n" < "$$CREDENTIALS_DIRECTORY/webhook-token"); export DISCORD_WEBHOOK_URL="https://discord.com/api/webhooks/$${id}/$${tok}"; exec /opt/podcheck/podcheck.sh -n -i'
TimeoutStartSec=10min
""",
)

timer_changed = deploy_unit(
    "podcheck.timer",
    """[Unit]
Description=Run podcheck daily in notify-only mode

[Timer]
OnCalendar=daily
Persistent=true
RandomizedDelaySec=15m

[Install]
WantedBy=timers.target
""",
)

systemd.service(
    name="Enable podcheck.timer",
    service="podcheck.timer",
    running=True,
    enabled=True,
    restarted=timer_changed,
    daemon_reload=service_changed or timer_changed,
)
