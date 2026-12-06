"""Forgejo Runner Quadlet, slice resource limits, and sysusers definitions."""

from __future__ import annotations

import json

from extensions.common import ExtensionEntry, FileSpec, normalize


def _runner_config() -> str:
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
    return normalize(json.dumps(settings, indent=2))


def sysext_base_entries(service_ids: dict[str, int]) -> dict[str, ExtensionEntry]:
    """Return sysusers and tmpfiles config for the runner-engine user."""
    engine_uid = service_ids["runner-engine"]
    runner_gid = service_ids["forgejo-runner"]
    return {
        "usr/lib/sysusers.d/forgejo-runner.conf": FileSpec(
            normalize(
                f"""
g forgejo-runner {runner_gid}
u runner-engine {engine_uid}:{runner_gid} "Forgejo runner engine" /var/cache/runner-engine /usr/sbin/nologin
"""
            )
        ),
        "usr/lib/tmpfiles.d/forgejo-runner.conf": FileSpec(
            normalize("d /var/cache/runner-engine 0700 runner-engine forgejo-runner -")
        ),
    }


def unit_groups(
    domain: str,
    service_ids: dict[str, int],
    images: dict[str, str],
) -> dict[str, dict[str, ExtensionEntry]]:
    """Return Forgejo Runner slice limits, config, and Quadlet entries."""
    engine_uid = service_ids["runner-engine"]
    runner_gid = service_ids["forgejo-runner"]
    image = images["forgejo-runner"]

    return {
        "forgejo-runner.service": {
            "usr/share/homelab/forgejo-runner/config.json": FileSpec(_runner_config()),
            f"usr/lib/systemd/system/user-{engine_uid}.slice.d/10-ci-limits.conf": FileSpec(
                normalize(
                    """
[Slice]
CPUWeight=25
MemoryHigh=3G
MemoryMax=4G
"""
                )
            ),
            "usr/share/containers/systemd/forgejo-runner-data.volume": FileSpec(
                normalize(
                    f"""
[Unit]
Description=Persistent Forgejo Runner registration state

[Volume]
User={engine_uid}
Group={runner_gid}
"""
                ),
                mode=0o600,
            ),
            "usr/share/containers/systemd/forgejo-runner.container": FileSpec(
                normalize(
                    f"""
[Unit]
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
Volume=/usr/share/homelab/forgejo-runner/config.json:/etc/forgejo-runner/config.json:ro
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
"""
                ),
                mode=0o600,
            ),
        },
    }
