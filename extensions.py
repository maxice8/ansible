"""Build systemd-sysext and systemd-confext directory trees for Mashu."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
BACKUP_CAPTURE_SOURCE = REPO_ROOT / "scripts/backup_capture.py"

SYSEXT_NAME = "mashu"
CONFEXT_NAME = "mashu-etc"
OS_ID = "ubuntu"
OS_VERSION_ID = "26.04"


@dataclass(frozen=True)
class FileSpec:
    """Describe one regular file inside an extension tree."""

    content: str
    mode: int = 0o644


@dataclass(frozen=True)
class SymlinkSpec:
    """Describe one symbolic link inside an extension tree."""

    target: str


ExtensionEntry = FileSpec | SymlinkSpec


def _normalize(text: str) -> str:
    return text.strip() + "\n"


def _sha256_entries(entries: list[tuple[str, ExtensionEntry]]) -> str:
    hasher = hashlib.sha256()
    for rel_path, entry in sorted(entries, key=lambda item: item[0]):
        hasher.update(rel_path.encode("utf-8"))
        if isinstance(entry, FileSpec):
            hasher.update(f":{entry.mode:o}:".encode("ascii"))
            hasher.update(entry.content.encode("utf-8"))
        else:
            hasher.update(f":symlink:{entry.target}".encode())
    return hasher.hexdigest()


def _release_metadata() -> str:
    return f"ID={OS_ID}\nVERSION_ID={OS_VERSION_ID}\n"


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
    return _normalize(json.dumps(static_config, indent=2)), _normalize(
        json.dumps(dynamic_config, indent=2)
    )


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
    return _normalize(json.dumps(config, indent=2))


def _forgejo_runner_config() -> str:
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
    return _normalize(json.dumps(settings, indent=2))


def build_confext_tree() -> dict[str, ExtensionEntry]:
    """Return all files for the strictly additive /etc confext image."""
    return {
        f"etc/extension-release.d/extension-release.{CONFEXT_NAME}": FileSpec(
            _release_metadata(),
            mode=0o644,
        ),
        "etc/ssh/sshd_config.d/10-homelab.conf": FileSpec(
            _normalize(
                """
AuthenticationMethods publickey
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitEmptyPasswords no
PermitRootLogin no
AllowUsers ubuntu
X11Forwarding no
AllowAgentForwarding no
AllowTcpForwarding local
PermitTunnel no
MaxAuthTries 3
LoginGraceTime 30
"""
            )
        ),
        "etc/apt/apt.conf.d/52homelab-periodic": FileSpec(
            _normalize(
                """
APT::Periodic::Enable "1";
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
APT::Periodic::AutocleanInterval "7";
"""
            )
        ),
        "etc/apt/apt.conf.d/52unattended-upgrades-local": FileSpec(
            _normalize(
                """
Unattended-Upgrade::Remove-Unused-Kernel-Packages "true";
Unattended-Upgrade::Remove-New-Unused-Dependencies "true";
Unattended-Upgrade::Remove-Unused-Dependencies "true";
Unattended-Upgrade::Automatic-Reboot "false";
"""
            )
        ),
        "etc/apt/sources.list.d/tailscale.list": FileSpec(
            "deb [signed-by=/usr/share/keyrings/tailscale-archive-keyring.gpg] "
            "https://pkgs.tailscale.com/stable/ubuntu resolute main\n"
        ),
    }


def _quadlet_and_unit_groups(
    domain: str,
    service_ids: dict[str, int],
    images: dict[str, str],
) -> dict[str, dict[str, ExtensionEntry]]:
    """Return extension entries grouped by the systemd unit they belong to."""
    traefik_static, traefik_routes = _traefik_configs(domain)
    traefik_uid = service_ids["traefik"]
    pomerium_uid = service_ids["pomerium"]
    pocket_id_uid = service_ids["pocket-id"]
    forgejo_uid = service_ids["forgejo"]
    syncthing_uid = service_ids["syncthing"]
    engine_uid = service_ids["runner-engine"]
    runner_gid = service_ids["forgejo-runner"]

    return {
        "homelab-ingress-network.service": {
            "usr/share/containers/systemd/homelab-ingress.network": FileSpec(
                _normalize(
                    """
[Unit]
Description=Internal ingress network between Traefik and web backends

