"""Podman user, Quadlet networks, and daily prune timer definitions."""

from __future__ import annotations

from extensions.common import ExtensionEntry, FileSpec, SymlinkSpec, normalize


def sysext_base_entries() -> dict[str, ExtensionEntry]:
    """Return sysusers config for the Podman UserNS=auto user."""
    return {
        "usr/lib/sysusers.d/podman.conf": FileSpec(
            normalize('u containers - "Podman containers"')
        ),
    }


def unit_groups() -> dict[str, dict[str, ExtensionEntry]]:
    """Return Quadlet network and prune timer entries."""
    return {
        "homelab-ingress-network.service": {
            "usr/share/containers/systemd/homelab-ingress.network": FileSpec(
                normalize(
                    """
[Unit]
Description=Internal ingress network between Traefik and web backends

[Network]
NetworkName=homelab-ingress
Internal=true
IPv6=true
Options=isolate=strict
"""
                ),
                mode=0o600,
            ),
        },
        "homelab-pomerium-network.service": {
            "usr/share/containers/systemd/homelab-pomerium.network": FileSpec(
                normalize(
                    """
[Unit]
Description=Internal network between Pomerium and protected apps

[Network]
NetworkName=homelab-pomerium
Internal=true
IPv6=true
Options=isolate=strict
"""
                ),
                mode=0o600,
            ),
        },
        "homelab-egress-network.service": {
            "usr/share/containers/systemd/homelab-egress.network": FileSpec(
                normalize(
                    """
[Unit]
Description=Outbound NAT network for containers requiring internet access

[Network]
NetworkName=homelab-egress
IPv6=true
Options=isolate=strict
"""
                ),
                mode=0o600,
            ),
        },
        "podman-system-prune.timer": {
            "usr/lib/systemd/system/podman-system-prune.service": FileSpec(
                normalize(
                    """
[Unit]
Description=Prune unused Podman images and build caches

[Service]
Type=oneshot
ExecStart=/usr/bin/podman system prune -af --filter until=168h
"""
                )
            ),
            "usr/lib/systemd/system/podman-system-prune.timer": FileSpec(
                normalize(
                    """
[Unit]
Description=Prune unused Podman artifacts daily

[Timer]
OnCalendar=daily
Persistent=true

[Install]
WantedBy=timers.target
"""
                )
            ),
            "usr/lib/systemd/system/timers.target.wants/podman-system-prune.timer": SymlinkSpec(
                "../podman-system-prune.timer"
            ),
        },
    }
