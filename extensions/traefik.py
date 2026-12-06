"""Traefik reverse proxy Quadlet and static/dynamic configuration."""

from __future__ import annotations

import json

from extensions.common import ExtensionEntry, FileSpec, normalize


def _traefik_configs(domain: str) -> tuple[str, str]:
    static_config = {
        "global": {
            "checkNewVersion": False,
            "sendAnonymousUsage": False,
        },
        "log": {"level": "INFO"},
        "accessLog": {
            "format": "json",
            "fields": {
                "defaultMode": "drop",
                "names": {
                    "StartUTC": "keep",
                    "Duration": "keep",
                    "RequestHost": "keep",
                    "RequestMethod": "keep",
                    "DownstreamStatus": "keep",
                    "RouterName": "keep",
                },
            },
        },
        "entryPoints": {
            "web": {
                "address": ":80",
                "http": {
                    "aliasHeadersStrategy": "reject",
                    "redirections": {
                        "entryPoint": {
                            "to": ":443",
                            "scheme": "https",
                            "permanent": True,
                        }
                    },
                },
            },
            "websecure": {
                "address": ":443",
                "transport": {"respondingTimeouts": {"readTimeout": "30m"}},
                "http": {
                    "aliasHeadersStrategy": "reject",
                    "tls": {
                        "certResolver": "letsencrypt",
                        "domains": [
                            {
                                "main": f"mashu.{domain}",
                                "sans": [
                                    f"*.mashu.{domain}",
                                    f"git.{domain}",
                                    f"id.{domain}",
                                    f"pomerium.{domain}",
                                ],
                            }
                        ],
                    },
                },
            },
            "health": {
                "address": ":9080",
                "http": {"aliasHeadersStrategy": "reject"},
            },
        },
        "ping": {"entryPoint": "health"},
        "providers": {
            "file": {
                "filename": "/etc/traefik/routes.yaml",
                "watch": False,
            }
        },
        "certificatesResolvers": {
            "letsencrypt": {
                "acme": {
                    "email": "thinkabit.ukim@gmail.com",
                    "storage": "/var/lib/data/traefik/acme.json",
                    "dnsChallenge": {
                        "provider": "cloudflare",
                        "resolvers": ["9.9.9.9:53", "1.1.1.1:53"],
                    },
                }
            }
        },
    }
    backends = {
        f"git.{domain}": "http://forgejo:3000",
        f"id.{domain}": "http://pocket-id:1411",
        f"share.mashu.{domain}": "http://pingvin-share:3000",
        f"pomerium.{domain}": "http://pomerium:8080",
        f"backrest.mashu.{domain}": "http://pomerium:8080",
        f"netdata.mashu.{domain}": "http://pomerium:8080",
        f"syncthing.mashu.{domain}": "http://pomerium:8080",
    }
    dynamic_config = {
        "http": {
            "routers": {
                hostname: {
                    "rule": f"Host(`{hostname}`)",
                    "entryPoints": ["websecure"],
                    "service": hostname,
                }
                for hostname in backends
            },
            "services": {
                hostname: {"loadBalancer": {"servers": [{"url": url}]}}
                for hostname, url in backends.items()
            },
        },
        "tls": {"options": {"default": {"minVersion": "VersionTLS12"}}},
    }
    return normalize(json.dumps(static_config, indent=2)), normalize(
        json.dumps(dynamic_config, indent=2)
    )


def unit_groups(
    domain: str,
    service_ids: dict[str, int],
    images: dict[str, str],
) -> dict[str, dict[str, ExtensionEntry]]:
    """Return Traefik configuration and Quadlet entries."""
    static_yaml, routes_yaml = _traefik_configs(domain)
    uid = service_ids["traefik"]
    image = images["traefik"]

    return {
        "traefik.service": {
            "usr/share/homelab/traefik/traefik.yaml": FileSpec(static_yaml),
            "usr/share/homelab/traefik/routes.yaml": FileSpec(routes_yaml),
            "usr/share/containers/systemd/traefik-data.volume": FileSpec(
                normalize(
                    f"""
[Unit]
Description=Persistent Traefik ACME certificate storage

[Volume]
User={uid}
Group={uid}
"""
                ),
                mode=0o600,
            ),
            "usr/share/containers/systemd/traefik.container": FileSpec(
                normalize(
                    f"""
[Unit]
Description=Traefik Reverse Proxy
After=network-online.target
Wants=network-online.target

[Container]
Image={image}
ContainerName=traefik
Label=diun.watch_mode=all
Label=diun.include_tags=^v[0-9]+[.][0-9]+$
Network=homelab-ingress.network
Network=homelab-egress.network
PublishPort=80:80/tcp
PublishPort=443:443/tcp
PublishPort=127.0.0.1:9080:9080/tcp

User={uid}:{uid}
UserNS=auto:size=6000
Timezone=local
Volume=traefik-data.volume:/var/lib/data/traefik:idmap
Volume=/usr/share/homelab/traefik/traefik.yaml:/etc/traefik/traefik.yaml:ro
Volume=/usr/share/homelab/traefik/routes.yaml:/etc/traefik/routes.yaml:ro

Secret=cloudflare_dns_api_token,type=env,target=CF_DNS_API_TOKEN

Exec=--configFile=/etc/traefik/traefik.yaml

NoNewPrivileges=true
DropCapability=ALL
AddCapability=NET_BIND_SERVICE
PodmanArgs=--security-opt=apparmor=unconfined
ReadOnly=true
Tmpfs=/tmp:rw,noexec,nosuid,size=32m

HealthCmd=CMD-SHELL traefik healthcheck --ping --entrypoints.health.address=:9080 || exit 1
HealthInterval=30s
HealthTimeout=5s
HealthRetries=3
HealthStartPeriod=15s
HealthOnFailure=kill
Notify=healthy

[Service]
Restart=on-failure
RestartSec=5
MemoryMax=256M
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
