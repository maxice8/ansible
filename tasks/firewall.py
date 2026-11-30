"""Manage Mashu host nftables policy with safe Podman and Tailscale support."""

from pyinfra.operations import server, systemd

from helpers import deploy_unit, get_public_interface, remove_nix_unit, write_etc_file

public_interface = get_public_interface()

nft_policy = f"""#!/usr/sbin/nft -f
# Own only the hostfilter table; Tailscale and Netavark own their own tables.
destroy table inet hostfilter

table inet hostfilter {{
  chain prerouting {{
    type nat hook prerouting priority dstnat; policy accept;
    # Redirect Forgejo Git SSH port 23 to unprivileged port 2222.
    iifname {{ "{public_interface}", "tailscale0" }} tcp dport 23 redirect to :2222
  }}

  chain output_nat {{
    type nat hook output priority dstnat; policy accept;
    fib daddr type local tcp dport 23 redirect to :2222
  }}

  chain input {{
    type filter hook input priority -10; policy drop;

    iifname "lo" accept
    iifname "tailscale0" accept
    ct state established,related accept
    udp sport 547 udp dport 546 accept
    ct state invalid drop
    meta l4proto {{ icmp, ipv6-icmp }} accept

    # Allow Podman containers to query aardvark-dns and reach host Netdata/Unbound.
    iifname "podman*" udp dport 53 accept
    iifname "podman*" tcp dport 53 accept
    iifname "podman*" tcp dport {{ 19999 }} accept

    # Public ingress: recovery SSH (22), web (80/443), Syncthing (22000), Tailscale (41641).
    tcp dport {{ 22, 80, 443, 22000 }} accept
    ct original proto-dst 23 tcp dport 2222 accept
    udp dport {{ 22000, 41641 }} accept
  }}

  chain forward {{
    type filter hook forward priority -10; policy drop;

    # Permit NAT forwarding for Podman bridge networks and DNATed published ports.
    iifname "podman*" accept
    oifname "podman*" ct state established,related accept
    oifname "podman*" ct status dnat accept
  }}

  chain output {{
    type filter hook output priority -10; policy accept;
  }}
}}
"""

remove_nix_unit("homelab-firewall.service", include_network=False)

firewall_changed = write_etc_file(
    "/etc/nftables.conf",
    nft_policy,
    name="Deploy Mashu host nftables policy",
    mode="0600",
)

if firewall_changed:
    server.shell(
        name="Validate nftables syntax before applying",
        commands=["/usr/sbin/nft --check -f /etc/nftables.conf"],
    )

unit_changed = deploy_unit(
    "homelab-firewall.service",
    """[Unit]
Description=Native host ingress and Podman forwarding policy
DefaultDependencies=no
Wants=network-pre.target
Before=network-pre.target tailscaled.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/sbin/nft -f /etc/nftables.conf
ExecReload=/usr/sbin/nft -f /etc/nftables.conf

[Install]
WantedBy=multi-user.target
""",
)

systemd.service(
    name="Enable homelab-firewall.service",
    service="homelab-firewall.service",
    running=True,
    enabled=True,
    daemon_reload=unit_changed,
)

if firewall_changed or unit_changed:
    systemd.service(
        name="Reload homelab-firewall.service",
        service="homelab-firewall.service",
        running=True,
        reloaded=True,
    )
