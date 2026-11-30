"""Manage Mashu host nftables policy with safe Podman and Tailscale support."""

from pyinfra.operations import server, systemd

from helpers import write_etc_file

nft_policy = """#!/usr/sbin/nft -f
# Own only the hostfilter table; Tailscale and Netavark own their own tables.
destroy table inet hostfilter

table inet hostfilter {
  chain input {
    type filter hook input priority -10; policy drop;

    iifname "lo" accept
    iifname "tailscale0" accept
    ct state established,related accept
    udp sport 547 udp dport 546 accept
    ct state invalid drop
    meta l4proto { icmp, ipv6-icmp } accept

    # Allow Podman containers to query aardvark-dns.
    iifname "podman*" udp dport 53 accept
    iifname "podman*" tcp dport 53 accept

    # Public ingress: recovery SSH (22), Forgejo SSH (23), web (80/443), Syncthing (22000), Tailscale (41641).
    tcp dport { 22, 23, 80, 443, 22000 } accept
    udp dport { 22000, 41641 } accept
  }

  chain forward {
    type filter hook forward priority -10; policy drop;

    # Permit NAT forwarding for Podman bridge networks and DNATed published ports.
    iifname "podman*" accept
    oifname "podman*" ct state established,related accept
    oifname "podman*" ct status dnat accept
  }

  chain output {
    type filter hook output priority -10; policy accept;
  }
}
"""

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

systemd.service(
    name="Enable nftables.service",
    service="nftables.service",
    running=True,
    enabled=True,
    reloaded=firewall_changed,
)
