"""Pyinfra inventory and pinned versions for Mashu."""

SERVICE_IDS = {
    "syncthing": 5001,
    "traefik": 5002,
    "pomerium": 5003,
    "pocket-id": 5004,
    "forgejo": 5005,
    "pingvin-share": 5006,
    "argus": 5007,
    "backrest": 5008,
    "runner-engine": 5009,
    "unbound": 5010,
    "netdata": 5011,
    "forgejo-runner": 5012,
    "archisteamfarm": 5013,
    "pingvin-share-frontend": 5014,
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
}

SOPS = {
    "version": "3.13.3",
    "url": "https://github.com/getsops/sops/releases/download/v3.13.3/sops-v3.13.3.linux.arm64",
    "sha256": "53b0abacd38ef1b12a66d6c100956691b9cefce018d91f81e73ddf7438b94d77",
}

PODCHECK = {
    "version": "1.3.3",
    "url": "https://github.com/sudo-kraken/podcheck/releases/download/v1.3.3/podcheck-v1.3.3.tar.gz",
    "sha256": "cb51df5bd3434b43fa4f5ed9b8d94f57ec5d04b3b767a5a2e898cf84d4be5b4a",
}

REGCTL = {
    "version": "0.11.7",
    "url": "https://github.com/regclient/regclient/releases/download/v0.11.7/regctl-linux-arm64",
    "sha256": "9f349bab5c407ac04f3dabf99c7c7a6b0f9e9723c23f2775380e804d02c6dbb9",
}

servers = [
    (
        "mashu",
        {
            "ssh_hostname": "2603:c025:4005:8f7e:0:b837:618:268c",
            "ssh_user": "ubuntu",
            "domain_name": "maxice8.com",
            "service_ids": SERVICE_IDS,
            "images": IMAGES,
            "sops": SOPS,
            "podcheck": PODCHECK,
            "regctl": REGCTL,
        },
    ),
]
