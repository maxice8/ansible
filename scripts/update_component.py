#!/usr/bin/env python3
"""Update pinned service container images and host binary versions in inventory.py."""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INVENTORY = ROOT / "inventory.py"
VERSION_RE = re.compile(r"^v?[0-9]+(?:\.[0-9]+)*(?:[-+][0-9A-Za-z][0-9A-Za-z.-]*)?$")


@dataclass(frozen=True)
class ImageComponent:
    repository: str
    prefix: str = ""
    suffix: str = ""
    allow_named_tags: tuple[str, ...] = ()

    def format_tag(self, version: str) -> str:
        if version in self.allow_named_tags:
            return version
        clean = version.removeprefix("v")
        if not VERSION_RE.fullmatch(version):
            raise ValueError(f"invalid version {version!r}")
        return f"{self.prefix}{clean}{self.suffix}"


IMAGE_COMPONENTS: dict[str, ImageComponent] = {
    "backrest": ImageComponent("ghcr.io/garethgeorge/backrest", prefix="v"),
    "forgejo": ImageComponent("codeberg.org/forgejo/forgejo", suffix="-rootless"),
    "forgejo-runner": ImageComponent("code.forgejo.org/forgejo/runner"),
    "netdata": ImageComponent(
        "docker.io/netdata/netdata",
        prefix="v",
        allow_named_tags=("stable", "edge"),
    ),
    "pingvin-share": ImageComponent("ghcr.io/smp46/pingvin-share-x", prefix="v"),
    "pocket-id": ImageComponent("ghcr.io/pocket-id/pocket-id", prefix="v"),
    "pomerium": ImageComponent("docker.io/pomerium/pomerium", prefix="v"),
    "syncthing": ImageComponent("docker.io/syncthing/syncthing"),
    "traefik": ImageComponent("docker.io/library/traefik", prefix="v"),
}


@dataclass(frozen=True)
class ReleaseComponent:
    block_name: str
    url_template: str
    checksum_url_template: str
    checksum_filename_template: str


RELEASE_COMPONENTS: dict[str, ReleaseComponent] = {
    "sops": ReleaseComponent(
        block_name="SOPS",
        url_template="https://github.com/getsops/sops/releases/download/v{ver}/sops-v{ver}.linux.arm64",
        checksum_url_template="https://github.com/getsops/sops/releases/download/v{ver}/sops-v{ver}.checksums.txt",
        checksum_filename_template="sops-v{ver}.linux.arm64",
    ),
    "podcheck": ReleaseComponent(
        block_name="PODCHECK",
        url_template="https://github.com/sudo-kraken/podcheck/releases/download/v{ver}/podcheck-v{ver}.tar.gz",
        checksum_url_template="https://github.com/sudo-kraken/podcheck/releases/download/v{ver}/checksums.txt",
        checksum_filename_template="podcheck-v{ver}.tar.gz",
    ),
    "regctl": ReleaseComponent(
        block_name="REGCTL",
        url_template="https://github.com/regclient/regclient/releases/download/v{ver}/regctl-linux-arm64",
        checksum_url_template="https://api.github.com/repos/regclient/regclient/releases/tags/v{ver}",
        checksum_filename_template="regctl-linux-arm64",
    ),
}

ALL_COMPONENTS = sorted((*IMAGE_COMPONENTS, *RELEASE_COMPONENTS))


def fetch_release_sha256(name: str, version: str) -> str:
    spec = RELEASE_COMPONENTS[name]
    clean = version.removeprefix("v")
    if not VERSION_RE.fullmatch(clean):
        raise ValueError(f"invalid {name} version {version!r}")
    url = spec.checksum_url_template.format(ver=clean)
    target = spec.checksum_filename_template.format(ver=clean)
    try:
        with urllib.request.urlopen(url, timeout=30) as response:
            body = response.read().decode("utf-8")
    except urllib.error.URLError as exc:
        raise RuntimeError(f"failed to download {url}: {exc}") from exc

    if url.startswith("https://api.github.com/"):
        import json

        data = json.loads(body)
        for asset in data.get("assets", ()):
            if asset.get("name") == target:
                digest = str(asset.get("digest", "")).removeprefix("sha256:").lower()
                if re.fullmatch(r"[0-9a-f]{64}", digest):
                    return digest
        raise RuntimeError(f"SHA-256 digest for {target} not found in {url}")

    for line in body.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1] == target:
            digest = parts[0].lower()
            if not re.fullmatch(r"[0-9a-f]{64}", digest):
                raise RuntimeError(f"invalid SHA-256 checksum for {target}")
            return digest
    raise RuntimeError(f"checksum for {target} not found in {url}")


