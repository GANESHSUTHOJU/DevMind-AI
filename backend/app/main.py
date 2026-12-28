from __future__ import annotations

import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import (
    agents,
    auth,
    execution,
    files,
    knowledge,
    operations,
    projects,
    quality,
    workflows,
    ws,
)
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.database.session import init_db
from app.observability.metrics import setup_telemetry


@asynccontextmanager
async def lifespan(app: FastAPI):  # noqa: ARG001
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL)
    setup_telemetry()
    init_db()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="DevMind AI 2.0 API",
        description="Autonomous Agentic Software Engineering Operating System",
        version="2.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        response = await call_next(request)
        response.headers["X-Request-ID"] = req_id
        return response

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):  # noqa: ARG001
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error", "type": exc.__class__.__name__},
        )

    prefix = settings.API_V1_PREFIX
    app.include_router(auth.router, prefix=prefix)
    app.include_router(projects.router, prefix=prefix)
    app.include_router(files.router, prefix=prefix)
    app.include_router(agents.router, prefix=prefix)
    app.include_router(workflows.router, prefix=prefix)
    app.include_router(execution.router, prefix=prefix)
    app.include_router(quality.router, prefix=prefix)
    app.include_router(knowledge.router, prefix=prefix)
    app.include_router(operations.router, prefix=prefix)
    app.include_router(ws.router, prefix=prefix)

    @app.get("/health", tags=["Health"])
    def health_check():
        return {"status": "healthy", "service": settings.APP_NAME, "version": "2.0.0"}

    return app


app = create_app()
