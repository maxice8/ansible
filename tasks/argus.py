"""Deploy Release Argus as a Podman Quadlet monitoring pinned container versions."""

import json

from pyinfra import host
from pyinfra.operations import files, systemd

from helpers import (
    deploy_quadlet,
    migrate_dir_to_volume,
    remove_nix_unit,
    write_etc_file,
)

uid = host.data.service_ids["argus"]
image = host.data.images["argus"]

nix_removed = remove_nix_unit("argus.service")

files.directory(
    name="Create /etc/argus directory",
    path="/etc/argus",
    user="root",
    group="root",
    mode="0755",
)

argus_config = {
    "settings": {
        "data": {
            "database_file": "/var/lib/data/argus/argus.db",
            "readonly": True,
        },
        "web": {
            "listen_host": "0.0.0.0",
            "listen_port": 8081,
            "disabled_routes": [
                "order_edit",
                "service_create",
                "service_update",
                "service_delete",
            ],
        },
    },
    "defaults": {
        "service": {
            "options": {
                "interval": "1h",
                "semantic_versioning": True,
            },
            "dashboard": {"auto_approve": False},
        },
    },
    "notify": {
        "discord": {
            "type": "discord",
            "url_fields": {
                "Token": "${ARGUS_DISCORD_TOKEN}",
                "WebhookID": "${ARGUS_DISCORD_WEBHOOK_ID}",
            },
        },
    },
    "service": {
        "argus": {
            "comment": "Pinned Podman Quadlet image in inventory.py",
            "notify": {"discord": {}},
            "latest_version": {
                "type": "github",
                "url": "release-argus/Argus",
                "url_commands": [{"type": "regex", "regex": "^v?([0-9.]+)$"}],
            },
            "deployed_version": {"type": "manual", "version": "0.39.0"},
        },
        "forgejo": {
            "comment": "Running Forgejo HTTP version",
            "notify": {"discord": {}},
            "latest_version": {
                "type": "url",
                "url": "https://code.forgejo.org/api/v1/repos/forgejo/forgejo/releases/latest",
                "url_commands": [
                    {"type": "regex", "regex": '"tag_name":"v?([0-9.]+)"'}
                ],
            },
            "deployed_version": {
                "type": "url",
                "url": "http://forgejo:3000/api/v1/version",
                "json": "version",
                "regex": "^([0-9.]+)",
            },
        },
        "pingvin-share": {
            "comment": "Pinned Podman Quadlet image in inventory.py",
            "notify": {"discord": {}},
            "latest_version": {
                "type": "github",
                "url": "smp46/pingvin-share-x",
                "url_commands": [{"type": "regex", "regex": "^v?([0-9.]+)$"}],
            },
            "deployed_version": {"type": "manual", "version": "2.1.1"},
        },
        "backrest": {
            "comment": "Pinned Podman Quadlet image in inventory.py",
            "notify": {"discord": {}},
            "latest_version": {
                "type": "github",
                "url": "garethgeorge/backrest",
                "url_commands": [{"type": "regex", "regex": "^v?([0-9.]+)$"}],
            },
            "deployed_version": {"type": "manual", "version": "1.14.1"},
        },
    },
}

config_changed = write_etc_file(
    "/etc/argus/config.yml",
    json.dumps(argus_config, indent=2),
    name="Write Argus configuration",
    mode="0644",
)

vol_changed = deploy_quadlet(
    "argus-data.volume",
    f"""[Unit]
Description=Persistent Release Argus SQLite database

[Volume]
User={uid}
Group={uid}
""",
)

if vol_changed:
    systemd.daemon_reload(name="Reload systemd for argus-data.volume")

systemd.service(
    name="Ensure argus-data-volume.service is active",
    service="argus-data-volume.service",
    running=True,
)

migrate_dir_to_volume(
    "argus-data",
    "/var/lib/data/argus",
    uid=uid,
    gid=uid,
)

container_changed = deploy_quadlet(
    "argus.container",
    f"""[Unit]
Description=Release Argus Monitoring
After=network-online.target sops-secrets.service homelab-pomerium-network.service homelab-ingress-network.service homelab-egress-network.service
Wants=network-online.target
Requires=sops-secrets.service

[Container]
Image={image}
ContainerName=argus
Network=homelab-pomerium.network
Network=homelab-ingress.network
Network=homelab-egress.network

User={uid}:{uid}
Volume=argus-data.volume:/var/lib/data/argus
Volume=/etc/argus/config.yml:/etc/argus/config.yml:ro

Secret=argus_discord_token,type=env,target=ARGUS_DISCORD_TOKEN
Secret=argus_discord_webhook_id,type=env,target=ARGUS_DISCORD_WEBHOOK_ID
Secret=argus_github_token,type=env,target=ARGUS_SERVICE_LATEST_VERSION_GITHUB_ACCESS_TOKEN

Exec=-config.file=/etc/argus/config.yml

NoNewPrivileges=true
DropCapability=ALL
ReadOnly=true
Tmpfs=/tmp:rw,noexec,nosuid

[Service]
Restart=on-failure
RestartSec=5
MemoryMax=128M
TasksMax=128
TimeoutStartSec=300

[Install]
WantedBy=multi-user.target
""",
)

changed = nix_removed or config_changed or vol_changed or container_changed
systemd.service(
    name="Ensure argus.service is running",
    service="argus.service",
    running=True,
    restarted=changed,
    daemon_reload=changed,
)
