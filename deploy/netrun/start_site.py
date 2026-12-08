"""Install the snapshot only into an empty data volume, then run FastAPI."""

import logging
import os
from pathlib import Path
import secrets
import shutil
import tempfile

ROOT = Path(__file__).resolve().parent


def install_once(source: Path, target: Path) -> None:
    if target.exists():
        return
    staged = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as temp:
            staged = Path(temp.name)
            with source.open("rb") as original:
                shutil.copyfileobj(original, temp)
            temp.flush()
            os.fsync(temp.fileno())
        os.link(staged, target)
    except FileExistsError:
        pass
    finally:
        if staged is not None:
            staged.unlink()


def configure() -> None:
    data = Path(os.environ.get("CAMPUS_DATA_DIR", "/data")).resolve()
    db = data / "campus.db"
    media = data / "media"
    media.mkdir(parents=True, exist_ok=True)
    if not db.exists():
        seed = ROOT / "seed"
        logging.warning("Installing initial snapshot in %s", data)
        for item in (seed / "media").iterdir():
            install_once(item, media / item.name)
        install_once(seed / "campus.db", db)

    os.environ.update(DATABASE_URL=f"sqlite:///{db.as_posix()}", MEDIA_DIR=str(media))
    os.environ.setdefault("COOKIE_SECURE", "true")
    os.environ.setdefault("DEMO_DATA_ENABLED", "false")
    os.environ.setdefault("BOOTSTRAP_REFERENCE_DATA", "false")
    os.environ.setdefault("AGENDA_AUTO_SYNC", "false")
    os.environ.setdefault("SEED_ADMIN_PASSWORD", secrets.token_urlsafe(32))


if __name__ == "__main__":
    configure()
    import sys
    import uvicorn

    sys.path.insert(0, str(ROOT / "backend"))
    uvicorn.run("app.main:app", host=os.environ.get("HOST", "0.0.0.0"),
                port=int(os.environ.get("PORT", "8080")), workers=1,
                access_log=False, proxy_headers=False)
