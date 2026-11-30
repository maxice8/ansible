"""Install host-side SOPS binary and sync encrypted secrets on Mashu."""

from pyinfra import host
from pyinfra.facts.files import File
from pyinfra.operations import files, server, systemd

from helpers import deploy_unit

sops_cfg = host.data.sops

files.download(
    name=f"Install sops {sops_cfg['version']}",
    src=sops_cfg["url"],
    dest="/usr/local/bin/sops",
    sha256sum=sops_cfg["sha256"],
    user="root",
    group="root",
    mode="0755",
)

files.directory(
    name="Create /etc/sops/age directory",
    path="/etc/sops/age",
    user="root",
    group="root",
    mode="0700",
)

# Migrate existing age identity from sops-nix without overwriting an existing key.
if not host.get_fact(File, path="/etc/sops/age/key.txt"):
    server.shell(
        name="Copy age key from /var/lib/sops-nix/key.txt",
        commands=[
            (
                "if [ -f /var/lib/sops-nix/key.txt ]; then "
                "install -m 0600 -o root -g root /var/lib/sops-nix/key.txt /etc/sops/age/key.txt; "
                "else echo 'Missing /etc/sops/age/key.txt and /var/lib/sops-nix/key.txt' >&2; exit 1; fi"
            ),
        ],
    )

secrets_changed = files.put(
    name="Upload encrypted secrets/mashu.sops.yaml",
    src="secrets/mashu.sops.yaml",
    dest="/etc/sops/mashu.sops.yaml",
    user="root",
    group="root",
    mode="0600",
).changed

script_changed = files.put(
    name="Install host-side SOPS sync script",
    src="scripts/sync_sops_secrets.py",
    dest="/usr/local/sbin/sync-sops-secrets",
    user="root",
    group="root",
    mode="0700",
).changed

unit_changed = deploy_unit(
    "sops-secrets.service",
    """[Unit]
Description=Decrypt host-side SOPS secrets into tmpfs and Podman secrets
DefaultDependencies=no
After=local-fs.target
Before=podman.service multi-user.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/local/sbin/sync-sops-secrets

[Install]
WantedBy=multi-user.target
""",
)

systemd.service(
    name="Enable sops-secrets.service",
    service="sops-secrets.service",
    running=True,
    enabled=True,
    restarted=secrets_changed or script_changed or unit_changed,
    daemon_reload=unit_changed,
)
