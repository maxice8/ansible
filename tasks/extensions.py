"""Build, upload, validate, and activate Mashu sysext and confext images."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from pyinfra import host
from pyinfra.facts.server import Command
from pyinfra.operations import files, server, systemd

from extensions import CONFEXT_NAME, SYSEXT_NAME
from helpers import CHANGED_SECRET_UNITS, REPO_ROOT
from scripts.build_extensions import build_images

BUILD_DIR = REPO_ROOT / "build"
MANIFEST_HOST_PATH = "/usr/share/homelab/manifest.json"
SYSEXT_LINK = f"/var/lib/extensions/{SYSEXT_NAME}.raw"
CONFEXT_LINK = f"/var/lib/confexts/{CONFEXT_NAME}.raw"


def _file_sha256(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


sysext_raw, confext_raw = build_images(BUILD_DIR)
sysext_sha = _file_sha256(sysext_raw)
confext_sha = _file_sha256(confext_raw)

new_manifest = json.loads(
    (BUILD_DIR / f"{SYSEXT_NAME}.stage/usr/share/homelab/manifest.json").read_text(
        encoding="utf-8"
    )
)

old_manifest_raw = host.get_fact(
    Command,
    command=f"cat {MANIFEST_HOST_PATH} 2>/dev/null || true",
)
old_unit_hashes: dict[str, str] = {}
if old_manifest_raw and old_manifest_raw.strip():
    try:
        old_unit_hashes = json.loads(old_manifest_raw).get("unit_hashes", {})
    except json.JSONDecodeError:
        old_unit_hashes = {}

sysext_store_file = f"/var/lib/extensions/.store/{SYSEXT_NAME}-{sysext_sha[:12]}.raw"
confext_store_file = f"/var/lib/confexts/.store/{CONFEXT_NAME}-{confext_sha[:12]}.raw"

files.put(
    name="Upload Mashu sysext image",
    src=str(sysext_raw),
    dest=sysext_store_file,
    user="root",
    group="root",
    mode="0644",
)

files.put(
    name="Upload Mashu confext image",
    src=str(confext_raw),
    dest=confext_store_file,
    user="root",
    group="root",
    mode="0644",
)

# Refresh confext first, validating sshd_config before keeping the new symlink.
server.shell(
    name="Activate confext image and validate sshd",
    commands=[
        (
            f"prev=$(readlink -f {CONFEXT_LINK} 2>/dev/null || true); "
            f"ln -sfn {confext_store_file} {CONFEXT_LINK}; "
            "systemd-confext refresh; "
            "if ! /usr/sbin/sshd -t; then "
            '  if [ -n "$prev" ] && [ -e "$prev" ]; then '
            f'    ln -sfn "$prev" {CONFEXT_LINK}; systemd-confext refresh; '
            "  fi; "
            "  exit 1; "
            "fi"
        )
    ],
)

server.shell(
    name="Activate sysext image and validate nftables",
    commands=[
        (
            f"prev=$(readlink -f {SYSEXT_LINK} 2>/dev/null || true); "
            f"ln -sfn {sysext_store_file} {SYSEXT_LINK}; "
            "systemd-sysext refresh; "
            "if ! /usr/sbin/nft --check -f /usr/share/homelab/nftables.conf; then "
            '  if [ -n "$prev" ] && [ -e "$prev" ]; then '
            f'    ln -sfn "$prev" {SYSEXT_LINK}; systemd-sysext refresh; '
            "  fi; "
            "  exit 1; "
            "fi"
        )
    ],
)

server.shell(
    name="Apply extension sysusers, tmpfiles, and sysctl",
    commands=[
        "systemd-sysusers",
        "systemd-tmpfiles --create",
        "/usr/lib/systemd/systemd-sysctl /usr/lib/sysctl.d/90-homelab.conf",
    ],
)

# Restart only units whose extension files or Podman secrets changed.
new_unit_hashes: dict[str, str] = new_manifest["unit_hashes"]
changed_units = {
    unit
    for unit, digest in new_unit_hashes.items()
    if old_unit_hashes.get(unit) != digest
}
changed_units.update(CHANGED_SECRET_UNITS)

systemd.service(
    name="Reload OpenSSH configuration",
    service="ssh.service",
    running=True,
    reloaded=True,
)

for unit in sorted(new_unit_hashes):
    systemd.service(
        name=f"Ensure {unit} is active",
        service=unit,
        running=True,
        restarted=unit in changed_units,
    )
