"""Pomerium identity-aware proxy Quadlet and route configuration."""

from __future__ import annotations

import json

from extensions.common import ExtensionEntry, FileSpec, normalize


def _pomerium_config(domain: str) -> str:
    def make_route(name: str, description: str, subdomain: str, upstream: str) -> dict:
        return {
            "name": name,
            "description": description,
            "from": f"https://{subdomain}.mashu.{domain}",
            "to": upstream,
            "policy": [{"allow": {"or": [{"authenticated_user": True}]}}],
        }

    config = {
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
                "Syncthing",
                "File Synchronization",
                "syncthing",
                "http://syncthing:8384",
            ),
            make_route(
                "Netdata",
                "System Monitoring",
                "netdata",
                "http://netdata:19999",
            ),
            make_route(
                "Backrest",
                "Backup Management",
                "backrest",
                "http://backrest:9898",
            ),
        ],
    }
    return normalize(json.dumps(config, indent=2))


def unit_groups(
    domain: str,
    service_ids: dict[str, int],
    images: dict[str, str],
) -> dict[str, dict[str, ExtensionEntry]]:
    """Return Pomerium configuration and Quadlet entries."""
    uid = service_ids["pomerium"]
    image = images["pomerium"]

    return {
        "pomerium.service": {
            "usr/share/homelab/pomerium/config.yaml": FileSpec(
                _pomerium_config(domain)
            ),
            "usr/share/containers/systemd/pomerium-data.volume": FileSpec(
                normalize(
                    f"""
[Unit]
Description=Persistent Pomerium databroker state

[Volume]
User={uid}
Group={uid}
"""
                ),
                mode=0o600,
            ),
            "usr/share/containers/systemd/pomerium.container": FileSpec(
                normalize(
                    f"""
[Unit]
Description=Pomerium Identity-Aware Proxy
After=network-online.target
Wants=network-online.target

[Container]
Image={image}
ContainerName=pomerium
Label=diun.watch_mode=all
Label=diun.include_tags=^v[0-9]+[.][0-9]+$
Network=homelab-ingress.network
Network=homelab-pomerium.network
Network=homelab-egress.network

User={uid}:{uid}
UserNS=auto:size=6000
Timezone=local
Volume=pomerium-data.volume:/var/lib/data/pomerium:idmap
Volume=/usr/share/homelab/pomerium/config.yaml:/pomerium/config.yaml:ro

Secret=pomerium_cookie_secret,type=env,target=COOKIE_SECRET
Secret=pomerium_shared_secret,type=env,target=SHARED_SECRET
Secret=pomerium_idp_client_id,type=env,target=IDP_CLIENT_ID
Secret=pomerium_idp_client_secret,type=env,target=IDP_CLIENT_SECRET
Environment=GOMAXPROCS=2

NoNewPrivileges=true
DropCapability=ALL
PodmanArgs=--security-opt=apparmor=unconfined
ReadOnly=true
Tmpfs=/tmp:rw,nosuid,size=256m

[Service]
Restart=on-failure
RestartSec=5
MemoryMax=512M
TasksMax=128
TimeoutStartSec=300

[Install]
WantedBy=multi-user.target
"""
                ),
                mode=0o600,
            ),
        },
    }
