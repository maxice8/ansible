"""Enroll Tailscale on Mashu when tailscaled is not yet connected."""

import io

from pyinfra import host
from pyinfra.facts.server import Command
from pyinfra.operations import files, server

from helpers import get_sops_secret

ts_state = host.get_fact(
    Command,
    command="tailscale status --json 2>/dev/null | jq -r '.BackendState // empty' 2>/dev/null || true",
)

if ts_state != "Running":
    auth_key_file = "/run/.pyinfra-tailscale-auth-key"
    files.put(
        name="Stage Tailscale auth key",
        src=io.StringIO(get_sops_secret("tailscale_auth_key")),
        dest=auth_key_file,
        user="root",
        group="root",
        mode="0600",
    )
    server.shell(
        name="Enroll Tailscale node",
        commands=[
            (
                f"trap 'rm -f {auth_key_file}' EXIT; "
                f"tailscale up --auth-key=file:{auth_key_file} "
                "--timeout=60s "
                "--ssh=true --accept-routes=true --accept-dns=true "
                "--advertise-tags=tag:server"
            )
        ],
    )
