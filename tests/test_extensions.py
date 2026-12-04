"""Validate generated systemd-sysext and systemd-confext trees."""

from __future__ import annotations

import ast
import json
import re
import tempfile
import unittest
from pathlib import Path

from extensions import (
    CONFEXT_NAME,
    SYSEXT_NAME,
    FileSpec,
    SymlinkSpec,
    build_confext_tree,
    build_sysext_tree,
)
from inventory import IMAGES, SERVICE_IDS, servers
from scripts.build_extensions import build_images

REPO_ROOT = Path(__file__).resolve().parent.parent


def _parse_secrets_from_tasks() -> tuple[set[str], set[str]]:
    """Parse PODMAN_SECRETS and HOST_SECRETS from tasks/secrets.py without Pyinfra."""
    source = (REPO_ROOT / "tasks/secrets.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    podman_secrets: set[str] = set()
    host_secrets: set[str] = set()
    for node in tree.body:
        target_name = None
        value_node = None
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            if isinstance(node.targets[0], ast.Name):
                target_name = node.targets[0].id
                value_node = node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            target_name = node.target.id
            value_node = node.value
        if target_name == "PODMAN_SECRETS" and value_node is not None:
            for item in ast.literal_eval(value_node):
                podman_secrets.add(item[1])
        elif target_name == "HOST_SECRETS" and value_node is not None:
            for item in ast.literal_eval(value_node):
                host_secrets.add(item)
    return podman_secrets, host_secrets


class ExtensionTreeTests(unittest.TestCase):
    """Verify consistency of Mashu sysext and confext definitions."""

    def setUp(self) -> None:
        self.domain = servers[0][1]["domain_name"]
        self.sysext = build_sysext_tree(self.domain, SERVICE_IDS, IMAGES)
        self.confext = build_confext_tree()

    def test_release_metadata_present(self) -> None:
        self.assertIn(
            f"usr/lib/extension-release.d/extension-release.{SYSEXT_NAME}",
            self.sysext,
        )
        self.assertIn(
            f"etc/extension-release.d/extension-release.{CONFEXT_NAME}",
            self.confext,
        )

    def test_all_inventory_images_have_quadlets(self) -> None:
        for service_name in IMAGES:
            quadlet_path = f"usr/share/containers/systemd/{service_name}.container"
            self.assertIn(quadlet_path, self.sysext)
            entry = self.sysext[quadlet_path]
            self.assertIsInstance(entry, FileSpec)
            assert isinstance(entry, FileSpec)
            self.assertIn(f"Image={IMAGES[service_name]}", entry.content)

    def test_quadlet_bind_mounts_exist_in_sysext(self) -> None:
        mount_re = re.compile(r"^Volume=(/usr/share/homelab/[^:]+):", re.MULTILINE)
        for path, entry in self.sysext.items():
            if not path.endswith(".container"):
                continue
            assert isinstance(entry, FileSpec)
            for match in mount_re.finditer(entry.content):
                rel = match.group(1).lstrip("/")
                self.assertIn(rel, self.sysext, f"{path} references missing {rel}")

    def test_secrets_match_tasks_secrets_exactly(self) -> None:
        podman_secrets, host_secrets = _parse_secrets_from_tasks()
        quadlet_secrets: set[str] = set()
        cred_secrets: set[str] = set()

        secret_re = re.compile(r"^Secret=([^,\s]+)", re.MULTILINE)
        cred_re = re.compile(
            r"^LoadCredential=url:/etc/homelab-secrets/([^\s]+)", re.MULTILINE
        )

        for path, entry in self.sysext.items():
            if not isinstance(entry, FileSpec):
                continue
            if path.endswith(".container"):
                quadlet_secrets.update(secret_re.findall(entry.content))
            elif path.endswith(".service"):
                cred_secrets.update(cred_re.findall(entry.content))

        self.assertEqual(quadlet_secrets, podman_secrets)
        self.assertEqual(cred_secrets, host_secrets)

    def test_confext_avoids_shadowed_host_paths(self) -> None:
        for path in self.confext:
            self.assertNotEqual(path, "etc/nftables.conf")
            self.assertFalse(path.startswith("etc/netplan/"))

    def test_manifest_is_deterministic_and_complete(self) -> None:
        manifest_entry = self.sysext["usr/share/homelab/manifest.json"]
        assert isinstance(manifest_entry, FileSpec)
        manifest = json.loads(manifest_entry.content)

        second = build_sysext_tree(self.domain, SERVICE_IDS, IMAGES)
        second_manifest = second["usr/share/homelab/manifest.json"]
        assert isinstance(second_manifest, FileSpec)
        self.assertEqual(manifest_entry.content, second_manifest.content)

        unit_hashes = manifest["unit_hashes"]
        for service_name in IMAGES:
            self.assertIn(f"{service_name}.service", unit_hashes)
        for timer_name in (
            "usg-audit.timer",
            "podman-system-prune.timer",
            "homelab-backup-capture.timer",
            "netdata-heartbeat.timer",
            "syncthing-heartbeat.timer",
        ):
            self.assertIn(timer_name, unit_hashes)
            wants_link = f"usr/lib/systemd/system/timers.target.wants/{timer_name}"
            self.assertIsInstance(self.sysext.get(wants_link), SymlinkSpec)

    def test_staging_only_build(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            sysext_stage, confext_stage = build_images(
                Path(tmpdir),
                staging_only=True,
            )
            self.assertTrue(
                (sysext_stage / "usr/share/homelab/manifest.json").is_file()
            )
            self.assertTrue(
                (confext_stage / "etc/ssh/sshd_config.d/10-homelab.conf").is_file()
            )


if __name__ == "__main__":
    unittest.main()
