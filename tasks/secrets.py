"""Sync workstation SOPS secrets into Podman secret store and /etc/homelab-secrets."""

from helpers import CHANGED_SECRET_UNITS, deploy_host_secret, sync_podman_secret

PODMAN_SECRETS: tuple[tuple[str, str, bool], ...] = (
    ("traefik.service", "cloudflare_dns_api_token", False),
    ("pomerium.service", "pomerium_cookie_secret", False),
    ("pomerium.service", "pomerium_shared_secret", False),
    ("pomerium.service", "pomerium_idp_client_id", False),
    ("pomerium.service", "pomerium_idp_client_secret", False),
    ("pocket-id.service", "pocket_id_encryption_key", False),
    ("forgejo.service", "forgejo_internal_token", False),
    ("forgejo.service", "forgejo_lfs_jwt_secret", False),
    ("forgejo.service", "forgejo_oauth2_jwt_secret", False),
    ("forgejo-runner.service", "forgejo_runner_registration_token", False),
    ("backrest.service", "backrest_repository_password", False),
    ("backrest.service", "backrest_ssh_key", True),
    ("backrest.service", "backrest_known_hosts", True),
    ("netdata.service", "netdata_health_alarm_notify_conf", True),
    ("diun.service", "diun_discord_webhook_url", False),
)

HOST_SECRETS: tuple[str, ...] = (
    "netdata_heartbeat_url",
    "syncthing_heartbeat_url",
)

for unit_name, secret_name, multiline in PODMAN_SECRETS:
    if sync_podman_secret(secret_name, multiline=multiline):
        CHANGED_SECRET_UNITS.add(unit_name)

for secret_name in HOST_SECRETS:
    deploy_host_secret(secret_name)
