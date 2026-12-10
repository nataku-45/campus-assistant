"""Точка входа FastAPI."""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from threading import Event as StopEvent

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .api import admin, chat, planner, public
from .config import REPO_ROOT, settings
from .db import SessionLocal, init_db
from .security import ensure_seed_user
from .seed import seed_initial_data
from .services.agenda import sync_agenda


log = logging.getLogger(__name__)


async def agenda_loop(stop: StopEvent) -> None:
    interval = max(5, settings.agenda_sync_interval_minutes) * 60
    while not stop.is_set():
        try:
            succeeded = await asyncio.to_thread(sync_agenda, stop=stop)
        except Exception as exc:
            log.error("agenda sync failed (%s)", type(exc).__name__)
            succeeded = 0
        await asyncio.sleep(interval if succeeded else min(interval, 300))


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    with SessionLocal() as db:
        # Первый редактор нужен всегда: без него не войти даже в пустую панель.
        ensure_seed_user(db)
        # Справочники вуза (группы, расписание, объединения) — всегда.
        # Демонстрационные события — только если DEMO_DATA_ENABLED=true.
        seed_initial_data(db)
    stop = StopEvent()
    task = asyncio.create_task(agenda_loop(stop)) if settings.agenda_auto_sync else None
    try:
        yield
    finally:
        stop.set()
        if task is not None:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description=(
        "Сервис навигации по внеучебной деятельности Московского Политеха. "
        "Публичная часть — без регистрации, редакторская — за закрытым входом."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(public.router)
app.include_router(planner.router)
app.include_router(chat.router)
app.include_router(admin.router)


@app.get("/vk.txt", include_in_schema=False)
def block_vk_token() -> None:
    """Токен VK лежит вне dist и не должен раздаваться даже при случайном копировании."""
    raise HTTPException(status_code=404, detail="Не найдено")


# Собранный frontend раздаётся тем же процессом (production-режим).
DIST_DIR = REPO_ROOT / "frontend" / "dist"
if DIST_DIR.is_dir():
    app.mount("/assets", StaticFiles(directory=DIST_DIR / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa_fallback(full_path: str):
        if full_path.startswith(("api/", "media/")):
            raise HTTPException(status_code=404, detail="Не найдено")
        candidate = (DIST_DIR / full_path).resolve()
        if DIST_DIR.resolve() in candidate.parents and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(DIST_DIR / "index.html")
