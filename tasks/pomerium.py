"""Deploy Pomerium identity-aware proxy as a Podman Quadlet."""

import json

from pyinfra import host
from pyinfra.operations import files, systemd

from helpers import (
    deploy_quadlet,
    migrate_dir_to_volume,
    remove_nix_unit,
    write_etc_file,
)

uid = host.data.service_ids["pomerium"]
domain = host.data.domain_name
image = host.data.images["pomerium"]

nix_removed = remove_nix_unit("pomerium.service")

files.directory(
    name="Create /etc/pomerium directory",
    path="/etc/pomerium",
    user="root",
    group="root",
    mode="0755",
)


def make_route(name: str, description: str, subdomain: str, upstream: str, **extra):
    route = {
        "name": name,
        "description": description,
        "from": f"https://{subdomain}.mashu.{domain}",
        "to": upstream,
        "policy": [{"allow": {"or": [{"authenticated_user": True}]}}],
    }
    route.update(extra)
    return route


pomerium_config = {
    "insecure_server": True,
    "address": ":8080",
    "grpc_address": "127.0.0.1:5443",
    "health_check_addr": "127.0.0.1:28080",
    "idp_provider": "oidc",
    "idp_provider_url": f"https://id.{domain}",
    "authenticate_service_url": f"https://pomerium.{domain}",
    "databroker_storage_type": "file",
    "databroker_storage_connection_string": "file:///var/lib/data/pomerium/databroker",
    "databroker_raft_bind_address": "127.0.0.1:0",
    "access_log_fields": ["authority", "method", "response-code", "duration"],
    "authorize_log_fields": ["host", "method"],
    "routes": [
        make_route(
            "Syncthing", "File Synchronization", "syncthing", "http://syncthing:8384"
        ),
        make_route(
            "Netdata",
            "System Monitoring",
            "netdata",
            "http://netdata:19999",
        ),
        make_route("Backrest", "Backup Management", "backrest", "http://backrest:9898"),
        make_route(
            "Argus",
            "Release Monitoring",
            "argus",
            "http://argus:8081",
            allow_websockets=True,
        ),
    ],
}

config_changed = write_etc_file(
    "/etc/pomerium/config.yaml",
    json.dumps(pomerium_config, indent=2),
    name="Write Pomerium configuration",
    mode="0644",
)

vol_changed = deploy_quadlet(
    "pomerium-data.volume",
    f"""[Unit]
Description=Persistent Pomerium databroker state

[Volume]
User={uid}
Group={uid}
""",
)

if vol_changed:
    systemd.daemon_reload(name="Reload systemd for pomerium-data.volume")

systemd.service(
    name="Ensure pomerium-data-volume.service is active",
    service="pomerium-data-volume.service",
    running=True,
)

migrate_dir_to_volume(
    "pomerium-data",
    "/var/lib/data/pomerium",
    uid=uid,
    gid=uid,
)

container_changed = deploy_quadlet(
    "pomerium.container",
    f"""[Unit]
Description=Pomerium Identity-Aware Proxy
After=network-online.target sops-secrets.service homelab-ingress-network.service homelab-pomerium-network.service homelab-egress-network.service
Wants=network-online.target
Requires=sops-secrets.service

[Container]
Image={image}
ContainerName=pomerium
Network=homelab-ingress.network
Network=homelab-pomerium.network
Network=homelab-egress.network
AddHost=host.containers.internal:host-gateway

User={uid}:{uid}
Volume=pomerium-data.volume:/var/lib/data/pomerium
Volume=/etc/pomerium/config.yaml:/pomerium/config.yaml:ro

Secret=pomerium_cookie_secret,type=env,target=COOKIE_SECRET
Secret=pomerium_shared_secret,type=env,target=SHARED_SECRET
Secret=pomerium_idp_client_id,type=env,target=IDP_CLIENT_ID
Secret=pomerium_idp_client_secret,type=env,target=IDP_CLIENT_SECRET
Environment=GOMAXPROCS=2

NoNewPrivileges=true
DropCapability=ALL
Tmpfs=/tmp:rw,nosuid

[Service]
Restart=on-failure
RestartSec=5
MemoryMax=512M
TasksMax=128
TimeoutStartSec=300

[Install]
WantedBy=multi-user.target
""",
)

changed = nix_removed or config_changed or vol_changed or container_changed
systemd.service(
    name="Ensure pomerium.service is running",
    service="pomerium.service",
    running=True,
    restarted=changed,
    daemon_reload=changed,
)
