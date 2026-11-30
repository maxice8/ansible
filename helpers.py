"""Shared Pyinfra helpers for Podman Quadlets, systemd units, and host config."""

import io

from pyinfra.operations import files, server


def write_etc_file(
    dest: str,
    content: str,
    *,
    name: str,
    mode: str = "0644",
) -> bool:
    """Write a root-owned configuration file."""
    return files.put(
        name=name,
        src=io.StringIO(content.strip() + "\n"),
        dest=dest,
        user="root",
        group="root",
        mode=mode,
    ).changed


def deploy_quadlet(filename: str, content: str) -> bool:
    """Write a Podman Quadlet file to /etc/containers/systemd."""
    return files.put(
        name=f"Deploy Quadlet {filename}",
        src=io.StringIO(content.strip() + "\n"),
        dest=f"/etc/containers/systemd/{filename}",
        user="root",
        group="root",
        mode="0600",
    ).changed


def deploy_unit(filename: str, content: str) -> bool:
    """Write a systemd unit file to /etc/systemd/system."""
    return write_etc_file(
        f"/etc/systemd/system/{filename}",
        content,
        name=f"Deploy systemd unit {filename}",
        mode="0644",
    )


def apply_sysusers(name: str, content: str) -> bool:
    """Write and immediately apply a systemd-sysusers config."""
    changed = write_etc_file(
        f"/etc/sysusers.d/{name}.conf",
        content,
        name=f"Configure sysusers {name}",
        mode="0644",
    )
    if changed:
        server.shell(
            name=f"Apply sysusers {name}",
            commands=[f"systemd-sysusers /etc/sysusers.d/{name}.conf"],
        )
    return changed
