"""Deploy Forgejo Runner with an isolated rootless Podman engine in ci.slice."""

import json

from pyinfra import host
from pyinfra.operations import files, server, systemd

from helpers import deploy_unit, remove_nix_unit, write_etc_file

runner_cfg = host.data.forgejo_runner
domain = host.data.domain_name

nix_runner_removed = remove_nix_unit("forgejo-runner.service")
nix_engine_removed = remove_nix_unit("runner-engine.service")
remove_nix_unit("runner-engine.socket", include_network=False)
remove_nix_unit("ci.slice", include_network=False)
remove_nix_unit("rootless-containers.service", include_network=False)

bin_changed = files.download(
    name=f"Install forgejo-runner {runner_cfg['version']}",
    src=runner_cfg["url"],
    dest="/usr/local/bin/forgejo-runner",
    sha256sum=runner_cfg["sha256"],
    user="root",
    group="root",
    mode="0755",
).changed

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
        "file": "/var/lib/data/forgejo-runner/.runner",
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
        "docker_host": "unix:///run/runner-engine/podman.sock",
        "force_pull": False,
    },
    "host": {"workdir_parent": "/var/cache/forgejo-runner/work"},
}

config_changed = write_etc_file(
    "/etc/forgejo-runner/config.json",
    json.dumps(settings, indent=2),
    name="Write Forgejo Runner configuration",
    mode="0644",
)

# Permit Ubuntu's pasta AppArmor profile to write PID/socket files under /run/runner-engine.
pasta_aa_changed = write_etc_file(
    "/etc/apparmor.d/local/usr.bin.pasta",
    "/run/runner-engine/** rwk,\n",
    name="Allow pasta access to /run/runner-engine in AppArmor",
    mode="0644",
)

if pasta_aa_changed:
    server.shell(
        name="Reload pasta AppArmor profile",
        commands=["/usr/sbin/apparmor_parser -r /etc/apparmor.d/usr.bin.pasta"],
    )

slice_changed = deploy_unit(
    "ci.slice",
    """[Unit]
Description=Forgejo CI resource budget

[Slice]
CPUWeight=25
MemoryHigh=3G
MemoryMax=4G
""",
)

socket_changed = deploy_unit(
    "runner-engine.socket",
    """[Unit]
Description=Rootless Podman API socket for Forgejo Runner

[Socket]
ListenStream=/run/runner-engine/podman.sock
SocketUser=runner-engine
SocketGroup=forgejo-runner
SocketMode=0660
DirectoryMode=0750
RemoveOnStop=true

[Install]
WantedBy=sockets.target
""",
)

engine_changed = deploy_unit(
    "runner-engine.service",
    """[Unit]
Description=Rootless Podman engine for Forgejo CI jobs
After=network-online.target runner-engine.socket
Requires=runner-engine.socket

[Service]
Slice=ci.slice
User=runner-engine
Group=forgejo-runner
Environment=HOME=/var/cache/runner-engine
Environment=XDG_RUNTIME_DIR=/run/runner-engine
CacheDirectory=runner-engine
CacheDirectoryMode=0700
RuntimeDirectory=runner-engine
RuntimeDirectoryMode=0750
RuntimeDirectoryPreserve=yes
ExecStart=/usr/bin/podman --cgroup-manager=cgroupfs --runtime=/usr/bin/crun --storage-driver=vfs --root=/var/cache/runner-engine/containers --runroot=/run/runner-engine/storage system service --time=0
UMask=0007
Restart=on-failure
RestartSec=5
MemoryMax=3G
TasksMax=2048
ProtectHome=true
PrivateTmp=true
ProtectSystem=strict
ReadWritePaths=/var/cache/runner-engine /run/runner-engine

[Install]
WantedBy=multi-user.target
""",
)

runner_changed = deploy_unit(
    "forgejo-runner.service",
    f"""[Unit]
Description=Forgejo Actions Runner
After=network-online.target forgejo.service runner-engine.service sops-secrets.service
Requires=runner-engine.service sops-secrets.service

[Service]
Slice=ci.slice
User=forgejo-runner
Group=forgejo-runner
Environment=HOME=/var/lib/data/forgejo-runner
Environment=DOCKER_HOST=unix:///run/runner-engine/podman.sock
StateDirectory=data/forgejo-runner
StateDirectoryMode=0700
CacheDirectory=forgejo-runner
WorkingDirectory=/var/lib/data/forgejo-runner
LoadCredential=registration-token:/run/homelab-secrets/forgejo_runner_registration_token
ExecStartPre=/bin/bash -euo pipefail -c 'if [ ! -s /var/lib/data/forgejo-runner/.runner ]; then {{ printf "%%s\\n" "https://git.{domain}"; printf "%%s\\n" "$(< "$CREDENTIALS_DIRECTORY/registration-token")"; printf "%%s\\n" "mashu-runner" ""; }} | /usr/local/bin/forgejo-runner register --config /etc/forgejo-runner/config.json; fi'
ExecStart=/usr/local/bin/forgejo-runner daemon --config /etc/forgejo-runner/config.json
Restart=on-failure
RestartSec=5
TimeoutStopSec=5s
MemoryMax=1G
TasksMax=256
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
PrivateDevices=true

[Install]
WantedBy=multi-user.target
""",
)

reload_needed = (
    nix_runner_removed
    or nix_engine_removed
    or slice_changed
    or socket_changed
    or engine_changed
    or runner_changed
)

systemd.service(
    name="Enable runner-engine.socket",
    service="runner-engine.socket",
    running=True,
    enabled=True,
    daemon_reload=reload_needed,
)

systemd.service(
    name="Enable runner-engine.service",
    service="runner-engine.service",
    running=True,
    enabled=True,
    restarted=nix_engine_removed or engine_changed,
)

systemd.service(
    name="Enable forgejo-runner.service",
    service="forgejo-runner.service",
    running=True,
    enabled=True,
    restarted=nix_runner_removed or bin_changed or config_changed or runner_changed,
)
