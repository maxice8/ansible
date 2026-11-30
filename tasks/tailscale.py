"""Install native Tailscale from upstream APT and enroll Mashu when needed."""

import io

from pyinfra import host
from pyinfra.facts.server import Command
from pyinfra.operations import apt, files, server, systemd

from helpers import write_etc_file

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

ts_state = host.get_fact(
    Command,
    command=(
        "tailscale status --json 2>/dev/null "
        '| python3 -c \'import json, sys; print(json.load(sys.stdin).get("BackendState", ""))\' '
        "2>/dev/null || true"
    ),
)

if ts_state != "Running":
    server.shell(
        name="Enroll Tailscale node",
        commands=[
            (
                "tailscale up "
                "--auth-key=file:/run/homelab-secrets/tailscale_auth_key "
                "--timeout=60s "
                "--ssh=true --accept-routes=true --accept-dns=true "
                "--advertise-tags=tag:server"
            )
        ],
    )
