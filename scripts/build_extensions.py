#!/usr/bin/env python3
"""Build Mashu systemd-sysext and systemd-confext squashfs images."""

from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from extensions import (
    CONFEXT_NAME,
    SYSEXT_NAME,
    build_confext_tree,
    build_sysext_tree,
    write_extension_tree,
)
from inventory import IMAGES, SERVICE_IDS, servers


def _sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def build_images(
    output_dir: Path,
    *,
    staging_only: bool = False,
) -> tuple[Path, Path]:
    """Write extension staging trees and optionally pack squashfs .raw images."""
    domain = servers[0][1]["domain_name"]
    output_dir.mkdir(parents=True, exist_ok=True)

    sysext_stage = output_dir / f"{SYSEXT_NAME}.stage"
    confext_stage = output_dir / f"{CONFEXT_NAME}.stage"
    for stage in (sysext_stage, confext_stage):
        if stage.exists():
            shutil.rmtree(stage)

    write_extension_tree(sysext_stage, build_sysext_tree(domain, SERVICE_IDS, IMAGES))
    write_extension_tree(confext_stage, build_confext_tree())

    if staging_only:
        return sysext_stage, confext_stage

    mksquashfs = shutil.which("mksquashfs")
    if mksquashfs is None:
        raise RuntimeError(
            "mksquashfs is required to build .raw images (or pass --staging-only)"
        )

    sysext_raw = output_dir / f"{SYSEXT_NAME}.raw"
    confext_raw = output_dir / f"{CONFEXT_NAME}.raw"
    for stage, raw_path in ((sysext_stage, sysext_raw), (confext_stage, confext_raw)):
        subprocess.run(
            [mksquashfs, str(stage), str(raw_path), "-all-root", "-noappend", "-quiet"],
            check=True,
        )
    return sysext_raw, confext_raw


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO_ROOT / "build",
        help="Output directory for staging trees and .raw images",
    )
    parser.add_argument(
        "--staging-only",
        action="store_true",
        help="Materialize staging directories without packing squashfs images",
    )
    args = parser.parse_args()

    first, second = build_images(args.output, staging_only=args.staging_only)
    if args.staging_only:
        print(f"Staged {first} and {second}")
    else:
        print(f"{first} sha256={_sha256_file(first)}")
        print(f"{second} sha256={_sha256_file(second)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