def update_image_text(text: str, name: str, version: str) -> tuple[str, str]:
    spec = IMAGE_COMPONENTS[name]
    tag = spec.format_tag(version)
    pattern = re.compile(
        rf'("{re.escape(name)}":\s*"{re.escape(spec.repository)}:)([^"]+)(")'
    )
    matches = list(pattern.finditer(text))
    if len(matches) != 1:
        raise RuntimeError(
            f"expected 1 match for {name} in inventory.py, found {len(matches)}"
        )
    updated = pattern.sub(rf"\g<1>{tag}\g<3>", text, count=1)
    return updated, tag


def update_release_text(
    text: str, name: str, version: str, sha256: str
) -> tuple[str, str]:
    spec = RELEASE_COMPONENTS[name]
    clean = version.removeprefix("v")
    url = spec.url_template.format(ver=clean)
    replacements = (
        (r'("version":\s*")([^"]+)(")', clean),
        (r'("url":\s*")([^"]+)(")', url),
        (r'("sha256":\s*")([0-9a-f]{64})(")', sha256),
    )
    block_pattern = re.compile(
        rf"({re.escape(spec.block_name)}\s*=\s*\{{)(.*?)(\}})", re.DOTALL
    )
    match = block_pattern.search(text)
    if not match:
        raise RuntimeError(f"{spec.block_name} block not found in inventory.py")
    body = match.group(2)
    for pat, val in replacements:
        body, count = re.subn(pat, rf"\g<1>{val}\g<3>", body, count=1)
        if count != 1:
            raise RuntimeError(
                f"failed to update {spec.block_name} field matching {pat}"
            )
    updated = text[: match.start(2)] + body + text[match.end(2) :]
    return updated, clean


def check_mappings() -> None:
    text = INVENTORY.read_text(encoding="utf-8")
    for name, spec in sorted(IMAGE_COMPONENTS.items()):
        pattern = re.compile(
            rf'"{re.escape(name)}":\s*"{re.escape(spec.repository)}:[^"]+"'
        )
        matches = list(pattern.finditer(text))
        if len(matches) != 1:
            raise RuntimeError(
                f"mapping check failed for {name}: found {len(matches)} matches"
            )
    for name, spec in sorted(RELEASE_COMPONENTS.items()):
        if not re.search(
            rf'{re.escape(spec.block_name)}\s*=\s*\{{[^}}]*"version":\s*"[^"]+"[^}}]*"url":\s*"[^"]+"[^}}]*"sha256":\s*"[0-9a-f]{{64}}"',
            text,
            re.DOTALL,
        ):
            raise RuntimeError(f"mapping check failed for {name}")


def ensure_clean_inventory() -> None:
    status = subprocess.run(
        ["git", "status", "--porcelain", "--", str(INVENTORY.relative_to(ROOT))],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    if status.stdout.strip():
        raise RuntimeError(
            "inventory.py has uncommitted changes; commit or stash them before updating"
        )


def commit_update(component: str, version_label: str) -> None:
    subprocess.run(
        [
            "git",
            "commit",
            "--only",
            "-m",
            f"chore({component}): update to {version_label}",
            "--",
            str(INVENTORY.relative_to(ROOT)),
        ],
        cwd=ROOT,
        check=True,
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("component", nargs="?", metavar="COMPONENT")
    parser.add_argument("version", nargs="?", metavar="VERSION")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.list or args.check:
        return args
    if not args.component or not args.version:
        parser.error("Usage: make update <service> <version> [dry_run=1]")
    if args.component not in ALL_COMPONENTS:
        parser.error(
            f"unknown service {args.component!r}. "
            f"Available: {', '.join(ALL_COMPONENTS)}"
        )
    return args


def main() -> int:
    args = parse_args()
    try:
        if args.list:
            for name in ALL_COMPONENTS:
                print(f"  {name}")
            return 0
        if args.check:
            check_mappings()
            print(f"Validated {len(ALL_COMPONENTS)} component mappings.")
            return 0

        text = INVENTORY.read_text(encoding="utf-8")
        if args.component in RELEASE_COMPONENTS:
            sha256 = fetch_release_sha256(args.component, args.version)
            updated, label = update_release_text(
                text, args.component, args.version, sha256
            )
        else:
            updated, label = update_image_text(text, args.component, args.version)

        if updated == text:
            print(f"{args.component} is already at {label}")
            return 0

        if args.dry_run:
            print(f"[dry-run] Would update {args.component} to {label} in inventory.py")
            return 0

        ensure_clean_inventory()
        INVENTORY.write_text(updated, encoding="utf-8")
        commit_update(args.component, label)
        print(f"Updated {args.component} to {label} and committed inventory.py")
        return 0
    except (OSError, RuntimeError, subprocess.CalledProcessError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
