"""Deploy Forgejo as a Podman Quadlet with volume-backed repos and native env config."""

from pyinfra import host
from pyinfra.operations import systemd

from helpers import deploy_quadlet, sync_podman_secret

uid = host.data.service_ids["forgejo"]
domain = host.data.domain_name
image = host.data.images["forgejo"]

vol_changed = deploy_quadlet(
    "forgejo-data.volume",
    f"""[Unit]
Description=Persistent Forgejo repositories, database, and state

[Volume]
User={uid}
Group={uid}
""",
)

secret_changed = any(
    [
        sync_podman_secret("forgejo_internal_token"),
        sync_podman_secret("forgejo_lfs_jwt_secret"),
        sync_podman_secret("forgejo_oauth2_jwt_secret"),
    ]
)

container_changed = deploy_quadlet(
    "forgejo.container",
    f"""[Unit]
Description=Forgejo Git Server
After=network-online.target
Wants=network-online.target

[Container]
Image={image}
ContainerName=forgejo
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
Environment=FORGEJO_WORK_DIR=/var/lib/data/forgejo
Environment=FORGEJO_CUSTOM=/var/lib/data/forgejo/gitea
Environment=FORGEJO__database__DB_TYPE=sqlite3
Environment=FORGEJO__database__PATH=/var/lib/data/forgejo/data/gitea.db
Environment=FORGEJO__repository__ROOT=/var/lib/data/forgejo/git/repositories
Environment=FORGEJO__repository0x2Elocal__LOCAL_COPY_PATH=/tmp/gitea/local-repo
Environment=FORGEJO__repository0x2Eupload__TEMP_PATH=/tmp/gitea/uploads
Environment=FORGEJO__lfs__PATH=/var/lib/data/forgejo/git/lfs
Environment=FORGEJO__picture__AVATAR_UPLOAD_PATH=/var/lib/data/forgejo/data/avatars
Environment=FORGEJO__picture__REPOSITORY_AVATAR_UPLOAD_PATH=/var/lib/data/forgejo/data/repo-avatars
Environment=FORGEJO__attachment__PATH=/var/lib/data/forgejo/data/attachments
Environment=FORGEJO__log__ROOT_PATH=/var/lib/data/forgejo/data/log
Environment=FORGEJO__log__MODE=console
Environment=FORGEJO__log__LEVEL=info
Environment=FORGEJO__server__APP_DATA_PATH=/var/lib/data/forgejo
Environment=FORGEJO__server__DOMAIN=git.{domain}
Environment=FORGEJO__server__ROOT_URL=https://git.{domain}
Environment=FORGEJO__server__SSH_DOMAIN=git.{domain}
Environment=FORGEJO__server__HTTP_ADDR=0.0.0.0
Environment=FORGEJO__server__HTTP_PORT=3000
Environment=FORGEJO__server__SSH_LISTEN_HOST=0.0.0.0
Environment=FORGEJO__server__SSH_LISTEN_PORT=2222
Environment=FORGEJO__server__SSH_PORT=23
Environment=FORGEJO__server__START_SSH_SERVER=true
Environment=FORGEJO__server__BUILTIN_SSH_SERVER_USER=git
Environment=FORGEJO__server__LFS_START_SERVER=true
Environment=FORGEJO__server__OFFLINE_MODE=true
Environment=FORGEJO__security__INSTALL_LOCK=true
Environment=FORGEJO__security__PASSWORD_HASH_ALGO=pbkdf2_hi
Environment=FORGEJO__security__REVERSE_PROXY_LIMIT=1
Environment=FORGEJO__security__REVERSE_PROXY_TRUSTED_PROXIES=*
Environment=FORGEJO__service__DISABLE_REGISTRATION=false
Environment=FORGEJO__service__SHOW_REGISTRATION_BUTTON=false
Environment=FORGEJO__service__ENABLE_BASIC_AUTHENTICATION=false
Environment=FORGEJO__service__ALLOW_ONLY_EXTERNAL_REGISTRATION=true
Environment=FORGEJO__service__NO_REPLY_ADDRESS=noreply.git.{domain}
Environment=FORGEJO__openid__ENABLE_OPENID_SIGNIN=false
Environment=FORGEJO__openid__ENABLE_OPENID_SIGNUP=false
Environment=FORGEJO__session__PROVIDER=memory
Environment=FORGEJO__cache__ADAPTER=memory
Environment=FORGEJO__queue__TYPE=level

NoNewPrivileges=true
DropCapability=ALL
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
""",
)

changed = vol_changed or secret_changed or container_changed
systemd.service(
    name="Ensure forgejo.service is running",
    service="forgejo.service",
    running=True,
    restarted=changed,
    daemon_reload=changed,
)
