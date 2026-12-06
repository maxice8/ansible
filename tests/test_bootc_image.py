"""Validate cross-file invariants for Mashu base OS, Pyinfra tasks, and templates."""

from __future__ import annotations

import ast
import json
import unittest
from pathlib import Path
from types import SimpleNamespace

import jinja2
import yaml

from inventory import IMAGES, SERVICE_IDS

REPO_ROOT = Path(__file__).resolve().parent.parent


def _parse_available_tasks() -> tuple[str, ...]:
    source = (REPO_ROOT / "deploy.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name) and target.id == "AVAILABLE_TASKS":
                return tuple(ast.literal_eval(node.value))
    raise AssertionError("AVAILABLE_TASKS not found in deploy.py")


class BootcAndTasksTests(unittest.TestCase):
    """Verify cross-file wiring between inventory, rootfs, and task templates."""

    def test_inventory_services_wired_in_deploy(self) -> None:
        available_tasks = _parse_available_tasks()
        available_set = set(available_tasks)

        for service_name in IMAGES:
            self.assertIn(service_name.replace("-", "_"), available_set)

        for task_name in available_tasks:
            task_path = REPO_ROOT / f"tasks/{task_name}/{task_name}.py"
            self.assertTrue(task_path.is_file(), f"Missing {task_path}")

    def test_rootfs_runner_ids_match_inventory(self) -> None:
        engine_uid = SERVICE_IDS["runner-engine"]
        runner_gid = SERVICE_IDS["forgejo-runner"]
        sysusers_path = (
            REPO_ROOT / "rootfs/mashu/usr/lib/sysusers.d/forgejo-runner.conf"
        )
        sysusers = sysusers_path.read_text(encoding="utf-8")
        self.assertIn(f"g forgejo-runner {runner_gid}", sysusers)
        self.assertIn(f"u runner-engine {engine_uid}:{runner_gid}", sysusers)

        slice_dropin = (
            REPO_ROOT
            / f"rootfs/mashu/usr/lib/systemd/system/user-{engine_uid}.slice.d/10-ci-limits.conf"
        )
        self.assertTrue(slice_dropin.is_file(), f"Missing {slice_dropin}")

    def test_task_templates_render_and_configs_parse(self) -> None:
        env = jinja2.Environment(
            undefined=jinja2.StrictUndefined,
            keep_trailing_newline=True,
        )
        host = SimpleNamespace(
            name="mashu",
            data=SimpleNamespace(
                images=IMAGES,
                service_ids=SERVICE_IDS,
                domain_name="maxice8.com",
            ),
        )

        for template_path in sorted((REPO_ROOT / "tasks").glob("*/files/*.j2")):
            rendered = env.from_string(
                template_path.read_text(encoding="utf-8")
            ).render(host=host)
            if template_path.name.endswith(".yaml.j2"):
                self.assertIsInstance(yaml.safe_load(rendered), dict)
            elif template_path.name.endswith(".json.j2"):
                self.assertIsInstance(json.loads(rendered), dict)

        for json_path in sorted((REPO_ROOT / "tasks").glob("*/files/*.json")):
            self.assertIsInstance(
                json.loads(json_path.read_text(encoding="utf-8")), dict
            )


if __name__ == "__main__":
    unittest.main()
