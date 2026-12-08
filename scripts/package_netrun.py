"""Create a private Netrun ZIP from the built frontend and a live SQLite snapshot."""

import argparse
from contextlib import closing
import re
from pathlib import Path, PurePosixPath
import sqlite3
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]


def snapshot(db_path: Path, destination: Path) -> list[str]:
    with closing(sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True)) as current:
        with closing(sqlite3.connect(destination)) as copy:
            current.backup(copy)
            copy.execute("PRAGMA secure_delete = ON")
            copy.execute("DELETE FROM editor_sessions")
            copy.commit()
            copy.execute("VACUUM")
            if copy.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise ValueError("SQLite snapshot failed integrity check")
            return [row[0] for row in copy.execute(
                "SELECT DISTINCT image_path FROM sources WHERE image_path IS NOT NULL"
            )]


def tree(base: str, suffixes: set[str] | None = None):
    for path in sorted((ROOT / base).rglob("*")):
        relative = path.relative_to(ROOT)
        if not path.is_file() or path.is_symlink():
            continue
        if any(part.startswith(".") or part == "__pycache__" for part in relative.parts):
            continue
        if suffixes is not None and path.suffix.lower() not in suffixes:
            continue
        yield path, relative.as_posix()


def package(output: Path) -> None:
    if not (ROOT / "frontend/dist/index.html").is_file():
        raise ValueError("Missing frontend/dist/index.html; build the frontend first")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        temp = Path(tmp)
        db = temp / "campus.db"
        references = snapshot(ROOT / "campus.db", db)
        assets = {}
        image_pattern = r"[A-Za-z0-9_.-]+\.(png|jpe?g|webp)"
        for value in references:
            parts = PurePosixPath(value).parts
            if (len(parts) != 2 or parts[0] != "media"
                    or not re.fullmatch(image_pattern, parts[1], re.I)):
                raise ValueError(f"Unexpected media reference: {value!r}")
            path = ROOT / parts[0] / parts[1]
            if not path.is_file() or path.is_symlink():
                print(f"WARNING: source references missing media: {value}", file=sys.stderr)
        for path in sorted((ROOT / "media").glob("*")):
            if path.is_file() and not path.is_symlink() and re.fullmatch(image_pattern, path.name, re.I):
                assets[path] = f"seed/media/{path.name}"

        bundle = temp / "package.zip"
        with ZipFile(bundle, "w", ZIP_DEFLATED) as archive:
            for name in ("Dockerfile", "start_site.py"):
                archive.write(ROOT / "deploy/netrun" / name, name)
            requirements = (ROOT / "backend/requirements.txt").read_text(encoding="utf-8")
            runtime = [line.replace("uvicorn[standard]", "uvicorn") for line in requirements.splitlines()
                       if line.strip() and not line.startswith(("#", "psycopg", "pytest"))]
            archive.writestr("requirements.txt", "\n".join(runtime) + "\n")
            archive.write(db, "seed/campus.db")
            archive.writestr("seed/media/", b"")
            for path, name in (*tree("backend/app", {".py"}), *tree("frontend/dist"),
                               *tree("fixtures", {".csv", ".json", ".txt", ".png"}), *assets.items()):
                if path.suffix.lower() != ".map":
                    archive.write(path, name)
        bundle.replace(output)
    print(f"{output}: {output.stat().st_size} bytes; {len(assets)} media files")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "logs" / "campus-assistant-netrun.private.zip")
    args = parser.parse_args()
    try:
        package(args.output.resolve())
    except (OSError, sqlite3.Error, ValueError) as exc:
        parser.exit(1, f"Packaging failed: {exc}\n")
