"""Shared types and helpers for Mashu systemd-sysext and systemd-confext trees."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

SYSEXT_NAME = "mashu"
CONFEXT_NAME = "mashu-etc"
OS_ID = "ubuntu"
OS_VERSION_ID = "26.04"


@dataclass(frozen=True)
class FileSpec:
    """Describe one regular file inside an extension tree."""

    content: str
    mode: int = 0o644


@dataclass(frozen=True)
class SymlinkSpec:
    """Describe one symbolic link inside an extension tree."""

    target: str


ExtensionEntry = FileSpec | SymlinkSpec


def normalize(text: str) -> str:
    """Trim outer whitespace and ensure one trailing newline."""
    return text.strip() + "\n"


def release_metadata() -> str:
    """Return extension-release metadata matching the target Ubuntu host."""
    return f"ID={OS_ID}\nVERSION_ID={OS_VERSION_ID}\n"


def sha256_entries(entries: list[tuple[str, ExtensionEntry]]) -> str:
    """Compute a deterministic SHA-256 digest over extension entries."""
    hasher = hashlib.sha256()
    for rel_path, entry in sorted(entries, key=lambda item: item[0]):
        hasher.update(rel_path.encode())
        if isinstance(entry, FileSpec):
            hasher.update(f":{entry.mode:o}:".encode("ascii"))
            hasher.update(entry.content.encode())
        else:
            hasher.update(f":symlink:{entry.target}".encode())
    return hasher.hexdigest()


def write_extension_tree(root: Path, entries: dict[str, ExtensionEntry]) -> None:
    """Materialize an extension tree into a staging directory."""
    for rel_path, entry in entries.items():
        target = root / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(entry, SymlinkSpec):
            target.symlink_to(entry.target)
        else:
            target.write_text(entry.content, encoding="utf-8")
            target.chmod(entry.mode)
