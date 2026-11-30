"""Deploy Forgejo Runner as a Podman Quadlet backed by a lingered rootless podman.socket."""

import json

from pyinfra import host
from pyinfra.facts.files import File
from pyinfra.operations import files, server, systemd

from helpers import deploy_quadlet, migrate_dir_to_volume, write_etc_file

engine_uid = host.data.service_ids["runner-engine"]
runner_gid = host.data.service_ids["forgejo-runner"]
domain = host.data.domain_name
image = host.data.images["forgejo-runner"]

# Clean up any legacy host-native runner units before Quadlet takeover.
legacy_units = (
    "forgejo-runner.service",
    "runner-engine.service",
    "runner-engine.socket",
    "ci.slice",
)
has_legacy = any(
    host.get_fact(File, path=f"/etc/systemd/system/{u}") for u in legacy_units
)
if has_legacy:
    server.shell(
        name="Remove legacy host-native Forgejo Runner units",
        commands=[
            "systemctl disable --now forgejo-runner.service runner-engine.service runner-engine.socket 2>/dev/null || true",
            "rm -f /etc/systemd/system/forgejo-runner.service /etc/systemd/system/runner-engine.service /etc/systemd/system/runner-engine.socket /etc/systemd/system/ci.slice /usr/local/bin/forgejo-runner",
            "systemctl daemon-reload",
        ],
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
        "valid_volumes": ["ansible-nix-ci"],
        "docker_host": "unix:///run/podman/podman.sock",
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

if vol_changed:
    systemd.daemon_reload(name="Reload systemd for forgejo-runner-data.volume")

systemd.service(
    name="Ensure forgejo-runner-data-volume.service is active",
    service="forgejo-runner-data-volume.service",
    running=True,
)

migrate_dir_to_volume(
    "forgejo-runner-data",
    "/var/lib/data/forgejo-runner",
    uid=engine_uid,
    gid=runner_gid,
)

container_changed = deploy_quadlet(
    "forgejo-runner.container",
    f"""[Unit]
Description=Forgejo Actions Runner
After=network-online.target sops-secrets.service forgejo.service user@{engine_uid}.service homelab-ingress-network.service homelab-egress-network.service
Wants=network-online.target
Requires=sops-secrets.service user@{engine_uid}.service

[Container]
Image={image}
ContainerName=forgejo-runner
Network=homelab-ingress.network
Network=homelab-egress.network

User={engine_uid}:{runner_gid}
Volume=forgejo-runner-data.volume:/data
Volume=/etc/forgejo-runner/config.json:/etc/forgejo-runner/config.json:ro
Volume=/run/user/{engine_uid}/podman/podman.sock:/run/podman/podman.sock

Secret=forgejo_runner_registration_token,type=env,target=FORGEJO_RUNNER_TOKEN
Environment=HOME=/data
Environment=DOCKER_HOST=unix:///run/podman/podman.sock

PodmanArgs=--entrypoint /bin/sh
Exec=-eu -c 'if [ ! -s /data/.runner ]; then forgejo-runner register --no-interactive --instance https://git.{domain} --token "$FORGEJO_RUNNER_TOKEN" --name mashu-runner --config /etc/forgejo-runner/config.json; fi; exec forgejo-runner daemon --config /etc/forgejo-runner/config.json'

NoNewPrivileges=true
DropCapability=ALL
ReadOnly=true
Tmpfs=/tmp:rw,nosuid

[Service]
Slice=user-{engine_uid}.slice
Restart=on-failure
RestartSec=5
TimeoutStopSec=5s
MemoryMax=1G
TasksMax=256
TimeoutStartSec=300

[Install]
WantedBy=multi-user.target
""",
)

changed = has_legacy or config_changed or vol_changed or container_changed
systemd.service(
    name="Ensure forgejo-runner.service is running",
    service="forgejo-runner.service",
    running=True,
    restarted=changed,
    daemon_reload=changed,
)
