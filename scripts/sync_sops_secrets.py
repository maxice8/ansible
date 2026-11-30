#!/usr/bin/env python3
"""Decrypt SOPS secrets on the host into tmpfs credentials and Podman secrets."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

SOPS_BIN = "/usr/local/bin/sops"
ENCRYPTED_FILE = Path("/etc/sops/mashu.sops.yaml")
AGE_KEY = Path("/etc/sops/age/key.txt")
SECRETS_DIR = Path("/run/homelab-secrets")
HASH_LABEL = "io.maxice8.content-sha256"

# Multiline file secrets whose exact trailing newlines should be preserved.
MULTILINE_SECRET_KEYS = {
    "forgejo_app_ini",
    "backrest_config_json",
    "backrest_ssh_key",
    "backrest_known_hosts",
}

# Keys synced into Podman secrets for Quadlet containers.
PODMAN_SECRET_KEYS = (
    "cloudflare_dns_api_token",
    "pocket_id_encryption_key",
    "pomerium_cookie_secret",
    "pomerium_shared_secret",
    "pomerium_idp_client_id",
    "pomerium_idp_client_secret",
    "forgejo_app_ini",
    "argus_discord_token",
    "argus_discord_webhook_id",
    "argus_github_token",
    "backrest_config_json",
    "backrest_ssh_key",
    "backrest_known_hosts",
    "backrest_repository_password",
    "netdata_discord_url",
    "forgejo_runner_registration_token",
)


def decrypt_secrets() -> dict[str, object]:
    if not AGE_KEY.is_file():
        raise RuntimeError(f"Missing SOPS age identity: {AGE_KEY}")
    env = os.environ.copy()
    env["SOPS_AGE_KEY_FILE"] = str(AGE_KEY)
    result = subprocess.run(
        [SOPS_BIN, "--decrypt", "--output-type", "json", str(ENCRYPTED_FILE)],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(result.stdout)
    if not isinstance(data, dict):
        raise TypeError("Decrypted SOPS document is not a mapping")
    return data


def sync_tmpfs_files(secrets: dict[str, object]) -> list[str]:
    SECRETS_DIR.mkdir(mode=0o700, exist_ok=True)
    os.chmod(SECRETS_DIR, 0o700)
    changed = []
    for key, value in secrets.items():
        if not isinstance(value, str):
            continue
        target = SECRETS_DIR / key
        payload = value.encode("utf-8")
        if target.is_file() and target.read_bytes() == payload:
            os.chmod(target, 0o400)
            continue
        tmp = SECRETS_DIR / f".{key}.tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o400)
        try:
            os.write(fd, payload)
        finally:
            os.close(fd)
        os.replace(tmp, target)
        changed.append(f"file:{key}")
    return changed


def sync_podman_secrets(secrets: dict[str, object]) -> list[str]:
    podman = shutil.which("podman")
    if not podman:
        return []
    changed = []
    for key in PODMAN_SECRET_KEYS:
        value = secrets.get(key)
        if not isinstance(value, str) or not value:
            continue
        if key not in MULTILINE_SECRET_KEYS:
            value = value.rstrip("\r\n")
        digest = hashlib.sha256(value.encode("utf-8")).hexdigest()
        inspect = subprocess.run(
            [
                podman,
                "secret",
                "inspect",
                "--format",
                f'{{{{ index .Spec.Labels "{HASH_LABEL}" }}}}',
                key,
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        if inspect.returncode == 0 and inspect.stdout.strip() == digest:
            continue
        subprocess.run(
            [
                podman,
                "secret",
                "create",
                "--replace",
                "--label",
                f"{HASH_LABEL}={digest}",
                key,
                "-",
            ],
            input=value.encode("utf-8"),
            check=True,
            stdout=subprocess.DEVNULL,
        )
        changed.append(f"podman:{key}")
    return changed


def main() -> int:
    secrets = decrypt_secrets()
    changed = sync_tmpfs_files(secrets)
    changed.extend(sync_podman_secrets(secrets))
    if changed:
        print("updated:", ", ".join(changed))
    else:
        print("unchanged")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
