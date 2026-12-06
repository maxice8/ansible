"""Shared Pyinfra helpers for Podman Quadlets, systemd units, nftables drop-ins, and SOPS secrets."""

import functools
import hashlib
import io
import json
import os
import subprocess
from pathlib import Path

from pyinfra import host
from pyinfra.facts.server import Command
from pyinfra.operations import files, server, systemd

REPO_ROOT = Path(__file__).resolve().parent
SOPS_SECRETS_FILE = REPO_ROOT / "secrets/mashu.sops.yaml"
DEFAULT_AGE_KEY = REPO_ROOT / ".age-key.txt"
SECRET_HASH_LABEL = "io.maxice8.content-sha256"


@functools.lru_cache(maxsize=1)
def _load_sops_secrets() -> dict[str, object]:
    """Decrypt secrets/mashu.sops.yaml locally once per Pyinfra run."""
    env = os.environ.copy()
    if "SOPS_AGE_KEY_FILE" not in env:
        if not DEFAULT_AGE_KEY.is_file():
            raise RuntimeError(
                f"Missing SOPS age identity: {DEFAULT_AGE_KEY} "
                "(or set SOPS_AGE_KEY_FILE)"
            )
        env["SOPS_AGE_KEY_FILE"] = str(DEFAULT_AGE_KEY)
    result = subprocess.run(
        ["sops", "--decrypt", "--output-type", "json", str(SOPS_SECRETS_FILE)],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(result.stdout)
    if not isinstance(data, dict):
        raise TypeError("Decrypted SOPS document is not a mapping")
    return data


def get_sops_secret(key: str, *, multiline: bool = False) -> str:
    """Return one decrypted secret value from secrets/mashu.sops.yaml."""
    value = _load_sops_secrets().get(key)
    if not isinstance(value, str) or not value:
        raise KeyError(f"Missing or empty SOPS secret: {key}")
    return value if multiline else value.rstrip("\r\n")


def sync_podman_secret(name: str, *, multiline: bool = False) -> bool:
    """Sync one SOPS secret into the host Podman secret store."""
    value = get_sops_secret(name, multiline=multiline)
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()
    current = host.get_fact(
        Command,
        command=(
            "podman secret inspect "
            f"--format '{{{{ index .Spec.Labels \"{SECRET_HASH_LABEL}\" }}}}' "
            f"{name} 2>/dev/null || true"
        ),
    )
    if (current or "").strip() == digest:
        return False
    staging = f"/run/.pyinfra-secret-{name}"
    files.put(
        name=f"Stage Podman secret {name}",
        src=io.StringIO(value),
        dest=staging,
        user="root",
        group="root",
        mode="0600",
    )
    server.shell(
        name=f"Update Podman secret {name}",
        commands=[
            (
                f"trap 'rm -f {staging}' EXIT; "
                f"podman secret create --replace "
                f"--label {SECRET_HASH_LABEL}={digest} {name} {staging}"
            )
        ],
    )
    return True


def deploy_host_secret(name: str, *, multiline: bool = False) -> bool:
    """Write one persistent root-only secret file to /etc/homelab-secrets."""
    value = get_sops_secret(name, multiline=multiline)
    return files.put(
        name=f"Deploy host secret {name}",
        src=io.StringIO(value),
        dest=f"/etc/homelab-secrets/{name}",
        user="root",
        group="root",
        mode="0400",
    ).changed


def deploy_file(
    src: Path | str,
    dest: str,
    *,
    name: str,
    mode: str = "0644",
) -> bool:
    """Deploy a static file or Jinja2 template as a root-owned configuration file."""
    path = Path(src).resolve()
    if path.suffix == ".j2":
        return files.template(
            name=name,
            src=str(path),
            dest=dest,
            user="root",
            group="root",
            mode=mode,
        ).changed
    return files.put(
        name=name,
        src=str(path),
        dest=dest,
        user="root",
        group="root",
        mode=mode,
    ).changed


def _target_name(src: Path | str) -> str:
    return Path(src).name.removesuffix(".j2")


def deploy_quadlet(src: Path | str) -> bool:
    """Deploy a Podman Quadlet file or template to /etc/containers/systemd."""
    filename = _target_name(src)
    return deploy_file(
        src,
        f"/etc/containers/systemd/{filename}",
        name=f"Deploy Quadlet {filename}",
        mode="0600",
    )


def deploy_unit(src: Path | str) -> bool:
    """Deploy a systemd unit file or template to /etc/systemd/system."""
    filename = _target_name(src)
    return deploy_file(
        src,
        f"/etc/systemd/system/{filename}",
        name=f"Deploy systemd unit {filename}",
        mode="0644",
    )


def deploy_nftables_dropin(src: Path | str) -> bool:
    """Deploy an nftables drop-in to /etc/nftables.d, validate, and reload."""
    filename = _target_name(src)
    changed = deploy_file(
        src,
        f"/etc/nftables.d/{filename}",
        name=f"Deploy nftables drop-in {filename}",
        mode="0600",
    )
    if changed:
        server.shell(
            name=f"Validate nftables policy for {filename}",
            commands=["/usr/sbin/nft --check -f /usr/share/homelab/nftables.conf"],
        )
        systemd.service(
            name=f"Reload nftables for {filename}",
            service="nftables.service",
            running=True,
            reloaded=True,
        )
    return changed
