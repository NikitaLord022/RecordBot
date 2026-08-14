"""Сборка FastAPI-приложения Mini App.

Живёт в ОДНОМ процессе с ботом (см. bot.py), чтобы переиспользовать общий
JobQueue для напоминаний и единый коннект к БД. Дополнительно отдаёт собранный
фронт (webapp/dist) как статику — тогда хватает одного HTTPS-origin и одного
туннеля.
"""

import logging
import os
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from telegram.ext import Application

from api.routes import router
from config.business_loader import BusinessConfig
from config.settings import Settings

logger = logging.getLogger(__name__)

# Папка с собранным фронтом (vite build → webapp/dist).
WEBAPP_DIST = Path(__file__).resolve().parent.parent / "webapp" / "dist"


def create_app(
    application: Application,
    business: BusinessConfig,
    settings: Settings,
    tz: ZoneInfo,
) -> FastAPI:
    app = FastAPI(title="DetailingBot Mini App API", docs_url="/api/docs")

    # Общее состояние — то же, что лежит в bot_data.
    app.state.application = application
    app.state.business = business
    app.state.settings = settings
    app.state.tz = tz

    # CORS: в деве фронт крутится на vite (localhost:5173). В проде фронт отдаётся
    # с того же origin, поэтому CORS фактически не нужен, но не мешает.
    allow_origins = os.getenv("WEBAPP_DEV_ORIGINS", "http://localhost:5173").split(",")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in allow_origins if o.strip()],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(router)

    @app.get("/api/health")
    async def health() -> dict:
        return {"ok": True, "business": business.info.name}

    # Статика фронта (если собран). SPA-fallback на index.html.
    if WEBAPP_DIST.exists():
        app.mount(
            "/assets",
            StaticFiles(directory=WEBAPP_DIST / "assets"),
            name="assets",
        )

        @app.get("/")
        async def index() -> FileResponse:
            return FileResponse(WEBAPP_DIST / "index.html")

        @app.get("/{full_path:path}")
        async def spa_fallback(full_path: str) -> FileResponse:
            # /api/* сюда не попадает (роуты выше). Всё остальное — SPA.
            candidate = WEBAPP_DIST / full_path
            if candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(WEBAPP_DIST / "index.html")
    else:
        logger.warning(
            "webapp/dist не найден — фронт не собран. Соберите: cd webapp && npm run build"
        )

    return app
