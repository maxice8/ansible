"""Install native Tailscale from upstream APT and reconcile enrollment."""

import io

from pyinfra.operations import apt, files, systemd

from helpers import deploy_unit, write_etc_file

key_changed = files.download(
    name="Install the Tailscale APT repository key",
    src="https://pkgs.tailscale.com/stable/ubuntu/resolute.noarmor.gpg",
    dest="/usr/share/keyrings/tailscale-archive-keyring.gpg",
    user="root",
    group="root",
    mode="0644",
).changed

repo_changed = files.put(
    name="Configure the Tailscale APT repository",
    src=io.StringIO(
        "deb [signed-by=/usr/share/keyrings/tailscale-archive-keyring.gpg] "
        "https://pkgs.tailscale.com/stable/ubuntu resolute main\n"
    ),
    dest="/etc/apt/sources.list.d/tailscale.list",
    user="root",
    group="root",
    mode="0644",
).changed

config_changed = write_etc_file(
    "/etc/default/tailscaled",
    'PORT="41641"\nFLAGS="--state=/var/lib/data/tailscale/tailscaled.state"\n',
    name="Configure tailscaled state path and port",
)

apt.packages(
    name="Install Tailscale package",
    packages=["tailscale"],
    update=key_changed or repo_changed,
)

systemd.service(
    name="Enable and start native tailscaled.service",
    service="tailscaled.service",
    running=True,
    enabled=True,
    restarted=config_changed,
)

helper_changed = files.put(
    name="Install Tailscale enrollment helper",
    src="scripts/configure_tailscale.py",
    dest="/usr/local/sbin/configure-tailscale",
    user="root",
    group="root",
    mode="0700",
).changed

enroll_unit_changed = deploy_unit(
    "tailscale-enroll.service",
    """[Unit]
Description=Reconcile Tailscale SSH, routing, DNS and server tag
After=tailscaled.service sops-secrets.service
Requires=tailscaled.service sops-secrets.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/bin/python3 /usr/local/sbin/configure-tailscale
LoadCredential=auth-key:/run/homelab-secrets/tailscale_auth_key
TimeoutStartSec=90s

[Install]
WantedBy=multi-user.target
""",
)

systemd.service(
    name="Enable tailscale-enroll.service",
    service="tailscale-enroll.service",
    running=True,
    enabled=True,
    restarted=helper_changed or enroll_unit_changed,
    daemon_reload=enroll_unit_changed,
)
