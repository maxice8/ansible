"""Deploy Traefik reverse proxy as a Podman Quadlet with Cloudflare DNS-01 ACME."""

import json

from pyinfra import host
from pyinfra.operations import files, systemd

from helpers import deploy_quadlet, sync_podman_secret, write_etc_file

uid = host.data.service_ids["traefik"]
domain = host.data.domain_name
image = host.data.images["traefik"]

files.directory(
    name="Create /etc/traefik directory",
    path="/etc/traefik",
    user="root",
    group="root",
    mode="0755",
)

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

static_changed = write_etc_file(
    "/etc/traefik/traefik.yaml",
    json.dumps(static_config, indent=2),
    name="Write Traefik static configuration",
    mode="0644",
)

routes_changed = write_etc_file(
    "/etc/traefik/routes.yaml",
    json.dumps(dynamic_config, indent=2),
    name="Write Traefik dynamic routes",
    mode="0644",
)

vol_changed = deploy_quadlet(
    "traefik-data.volume",
    f"""[Unit]
Description=Persistent Traefik ACME certificate storage

[Volume]
User={uid}
Group={uid}
""",
)

secret_changed = sync_podman_secret("cloudflare_dns_api_token")

container_changed = deploy_quadlet(
    "traefik.container",
    f"""[Unit]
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
Volume=/etc/traefik/traefik.yaml:/etc/traefik/traefik.yaml:ro
Volume=/etc/traefik/routes.yaml:/etc/traefik/routes.yaml:ro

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
""",
)

changed = (
    static_changed
    or routes_changed
    or vol_changed
    or secret_changed
    or container_changed
)
systemd.service(
    name="Ensure traefik.service is running",
    service="traefik.service",
    running=True,
    restarted=changed,
    daemon_reload=changed,
)
