"""Validate cross-file invariants for Mashu rootfs Quadlets, configs, and secrets."""

from __future__ import annotations

import ast
import json
import unittest
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
MASHU_ROOT = REPO_ROOT / "rootfs/mashu"
QUADLET_DIR = MASHU_ROOT / "usr/share/containers/systemd"
HOMELAB_DIR = MASHU_ROOT / "usr/share/homelab"
SYSTEMD_DIR = MASHU_ROOT / "usr/lib/systemd/system"


def _parse_sync_secret_names() -> tuple[set[str], set[str]]:
    """Read PODMAN_SECRETS and HOST_CREDENTIALS names from sync-secrets."""
    source = (MASHU_ROOT / "usr/libexec/homelab/sync-secrets").read_text(
        encoding="utf-8"
    )
    tree = ast.parse(source)
    values: dict[str, object] = {}
    for node in tree.body:
        if (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id in {"PODMAN_SECRETS", "HOST_CREDENTIALS"}
        ):
            values[node.target.id] = ast.literal_eval(node.value)
        elif isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name) and target.id in {
                "PODMAN_SECRETS",
                "HOST_CREDENTIALS",
            }:
                values[target.id] = ast.literal_eval(node.value)

    podman_secrets = values["PODMAN_SECRETS"]
    host_credentials = values["HOST_CREDENTIALS"]
    assert isinstance(podman_secrets, dict)
    assert isinstance(host_credentials, tuple)
    return set(podman_secrets), set(host_credentials)


class BootcRootfsTests(unittest.TestCase):
    """Verify cross-file wiring inside rootfs/mashu."""

    def test_homelab_configs_parse(self) -> None:
        """Verify all YAML and JSON config files under /usr/share/homelab parse."""
        yaml_paths = sorted(HOMELAB_DIR.rglob("*.yaml"))
        self.assertTrue(yaml_paths)
        for path in yaml_paths:
            if path.name == "secrets.sops.yaml":
                continue
            self.assertIsInstance(
                yaml.safe_load(path.read_text(encoding="utf-8")), dict
            )

        json_paths = sorted(HOMELAB_DIR.rglob("*.json"))
        self.assertTrue(json_paths)
        for path in json_paths:
            self.assertIsInstance(json.loads(path.read_text(encoding="utf-8")), dict)

    def test_quadlet_references_exist(self) -> None:
        """Verify container Quadlets reference existing networks, volumes, and configs."""
        containers = sorted(QUADLET_DIR.glob("*.container"))
        self.assertTrue(containers)

        for container_path in containers:
            for raw_line in container_path.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if line.startswith("Network="):
                    network_name = line.removeprefix("Network=")
                    self.assertTrue(
                        (QUADLET_DIR / network_name).is_file(),
                        f"Missing {network_name} for {container_path.name}",
                    )
                elif line.startswith("Volume="):
                    source = line.removeprefix("Volume=").split(":", 1)[0]
                    if source.endswith(".volume"):
                        self.assertTrue(
                            (QUADLET_DIR / source).is_file(),
                            f"Missing {source} for {container_path.name}",
                        )
                    elif source.startswith("/usr/share/homelab/"):
                        rel = source.removeprefix("/usr/share/homelab/")
                        self.assertTrue(
                            (HOMELAB_DIR / rel).is_file(),
                            f"Missing {source} for {container_path.name}",
                        )

    def test_secrets_match_sync_script(self) -> None:
        """Verify Podman secrets and host credentials match SOPS and unit references."""
        podman_secrets, host_credentials = _parse_sync_secret_names()

        for container_path in sorted(QUADLET_DIR.glob("*.container")):
            for raw_line in container_path.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if line.startswith("Secret="):
                    secret_name = line.removeprefix("Secret=").split(",", 1)[0]
                    self.assertIn(secret_name, podman_secrets)

        for unit_path in sorted(SYSTEMD_DIR.glob("*.service")):
            for raw_line in unit_path.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if line.startswith("LoadCredential="):
                    cred_name = line.removeprefix("LoadCredential=").split(":", 1)[0]
                    self.assertIn(cred_name, host_credentials)

        sops_doc = yaml.safe_load(
            (HOMELAB_DIR / "secrets.sops.yaml").read_text(encoding="utf-8")
        )
        self.assertIsInstance(sops_doc, dict)
        for key in podman_secrets | host_credentials:
            self.assertIn(key, sops_doc)

    def test_runner_ids_consistent(self) -> None:
        """Verify Forgejo Runner UID 5009 and GID 5012 match across rootfs files."""
        sysusers = (MASHU_ROOT / "usr/lib/sysusers.d/forgejo-runner.conf").read_text(
            encoding="utf-8"
        )
        self.assertIn("g forgejo-runner 5012", sysusers)
        self.assertIn("u runner-engine 5009:5012", sysusers)

        slice_dropin = SYSTEMD_DIR / "user-5009.slice.d/10-ci-limits.conf"
        self.assertTrue(slice_dropin.is_file())

        volume = (QUADLET_DIR / "forgejo-runner-data.volume").read_text(
            encoding="utf-8"
        )
        self.assertIn("User=5009", volume)
        self.assertIn("Group=5012", volume)

        container = (QUADLET_DIR / "forgejo-runner.container").read_text(
            encoding="utf-8"
        )
        self.assertIn("User=5009:5012", container)
        self.assertIn("/run/user/5009/podman/podman.sock", container)
        self.assertIn("Slice=user-5009.slice", container)

        config = (HOMELAB_DIR / "forgejo-runner/config.json").read_text(
            encoding="utf-8"
        )
        self.assertIn("/run/user/5009/podman/podman.sock", config)


if __name__ == "__main__":
    unittest.main()
