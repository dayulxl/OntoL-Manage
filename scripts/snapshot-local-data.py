"""Create a consistent local-data overlay for offline Docker packaging."""

import shutil
import sqlite3
import sys
from pathlib import Path


def backup_sqlite(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(f"file:{source.as_posix()}?mode=ro", uri=True) as src:
        with sqlite3.connect(destination) as dst:
            src.backup(dst)
            if dst.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise RuntimeError(f"SQLite backup failed validation: {source}")


def main(root: Path, snapshot: Path) -> None:
    db_dir = root / "infrastructure/db"
    chroma_dir = root / "infrastructure/chromadb/data"
    uploads_dir = root / "infrastructure/storage/uploads"
    for name in ("ontol.db", "ontol_sys.db"):
        backup_sqlite(db_dir / name, snapshot / "db" / name)

    shutil.copytree(
        chroma_dir,
        snapshot / "chroma",
        ignore=shutil.ignore_patterns("chroma.sqlite3", "chroma.sqlite3-wal", "chroma.sqlite3-shm"),
    )
    backup_sqlite(chroma_dir / "chroma.sqlite3", snapshot / "chroma/chroma.sqlite3")
    if uploads_dir.is_dir():
        shutil.copytree(uploads_dir, snapshot / "uploads")
    else:
        (snapshot / "uploads").mkdir(parents=True)
    print(f"Local data snapshot ready: {snapshot}", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
