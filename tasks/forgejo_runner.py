"""Deploy Forgejo Runner as a Podman Quadlet backed by a lingered rootless podman.socket."""

import json

from pyinfra import host
from pyinfra.facts.server import Command
from pyinfra.operations import files, server, systemd

from helpers import apply_sysusers, deploy_quadlet, sync_podman_secret, write_etc_file

engine_uid = host.data.service_ids["runner-engine"]
runner_gid = host.data.service_ids["forgejo-runner"]
domain = host.data.domain_name
image = host.data.images["forgejo-runner"]

apply_sysusers(
    "homelab",
    "\n".join(
        [
            f"g forgejo-runner {runner_gid}",
            f'u runner-engine {engine_uid}:{runner_gid} "Forgejo runner engine" /var/cache/runner-engine /usr/sbin/nologin',
        ]
    ),
)

for db in ("/etc/subuid", "/etc/subgid"):
    files.line(
        name=f"Reserve runner-engine range in {db}",
        path=db,
        line="runner-engine:500000:65536",
    )

# Apply the CI CPU/memory resource budget directly to the runner-engine user slice.
files.directory(
    name=f"Create /etc/systemd/system/user-{engine_uid}.slice.d",
    path=f"/etc/systemd/system/user-{engine_uid}.slice.d",
    user="root",
    group="root",
    mode="0755",
)

slice_changed = write_etc_file(
    f"/etc/systemd/system/user-{engine_uid}.slice.d/10-ci-limits.conf",
    """[Slice]
CPUWeight=25
MemoryHigh=3G
MemoryMax=4G
""",
    name="Configure CI resource limits on runner-engine user slice",
)

if slice_changed:
    systemd.daemon_reload(name="Reload systemd for runner-engine slice limits")

# Ensure runner-engine has a home directory and a lingered user session for rootless podman.socket.
files.directory(
    name="Ensure runner-engine home directory",
    path="/var/cache/runner-engine",
    user="runner-engine",
    group="forgejo-runner",
    mode="0700",
)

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

files.directory(
    name="Create /etc/forgejo-runner directory",
    path="/etc/forgejo-runner",
    user="root",
    group="root",
    mode="0755",
)

settings = {
    "log": {"level": "info"},
    "runner": {
        "file": "/data/.runner",
        "capacity": 1,
        "timeout": "3h",
        "shutdown_timeout": "0s",
        "labels": [
            "alpine:docker://alpine:latest",
            "docker:docker://docker:dind",
            "ubuntu-latest:docker://node:20-bookworm",
        ],
    },
    "cache": {"enabled": False},
    "container": {
        "network": "",
        "privileged": False,
        "enable_ipv6": False,
        "options": "--cap-drop=ALL --security-opt=no-new-privileges",
        "valid_volumes": [],
        # Do not mount the Podman socket inside CI job containers.
        "docker_host": "-",
        "force_pull": False,
    },
    "host": {"workdir_parent": "/tmp/forgejo-runner-work"},
}

config_changed = write_etc_file(
    "/etc/forgejo-runner/config.json",
    json.dumps(settings, indent=2),
    name="Write Forgejo Runner configuration",
    mode="0644",
)

vol_changed = deploy_quadlet(
    "forgejo-runner-data.volume",
    f"""[Unit]
Description=Persistent Forgejo Runner registration state

[Volume]
User={engine_uid}
Group={runner_gid}
""",
)

secret_changed = sync_podman_secret("forgejo_runner_registration_token")

container_changed = deploy_quadlet(
    "forgejo-runner.container",
    f"""[Unit]
Description=Forgejo Actions Runner
After=network-online.target forgejo.service user@{engine_uid}.service
Wants=network-online.target
Requires=user@{engine_uid}.service

[Container]
Image={image}
ContainerName=forgejo-runner
Label=diun.watch_mode=all
Label=diun.include_tags=^[0-9]+[.][0-9]+$
Network=homelab-egress.network

User={engine_uid}:{runner_gid}
Timezone=local
Volume=forgejo-runner-data.volume:/data
Volume=/etc/forgejo-runner/config.json:/etc/forgejo-runner/config.json:ro
Volume=/run/user/{engine_uid}/podman/podman.sock:/run/user/{engine_uid}/podman/podman.sock

Secret=forgejo_runner_registration_token,type=env,target=FORGEJO_RUNNER_TOKEN
Environment=HOME=/data
Environment=DOCKER_HOST=unix:///run/user/{engine_uid}/podman/podman.sock

Entrypoint=/bin/sh
Exec=-eu -c 'if [ ! -s /data/.runner ]; then forgejo-runner register --no-interactive --instance https://git.{domain} --token "$FORGEJO_RUNNER_TOKEN" --name mashu-runner --config /etc/forgejo-runner/config.json; fi; exec forgejo-runner daemon --config /etc/forgejo-runner/config.json'
StopTimeout=5

NoNewPrivileges=true
DropCapability=ALL
ReadOnly=true
Tmpfs=/tmp:rw,nosuid,size=64m

[Service]
Slice=user-{engine_uid}.slice
Restart=on-failure
RestartSec=5
MemoryMax=1G
TasksMax=256
TimeoutStartSec=300

[Install]
WantedBy=multi-user.target
""",
)

changed = config_changed or vol_changed or secret_changed or container_changed
systemd.service(
    name="Ensure forgejo-runner.service is running",
    service="forgejo-runner.service",
    running=True,
    restarted=changed,
    daemon_reload=changed,
)
