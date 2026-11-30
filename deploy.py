"""Pyinfra deployment entrypoint for Mashu."""

import os

from pyinfra import host, local
from pyinfra.operations import server

AVAILABLE_TASKS = (
    "sops",
    "host_policy",
    "users",
    "podman",
    "firewall",
    "tailscale",
    "pocket_id",
    "forgejo",
    "syncthing",
    "podcheck",
    "pingvin_share",
    "backrest",
    "netdata",
    "forgejo_runner",
    "pomerium",
    "traefik",
)

only_tasks_env = os.environ.get("TASKS")
targeted_tasks = (
    {task.strip() for task in only_tasks_env.split(",") if task.strip()}
    if only_tasks_env
    else None
)

if targeted_tasks is not None:
    unknown_tasks = targeted_tasks.difference(AVAILABLE_TASKS)
    if unknown_tasks:
        raise ValueError(
            f"Unknown TASKS: {', '.join(sorted(unknown_tasks))}. "
            f"Available tasks: {', '.join(AVAILABLE_TASKS)}"
        )


def should_run(task_name: str) -> bool:
    """Return True when the task is selected for this deployment."""
    if targeted_tasks is None:
        return True
    return task_name in targeted_tasks


if targeted_tasks is None:
    server.hostname(
        name="Set the Mashu host name",
        hostname=host.name,
    )

for task in AVAILABLE_TASKS:
    if should_run(task):
        local.include(f"tasks/{task}.py")
