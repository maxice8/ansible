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
    "pomerium": "docker.io/pomerium/pomerium:v0.32.2",
    "pocket-id": "ghcr.io/pocket-id/pocket-id:v2",
    "forgejo": "codeberg.org/forgejo/forgejo:17.0.1-rootless",
    "syncthing": "docker.io/syncthing/syncthing:2.0",
    "argus": "ghcr.io/release-argus/argus:0.39.0",
    "pingvin-share": "ghcr.io/smp46/pingvin-share-x:v2.1.1",
    "backrest": "ghcr.io/garethgeorge/backrest:v1.14.1",
    "netdata": "docker.io/netdata/netdata:stable",
}

SOPS = {
    "version": "3.13.3",
    "url": "https://github.com/getsops/sops/releases/download/v3.13.3/sops-v3.13.3.linux.arm64",
    "sha256": "53b0abacd38ef1b12a66d6c100956691b9cefce018d91f81e73ddf7438b94d77",
}

FORGEJO_RUNNER = {
    "version": "13.2.2",
    "url": "https://code.forgejo.org/forgejo/runner/releases/download/v13.2.2/forgejo-runner-13.2.2-linux-arm64",
    "sha256": "9122a9f0ce9cc247eeaf11c15b76cb9171c4339fa8c7592180c9f6ba87e453bb",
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
            "forgejo_runner": FORGEJO_RUNNER,
        },
    ),
]
