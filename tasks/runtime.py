"""Configure runtime host state: rootless runner socket and Tailscale enrollment."""

import io

from pyinfra import host
from pyinfra.facts.server import Command
from pyinfra.operations import files, server

from helpers import get_sops_secret

engine_uid = host.data.service_ids["runner-engine"]

linger_ready = host.get_fact(
    Command,
    command=(
        "if [ -f /var/lib/systemd/linger/runner-engine ] && "
        "systemctl --machine=runner-engine@.host --user is-enabled podman.socket >/dev/null 2>&1 && "
        "systemctl --machine=runner-engine@.host --user is-active podman.socket >/dev/null 2>&1; "
        "then printf ready; else printf pending; fi"
    ),
)

if linger_ready != "ready":
    server.shell(
        name="Enable lingered rootless podman.socket for runner-engine",
        commands=[
            "loginctl enable-linger runner-engine",
            f"systemctl start user@{engine_uid}.service",
            "systemctl --machine=runner-engine@.host --user enable --now podman.socket",
        ],
    )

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
