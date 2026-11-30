#!/usr/bin/env python3
"""Capture consistent SQLite and directory snapshots from Podman Quadlet volumes."""

import shutil
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

VOLUMES = Path("/var/lib/containers/storage/volumes")
DEST = Path("/var/lib/data/backup-capture")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def main() -> None:
    DEST.mkdir(mode=0o700, exist_ok=True)
    sqlite_sources = {
        "argus": VOLUMES / "systemd-argus-data/_data/argus.db",
        "forgejo": VOLUMES / "systemd-forgejo-data/_data/data/gitea.db",
        "pocket-id": VOLUMES / "systemd-pocket-id-data/_data/pocket-id.db",
        "pingvin-share": VOLUMES / "systemd-pingvin-share-data/_data/pingvin-share.db",
    }
    for name, source in sqlite_sources.items():
        require(
            source.is_file() and not source.is_symlink(),
            f"Invalid SQLite source: {source}",
        )
        temporary = DEST / f"{name}.sqlite.new"
        temporary.unlink(missing_ok=True)
        with tempfile.TemporaryDirectory(dir=DEST) as directory:
            database = Path(directory) / source.name
            shutil.copyfile(source, database)
            wal = source.with_name(source.name + "-wal")
            if wal.exists():
                require(
                    wal.is_file() and not wal.is_symlink(), f"Invalid WAL file: {wal}"
                )
                shutil.copyfile(wal, database.with_name(database.name + "-wal"))
            with (
                closing(sqlite3.connect(database)) as reader,
                closing(sqlite3.connect(temporary)) as writer,
            ):
                reader.backup(writer)
                require(
                    writer.execute("pragma quick_check").fetchone() == ("ok",),
                    f"SQLite integrity check failed for {name}",
                )
        temporary.chmod(0o600)
        temporary.replace(DEST / f"{name}.sqlite")

    dir_sources = {
        "pomerium": VOLUMES / "systemd-pomerium-data/_data/databroker",
        "syncthing": VOLUMES / "systemd-syncthing-data/_data/config",
    }
    for name, source in dir_sources.items():
        require(
            source.is_dir() and not source.is_symlink(),
            f"Invalid directory source: {source}",
        )
        temporary = DEST / f"{name}.new"
        if temporary.exists():
            shutil.rmtree(temporary)
        shutil.copytree(source, temporary)
        old = DEST / f"{name}.old"
        if old.exists():
            shutil.rmtree(old)
        target = DEST / name
        if target.exists():
            target.rename(old)
        temporary.rename(target)
        if old.exists():
            shutil.rmtree(old)


if __name__ == "__main__":
    main()