[Network]
NetworkName=homelab-ingress
Internal=true
IPv6=true
Options=isolate=strict
"""
                ),
                mode=0o600,
            ),
        },
        "homelab-pomerium-network.service": {
            "usr/share/containers/systemd/homelab-pomerium.network": FileSpec(
                _normalize(
                    """
[Unit]
Description=Internal network between Pomerium and protected apps

[Network]
NetworkName=homelab-pomerium
Internal=true
IPv6=true
Options=isolate=strict
"""
                ),
                mode=0o600,
            ),
        },
        "homelab-egress-network.service": {
            "usr/share/containers/systemd/homelab-egress.network": FileSpec(
                _normalize(
                    """
[Unit]
Description=Outbound NAT network for containers requiring internet access

[Network]
NetworkName=homelab-egress
IPv6=true
Options=isolate=strict
"""
                ),
                mode=0o600,
            ),
        },
        "traefik.service": {
            "usr/share/homelab/traefik/traefik.yaml": FileSpec(traefik_static),
            "usr/share/homelab/traefik/routes.yaml": FileSpec(traefik_routes),
            "usr/share/containers/systemd/traefik-data.volume": FileSpec(
                _normalize(
                    f"""
[Unit]
Description=Persistent Traefik ACME certificate storage

[Volume]
User={traefik_uid}
Group={traefik_uid}
"""
                ),
                mode=0o600,
            ),
            "usr/share/containers/systemd/traefik.container": FileSpec(
                _normalize(
                    f"""
[Unit]
Description=Traefik Reverse Proxy
After=network-online.target
Wants=network-online.target

[Container]
Image={images["traefik"]}
ContainerName=traefik
Label=diun.watch_mode=all
Label=diun.include_tags=^v[0-9]+[.][0-9]+$
Network=homelab-ingress.network
Network=homelab-egress.network
PublishPort=80:80/tcp
PublishPort=443:443/tcp
PublishPort=127.0.0.1:9080:9080/tcp

