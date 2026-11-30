"""Pyinfra inventory and pinned versions for Mashu."""

import os

SERVICE_IDS = {
    "syncthing": 5001,
    "traefik": 5002,
    "pomerium": 5003,
    "pocket-id": 5004,
    "forgejo": 5005,
    "runner-engine": 5009,
    "forgejo-runner": 5012,
}

IMAGES = {
    "traefik": "docker.io/library/traefik:v3.7",
    "pomerium": "docker.io/pomerium/pomerium:v0.34.2",
    "pocket-id": "ghcr.io/pocket-id/pocket-id:v2",
    "forgejo": "codeberg.org/forgejo/forgejo:17.0.1-rootless",
    "syncthing": "docker.io/syncthing/syncthing:2.0",
    "pingvin-share": "ghcr.io/smp46/pingvin-share-x:v2.1.1",
    "backrest": "ghcr.io/garethgeorge/backrest:v1.14.1",
    "netdata": "docker.io/netdata/netdata:stable",
    "forgejo-runner": "code.forgejo.org/forgejo/runner:13.2.2",
    "diun": "docker.io/crazymax/diun:4.34.0",
}

SOPS = {
    "version": "3.13.3",
    "url": "https://github.com/getsops/sops/releases/download/v3.13.3/sops-v3.13.3.linux.arm64",
    "sha256": "53b0abacd38ef1b12a66d6c100956691b9cefce018d91f81e73ddf7438b94d77",
}

servers = [
    (
        "mashu",
        {
            "ssh_hostname": os.environ.get("MASHU_HOST", "mashu"),
            "ssh_user": "ubuntu",
            "domain_name": "maxice8.com",
            "service_ids": SERVICE_IDS,
            "images": IMAGES,
            "sops": SOPS,
        },
    ),
]
