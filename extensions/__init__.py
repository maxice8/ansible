"""Assemble Mashu systemd-sysext and systemd-confext trees from component modules."""

from __future__ import annotations

import json

from extensions import (
    backrest,
    diun,
    firewall,
    forgejo,
    forgejo_runner,
    host_policy,
    netdata,
    pingvin_share,
    pocket_id,
    podman,
    pomerium,
    syncthing,
    traefik,
)
from extensions.common import (
    CONFEXT_NAME,
    SYSEXT_NAME,
    ExtensionEntry,
    FileSpec,
    SymlinkSpec,
    normalize,
    release_metadata,
    sha256_entries,
    write_extension_tree,
)

__all__ = [
    "CONFEXT_NAME",
    "SYSEXT_NAME",
    "ExtensionEntry",
    "FileSpec",
    "SymlinkSpec",
    "build_confext_tree",
    "build_sysext_tree",
    "write_extension_tree",
]


def build_confext_tree() -> dict[str, ExtensionEntry]:
    """Return all files for the strictly additive /etc confext image."""
    entries: dict[str, ExtensionEntry] = {
        f"etc/extension-release.d/extension-release.{CONFEXT_NAME}": FileSpec(
            release_metadata()
        ),
    }
    entries.update(host_policy.confext_entries())
    return entries


def build_sysext_tree(
    domain: str,
    service_ids: dict[str, int],
    images: dict[str, str],
) -> dict[str, ExtensionEntry]:
    """Return all files and symlinks for the /usr sysext image."""
    entries: dict[str, ExtensionEntry] = {
        f"usr/lib/extension-release.d/extension-release.{SYSEXT_NAME}": FileSpec(
            release_metadata()
        ),
    }
    entries.update(host_policy.sysext_base_entries())
    entries.update(podman.sysext_base_entries())
    entries.update(forgejo_runner.sysext_base_entries(service_ids))
    entries.update(backrest.sysext_base_entries())

    groups: dict[str, dict[str, ExtensionEntry]] = {}
    for group_map in (
        host_policy.unit_groups(),
        firewall.unit_groups(),
        podman.unit_groups(),
        traefik.unit_groups(domain, service_ids, images),
        pomerium.unit_groups(domain, service_ids, images),
        pocket_id.unit_groups(domain, service_ids, images),
        forgejo.unit_groups(domain, service_ids, images),
        forgejo_runner.unit_groups(domain, service_ids, images),
        syncthing.unit_groups(service_ids, images),
        pingvin_share.unit_groups(images),
        backrest.unit_groups(images),
        netdata.unit_groups(images),
        diun.unit_groups(images),
    ):
        groups.update(group_map)

    unit_hashes: dict[str, str] = {}
    for unit_name, group_entries in groups.items():
        unit_hashes[unit_name] = sha256_entries(list(group_entries.items()))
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
        normalize(json.dumps(manifest, indent=2, sort_keys=True))
    )
    return entries
