"""Shared Pyinfra helpers for systemd units, Quadlets, and Nix migration."""

import io
import re
import shlex

from pyinfra import host
from pyinfra.facts.server import Command
from pyinfra.operations import files, server


def get_public_interface() -> str:
    """Return the host's primary public network interface name."""
    interface = host.get_fact(
        Command,
        command=(
            "ip -o -4 route show default | "
            "awk 'NR == 1 {for (i = 1; i <= NF; i++) "
            'if ($i == "dev") {print $(i + 1); exit}}\''
        ),
    )
    if not interface or not re.fullmatch(r"[A-Za-z0-9_.:@-]+", interface):
        raise RuntimeError("Cannot discover the public network interface")
    return interface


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


def write_etc_file(
    dest: str,
    content: str,
    *,
    name: str,
    mode: str = "0644",
) -> bool:
    """Write a file under /etc, first unlinking any System Manager symlink."""
    is_nix_link = host.get_fact(
        Command,
        command=(
            f"if [ -L {shlex.quote(dest)} ]; then "
            f"t=$(readlink -f {shlex.quote(dest)} 2>/dev/null || true); "
            'case "$t" in /nix/store/*|/etc/static/*) printf yes; exit 0;; esac; '
            "fi; printf no"
        ),
    )
    if is_nix_link == "yes":
        server.shell(
            name=f"Unlink legacy Nix file {dest}",
            commands=[f"rm -f {shlex.quote(dest)}"],
        )
    return files.put(
        name=name,
        src=io.StringIO(content.strip() + "\n"),
        dest=dest,
        user="root",
        group="root",
        mode=mode,
    ).changed


def deploy_unit(filename: str, content: str) -> bool:
    """Write a systemd unit file to /etc/systemd/system."""
    dest = f"/etc/systemd/system/{filename}"
    return write_etc_file(
        dest, content, name=f"Deploy systemd unit {filename}", mode="0644"
    )


def apply_sysusers(name: str, content: str) -> bool:
    """Write and immediately apply a systemd-sysusers config."""
    changed = files.put(
        name=f"Configure sysusers {name}",
        src=io.StringIO(content.strip() + "\n"),
        dest=f"/etc/sysusers.d/{name}.conf",
        user="root",
        group="root",
        mode="0644",
    ).changed
    if changed:
        server.shell(
            name=f"Apply sysusers {name}",
            commands=[f"systemd-sysusers /etc/sysusers.d/{name}.conf"],
        )
    return changed


def apply_tmpfiles(name: str, content: str) -> bool:
    """Write and immediately apply a systemd-tmpfiles config."""
    changed = files.put(
        name=f"Configure tmpfiles {name}",
        src=io.StringIO(content.strip() + "\n"),
        dest=f"/etc/tmpfiles.d/{name}.conf",
        user="root",
        group="root",
        mode="0644",
    ).changed
    if changed:
        server.shell(
            name=f"Apply tmpfiles {name}",
            commands=[f"systemd-tmpfiles --create /etc/tmpfiles.d/{name}.conf"],
        )
    return changed


def migrate_dir_to_volume(
    volume_name: str,
    src_dir: str,
    *,
    uid: int,
    gid: int,
    move: bool = False,
) -> bool:
    """Copy or move legacy /var/lib/data/<service> into a Podman Quadlet volume once.

    Runs only if the target Quadlet volume's _data directory is empty and
    src_dir exists and is non-empty. Sets target ownership.
    """
    vol_data = f"/var/lib/containers/storage/volumes/systemd-{volume_name}/_data"
    state = host.get_fact(
        Command,
        command=(
            f"if [ ! -d {shlex.quote(src_dir)} ] || "
            f'[ -z "$(ls -A {shlex.quote(src_dir)} 2>/dev/null)" ]; then printf no_src; '
            f"elif [ -d {shlex.quote(vol_data)} ] && "
            f'[ -n "$(ls -A {shlex.quote(vol_data)} 2>/dev/null)" ]; then printf populated; '
            "else printf migrate; fi"
        ),
    )
    if state != "migrate":
        return False

    if move:
        transfer = (
            f"find {shlex.quote(src_dir)} -mindepth 1 -maxdepth 1 "
            f"-exec mv -t {shlex.quote(vol_data)} -- {{}} +"
        )
    else:
        transfer = f"cp -a {shlex.quote(src_dir)}/. {shlex.quote(vol_data)}/"

    server.shell(
        name=f"Migrate {src_dir} into Podman volume systemd-{volume_name}",
        commands=[
            transfer,
            f"chown -R {uid}:{gid} {shlex.quote(vol_data)}",
        ],
    )
    return True


def remove_nix_unit(unit_name: str, *, include_network: bool = True) -> bool:
    """Stop and unlink a legacy System Manager unit before Quadlet takeover.

    Systemd prefers /etc/systemd/system/<unit> over generated Quadlet units.
    Only removes symlinks pointing into /nix/store so native units stay intact.
    """
    units = [unit_name]
    if include_network and unit_name.endswith(".service"):
        base = unit_name.removesuffix(".service")
        units.append(f"{base}-network.service")

    q_units = " ".join(shlex.quote(u) for u in units)
    check = host.get_fact(
        Command,
        command=(
            f"for u in {q_units}; do "
            't=$(readlink -f "/etc/systemd/system/$u" 2>/dev/null || true); '
            'case "$t" in /nix/store/*) printf present; exit 0;; esac; '
            "done; printf absent"
        ),
    )
    if check != "present":
        return False

    cmds = []
    for unit in units:
        qu = shlex.quote(unit)
        cmds.append(
            f'if [ -L "/etc/systemd/system/{unit}" ] && '
            f'readlink -f "/etc/systemd/system/{unit}" | grep -q "^/nix/store/"; then '
            f"systemctl stop {qu} 2>/dev/null || true; "
            f'rm -f "/etc/systemd/system/{unit}" '
            f'"/etc/systemd/system/system-manager.target.wants/{unit}" '
            f'"/etc/systemd/system/multi-user.target.wants/{unit}" '
            f'"/etc/systemd/system/timers.target.wants/{unit}"; '
            "fi"
        )
    cmds.append("systemctl daemon-reload")
    server.shell(
        name=f"Remove legacy Nix unit {unit_name}",
        commands=cmds,
    )
    return True
