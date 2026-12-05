from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from superwiki_core import __version__
from superwiki_core.api.admin import router as admin_router
from superwiki_core.api.agent import router as agent_router
from superwiki_core.api.assets import router as assets_router
from superwiki_core.application.auth import AuthError
from superwiki_core.application.errors import DomainServiceError
from superwiki_core.application.telemetry import telemetry
from superwiki_core.infrastructure.db.session import get_db_session


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await telemetry.started()
    try:
        yield
    finally:
        await telemetry.close()


app = FastAPI(
    title="SuperWiki Core API",
    version=__version__,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "tauri://localhost",
        "http://tauri.localhost",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(AuthError)
async def auth_error_handler(_request: Request, exc: AuthError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "code": exc.code,
            "message": exc.message,
            "request_id": str(uuid.uuid4()),
        },
    )


@app.exception_handler(DomainServiceError)
async def domain_error_handler(_request: Request, exc: DomainServiceError) -> JSONResponse:
    telemetry.record("core_error", {"error_code": exc.code, "component": "api"})
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "code": exc.code,
            "message": exc.message,
            "request_id": str(uuid.uuid4()),
            "details": exc.details,
        },
    )


@app.exception_handler(Exception)
async def unexpected_error_handler(_request: Request, _exc: Exception) -> JSONResponse:
    telemetry.record("core_error", {"error_code": "INTERNAL_ERROR", "component": "api"})
    return JSONResponse(status_code=500, content={"code": "INTERNAL_ERROR",
                        "message": "An unexpected core error occurred.", "request_id": str(uuid.uuid4())})


app.include_router(admin_router)
app.include_router(agent_router)
app.include_router(assets_router)


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok", "service": "superwiki-core", "version": __version__}


@app.get("/readyz")
async def readyz(session: Annotated[AsyncSession, Depends(get_db_session)]) -> JSONResponse:
    try:
        await session.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "db": "unreachable", "detail": str(exc)},
        )
    return JSONResponse(
        status_code=200,
        content={"status": "ready", "db": "connected", "service": "superwiki-core", "version": __version__},
    )