User={traefik_uid}:{traefik_uid}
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
        "pomerium.service": {
            "usr/share/homelab/pomerium/config.yaml": FileSpec(
                _pomerium_config(domain)
            ),
            "usr/share/containers/systemd/pomerium-data.volume": FileSpec(
                _normalize(
                    f"""
[Unit]
Description=Persistent Pomerium databroker state

[Volume]
User={pomerium_uid}
Group={pomerium_uid}
"""
                ),
                mode=0o600,
            ),
            "usr/share/containers/systemd/pomerium.container": FileSpec(
                _normalize(
                    f"""
[Unit]
Description=Pomerium Identity-Aware Proxy
After=network-online.target
Wants=network-online.target

[Container]
Image={images["pomerium"]}
ContainerName=pomerium
Label=diun.watch_mode=all
Label=diun.include_tags=^v[0-9]+[.][0-9]+$
Network=homelab-ingress.network
Network=homelab-pomerium.network
Network=homelab-egress.network

User={pomerium_uid}:{pomerium_uid}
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
        "pocket-id.service": {
            "usr/share/containers/systemd/pocket-id-data.volume": FileSpec(
                _normalize(
                    f"""
[Unit]
Description=Persistent Pocket ID database and uploads

[Volume]
User={pocket_id_uid}
Group={pocket_id_uid}
"""
                ),
                mode=0o600,
            ),
            "usr/share/containers/systemd/pocket-id.container": FileSpec(
                _normalize(
                    f"""
[Unit]
Description=Pocket ID (OIDC Provider)
After=network-online.target
Wants=network-online.target

[Container]
Image={images["pocket-id"]}
ContainerName=pocket-id
Label=diun.watch_mode=all
Label=diun.include_tags=^v[0-9]+$
Network=homelab-ingress.network
Network=homelab-egress.network

User={pocket_id_uid}:{pocket_id_uid}
UserNS=auto:size=6000
Timezone=local
Volume=pocket-id-data.volume:/app/data:idmap

Secret=pocket_id_encryption_key,type=env,target=ENCRYPTION_KEY
Environment=APP_URL=https://id.{domain}
Environment=HOST=0.0.0.0
Environment=PORT=1411
Environment=ACTORS_HOST=127.0.0.1
Environment=ACTORS_PORT=1414
Environment=TRUST_PROXY=true
Environment=DB_CONNECTION_STRING=/app/data/pocket-id.db
Environment=UPLOAD_PATH=/app/data/uploads
Environment=GEOLITE_DB_PATH=/app/data/GeoLite2-City.mmdb
Environment=VERSION_CHECK_DISABLED=true
Environment=ANALYTICS_DISABLED=true

NoNewPrivileges=true
DropCapability=ALL
PodmanArgs=--security-opt=apparmor=unconfined
ReadOnly=true
Tmpfs=/tmp:rw,noexec,nosuid,size=64m

HealthCmd=/app/pocket-id healthcheck
HealthInterval=30s
HealthTimeout=5s
HealthRetries=3
HealthStartPeriod=20s
HealthOnFailure=kill
Notify=healthy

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
        "forgejo.service": {
            "usr/share/containers/systemd/forgejo-data.volume": FileSpec(
                _normalize(
                    f"""
[Unit]
Description=Persistent Forgejo repositories, database, and state

[Volume]
User={forgejo_uid}
Group={forgejo_uid}
"""
                ),
                mode=0o600,
            ),
            "usr/share/containers/systemd/forgejo.container": FileSpec(
                _normalize(
                    f"""
[Unit]
Description=Forgejo Git Server
After=network-online.target
Wants=network-online.target

[Container]
Image={images["forgejo"]}
ContainerName=forgejo
Label=diun.watch_mode=all
Label=diun.include_tags=^[0-9]+[.][0-9]+-rootless$
Network=homelab-ingress.network
Network=homelab-egress.network
PublishPort=23:2222

User={forgejo_uid}:{forgejo_uid}
UserNS=auto:size=6000
Timezone=local
Volume=forgejo-data.volume:/var/lib/data/forgejo:idmap

Secret=forgejo_internal_token,type=env,target=FORGEJO__security__INTERNAL_TOKEN
Secret=forgejo_lfs_jwt_secret,type=env,target=FORGEJO__server__LFS_JWT_SECRET
Secret=forgejo_oauth2_jwt_secret,type=env,target=FORGEJO__oauth2__JWT_SECRET

Environment=USER_UID={forgejo_uid}
Environment=USER_GID={forgejo_uid}
Environment=HOME=/var/lib/data/forgejo/gitea/git
Environment=GITEA_WORK_DIR=/var/lib/data/forgejo
Environment=GITEA_CUSTOM=/var/lib/data/forgejo/gitea
Environment=GITEA_APP_INI=/tmp/forgejo/app.ini
Environment=FORGEJO__server__DOMAIN=git.{domain}
Environment=FORGEJO__server__ROOT_URL=https://git.{domain}
Environment=FORGEJO__server__SSH_DOMAIN=git.{domain}
Environment=FORGEJO__server__SSH_PORT=23
Environment=FORGEJO__server__LFS_START_SERVER=true
Environment=FORGEJO__server__OFFLINE_MODE=true
Environment=FORGEJO__security__INSTALL_LOCK=true
Environment=FORGEJO__security__REVERSE_PROXY_TRUSTED_PROXIES=*
Environment=FORGEJO__service__SHOW_REGISTRATION_BUTTON=false
Environment=FORGEJO__service__ENABLE_BASIC_AUTHENTICATION=false
Environment=FORGEJO__service__ALLOW_ONLY_EXTERNAL_REGISTRATION=true
Environment=FORGEJO__service__NO_REPLY_ADDRESS=noreply.git.{domain}

NoNewPrivileges=true
DropCapability=ALL
PodmanArgs=--security-opt=apparmor=unconfined
ReadOnly=true
Tmpfs=/tmp:rw,nosuid,size=256m

HealthCmd=CMD-SHELL curl -fsS -m 2 http://127.0.0.1:3000/api/healthz > /dev/null || exit 1
HealthInterval=30s
HealthTimeout=5s
HealthRetries=3
HealthStartPeriod=30s
HealthOnFailure=kill
Notify=healthy

[Service]
Restart=on-failure
RestartSec=5
MemoryHigh=768M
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
        "forgejo-runner.service": {
            "usr/share/homelab/forgejo-runner/config.json": FileSpec(
                _forgejo_runner_config()
            ),
            f"usr/lib/systemd/system/user-{engine_uid}.slice.d/10-ci-limits.conf": FileSpec(
                _normalize(
                    """
[Slice]
CPUWeight=25
MemoryHigh=3G
MemoryMax=4G
"""
                )
            ),
            "usr/share/containers/systemd/forgejo-runner-data.volume": FileSpec(
                _normalize(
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
                _normalize(
                    f"""
[Unit]
Description=Forgejo Actions Runner
After=network-online.target forgejo.service user@{engine_uid}.service
Wants=network-online.target
Requires=user@{engine_uid}.service

[Container]
Image={images["forgejo-runner"]}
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
        "syncthing.service": {
            "usr/share/containers/systemd/syncthing-data.volume": FileSpec(
                _normalize(
                    f"""
[Unit]
Description=Persistent Syncthing config and synchronized folders

[Volume]
User={syncthing_uid}
Group={syncthing_uid}
"""
                ),
                mode=0o600,
            ),
            "usr/share/containers/systemd/syncthing.container": FileSpec(
                _normalize(
                    f"""
[Unit]
Description=Syncthing File Synchronization
After=network-online.target
Wants=network-online.target

[Container]
Image={images["syncthing"]}
ContainerName=syncthing
Label=diun.watch_mode=all
Label=diun.include_tags=^[0-9]+[.][0-9]+$
Network=homelab-pomerium.network
Network=homelab-egress.network
PublishPort=22000:22000/tcp
PublishPort=22000:22000/udp
PublishPort=21027:21027/udp

User={syncthing_uid}:{syncthing_uid}
UserNS=auto:size=6000
Timezone=local
Volume=syncthing-data.volume:/var/lib/data/syncthing:idmap
Environment=HOME=/var/lib/data/syncthing
Environment=STNOUPGRADE=1

Exec=serve --home=/var/lib/data/syncthing/config --gui-address=0.0.0.0:8384 --no-browser --no-restart --no-upgrade --no-port-probing

NoNewPrivileges=true
DropCapability=ALL
PodmanArgs=--security-opt=apparmor=unconfined
ReadOnly=true
Tmpfs=/tmp:rw,noexec,nosuid,size=64m

HealthCmd=CMD-SHELL wget -qO- http://127.0.0.1:8384/rest/noauth/health > /dev/null || exit 1
HealthInterval=30s
HealthTimeout=5s
HealthRetries=3
HealthStartPeriod=20s
HealthOnFailure=kill
Notify=healthy

[Service]
Restart=on-failure
RestartSec=5
MemoryHigh=1536M
MemoryMax=2G
IOWeight=50
TasksMax=256
TimeoutStartSec=300

[Install]
WantedBy=multi-user.target
"""
                ),
                mode=0o600,
            ),
        },
        "pingvin-share.service": {
            "usr/share/containers/systemd/pingvin-share-data.volume": FileSpec(
                _normalize(
                    """
[Unit]
Description=Persistent Pingvin Share database and uploads

[Volume]
"""
                ),
                mode=0o600,
            ),
            "usr/share/containers/systemd/pingvin-share-images.volume": FileSpec(
                _normalize(
                    """
[Unit]
Description=Persistent Pingvin Share custom images

[Volume]
"""
                ),
                mode=0o600,
            ),
            "usr/share/containers/systemd/pingvin-share.container": FileSpec(
                _normalize(
                    f"""
[Unit]
Description=Pingvin Share X File Sharing
After=network-online.target
Wants=network-online.target

[Container]
Image={images["pingvin-share"]}
ContainerName=pingvin-share
Label=diun.watch_mode=all
Label=diun.include_tags=^v[0-9]+[.][0-9]+$
Network=homelab-ingress.network

UserNS=auto
Timezone=local
Volume=pingvin-share-data.volume:/opt/app/backend/data:idmap
Volume=pingvin-share-images.volume:/opt/app/frontend/public/img:idmap

Environment=TRUST_PROXY=true

Tmpfs=/tmp:rw,nosuid,size=128m

HealthCmd=CMD-SHELL wget -qO- http://127.0.0.1:3000/api/health > /dev/null || exit 1
HealthInterval=30s
HealthTimeout=5s
HealthRetries=3
HealthStartPeriod=30s
HealthOnFailure=kill
Notify=healthy

[Service]
Restart=on-failure
RestartSec=5
MemoryMax=768M
TasksMax=256
TimeoutStartSec=300

[Install]
WantedBy=multi-user.target
"""
                ),
                mode=0o600,
            ),
        },
        "backrest.service": {
            "usr/share/containers/systemd/backrest-data.volume": FileSpec(
                _normalize(
                    """
[Unit]
Description=Persistent Backrest configuration and oplog database

[Volume]
"""
                ),
                mode=0o600,
            ),
            "usr/share/containers/systemd/backrest-cache.volume": FileSpec(
                _normalize(
                    """
[Unit]
Description=Backrest Restic cache volume

[Volume]
"""
                ),
                mode=0o600,
            ),
            "usr/share/containers/systemd/backrest.container": FileSpec(
                _normalize(
                    f"""
[Unit]
Description=Backrest Backup Service
After=network-online.target
Wants=network-online.target

[Container]
Image={images["backrest"]}
ContainerName=backrest
Label=diun.watch_mode=all
Label=diun.include_tags=^v[0-9]+[.][0-9]+$
Network=homelab-pomerium.network
Network=homelab-egress.network

Timezone=America/Sao_Paulo
Volume=backrest-data.volume:/var/lib/data/backrest
Volume=backrest-cache.volume:/var/cache/backrest
Volume=/var/lib/containers/storage/volumes:/var/lib/containers/storage/volumes:ro
Volume=/var/lib/data:/var/lib/data:ro

Secret=backrest_repository_password,type=mount,target=/run/secrets/repository-password,mode=0400
Secret=backrest_ssh_key,type=mount,target=/root/.ssh/id_ed25519,mode=0600
Secret=backrest_known_hosts,type=mount,target=/root/.ssh/known_hosts,mode=0644

Environment=BACKREST_CONFIG=/var/lib/data/backrest/config.json
Environment=BACKREST_DATA=/var/lib/data/backrest
Environment=BACKREST_PORT=0.0.0.0:9898
Environment=RESTIC_PASSWORD_FILE=/run/secrets/repository-password
Environment=XDG_CACHE_HOME=/var/cache/backrest

NoNewPrivileges=true
DropCapability=ALL
AddCapability=DAC_READ_SEARCH
ReadOnly=true
Tmpfs=/tmp:rw,nosuid,size=128m
Tmpfs=/run/secrets:rw,noexec,nosuid,size=1m
Tmpfs=/root/.ssh:rw,noexec,nosuid,size=1m

HealthCmd=CMD-SHELL wget -qO- http://127.0.0.1:9898/ > /dev/null || exit 1
HealthInterval=30s
HealthTimeout=5s
HealthRetries=3
HealthStartPeriod=20s
HealthOnFailure=kill
Notify=healthy

[Service]
Restart=on-failure
RestartSec=5
CPUWeight=50
IOWeight=50
MemoryMax=512M
TasksMax=256
TimeoutStartSec=300

[Install]
WantedBy=multi-user.target
"""
                ),
                mode=0o600,
            ),
        },
        "netdata.service": {
            "usr/share/homelab/netdata/netdata.conf": FileSpec(
                _normalize(
                    """
[global]
  hostname = mashu

[db]
  mode = dbengine
  storage tiers = 2
  dbengine tier 0 retention size = 1GiB
  dbengine tier 0 retention time = 7d
  dbengine tier 1 retention size = 1GiB
  dbengine tier 1 retention time = 30d

[web]
  bind to = 0.0.0.0:19999
"""
                )
            ),
            "usr/share/containers/systemd/netdata-lib.volume": FileSpec(
                _normalize(
                    """
[Unit]
Description=Persistent Netdata lib state

[Volume]
"""
                ),
                mode=0o600,
            ),
            "usr/share/containers/systemd/netdata-cache.volume": FileSpec(
                _normalize(
                    """
[Unit]
Description=Persistent Netdata dbengine metrics cache

[Volume]
"""
                ),
                mode=0o600,
            ),
            "usr/share/containers/systemd/netdata.container": FileSpec(
                _normalize(
                    f"""
[Unit]
Description=Netdata System Monitoring
After=network-online.target
Wants=network-online.target

[Container]
Image={images["netdata"]}
ContainerName=netdata
HostName=mashu
Network=homelab-pomerium.network
Network=homelab-egress.network

Timezone=local
Volume=netdata-lib.volume:/var/lib/netdata
Volume=netdata-cache.volume:/var/cache/netdata
Volume=/usr/share/homelab/netdata/netdata.conf:/etc/netdata/netdata.conf:ro
Volume=/proc:/host/proc:ro
Volume=/sys:/host/sys:ro
Volume=/etc/os-release:/host/etc/os-release:ro

Secret=netdata_health_alarm_notify_conf,type=mount,target=/etc/netdata/health_alarm_notify.conf,mode=0444

Environment=DO_NOT_TRACK=1
Environment=NETDATA_DISABLE_CLOUD=1

DropCapability=ALL
AddCapability=CHOWN
AddCapability=DAC_OVERRIDE
AddCapability=DAC_READ_SEARCH
AddCapability=FOWNER
AddCapability=SETGID
AddCapability=SETUID
AddCapability=SYS_PTRACE
AddCapability=SYS_ADMIN
PodmanArgs=--security-opt=apparmor=unconfined

HealthCmd=CMD-SHELL curl -fsS http://127.0.0.1:19999/api/v1/info > /dev/null || exit 1
HealthInterval=30s
HealthTimeout=5s
HealthRetries=3
HealthStartPeriod=30s
HealthOnFailure=kill
Notify=healthy

[Service]
Restart=on-failure
RestartSec=5
CPUWeight=50
MemoryHigh=768M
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
        "diun.service": {
            "usr/share/containers/systemd/diun-data.volume": FileSpec(
                _normalize(
                    """
[Unit]
Description=Persistent Diun image manifest database

[Volume]
"""
                ),
                mode=0o600,
            ),
            "usr/share/containers/systemd/diun.container": FileSpec(
                _normalize(
                    f"""
[Unit]
Description=Diun Container Image Update Notifier
After=network-online.target podman.socket
Wants=network-online.target
Requires=podman.socket

[Container]
Image={images["diun"]}
ContainerName=diun
HostName=mashu
Network=homelab-egress.network

Timezone=America/Sao_Paulo
Volume=diun-data.volume:/data
Volume=/run/podman/podman.sock:/var/run/docker.sock:ro

Secret=diun_discord_webhook_url,type=env,target=DIUN_NOTIF_DISCORD_WEBHOOKURL
Environment="DIUN_WATCH_SCHEDULE=0 */6 * * *"
Environment=DIUN_PROVIDERS_DOCKER=true
Environment=DIUN_PROVIDERS_DOCKER_WATCHBYDEFAULT=true
Environment=DIUN_DEFAULTS_WATCHMODE=tag
Environment=DIUN_DEFAULTS_SORTTAGS=semver
Environment=DIUN_DEFAULTS_MAXTAGS=2

Label=diun.watch_mode=all
Label=diun.include_tags=^[0-9]+[.][0-9]+$

NoNewPrivileges=true
DropCapability=ALL
ReadOnly=true
Tmpfs=/tmp:rw,noexec,nosuid,size=32m

[Service]
Restart=on-failure
RestartSec=5
MemoryMax=128M
TasksMax=64
TimeoutStartSec=300

[Install]
WantedBy=multi-user.target
"""
                ),
                mode=0o600,
            ),
        },
        "nftables.service": {
            "usr/share/homelab/nftables.conf": FileSpec(
                _normalize(
                    """
#!/usr/sbin/nft -f
# Own only the hostfilter table; Tailscale and Netavark own their own tables.
destroy table inet hostfilter

table inet hostfilter {
  chain input {
    type filter hook input priority -10; policy drop;

    iifname "lo" accept
    iifname "tailscale0" accept
    ct state established,related accept
    udp sport 547 udp dport 546 accept
    ct state invalid drop
    meta l4proto { icmp, ipv6-icmp } accept

    # Allow Podman containers to query aardvark-dns.
    iifname "podman*" udp dport 53 accept
    iifname "podman*" tcp dport 53 accept

    # Public ingress: recovery SSH (22), Forgejo SSH (23), web (80/443), Syncthing (22000), Tailscale (41641).
    tcp dport { 22, 23, 80, 443, 22000 } accept
    udp dport { 22000, 41641 } accept
  }

  chain forward {
    type filter hook forward priority -10; policy drop;

    # Permit NAT forwarding for Podman bridge networks and DNATed published ports.
    iifname "podman*" accept
    oifname "podman*" ct state established,related accept
    oifname "podman*" ct status dnat accept
  }

  chain output {
    type filter hook output priority -10; policy accept;
  }
}
"""
                ),
                mode=0o600,
            ),
            "usr/lib/systemd/system/nftables.service.d/10-homelab.conf": FileSpec(
                _normalize(
                    """
[Service]
ExecStart=
ExecStart=/usr/sbin/nft -f /usr/share/homelab/nftables.conf
ExecReload=
ExecReload=/usr/sbin/nft -f /usr/share/homelab/nftables.conf
"""
                )
            ),
        },
        "systemd-journald.service": {
            "usr/lib/systemd/journald.conf.d/10-retention.conf": FileSpec(
                _normalize(
                    """
[Journal]
Storage=persistent
Compress=yes
SystemMaxUse=512M
SystemKeepFree=5G
SystemMaxFileSize=64M
MaxRetentionSec=7day
MaxFileSec=1day
"""
                )
            ),
        },
        "usg-audit.timer": {
            "usr/lib/systemd/system/usg-audit.service": FileSpec(
                _normalize(
                    """
[Unit]
Description=Audit Ubuntu CIS Level 1 Server compliance
ConditionFileIsExecutable=/usr/sbin/usg

[Service]
Type=oneshot
ExecStart=/bin/sh -eu -c 'if [ -d /var/lib/usg ]; then /usr/bin/find /var/lib/usg -maxdepth 1 -type f \\( -name "*.html" -o -name "*.xml" \\) -mtime +90 -delete; fi; /usr/sbin/usg audit cis_level1_server'
Nice=10
IOSchedulingClass=idle
UMask=0077
TimeoutStartSec=2h
"""
                )
            ),
            "usr/lib/systemd/system/usg-audit.timer": FileSpec(
                _normalize(
                    """
[Unit]
Description=Run the Ubuntu CIS audit each day

[Timer]
OnCalendar=*-*-* 00:00:00
Persistent=true
AccuracySec=1s

[Install]
WantedBy=timers.target
"""
                )
            ),
            "usr/lib/systemd/system/timers.target.wants/usg-audit.timer": SymlinkSpec(
                "../usg-audit.timer"
            ),
        },
        "podman-system-prune.timer": {
            "usr/lib/systemd/system/podman-system-prune.service": FileSpec(
                _normalize(
                    """
[Unit]
Description=Prune unused Podman images and build caches

[Service]
Type=oneshot
ExecStart=/usr/bin/podman system prune -af --filter until=168h
"""
                )
            ),
            "usr/lib/systemd/system/podman-system-prune.timer": FileSpec(
                _normalize(
                    """
[Unit]
Description=Prune unused Podman artifacts daily

[Timer]
OnCalendar=daily
Persistent=true

[Install]
WantedBy=timers.target
"""
                )
            ),
            "usr/lib/systemd/system/timers.target.wants/podman-system-prune.timer": SymlinkSpec(
                "../podman-system-prune.timer"
            ),
        },
        "homelab-backup-capture.timer": {
            "usr/libexec/homelab/backup-capture": FileSpec(
                BACKUP_CAPTURE_SOURCE.read_text(encoding="utf-8"),
                mode=0o700,
            ),
            "usr/lib/systemd/system/homelab-backup-capture.service": FileSpec(
                _normalize(
                    """
[Unit]
Description=Capture consistent database snapshots from Podman Quadlet volumes

[Service]
Type=oneshot
ExecStartPre=/usr/bin/systemctl stop syncthing.service
ExecStart=/usr/bin/python3 /usr/libexec/homelab/backup-capture
ExecStopPost=/usr/bin/systemctl start syncthing.service
TimeoutStartSec=5min
"""
                )
            ),
            "usr/lib/systemd/system/homelab-backup-capture.timer": FileSpec(
                _normalize(
                    """
[Unit]
Description=Run consistent database backup capture daily before Backrest

[Timer]
OnCalendar=*-*-* 05:50:00
Persistent=true

[Install]
WantedBy=timers.target
"""
                )
            ),
            "usr/lib/systemd/system/timers.target.wants/homelab-backup-capture.timer": SymlinkSpec(
                "../homelab-backup-capture.timer"
            ),
        },
        "netdata-heartbeat.timer": {
            "usr/lib/systemd/system/netdata-heartbeat.service": FileSpec(
                _normalize(
                    """
[Unit]
Description=Send Netdata uptime heartbeat
After=netdata.service
Requires=netdata.service

[Service]
Type=oneshot
ExecCondition=/usr/bin/podman healthcheck run netdata
ExecStart=/bin/sh -eu -c '/usr/bin/curl -fsS --max-time 10 --output /dev/null --proto "=https" --variable "heartbeat@$CREDENTIALS_DIRECTORY/url" --expand-url "{{heartbeat:trim}}"'
LoadCredential=url:/etc/homelab-secrets/netdata_heartbeat_url
TimeoutStartSec=30
"""
                )
            ),
            "usr/lib/systemd/system/netdata-heartbeat.timer": FileSpec(
                _normalize(
                    """
[Unit]
Description=Periodic Netdata uptime heartbeat

[Timer]
OnActiveSec=1min
OnUnitActiveSec=1min
AccuracySec=5s

[Install]
WantedBy=timers.target
"""
                )
            ),
            "usr/lib/systemd/system/timers.target.wants/netdata-heartbeat.timer": SymlinkSpec(
                "../netdata-heartbeat.timer"
            ),
        },
        "syncthing-heartbeat.timer": {
            "usr/lib/systemd/system/syncthing-heartbeat.service": FileSpec(
                _normalize(
                    """
[Unit]
Description=Send Syncthing uptime heartbeat
After=syncthing.service
Requires=syncthing.service

[Service]
Type=oneshot
ExecCondition=/usr/bin/podman healthcheck run syncthing
ExecStart=/bin/sh -eu -c '/usr/bin/curl --fail --silent --show-error --max-time 10 --output /dev/null --proto "=https" --variable "heartbeat@$CREDENTIALS_DIRECTORY/url" --expand-url "{{heartbeat:trim}}"'
LoadCredential=url:/etc/homelab-secrets/syncthing_heartbeat_url
TimeoutStartSec=30
"""
                )
            ),
            "usr/lib/systemd/system/syncthing-heartbeat.timer": FileSpec(
                _normalize(
                    """
[Unit]
Description=Periodic Syncthing uptime heartbeat

[Timer]
OnActiveSec=1min
OnUnitActiveSec=1min
AccuracySec=5s

[Install]
WantedBy=timers.target
"""
                )
            ),
            "usr/lib/systemd/system/timers.target.wants/syncthing-heartbeat.timer": SymlinkSpec(
                "../syncthing-heartbeat.timer"
            ),
        },
    }


def build_sysext_tree(
    domain: str,
    service_ids: dict[str, int],
    images: dict[str, str],
) -> dict[str, ExtensionEntry]:
    """Return all files and symlinks for the /usr sysext image."""
    engine_uid = service_ids["runner-engine"]
    runner_gid = service_ids["forgejo-runner"]

    entries: dict[str, ExtensionEntry] = {
        f"usr/lib/extension-release.d/extension-release.{SYSEXT_NAME}": FileSpec(
            _release_metadata(),
            mode=0o644,
        ),
        "usr/lib/sysusers.d/homelab.conf": FileSpec(
            _normalize(
                f"""
u containers - "Podman containers"
g forgejo-runner {runner_gid}
u runner-engine {engine_uid}:{runner_gid} "Forgejo runner engine" /var/cache/runner-engine /usr/sbin/nologin
"""
            )
        ),
        "usr/lib/tmpfiles.d/homelab.conf": FileSpec(
            _normalize(
                """
d /var/lib/data 0711 root root -
d /var/cache/runner-engine 0700 runner-engine forgejo-runner -
"""
            )
        ),
        "usr/lib/sysctl.d/90-homelab.conf": FileSpec(
            _normalize(
                """
fs.inotify.max_user_instances = 8192
fs.inotify.max_user_watches = 524288
net.ipv6.conf.all.accept_ra = 2
net.ipv6.conf.default.accept_ra = 2
"""
            )
        ),
    }

    groups = _quadlet_and_unit_groups(domain, service_ids, images)
    unit_hashes: dict[str, str] = {}
    for unit_name, group_entries in groups.items():
        unit_hashes[unit_name] = _sha256_entries(list(group_entries.items()))
        entries.update(group_entries)

    confext_tree = build_confext_tree()
    manifest = {
        "unit_hashes": unit_hashes,
        "sysext_paths": sorted(
            path
            for path in entries
            if not path.startswith("usr/lib/extension-release.d/")
        ),
        "confext_paths": sorted(
            path
            for path in confext_tree
            if not path.startswith("etc/extension-release.d/")
        ),
    }
    entries["usr/share/homelab/manifest.json"] = FileSpec(
        _normalize(json.dumps(manifest, indent=2, sort_keys=True))
    )
    return entries


def write_extension_tree(root: Path, entries: dict[str, ExtensionEntry]) -> None:
    """Materialize an extension tree into a staging directory."""
    for rel_path, entry in entries.items():
        target = root / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(entry, SymlinkSpec):
            target.symlink_to(entry.target)
        else:
            target.write_text(entry.content, encoding="utf-8")
            target.chmod(entry.mode)
