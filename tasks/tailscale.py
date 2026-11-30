"""Install native Tailscale from upstream APT while preserving Mashu's node identity."""

import io

from pyinfra import host
from pyinfra.facts.server import Command
from pyinfra.operations import apt, files, server, systemd

from helpers import deploy_unit, remove_nix_unit, write_etc_file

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

# Preserve existing Tailscale node identity in /var/lib/data/tailscale/tailscaled.state.
config_changed = write_etc_file(
    "/etc/default/tailscaled",
    'PORT="41641"\nFLAGS="--state=/var/lib/data/tailscale/tailscaled.state"\n',
    name="Configure tailscaled to use /var/lib/data/tailscale/tailscaled.state",
)

apt.packages(
    name="Install Tailscale package",
    packages=["tailscale"],
    update=key_changed or repo_changed,
)

# Remove legacy Nix symlink so /usr/bin/tailscale is used.
nix_ts_bin = host.get_fact(
    Command,
    command=(
        "t=$(readlink -f /usr/local/bin/tailscale 2>/dev/null || true); "
        'case "$t" in /nix/store/*) printf yes;; *) printf no;; esac'
    ),
)
if nix_ts_bin == "yes":
    server.shell(
        name="Remove legacy Nix /usr/local/bin/tailscale symlink",
        commands=["rm -f /usr/local/bin/tailscale"],
    )

nix_unit_removed = remove_nix_unit("tailscaled.service", include_network=False)
remove_nix_unit("tailscale-enroll.service", include_network=False)

systemd.service(
    name="Enable and start native tailscaled.service",
    service="tailscaled.service",
    running=True,
    enabled=True,
    restarted=config_changed or nix_unit_removed,
    daemon_reload=nix_unit_removed,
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
