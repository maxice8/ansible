"""Forgejo Git server Quadlet definitions."""

from __future__ import annotations

from extensions.common import ExtensionEntry, FileSpec, normalize


def unit_groups(
    domain: str,
    service_ids: dict[str, int],
    images: dict[str, str],
) -> dict[str, dict[str, ExtensionEntry]]:
    """Return Forgejo Quadlet entries."""
    uid = service_ids["forgejo"]
    image = images["forgejo"]

    return {
        "forgejo.service": {
            "usr/share/containers/systemd/forgejo-data.volume": FileSpec(
                normalize(
                    f"""
[Unit]
Description=Persistent Forgejo repositories, database, and state

[Volume]
User={uid}
Group={uid}
"""
                ),
                mode=0o600,
            ),
            "usr/share/containers/systemd/forgejo.container": FileSpec(
                normalize(
                    f"""
[Unit]
Description=Forgejo Git Server
After=network-online.target
Wants=network-online.target

[Container]
Image={image}
ContainerName=forgejo
Label=diun.watch_mode=all
Label=diun.include_tags=^[0-9]+[.][0-9]+-rootless$
Network=homelab-ingress.network
Network=homelab-egress.network
PublishPort=23:2222

User={uid}:{uid}
UserNS=auto:size=6000
Timezone=local
Volume=forgejo-data.volume:/var/lib/data/forgejo:idmap

Secret=forgejo_internal_token,type=env,target=FORGEJO__security__INTERNAL_TOKEN
Secret=forgejo_lfs_jwt_secret,type=env,target=FORGEJO__server__LFS_JWT_SECRET
Secret=forgejo_oauth2_jwt_secret,type=env,target=FORGEJO__oauth2__JWT_SECRET

Environment=USER_UID={uid}
Environment=USER_GID={uid}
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
    }
