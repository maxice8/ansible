"""Ensure host accounts for rootless CI runner and Podman UserNS=auto exist."""

from pyinfra import host
from pyinfra.operations import files, server

from helpers import apply_sysusers

engine_uid = host.data.service_ids["runner-engine"]
runner_gid = host.data.service_ids["forgejo-runner"]

apply_sysusers(
    "homelab",
    "\n".join(
        [
            f"g forgejo-runner {runner_gid}",
            f'u runner-engine {engine_uid}:{runner_gid} "Forgejo runner engine" /var/cache/runner-engine /usr/sbin/nologin',
        ]
    ),
)

# Allocate subordinate IDs for rootless CI runner engine and Podman UserNS=auto.
server.user(
    name="Create containers user for Podman UserNS=auto",
    user="containers",
    system=True,
    shell="/usr/sbin/nologin",
    create_home=False,
)

for db in ("/etc/subuid", "/etc/subgid"):
    files.line(
        name=f"Reserve runner-engine range in {db}",
        path=db,
        line="runner-engine:500000:65536",
    )
    files.line(
        name=f"Reserve containers range in {db}",
        path=db,
        line="containers:1000000:1048576",
    )

files.directory(
    name="Ensure /var/lib/data root directory",
    path="/var/lib/data",
    user="root",
    group="root",
    mode="0711",
)
