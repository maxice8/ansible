"""Ensure reserved service UIDs/GIDs (5001-5014) and /var/lib/data exist."""

from pyinfra import host
from pyinfra.operations import files, server

from helpers import apply_sysusers

service_ids = host.data.service_ids

sysusers_lines = []
for name, uid in sorted(service_ids.items(), key=lambda item: item[1]):
    sysusers_lines.append(f"g {name} {uid}")
    if name == "runner-engine":
        gid = service_ids["forgejo-runner"]
        sysusers_lines.append(
            f'u {name} {uid}:{gid} "Forgejo runner engine" /var/cache/runner-engine /usr/sbin/nologin'
        )
    else:
        sysusers_lines.append(
            f'u {name} {uid}:{uid} "Homelab {name}" /nonexistent /usr/sbin/nologin'
        )

apply_sysusers("homelab", "\n".join(sysusers_lines))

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
