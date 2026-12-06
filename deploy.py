"""Pyinfra deployment entrypoint for Mashu."""

import os

from pyinfra import local

AVAILABLE_TASKS = (
    "podman",
    "tailscale",
    "pocket_id",
    "forgejo",
    "syncthing",
    "diun",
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

selected_tasks = (
    [task for task in AVAILABLE_TASKS if task in targeted_tasks]
    if targeted_tasks is not None
    else list(AVAILABLE_TASKS)
)

for task in selected_tasks:
    local.include(f"tasks/{task}/{task}.py")
