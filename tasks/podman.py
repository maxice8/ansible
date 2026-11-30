"""Install Podman, configure Quadlet networks, sync Podman secrets, and prune timer."""

from pyinfra.operations import apt, files, server, systemd

from helpers import deploy_quadlet, deploy_unit, write_etc_file

podman_installed = apt.packages(
    name="Install Podman and rootless networking helpers",
    packages=[
        "podman",
        "crun",
        "uidmap",
        "slirp4netns",
        "passt",
        "aardvark-dns",
        "netavark",
    ],
).changed

write_etc_file(
    "/etc/containers/containers.conf",
    """[engine]
runtime = "crun"
cgroup_manager = "systemd"
""",
    name="Configure native Ubuntu Podman engine",
)

write_etc_file(
    "/etc/containers/policy.json",
    """{
  "default": [
    {
      "type": "insecureAcceptAnything"
    }
  ]
}
""",
    name="Configure Podman image signature policy",
)

write_etc_file(
    "/etc/containers/registries.conf",
    """unqualified-search-registries = ["docker.io", "ghcr.io", "codeberg.org"]
""",
    name="Configure Podman container registries",
)

files.directory(
    name="Create Podman Quadlet directory",
    path="/etc/containers/systemd",
    user="root",
    group="root",
    mode="0700",
)

# Isolated Quadlet networks:
# - homelab-ingress: internal-only bridge for Traefik <-> public web backends
# - homelab-pomerium: internal-only bridge for Pomerium <-> protected admin apps
# - homelab-egress: NAT bridge attached only to containers needing outbound internet
ingress_changed = deploy_quadlet(
    "homelab-ingress.network",
    """[Unit]
Description=Internal ingress network between Traefik and web backends

[Network]
NetworkName=homelab-ingress
Internal=true
IPv6=true
Options=isolate=strict
""",
)

pomerium_changed = deploy_quadlet(
    "homelab-pomerium.network",
    """[Unit]
Description=Internal network between Pomerium and protected apps

[Network]
NetworkName=homelab-pomerium
Internal=true
IPv6=true
Options=isolate=strict
""",
)

egress_changed = deploy_quadlet(
    "homelab-egress.network",
    """[Unit]
Description=Outbound NAT network for containers requiring internet access

[Network]
NetworkName=homelab-egress
IPv6=true
DisableDNS=true
Options=isolate=strict
""",
)

if ingress_changed or pomerium_changed or egress_changed:
    systemd.daemon_reload(name="Reload systemd for Podman Quadlet networks")

for net_unit in (
    "homelab-ingress-network.service",
    "homelab-pomerium-network.service",
    "homelab-egress-network.service",
):
    systemd.service(
        name=f"Ensure {net_unit} is active",
        service=net_unit,
        running=True,
    )

# Populate Podman secrets when Podman is newly installed; tasks/sops.py handles updates.
if podman_installed:
    server.shell(
        name="Sync host SOPS secrets into Podman secret store",
        commands=["/usr/local/sbin/sync-sops-secrets"],
    )

prune_service_changed = deploy_unit(
    "podman-system-prune.service",
    """[Unit]
Description=Prune unused Podman images and build caches

[Service]
Type=oneshot
ExecStart=/usr/bin/podman system prune -af --filter until=168h
""",
)

prune_timer_changed = deploy_unit(
    "podman-system-prune.timer",
    """[Unit]
Description=Prune unused Podman artifacts daily

[Timer]
OnCalendar=daily
Persistent=true

[Install]
WantedBy=timers.target
""",
)

systemd.service(
    name="Enable podman-system-prune.timer",
    service="podman-system-prune.timer",
    running=True,
    enabled=True,
    restarted=prune_timer_changed,
    daemon_reload=prune_service_changed or prune_timer_changed,
)
