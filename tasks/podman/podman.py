"""Configure Podman Quadlet networks on Mashu."""

from pathlib import Path

from pyinfra.operations import systemd

from helpers import deploy_quadlet

FILES = Path(__file__).resolve().parent / "files"

# Isolated Quadlet networks:
# - homelab-ingress: internal-only bridge for Traefik <-> public web backends
# - homelab-pomerium: internal-only bridge for Pomerium <-> protected admin apps
# - homelab-egress: NAT bridge attached only to containers needing outbound internet
ingress_changed = deploy_quadlet(FILES / "homelab-ingress.network")
pomerium_changed = deploy_quadlet(FILES / "homelab-pomerium.network")
egress_changed = deploy_quadlet(FILES / "homelab-egress.network")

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
